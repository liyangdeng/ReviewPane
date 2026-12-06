'use strict';
const $ = id => document.getElementById(id);
let token, dataset = null, index = 0, selected = [], aiReview = null, dirty = false, busy = false;
let pinnedPaths = [];
let referencePaths = [];
let diffPair=[0,1];
let promptExcludedPaths=new Set();
let sentencePicks = [null, null], semanticPending = false, semanticEpoch = 0;
let diffCache = null, diffPendingKey = null, diffFailedKey = null;
const pretty = value => typeof value === 'string' ? value : JSON.stringify(value, null, 2);
// Display primitive values without JSON containers or ancestor labels.
function textParagraphs(value) {
  if (value === null) return ['null'];
  if (typeof value !== 'object') return [String(value)];
  if (value !== null && typeof value === 'object') return Object.values(value).flatMap(textParagraphs);
  return [];
}
function readableText(value) {
  return textParagraphs(value).join('\n\n');
}
const pathKey = path => JSON.stringify(path);
const pathLabel = path => path.map(String).join(' › ');
function element(tag, cls, text) { const el = document.createElement(tag); if (cls) el.className = cls; if (text !== undefined) el.textContent = text; return el; }
function message(text, error = false) { $('message').textContent = text; $('message').className = error ? 'error' : ''; }
async function api(route, body) {
  const response = await fetch(route, { method:'POST', headers:{'Content-Type':'application/json','X-Review-Token':token}, body:JSON.stringify(body) });
  const result = await response.json(); if (!response.ok) throw new Error(result.error || 'Request failed'); return result;
}
function identity() { return {file:dataset.file, version:dataset.version, source_version:dataset.source_version, index}; }
function canLeave() { return !dirty || window.confirm('This review has unsaved changes. Discard them?'); }
function controls() {
  $('review').disabled = busy || !dataset || !promptPaths().length;
  $('save').disabled = busy || !dataset || !dataset.items.length;
  for (const id of ['file','instance','prev','next','refresh','clear','search']) $(id).disabled = busy;
  $('pin-fields').disabled = busy || !dataset || !selected.length;
  $('unpin-fields').disabled = busy || !pinnedPaths.length;
  $('prev').disabled = busy || !dataset || index === 0;
  $('next').disabled = busy || !dataset || index >= dataset.items.length-1;
}
function valueAt(path) { return path.reduce((value,key) => value[key], dataset.items[index]); }
function hasPath(item, path) {
  let value = item;
  for (const key of path) {
    if (value === null || typeof value !== 'object' ||
        (Array.isArray(value) ? !Number.isInteger(key) || key < 0 : typeof key !== 'string') ||
        !Object.prototype.hasOwnProperty.call(value, key)) return false;
    value = value[key];
  }
  return true;
}
function pinStorageKey() { return 'ba-en-pinned-fields:' + dataset.file; }
function loadPinnedPaths() {
  try {
    const saved = JSON.parse(localStorage.getItem(pinStorageKey()) || '[]');
    if (!Array.isArray(saved) || saved.length > 4) return [];
    return saved.filter(path => Array.isArray(path) && path.length && path[0] !== 'validation_reviews' &&
      path.every(key => typeof key === 'string' || (Number.isInteger(key) && key >= 0)))
      .filter((path,i,all) => all.findIndex(p=>pathKey(p)===pathKey(path))===i);
  } catch { return []; }
}
function persistPins() {
  try { localStorage.setItem(pinStorageKey(), JSON.stringify(pinnedPaths)); }
  catch { message('Pinned fields apply to this page, but the browser did not allow persistent storage.', true); }
}
function renderPins() {
  const container = $('pinned-fields'); container.replaceChildren();
  if (!pinnedPaths.length) {
    container.textContent='No pinned fields. Select 1–4 fields, then pin them.'; return;
  }
  const item=dataset?.items[index];
  pinnedPaths.forEach((path,i)=>{
    const present=hasPath(item,path);
    container.append(element('div',present?'pinned-path':'pinned-path missing',
      `${i+1}. ${pathLabel(path)}${present?'':' (missing in this instance)'}`));
  });
  container.append(element('div','', 'Restored when switching instances. Use “Pin current fields” to update the selection.'));
}
$('pin-fields').onclick=()=>{
  if (busy || !dataset || !selected.length) return;
  pinnedPaths=selected.map(path=>[...path]); persistPins();renderPins();controls();
};
$('unpin-fields').onclick=()=>{
  if (busy || !dataset) return;
  pinnedPaths=[];persistPins();renderPins();controls();
};
function selectPath(path) {
  if (busy) return;
  const found = selected.findIndex(p => pathKey(p) === pathKey(path));
  if (found >= 0) selected.splice(found, 1);
  else {
    // An inner field replaces its selected parent instead of sending both.
    const overlaps = p => p.every((part,i) => part === path[i]) || path.every((part,i) => part === p[i]);
    const remaining = selected.filter(p => !overlaps(p));
    if (remaining.length >= 4) { message('Four fields are already selected. Deselect one or click “Clear selection”.', true); return; }
    selected = [...remaining, path];
  }
  diffPair=[0,1]; resetSentences(); renderFields(); renderCompare();
}
function childPaths(value, prefix) {
  if (value === null || typeof value !== 'object') return [];
  return Object.entries(value).flatMap(([key, child]) => {
    const path = [...prefix, Array.isArray(value) ? Number(key) : key];
    return [path, ...childPaths(child,path)];
  });
}
function renderFields() {
  $('fields').replaceChildren(); if (!dataset || !dataset.items.length) return;
  const query = $('search').value.toLowerCase();
  for (const [key,value] of Object.entries(dataset.items[index])) {
    const nestedPaths=key === 'validation_reviews' ? [] : childPaths(value,[key]);
    if (query && !([key,...nestedPaths.map(pathLabel)].join(' ')).toLowerCase().includes(query)) continue;
    const chosen = selected.some(path => pathKey(path) === pathKey([key]));
    const card = element('div', 'field' + (chosen ? ' selected' : ''));
    const button = element('button', 'field-button');
    button.append(element('div','field-label',key + (chosen ? '  ✓' : '  ↗')));
    button.disabled = busy || key === 'validation_reviews'; button.onclick = () => selectPath([key]); card.append(button);
    if (key !== 'validation_reviews') {
      const nested = element('div','nested');
      for (const path of nestedPaths) {
        const chip = element('button',selected.some(p=>pathKey(p)===pathKey(path))?'selected':'',pathLabel(path.slice(1)));
        chip.disabled = busy; chip.onclick = () => selectPath(path); nested.append(chip);
      }
      if (nested.children.length) card.append(nested);
    }
    $('fields').append(card);
  }
}
function referenceStorageKey() { return 'ba-en-reference-fields:' + dataset.file; }
function loadReferencePaths() {
  try {
    const saved=JSON.parse(localStorage.getItem(referenceStorageKey()) || '[]');
    if (!Array.isArray(saved)) return [];
    return saved.filter(path=>Array.isArray(path) && path.length && path[0]!=='validation_reviews' &&
      path.every(key=>typeof key==='string' || (Number.isInteger(key) && key>=0)))
      .filter((path,i,all)=>all.findIndex(p=>pathKey(p)===pathKey(path))===i);
  } catch { return []; }
}
function persistReferencePaths() {
  try { localStorage.setItem(referenceStorageKey(),JSON.stringify(referencePaths)); }
  catch { message('Reference fields apply to this page, but the browser did not allow persistent storage.',true); }
}
function renderReference() {
  const picker=$('reference-field'), previous=picker.value;
  picker.replaceChildren();
  const placeholder=element('option','',dataset?'Select a field (including nested fields)':'Open a dataset first');
  placeholder.value='';picker.append(placeholder);
  const item=dataset?.items[index];
  if (item) for (const [key,value] of Object.entries(item)) {
    if (key==='validation_reviews') continue;
    for (const path of [[key],...childPaths(value,[key])]) {
      const option=element('option','',pathLabel(path)); option.value=pathKey(path);picker.append(option);
    }
  }
  picker.value=[...picker.children].some(option=>option.value===previous)?previous:'';
  picker.disabled=!item; $('reference-add').disabled=!item;
  const content=$('reference-content');content.replaceChildren();
  if (!referencePaths.length) { content.append(element('p','hint','Add fields for reference.'));return; }
  for (const path of referencePaths) {
    const card=element('article','reference-card'), header=element('div','reference-card-title');
    const remove=element('button','','×');remove.setAttribute('aria-label','Remove reference field '+pathLabel(path));
    remove.onclick=()=>{referencePaths=referencePaths.filter(p=>pathKey(p)!==pathKey(path));persistReferencePaths();renderReference();};
    header.append(element('span','',pathLabel(path)),remove);
    const present=hasPath(item,path);
    card.append(header,element('div',present?'reference-text':'reference-text missing',
      present?(readableText(valueAt(path)) || '(empty field)'):'This field is missing from the current instance'));
    content.append(card);
  }
}
function toggleReference(open) {
  $('reference-panel').hidden=!open;
  $('reference-toggle').setAttribute('aria-expanded',String(open));
  $('reference-toggle').textContent=open?'Close reference panel':'Open reference panel';
  if (open) renderReference();
}
$('reference-toggle').onclick=()=>toggleReference($('reference-panel').hidden);
$('reference-close').onclick=()=>toggleReference(false);
$('reference-add').onclick=()=>{
  if (!dataset || !$('reference-field').value) return;
  const path=JSON.parse($('reference-field').value);
  if (hasPath(dataset.items[index],path) && !referencePaths.some(p=>pathKey(p)===pathKey(path))) {
    referencePaths.push(path);persistReferencePaths();renderReference();
  }
};
window.addEventListener('keydown',event=>{
  if(event.key==='Escape' && !$('reference-panel').hidden) toggleReference(false);
});
// A floating, non-modal panel leaves the three-column layout unchanged.
let referenceDrag=null;
$('reference-drag').onpointerdown=event=>{
  if (event.target.closest('button')) return;
  const box=$('reference-panel').getBoundingClientRect();
  referenceDrag={x:event.clientX-box.left,y:event.clientY-box.top};
  $('reference-drag').setPointerCapture(event.pointerId);event.preventDefault();
};
$('reference-drag').onpointermove=event=>{
  if (!referenceDrag) return;
  const panel=$('reference-panel'),box=panel.getBoundingClientRect();
  panel.style.left=Math.max(0,Math.min(window.innerWidth-box.width,event.clientX-referenceDrag.x))+'px';
  panel.style.top=Math.max(0,Math.min(window.innerHeight-box.height,event.clientY-referenceDrag.y))+'px';
  panel.style.right='auto';
};
$('reference-drag').onpointerup=$('reference-drag').onpointercancel=()=>{referenceDrag=null;};
function countLabel(text) {
  const words=typeof Intl.Segmenter==='function'
    ? [...new Intl.Segmenter('en',{granularity:'word'}).segment(text)].filter(p=>p.isWordLike).length
    : (text.trim()?text.trim().split(/\s+/).length:0);
  const characters=[...text.replace(/\s/gu,'')].length;
  return `${words} words · ${characters} characters`;
}
function diffTexts() {
  return diffPair.filter(i=>i<selected.length).map(i=>readableText(valueAt(selected[i])));
}
function renderDiffSelectors() {
  if (diffPair.some(i=>i>=selected.length)) diffPair=[0,1];
  ['diff-a','diff-b'].forEach((id,slot)=>{
    const picker=$(id);picker.replaceChildren();
    selected.forEach((path,i)=>{const option=element('option','',`${i+1}. ${pathLabel(path)}`);option.value=String(i);picker.append(option);});
    picker.value=String(diffPair[slot]);picker.disabled=selected.length<2;
  });
}
['diff-a','diff-b'].forEach((id,slot)=>{
  $(id).onchange=()=>{
    const next=Number($(id).value),other=1-slot,old=diffPair[slot];
    if (diffPair[other]===next) diffPair[other]=old;
    diffPair[slot]=next;diffFailedKey=null;renderCompare();
  };
});
function promptPaths() { return selected.filter(path=>!promptExcludedPaths.has(pathKey(path))); }
function renderPromptFields() {
  const container=$('prompt-fields');container.replaceChildren();
  if (!selected.length) container.append(element('div','hint','Select fields on the left to read them here.'));
  selected.forEach((path,i)=>{
    const label=element('label','inline-control'),checkbox=element('input');
    checkbox.type='checkbox';checkbox.checked=!promptExcludedPaths.has(pathKey(path));checkbox.disabled=busy;
    checkbox.onchange=()=>{
      if(checkbox.checked)promptExcludedPaths.delete(pathKey(path));else promptExcludedPaths.add(pathKey(path));
      $('context').value=promptPaths().map(path=>readableText(valueAt(path))).join('\n\n');controls();
    };
    label.append(checkbox,element('span','',`${i+1}. ${pathLabel(path)}`));container.append(label);
  });
  $('context').value=promptPaths().map(path=>readableText(valueAt(path))).join('\n\n');
}
function loadPromptLibrary() {
  try {
    const saved=JSON.parse(localStorage.getItem('ba-review-en-prompts') || '[]');
    return Array.isArray(saved)?saved.filter(p=>p && typeof p.name==='string' && typeof p.text==='string'):[];
  } catch { return []; }
}
function renderPromptLibrary(chosen='') {
  const picker=$('prompt-library');picker.replaceChildren();
  const placeholder=element('option','','Select saved instructions');placeholder.value='';picker.append(placeholder);
  loadPromptLibrary().forEach(p=>{const option=element('option','',p.name);option.value=p.name;picker.append(option);});
  picker.value=chosen;
}
$('prompt-save').onclick=()=>{
  const name=$('prompt-name').value.trim(),text=$('instruction').value;
  if (!name || !text.trim()) { $('prompt-feedback').textContent='Please enter a name and review instructions.';return; }
  const library=loadPromptLibrary(),existing=library.findIndex(p=>p.name===name);
  if(existing>=0 && !window.confirm('A prompt with this name already exists. Update it?'))return;
  const saved={name,text,saved_at:new Date().toISOString()};
  if(existing>=0)library[existing]=saved;else library.push(saved);
  try {localStorage.setItem('ba-review-en-prompts',JSON.stringify(library));renderPromptLibrary(name);$('prompt-feedback').textContent='Saved. Available across datasets.';}
  catch {$('prompt-feedback').textContent='Save failed: the browser did not allow persistent storage.';}
};
$('prompt-load').onclick=()=>{
  const saved=loadPromptLibrary().find(p=>p.name===$('prompt-library').value);
  if(!saved){$('prompt-feedback').textContent='Please select a saved prompt first.';return;}
  if($('instruction').value!==saved.text && !window.confirm('Loading will replace the current review instructions. Continue?'))return;
  $('instruction').value=saved.text;$('prompt-name').value=saved.name;
  try {localStorage.setItem('ba-review-en-instruction',saved.text);}catch {}
  $('prompt-feedback').textContent='Loaded.';
};
renderPromptLibrary();
function renderCompare() {
  $('selection-info').textContent = `${selected.length} / 4 fields selected · Click a field to deselect`;
  $('comparison').replaceChildren(); $('comparison').className = `comparison count-${selected.length}` + (selected.length === 1 ? ' single' : '');
  if (!selected.length) { const empty=element('div','empty'); empty.append(element('span','empty-symbol','⇄'),element('h2','','Select fields on the left for closer reading'),element('p','','Select up to four fields for comparison.')); $('comparison').append(empty); }
  const texts = selected.map(path => readableText(valueAt(path)));
  renderDiffSelectors();
  const pairTexts=diffTexts();
  const diffKey = JSON.stringify(pairTexts);
  for (const [side, path] of selected.entries()) {
    const card=element('article','reading-card'), header=element('div','reading-title');
    const remove=element('button','','×'); remove.setAttribute('aria-label','Deselect '+pathLabel(path)); remove.disabled=busy; remove.onclick=()=>selectPath(path);
    header.title=pathLabel(path);
    header.append(element('span','',String(path[path.length - 1])),remove);
    const slot=diffPair.indexOf(side);
    const count=element('div','reading-count',countLabel(texts[side]));
    count.title='Words use browser word segmentation; characters exclude whitespace.';
    card.append(header, sentenceBody(side, texts[side], $('diff-toggle').checked && slot>=0 && diffCache?.key === diffKey ? diffCache.chunks[slot] : null), count); $('comparison').append(card);
  }
  renderPromptFields();
  updateSentenceControls();
  refreshDiff(pairTexts, diffKey);
  controls();
}
function resetSentences() {
  sentencePicks = [null, null]; semanticEpoch++; semanticPending = false;
  $('similarity-result').textContent = '';
}
function updateSentenceControls() {
  for (const [side, id] of ['sentence-a','sentence-b'].entries()) {
    const text = sentencePicks[side]?.text;
    $(id).textContent = `Sentence ${side+1}: ${text || 'No sentence selected'}`;
    $(id).title = text || '';
  }
  $('similarity').disabled = semanticPending || !sentencePicks.every(Boolean);
  $('similarity').textContent = semanticPending ? 'Computing locally…' : 'Compare sentences';
}
function sentenceSegments(text) {
  if (typeof Intl.Segmenter === 'function') {
    return [...new Intl.Segmenter('en', {granularity:'sentence'}).segment(text)]
      .map(part => ({text:part.segment, start:part.index}));
  }
  return [...text.matchAll(/[^.!?。！？\n]+[.!?。！？]*\s*|[.!?。！？\n]+/g)]
    .map(part => ({text:part[0], start:part.index}));
}
function sentenceBody(side, text, chunks) {
  const body = element('div','reading-body');
  let offset = 0;
  const ranges = (chunks || [{kind:'equal',text}]).map(chunk => {
    const range = {...chunk, start:offset, end:offset + chunk.text.length};
    offset = range.end; return range;
  });
  for (const segment of sentenceSegments(text)) {
    const sentence = element('span','sentence');
    sentence.dataset.side = side; sentence.dataset.start = segment.start;
    const selectable = Boolean(segment.text.trim());
    if (selectable) {
      sentence.tabIndex=0; sentence.setAttribute('role','button');
      sentence.title='Click to select this sentence for local semantic comparison';
      const isPicked = sentencePicks.some(p=>p?.side===side && p.start===segment.start);
      sentence.classList.toggle('picked', isPicked); sentence.setAttribute('aria-pressed',String(isPicked));
      const pick = () => {
        semanticEpoch++; semanticPending=false; $('similarity-result').textContent='';
        const existing=sentencePicks.findIndex(p=>p?.side===side && p.start===segment.start);
        if (existing>=0) sentencePicks[existing]=null;
        else {
          const empty=sentencePicks.findIndex(p=>p===null);
          sentencePicks[empty>=0?empty:1]={side,start:segment.start,text:segment.text.trim()};
        }
        for (const node of document.querySelectorAll('.sentence')) {
          const chosen = sentencePicks.some(p=>p?.side===Number(node.dataset.side) && p.start===Number(node.dataset.start));
          node.classList.toggle('picked',chosen); node.setAttribute('aria-pressed',String(chosen));
        }
        updateSentenceControls();
      };
      sentence.onclick=pick;
      sentence.onkeydown=event=>{if(event.key==='Enter' || event.key===' '){event.preventDefault();pick();}};
    }
    const end = segment.start + segment.text.length;
    for (const range of ranges) {
      const left=Math.max(segment.start,range.start), right=Math.min(end,range.end);
      if (right > left) sentence.append(element('span',range.kind==='equal'?'':`diff-${range.kind}`,text.slice(left,right)));
    }
    body.append(sentence);
  }
  return body;
}
async function refreshDiff(texts, key) {
  if (!$('diff-toggle').checked || texts.length !== 2) { $('diff-state').textContent=''; return; }
  if (diffCache?.key === key) { $('diff-state').textContent='Text changes do not indicate correctness'; return; }
  if (diffPendingKey === key || diffFailedKey === key) return;
  diffPendingKey=key; $('diff-state').textContent='Computing differences…';
  try {
    const result=await api('/api/diff',{texts});
    const currentKey=JSON.stringify(diffTexts());
    if (currentKey===key) { diffCache={key,chunks:result.chunks}; renderCompare(); }
  } catch(error) { diffFailedKey=key; $('diff-state').textContent=error.message; }
  finally { if(diffPendingKey===key) diffPendingKey=null; }
}
$('diff-toggle').onchange=()=>{diffFailedKey=null; renderCompare();};
$('clear-sentences').onclick=()=>{resetSentences();renderCompare();};
$('embedding-path').value=localStorage.getItem('ba-en-embedding-path') || '';
$('embedding-path').oninput=()=>{
  semanticEpoch++; semanticPending=false; $('similarity-result').textContent='';
  localStorage.setItem('ba-en-embedding-path',$('embedding-path').value);updateSentenceControls();
};
$('similarity').onclick=async()=>{
  if (!sentencePicks.every(Boolean) || semanticPending) return;
  const epoch=++semanticEpoch;
  semanticPending=true; updateSentenceControls(); $('similarity-result').textContent='Initial model loading may take a moment…';
  try {
    const result=await api('/api/similarity',{texts:sentencePicks.map(p=>p.text),model_path:$('embedding-path').value});
    if(epoch!==semanticEpoch) return;
    $('similarity-result').textContent=`Cosine similarity ${result.similarity.toFixed(4)} · CPU · ${result.elapsed_seconds}s`;
    $('similarity-result').title=`Model: ${result.model_path}; sentence token counts: ${result.token_counts.join(' / ')}; not an accuracy score`;
  } catch(error) { if(epoch===semanticEpoch) $('similarity-result').textContent=error.message; }
  finally { if(epoch===semanticEpoch){semanticPending=false;updateSentenceControls();} }
};
function showItem() {
  diffPair=[0,1]; resetSentences(); selected=pinnedPaths.filter(path=>hasPath(dataset.items[index],path)).map(path=>[...path]); aiReview=null; dirty=false; $('status').value='pending'; $('notes').value=''; $('search').value='';
  $('result').textContent='Review suggestions will appear here.'; $('ai-state').textContent='Not requested';
  $('counter').textContent=dataset.items.length ? `${index+1} / ${dataset.items.length}` : 'Empty dataset'; $('instance').value=String(index);
  const history=dataset.items[index]?.validation_reviews || [];
  $('history-count').textContent=Array.isArray(history)?history.length:'Invalid format'; $('history').replaceChildren();
  if (Array.isArray(history)) for (const record of [...history].reverse()) {
    const entry=element('div','history-entry'); entry.append(element('strong','',`${record.human_status} · ${record.saved_at}`),element('div','',record.human_notes || 'No human notes'));
    if (record.ai_review) { const details=element('details'); details.append(element('summary','','View AI suggestions and review context'),element('pre','result',pretty(record.ai_review))); entry.append(details); }
    $('history').append(entry);
  }
  renderPins(); renderFields(); renderCompare(); renderReference(); if (!dataset.items.length) $('save').disabled=true;
}
async function openFile(name) {
  try { dataset=await api('/api/load',{file:name}); index=0; promptExcludedPaths=new Set(); pinnedPaths=loadPinnedPaths(); referencePaths=loadReferencePaths();
    $('instance').replaceChildren(); dataset.items.forEach((item,i)=>{ const label=item.question_id ?? item.id ?? i+1; const option=element('option','',`${i+1}. ${label} · ${(item.question || item.type || '').slice(0,70)}`); option.value=String(i); $('instance').append(option); });
    showItem(); message(`Opened ${name} · ${dataset.items.length} instances${dataset.reviewed_copy?' · Reviewed copy restored':''}`);
  } catch (error) { message(error.message,true); $('file').value=dataset?.file || ''; }
}
async function refresh() {
  try { const response=await fetch('/api/bootstrap'); const data=await response.json(); token=data.token; if (!$('embedding-path').value) $('embedding-path').value=data.embedding_model_path; const current=dataset?.file || ''; $('file').replaceChildren(element('option','','Select a JSON file'));
    $('file').firstChild.value=''; for (const name of data.files) {const option=element('option','',name); option.value=name; $('file').append(option);} $('file').value=current;
    $('data-directory').textContent='Dataset · '+data.data_directory;
    message(data.files.length ? `Found ${data.files.length} JSON files. Select a dataset to begin.` : `No JSON files found. Copy your datasets into ${data.data_directory}, then click “Refresh files”.`);
  } catch(error) { message('Cannot connect to the local service: '+error.message,true); }
}
$('file').onchange=()=>{if (!$('file').value || !canLeave()) {$('file').value=dataset?.file || '';return;} openFile($('file').value);};
$('instance').onchange=()=>{if(canLeave()){index=Number($('instance').value);showItem();}else $('instance').value=String(index);};
$('prev').onclick=()=>{if(canLeave() && index>0){index--;showItem();}};
$('next').onclick=()=>{if(canLeave() && index<dataset.items.length-1){index++;showItem();}};
$('search').oninput=renderFields; $('clear').onclick=()=>{resetSentences();selected=[];renderFields();renderCompare();}; $('refresh').onclick=refresh;
$('notes').oninput=$('status').onchange=()=>{dirty=true;};
$('instruction').value=localStorage.getItem('ba-review-en-instruction') || $('instruction').value;
$('model').value=localStorage.getItem('ba-review-en-model') || $('model').value;
$('instruction').oninput=()=>localStorage.setItem('ba-review-en-instruction',$('instruction').value);
$('model').oninput=()=>localStorage.setItem('ba-review-en-model',$('model').value);
$('review').onclick=async()=>{
  if (aiReview && !window.confirm('A new request will replace the unsaved AI suggestions. Continue?')) return;
  busy=true;controls();renderFields();renderCompare();$('review').textContent='DeepSeek is reviewing…'; message('Contacting DeepSeek. Please wait (up to about 180 seconds).');
  try { const result=await api('/api/review',{...identity(),paths:promptPaths(),key:$('key').value,model:$('model').value,instruction:$('instruction').value}); aiReview=result; dirty=true; $('result').textContent=result.response_text; $('ai-state').textContent=`${result.raw_response.model || result.requested_model} · ${result.elapsed_seconds}s`; message('AI suggestions received. Enter your human review decision, then save the record.'); }
  catch(error){message(error.message,true);}
  finally{busy=false;controls();renderFields();renderCompare();$('review').textContent='Send selected fields for review ↗';}
};
$('save').onclick=async()=>{
  busy=true;controls();
  try{const result=await api('/api/save',{...identity(),status:$('status').value,notes:$('notes').value,ai_review:aiReview}); dataset=result.dataset; showItem(); message('Saved: '+result.saved_to);}
  catch(error){message(error.message,true);}
  finally{busy=false;controls();}
};
window.addEventListener('beforeunload',event=>{if(dirty || busy){event.preventDefault();event.returnValue='';}});
controls();refresh();
