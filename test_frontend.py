"""Run frontend syntax and DOM logic with macOS JavaScriptCore, without a port."""
import ctypes
from pathlib import Path

import pytest


@pytest.fixture
def javascript():
    try:
        engine = ctypes.CDLL('/System/Library/Frameworks/JavaScriptCore.framework/JavaScriptCore')
    except OSError:
        pytest.skip('JavaScriptCore is not available on this platform')
    pointer = ctypes.c_void_p
    engine.JSGlobalContextCreate.argtypes = [pointer]
    engine.JSGlobalContextCreate.restype = pointer
    engine.JSStringCreateWithUTF8CString.argtypes = [ctypes.c_char_p]
    engine.JSStringCreateWithUTF8CString.restype = pointer
    engine.JSEvaluateScript.argtypes = [pointer, pointer, pointer, pointer, ctypes.c_int, ctypes.POINTER(pointer)]
    engine.JSEvaluateScript.restype = pointer
    engine.JSValueToStringCopy.argtypes = [pointer, pointer, ctypes.POINTER(pointer)]
    engine.JSValueToStringCopy.restype = pointer
    engine.JSStringGetMaximumUTF8CStringSize.argtypes = [pointer]
    engine.JSStringGetMaximumUTF8CStringSize.restype = ctypes.c_size_t
    engine.JSStringGetUTF8CString.argtypes = [pointer, ctypes.c_char_p, ctypes.c_size_t]
    engine.JSStringRelease.argtypes = [pointer]
    engine.JSGlobalContextRelease.argtypes = [pointer]
    context = engine.JSGlobalContextCreate(None)

    def evaluate(source):
        script = engine.JSStringCreateWithUTF8CString(source.encode())
        exception = pointer()
        engine.JSEvaluateScript(context, script, None, None, 1, ctypes.byref(exception))
        engine.JSStringRelease(script)
        if exception:
            text = engine.JSValueToStringCopy(context, exception, None)
            size = engine.JSStringGetMaximumUTF8CStringSize(text)
            buffer = ctypes.create_string_buffer(size)
            engine.JSStringGetUTF8CString(text, buffer, size)
            engine.JSStringRelease(text)
            pytest.fail(buffer.value.decode())

    yield evaluate
    engine.JSGlobalContextRelease(context)


@pytest.fixture
def frontend(javascript):
    harness = r'''
    const nodes = new Map();
    class FakeElement {
      constructor(tag) { this.tag=tag;this.children=[];this.dataset={};this.attrs={};this.value='';this.checked=false;this._text='';this.classes=new Set();this.classList={toggle:(key,on)=>{if(on)this.classes.add(key);else this.classes.delete(key);}}; }
      append(...children) { this.children.push(...children); }
      replaceChildren(...children) { this._text='';this.children=[...children]; }
      set textContent(text) { this._text=String(text);this.children=[]; }
      get textContent() { return this._text+this.children.map(c=>c.textContent).join(''); }
      setAttribute(key,value) {this.attrs[key]=value;}
      get firstChild() {return this.children[0];}
    }
    const document = {
      getElementById:id=>{if(!nodes.has(id))nodes.set(id,new FakeElement('div'));return nodes.get(id);},
      createElement:tag=>new FakeElement(tag),
      querySelectorAll:selector=>{
        const all=[]; const walk=node=>{if(node.className==='sentence')all.push(node);node.children.forEach(walk);};
        walk(document.getElementById('comparison'));return all;
      }
    };
    const localStorage={getItem:()=>null,setItem:()=>{}};
    const window={addEventListener:()=>{},confirm:()=>true};
    function assert(condition,label){if(!condition)throw Error(label);}
    '''
    source = Path(__file__).with_name('static').joinpath('app.js').read_text()
    # Bootstrap/network are covered separately; execute all other initialization.
    source = source.removesuffix('controls();refresh();\n')
    javascript(harness + source)
    return javascript


def test_sentence_selection_rendering_and_parent_replacement(frontend):
    javascript = frontend
    tests = r'''
    const a = 'First sentence. Second sentence!\n\n<script>safe</script> 末句。';
    const b = 'Changed sentence. Another sentence.';
    dataset={file:'test.json',version:'v1',source_version:'s1',items:[{answers:{cc:{answer:a},ce:{answer:b}}}]};
    selected=[['answers','cc','answer'],['answers','ce','answer']];
    $('diff-toggle').checked=true;
    diffCache={key:JSON.stringify([a,b]),chunks:[[{kind:'delete',text:a}],[{kind:'insert',text:b}]]};
    renderCompare();
    const cards=$('comparison').children;
    assert(cards[0].children[1].textContent===a,'upper text must remain lossless');
    assert(cards[1].children[1].textContent===b,'lower text must remain lossless');
    assert($('context').value===a+'\n\n'+b,'prompt must contain only selected string values');
    assert(document.querySelectorAll('.sentence').length>=4,'sentence splitting');
    cards[0].children[1].children[0].onclick();
    cards[1].children[1].children[0].onclick();
    assert(sentencePicks[0].text==='First sentence.','select exact upper sentence');
    assert(sentencePicks[1].text==='Changed sentence.','select exact lower sentence');
    assert(!$('similarity').disabled,'two selected sentences enable comparison');
    cards[0].children[1].children[0].onclick();
    assert($('similarity').disabled,'deselect disables comparison');
    $('diff-toggle').checked=false;
    selected=[['answers','cc']];
    selectPath(['answers','cc','answer']);
    assert(selected.length===1 && selected[0].length===3,'inner selection replaces parent');
    assert(sentencePicks.every(p=>p===null),'changing field resets sentence picks');
    assert(readableText({cc:{answer:'Only text'}})==='Only text','no ancestor labels');
    assert(sentenceSegments(a).map(s=>s.text).join('')===a,'segmentation must preserve source');
    '''
    # Keep JS escapes intact: raw Python strings contain the intended JS \n escapes.
    javascript(tests)
    javascript(r'''
      selected=[['answers','cc','answer'],['answers','ce','answer']];
      renderCompare();
      const live=$('comparison').children;
      live[0].children[1].children[0].onclick();
      live[1].children[1].children[0].onclick();
      globalThis.sentRequest=null;
      api=async(route,body)=>{
        globalThis.sentRequest={route,body};
        return {similarity:0.75,elapsed_seconds:0.01,model_path:'local',token_counts:[4,4]};
      };
      $('similarity').onclick();
    ''')
    javascript(r'''
      assert(sentRequest.route==='/api/similarity','local route');
      assert(sentRequest.body.texts.length===2,'send exactly two sentences');
      assert(sentRequest.body.texts[0]==='First sentence.','upper sentence only');
      assert(sentRequest.body.texts[1]==='Changed sentence.','lower sentence only');
      assert(!('key' in sentRequest.body),'no API key');
      assert($('similarity-result').textContent.includes('0.7500'),'display cosine score');
      globalThis.resolveStale=null;
      api=()=>new Promise(resolve=>{globalThis.resolveStale=resolve;});
      $('similarity').onclick();
      resetSentences();
      resolveStale({similarity:1,elapsed_seconds:1,model_path:'old',token_counts:[4,4]});
    ''')
    javascript("assert($('similarity-result').textContent==='', 'ignore stale semantic response');")


def test_pinned_fields_restore_exact_nested_paths(frontend):
    frontend(r'''
      const stored=new Map();
      localStorage.getItem=key=>stored.get(key) ?? null;
      localStorage.setItem=(key,value)=>stored.set(key,value);
      dataset={file:'nested.json',items:[
        {answers:{cc:{answer:'Correct one',note:'Never include this'},ce:{answer:'Error one'}}},
        {answers:{cc:{answer:'Correct two',note:'Other sibling'},ce:{answer:'Error two'}}},
        {answers:{cc:{note:'Missing answer'},ce:{answer:'Error three'}}},
        {answers:{cc:{answer:'Correct four'},ce:{answer:'Error four'}}}
      ]};
      selected=[['answers','cc','answer'],['answers','ce','answer']];
      index=0;
      $('pin-fields').onclick();
      assert(pinnedPaths.length===2,'pin both fields');
      assert(stored.has('ba-en-pinned-fields:nested.json'),'persist per dataset');
      index=1;showItem();
      assert(selected.length===2,'restore two fields on navigation');
      assert($('context').value==='Correct two\n\nError two','use new instance leaf text');
      assert(!$('context').value.includes('sibling'),'exclude siblings');
      index=2;showItem();
      assert(selected.length===1,'skip missing leaf');
      assert($('context').value==='Error three','no stale content or parent fallback');
      assert($('pinned-fields').textContent.includes('missing'),'show missing warning');
      index=3;showItem();
      assert(selected.length===2 && $('context').value==='Correct four\n\nError four','recover missing path on later instance');
      $('clear').onclick();
      assert(selected.length===0 && pinnedPaths.length===2,'clear current without losing pins');
      showItem();
      assert(selected.length===2,'restore after clear and navigation');
      const originalPins=JSON.stringify(pinnedPaths);
      dataset.file='other.json';
      assert(loadPinnedPaths().length===0,'isolate datasets');
      dataset.file='nested.json';
      assert(JSON.stringify(loadPinnedPaths())===originalPins,'restore stored nested paths');
      $('unpin-fields').onclick();
      assert(pinnedPaths.length===0 && selected.length===2,'unpin keeps current view');
      index=0;showItem();
      assert(selected.length===0,'unpin stops auto selection');
      assert(hasPath({'a.b':[{answer:'yes'}]},['a.b',0,'answer']),'literal keys and numeric array index');
      assert(!hasPath({'a.b':[{answer:'yes'}]},['a','b',0,'answer']),'never split dotted keys');
      assert(!hasPath({list:[{answer:'yes'}]},['list','0','answer']),'numeric vs string index');
      assert(!hasPath({answers:null},['answers','cc']),'null parent does not crash');
      assert(!hasPath({},['toString']),'only own JSON fields');
      assert(hasPath({value:''},['value']),'empty string is a present field');
      stored.set(pinStorageKey(),'not JSON');
      assert(loadPinnedPaths().length===0,'ignore corrupted saved config');
      const deep={a:{b:{c:{d:{e:{f:{answer:'deep text'}}}}}}};
      assert(childPaths(deep,[]).some(p=>pathKey(p)===pathKey(['a','b','c','d','e','f','answer'])),'deep nested leaves remain selectable');
    ''')


def test_reference_panel_and_name_only_field_list(frontend):
    frontend(r'''
      const stored=new Map();
      localStorage.getItem=key=>stored.get(key) ?? null;
      localStorage.setItem=(key,value)=>stored.set(key,value);
      dataset={file:'reference.json',items:[
        {question:'Unique question content',answers:{cc:{answer:'Upper only',note:'Hidden sibling'},ce:{answer:'Lower only'}},rubric:[{description:'Reference first'}]},
        {question:'Second question',answers:{cc:{answer:'Upper second'},ce:{answer:'Lower second'}},rubric:[{description:'Reference second'}]},
        {question:'Third question',answers:{cc:{answer:'Upper third'},ce:{answer:'Lower third'}}}
      ]};
      $('diff-toggle').checked=false;
      selected=[['answers','cc','answer'],['answers','ce','answer']];
      index=0;renderFields();renderCompare();
      assert(!$('fields').textContent.includes('Unique question content'),'left hides question content');
      assert(!$('fields').textContent.includes('Hidden sibling'),'left hides nested values');
      assert($('fields').textContent.includes('cc › answer'),'left keeps nested field names');
      const oldSelection=JSON.stringify(selected),oldPrompt=$('context').value;
      $('reference-panel').hidden=true;
      $('reference-toggle').onclick();
      assert(!$('reference-panel').hidden,'reference panel opens');
      assert($('reference-toggle').attrs['aria-expanded']==='true','expanded state');
      $('reference-field').value=JSON.stringify(['rubric',0,'description']);
      $('reference-add').onclick();
      assert(referencePaths.length===1,'add exact nested reference');
      assert($('reference-content').textContent.includes('Reference first'),'show nested text');
      $('reference-field').value=JSON.stringify(['rubric',0,'description']);
      $('reference-add').onclick();
      assert(referencePaths.length===1,'ignore duplicate reference');
      $('reference-field').value=JSON.stringify(['question']);
      $('reference-add').onclick();
      assert(referencePaths.length===2,'support multiple references');
      assert(JSON.stringify(selected)===oldSelection && $('context').value===oldPrompt,'reference does not change compare fields or prompt');
      $('reference-close').onclick();
      assert($('reference-panel').hidden && referencePaths.length===2,'close retains reference fields');
      index=1;showItem();
      $('reference-toggle').onclick();
      assert($('reference-content').textContent.includes('Reference second'),'update reference for new instance');
      assert(!$('reference-content').textContent.includes('Reference first'),'never retain previous instance text');
      index=2;showItem();
      assert($('reference-content').textContent.includes('missing from the current instance'),'report missing reference path');
      assert(!$('reference-content').textContent.includes('Reference second'),'missing reference clears old text');
      assert(JSON.stringify(loadReferencePaths())===JSON.stringify(referencePaths),'remember fields per dataset');
      dataset.file='other.json';
      assert(loadReferencePaths().length===0,'reference settings isolated by dataset');
      dataset.file='reference.json';
      const firstReference=$('reference-content').children[0];
      firstReference.children[0].children[1].onclick();
      assert(referencePaths.length===1,'remove individual reference');
      index=0;renderFields();
      const answerCard=$('fields').children.find(card=>card.children[0].textContent.includes('answers'));
      const inner=answerCard.children[1].children.find(button=>button.textContent==='cc › answer');
      inner.onclick();
      assert($('context').value==='Upper only','name-only list still selects exact inner value');
    ''')


def test_four_cards_counts_numeric_and_prompt_subset(frontend):
    frontend(r'''
      const stored=new Map();
      localStorage.getItem=key=>stored.get(key) ?? null;
      localStorage.setItem=(key,value)=>stored.set(key,value);
      dataset={file:'four.json',items:[
        {answers:{cc:{answer:'First sentence.'},ce:{answer:'Second sentence.'}},score:0,decimal:2.5,fifth:'Extra'},
        {answers:{cc:{answer:'Next first.'},ce:{answer:'Next second.'}},score:5,decimal:0.75}
      ],version:'v1',source_version:'s1'};
      index=0;$('diff-toggle').checked=false;
      for (const path of [['answers','cc','answer'],['answers','ce','answer'],['score'],['decimal']]) selectPath(path);
      assert(selected.length===4,'select four entries');
      assert($('comparison').children.length===4,'render four cards');
      assert($('comparison').children[2].children[1].textContent==='0','display zero');
      assert($('comparison').children[3].children[1].textContent==='2.5','display decimals');
      assert($('comparison').children[2].children[2].textContent.includes('1 characters'),'count numeric text');
      assert(countLabel('Hello world!').includes('2 words'),'word count');
      assert(countLabel('😀').includes('1 characters'),'Unicode character count');
      selectPath(['fifth']);assert(selected.length===4,'reject fifth entry');
      const checks=$('prompt-fields').children;
      checks[0].children[0].checked=false;checks[0].children[0].onchange();
      checks[2].children[0].checked=false;checks[2].children[0].onchange();
      assert(promptPaths().length===2,'subset of enlarged entries');
      assert($('context').value==='Second sentence.\n\n2.5','exclude unchecked entries but include numeric content');
      $('pin-fields').onclick();index=1;showItem();
      assert(selected.length===4 && loadPinnedPaths().length===4,'persist and restore four pins');
      assert($('context').value==='Next second.\n\n0.75','retain prompt subset on navigation');
      $('diff-b').value='3';$('diff-b').onchange();
      assert(diffPair[1]===3 && diffTexts()[1]==='0.75','choose diff pair among four');
      $('diff-a').value='3';$('diff-a').onchange();
      assert(diffPair[0]!==diffPair[1],'diff pair stays distinct');
      const cards=$('comparison').children;
      cards[2].children[1].children[0].onclick();
      cards[3].children[1].children[0].onclick();
      assert(sentencePicks.every(Boolean),'pick sentences from third and fourth cards');
      assert(sentencePicks[0].side===2 && sentencePicks[1].side===3,'track arbitrary card source');
      globalThis.reviewRequest=null;
      api=async(route,body)=>{globalThis.reviewRequest={route,body};return {response_text:'Advice',raw_response:{model:'mock'},elapsed_seconds:0};};
      $('instruction').value='Review instruction';$('key').value='secret';$('model').value='mock';
      $('review').onclick();
    ''')
    frontend(r'''
      assert(reviewRequest.route==='/api/review','review route');
      assert(JSON.stringify(reviewRequest.body.paths)===JSON.stringify([['answers','ce','answer'],['decimal']]),'send only checked paths');
    ''')


def test_named_prompt_save_and_reload(frontend):
    frontend(r'''
      const stored=new Map();
      localStorage.getItem=key=>stored.get(key) ?? null;
      localStorage.setItem=(key,value)=>stored.set(key,value);
      $('key').value='DO-NOT-SAVE-KEY';
      $('prompt-name').value='Concept validation';$('instruction').value='My custom prompt\nSecond line.';
      $('prompt-save').onclick();
      assert(loadPromptLibrary().length===1,'save named instruction');
      assert(!stored.get('ba-review-en-prompts').includes('DO-NOT-SAVE-KEY'),'do not persist credential');
      $('instruction').value='Different draft';$('prompt-library').value='Concept validation';
      $('prompt-load').onclick();
      assert($('instruction').value==='My custom prompt\nSecond line.','restore exact newlines');
      $('instruction').value='Updated instruction';$('prompt-save').onclick();
      assert(loadPromptLibrary().length===1 && loadPromptLibrary()[0].text==='Updated instruction','update same name after confirmation');
      const original=stored.get('ba-review-en-prompts');
      window.confirm=()=>false;$('instruction').value='Declined overwrite';$('prompt-save').onclick();
      assert(stored.get('ba-review-en-prompts')===original,'cancel overwrite keeps saved version');
      $('prompt-name').value='';$('prompt-save').onclick();
      assert(stored.get('ba-review-en-prompts')===original,'reject empty name');
      stored.set('ba-review-en-prompts','bad json');
      assert(loadPromptLibrary().length===0,'ignore invalid storage');
    ''')
