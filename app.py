"""Local dataset review UI. Local embedding models are loaded only on demand."""
from __future__ import annotations

import sys

if sys.version_info < (3, 10):
    raise SystemExit('Python 3.10+ is required. Set up a venv or Conda environment as described in README.md.')

import argparse
import hashlib
import json
import math
import re
from collections import OrderedDict
from difflib import SequenceMatcher
import secrets
import threading
import time
import uuid
import webbrowser
from datetime import datetime, timezone
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data'
OUTPUT = ROOT / 'reviewed'
LOCK = threading.Lock()
TOKEN = secrets.token_urlsafe(32)
EMBED_LOCK = threading.Lock()
EMBED_MODEL = None
EMBED_PATH = None
EMBED_CACHE = OrderedDict()
DEFAULT_EMBED_MODEL = ROOT / 'models' / 'all-MiniLM-L6-v2'



def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def safe_path(base: Path, name: str) -> Path:
    path = (base / name).resolve()
    if not path.is_relative_to(base.resolve()) or path.suffix != '.json':
        raise ValueError('Invalid JSON path.')
    return path


def instances(document: object) -> tuple[list, str | None]:
    """Accept an array, common wrapped arrays, or a single object."""
    if isinstance(document, list):
        rows, container = document, None
    elif isinstance(document, dict):
        candidates = [k for k in ('items', 'questions', 'instances', 'data')
                      if isinstance(document.get(k), list)]
        if len(candidates) > 1:
            raise ValueError('Multiple candidate data arrays found; the instance container is ambiguous.')
        container = candidates[0] if candidates else None
        rows = document[container] if container else [document]
    else:
        raise ValueError('The dataset must be an object or an array of objects.')
    if not all(isinstance(row, dict) for row in rows):
        raise ValueError('Every instance must be a JSON object.')
    return rows, container


def load_dataset(name: str) -> dict:
    source = safe_path(DATA, name)
    source_raw = source.read_bytes()
    target = safe_path(OUTPUT, name)
    raw = target.read_bytes() if target.exists() else source_raw
    document = json.loads(raw)
    rows, _ = instances(document)
    return {'file': name, 'document': document, 'items': rows,
            'version': digest(raw), 'source_version': digest(source_raw),
            'reviewed_copy': target.exists()}


def selected_values(item: dict, paths: list) -> list:
    if not isinstance(paths, list) or not 1 <= len(paths) <= 4:
        raise ValueError('Please select 1–4 fields.')
    values = []
    for path in paths:
        if not isinstance(path, list) or not path or path[0] == 'validation_reviews':
            raise ValueError('Invalid field path.')
        value = item
        for part in path:
            if isinstance(value, list) and type(part) is int:
                value = value[part]
            elif isinstance(value, dict) and isinstance(part, str):
                value = value[part]
            else:
                raise ValueError('Invalid field path.')
        values.append({'path': path, 'value': value})
    return values


def current_item(payload: dict) -> tuple[dict, dict]:
    dataset = load_dataset(payload['file'])
    if dataset['version'] != payload['version'] or dataset['source_version'] != payload['source_version']:
        raise ValueError('The file has been modified externally. Reopen the dataset before continuing.')
    index = payload['index']
    if type(index) is not int or not 0 <= index < len(dataset['items']):
        raise ValueError('Invalid instance index.')
    return dataset, dataset['items'][index]


def text_paragraphs(value: object) -> list[str]:
    """Extract primitive text without adding keys or ancestor labels."""
    if value is None:
        return ['null']
    if isinstance(value, bool):
        return ['true' if value else 'false']
    if isinstance(value, (int, float)):
        if isinstance(value, int):
            return [str(value)]
        if not math.isfinite(value):
            raise ValueError('Numeric fields must contain finite values.')
        if value == 0:
            return ['0']
        # Use the browser's decimal/exponent cutoffs for the prompt preview.
        if 1e-6 <= abs(value) < 1e21:
            number = format(Decimal(str(value)), 'f')
            return [number.rstrip('0').rstrip('.') if '.' in number else number]
        mantissa, exponent = str(value).lower().split('e')
        mantissa = mantissa.removesuffix('.0')
        return [f'{mantissa}e{int(exponent):+d}']
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [text for child in value.values() for text in text_paragraphs(child)]
    if isinstance(value, list):
        return [text for child in value for text in text_paragraphs(child)]
    return []


def text_diff(payload: dict) -> dict:
    """Return lossless, token-level changes for two text passages."""
    texts = payload.get('texts')
    if (not isinstance(texts, list) or len(texts) != 2
            or not all(isinstance(text, str) and len(text) <= 50000 for text in texts)):
        raise ValueError('Please select two texts, each with at most 50,000 characters.')
    # Match CJK characters separately, retaining whitespace and punctuation.
    pattern = r'[\u3400-\u9fff]|[^\W_]+|_|\s+|[^\w\s]'
    a, b = [re.findall(pattern, text) for text in texts]
    if len(a) + len(b) > 12000:
        raise ValueError('Text is too long. Select smaller fields for comparison.')
    chunks = [[], []]
    for tag, i1, i2, j1, j2 in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if i1 != i2:
            chunks[0].append({'kind': 'equal' if tag == 'equal' else 'delete',
                              'text': ''.join(a[i1:i2])})
        if j1 != j2:
            chunks[1].append({'kind': 'equal' if tag == 'equal' else 'insert',
                              'text': ''.join(b[j1:j2])})
    return {'chunks': chunks}


def load_embedding_model(model_path: str):
    """Load a local Sentence Transformer once, with remote code disabled."""
    global EMBED_MODEL, EMBED_PATH
    path = Path(model_path).expanduser().resolve()
    if not (path / 'modules.json').is_file():
        raise ValueError('Local Sentence Transformer model not found. Follow the README to prepare it or enter a model directory.')
    if EMBED_MODEL is not None and EMBED_PATH == str(path):
        return EMBED_MODEL
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError:
        raise ValueError('Missing sentence-transformers dependency. Install requirements.txt as described in the README.') from None
    # Release the previous model before loading another to limit memory use.
    EMBED_MODEL = None
    EMBED_PATH = None
    EMBED_CACHE.clear()
    try:
        model = SentenceTransformer(str(path), device='cpu', local_files_only=True,
                                    trust_remote_code=False)
    except Exception:
        raise ValueError('Failed to load the local model. Check the model files and dependency versions.') from None
    EMBED_MODEL, EMBED_PATH = model, str(path)
    return model


def cosine_similarity(a: tuple, b: tuple) -> float:
    if len(a) != len(b) or not a:
        raise ValueError('The model returned empty vectors or inconsistent dimensions.')
    denominator = math.sqrt(sum(x*x for x in a) * sum(x*x for x in b))
    if not denominator or not math.isfinite(denominator):
        raise ValueError('The model returned an invalid vector.')
    score = sum(x*y for x, y in zip(a, b)) / denominator
    if not math.isfinite(score):
        raise ValueError('The model returned an invalid similarity score.')
    return max(-1.0, min(1.0, score))


def sentence_similarity(payload: dict) -> dict:
    """Compare only the two explicitly selected sentences, entirely locally."""
    texts = payload.get('texts')
    if (not isinstance(texts, list) or len(texts) != 2
            or not all(isinstance(t, str) and t.strip() and len(t) <= 10000 for t in texts)):
        raise ValueError('Please select two nonempty sentences (at most 10,000 characters each).')
    model_path = payload.get('model_path') or str(DEFAULT_EMBED_MODEL)
    if not isinstance(model_path, str):
        raise ValueError('The model directory must be a string.')
    started = time.monotonic()
    with EMBED_LOCK:
        model = load_embedding_model(model_path)
        lengths = [len(model.tokenizer.encode(t, add_special_tokens=True, truncation=False)) for t in texts]
        if any(length > model.max_seq_length for length in lengths):
            raise ValueError(f'The selected sentence exceeds the model limit of {model.max_seq_length} tokens. Select a shorter sentence; no truncation was performed.')
        vectors = []
        for text in texts:
            if text not in EMBED_CACHE:
                try:
                    encoded = model.encode([text], batch_size=1, show_progress_bar=False,
                                           normalize_embeddings=True, convert_to_numpy=True)
                    EMBED_CACHE[text] = tuple(float(v) for v in encoded[0])
                except Exception:
                    raise ValueError('Local sentence encoding failed. Check the model and dependencies.') from None
            EMBED_CACHE.move_to_end(text)
            vectors.append(EMBED_CACHE[text])
            if len(EMBED_CACHE) > 256:
                EMBED_CACHE.popitem(last=False)
        score = cosine_similarity(*vectors)
        return {'similarity': score, 'metric': 'cosine', 'model_path': EMBED_PATH,
                'device': 'cpu', 'texts': texts, 'token_counts': lengths,
                'max_seq_length': model.max_seq_length,
                'elapsed_seconds': round(time.monotonic() - started, 3)}


def request_review(payload: dict) -> dict:
    _, item = current_item(payload)
    selected = selected_values(item, payload['paths'])
    key = str(payload.get('key', '')).strip()
    model = str(payload.get('model', '')).strip()
    instruction = str(payload.get('instruction', '')).strip()
    if not key or not model or not instruction:
        raise ValueError('Please enter an API key, model name, and the first prompt section.')
    content = '\n\n'.join(text for field in selected for text in text_paragraphs(field['value']))
    if not content.strip():
        raise ValueError('The selected fields are empty. Select fields containing content.')
    request_body = {'model': model, 'messages': [
        {'role': 'system', 'content': instruction},
        {'role': 'user', 'content': content}], 'stream': False}
    request = Request('https://api.deepseek.com/chat/completions',
                      data=json.dumps(request_body).encode(), method='POST',
                      headers={'Content-Type': 'application/json',
                               'Authorization': f'Bearer {key}'})
    start = time.monotonic()
    try:
        with urlopen(request, timeout=180) as response:
            raw = json.load(response)
    except HTTPError as error:
        # Never reflect upstream bodies or authorization values to logs/UI.
        raise ValueError(f'DeepSeek HTTP {error.code}: check the API key, balance, and model name, or try again later.') from None
    except (URLError, TimeoutError):
        raise ValueError('DeepSeek connection failed or timed out. Check your network and try again.') from None
    try:
        answer = raw['choices'][0]['message']['content']
        if not isinstance(answer, str) or not answer.strip():
            raise ValueError
    except (KeyError, IndexError, TypeError, ValueError):
        raise ValueError('DeepSeek returned no valid text. This result was not saved.') from None
    return {'id': str(uuid.uuid4()), 'timestamp': datetime.now(timezone.utc).isoformat(),
            'provider': 'DeepSeek', 'requested_model': model,
            'prompt_part_1': instruction, 'prompt_part_2': content,
            'selected_fields': selected, 'response_text': answer,
            'raw_response': raw, 'elapsed_seconds': round(time.monotonic() - start, 3),
            'request_parameters': {'stream': False, 'other_parameters': 'provider defaults'},
            'source_sha256': payload['source_version']}


def save_review(payload: dict) -> dict:
    """Append annotations to a derived dataset; never alter source data."""
    with LOCK:
        dataset, item = current_item(payload)
        status = payload.get('status')
        if status not in ('pending', 'accepted', 'needs_changes', 'rejected'):
            raise ValueError('Invalid review status.')
        history = item.get('validation_reviews', [])
        if not isinstance(history, list):
            raise ValueError('Existing validation_reviews is not an array; cannot append safely.')
        record = {'review_id': str(uuid.uuid4()),
                  'saved_at': datetime.now(timezone.utc).isoformat(),
                  'instance_index': payload['index'],
                  'instance_id': item.get('question_id', item.get('id')),
                  'source_file': payload['file'],
                  'source_sha256': dataset['source_version'],
                  'human_status': status, 'human_notes': str(payload.get('notes', '')),
                  'ai_review': payload.get('ai_review')}
        if record['ai_review'] is not None:
            selected = selected_values(item, [v['path'] for v in record['ai_review']['selected_fields']])
            if selected != record['ai_review']['selected_fields']:
                raise ValueError('The AI review does not match the current instance.')
        item['validation_reviews'] = history + [record]
        target = safe_path(OUTPUT, payload['file'])
        target.parent.mkdir(parents=True, exist_ok=True)
        # Preserve every saved version before replacing the working copy.
        if target.exists():
            backup = ROOT / 'history' / str(uuid.uuid4()) / payload['file']
            backup.parent.mkdir(parents=True, exist_ok=True)
            backup.write_bytes(target.read_bytes())
        temporary = target.with_name(target.name + '.tmp')
        temporary.write_text(json.dumps(dataset['document'], ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        temporary.replace(target)
        return {'saved_to': str(target), 'dataset': load_dataset(payload['file'])}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_args: object) -> None:
        pass

    def send_json(self, value: object, status: int = 200) -> None:
        raw = json.dumps(value, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(raw)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        if self.headers.get('Host') != f'127.0.0.1:{self.server.server_port}':
            self.send_error(403)
            return
        if self.path == '/api/bootstrap':
            self.send_json({'token': TOKEN, 'data_directory': str(DATA),
                'output_directory': str(OUTPUT), 'embedding_model_path': str(DEFAULT_EMBED_MODEL), 'files': sorted(
                str(p.relative_to(DATA)) for p in DATA.rglob('*.json')
                if p.resolve().is_relative_to(DATA.resolve()))})
            return
        assets = {'/': ('index.html', 'text/html'), '/app.js': ('app.js', 'text/javascript'),
                  '/style.css': ('style.css', 'text/css')}
        if self.path not in assets:
            self.send_error(404)
            return
        name, content_type = assets[self.path]
        raw = (ROOT / 'static' / name).read_bytes()
        self.send_response(200)
        self.send_header('Content-Type', content_type + '; charset=utf-8')
        self.send_header('Content-Length', str(len(raw)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', "default-src 'self'; style-src 'self'; script-src 'self'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self) -> None:
        expected = f'127.0.0.1:{self.server.server_port}'
        if (self.headers.get('Host') != expected or self.headers.get('X-Review-Token') != TOKEN
                or self.headers.get('Origin') not in (None, f'http://{expected}')):
            self.send_error(403)
            return
        try:
            length = int(self.headers.get('Content-Length', 0))
            if not 0 < length <= 8_000_000:
                raise ValueError('The request body is empty or too large.')
            payload = json.loads(self.rfile.read(length))
            routes = {'/api/load': lambda p: load_dataset(p['file']),
                      '/api/review': request_review, '/api/save': save_review,
                      '/api/diff': text_diff, '/api/similarity': sentence_similarity}
            if self.path not in routes:
                self.send_error(404)
                return
            self.send_json(routes[self.path](payload))
        except (ValueError, KeyError, TypeError, IndexError, OSError) as error:
            self.send_json({'error': str(error)}, 400)


def configure_workspace(data_dir: Path | None = None) -> None:
    """Resolve input relative to the caller; keep generated files in this tool."""
    global DATA
    if data_dir is None:
        DATA = ROOT / 'data'
        DATA.mkdir(parents=True, exist_ok=True)
    else:
        DATA = data_dir.expanduser().resolve()
        if not DATA.is_dir():
            raise ValueError(f'Data directory does not exist: {DATA}')
    # Never allow generated review copies to become source datasets.
    for generated in (OUTPUT.resolve(), (ROOT / 'history').resolve()):
        if DATA.is_relative_to(generated) or generated.is_relative_to(DATA):
            raise ValueError('The data directory must not overlap reviewed/ or history/.')


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description='Local JSON data review tool')
    parser.add_argument('--port', type=int, default=8766)
    parser.add_argument('--no-browser', action='store_true')
    parser.add_argument('--data-dir', type=Path, help='Existing JSON data directory (default: data/ beside app.py)')
    args = parser.parse_args(argv)
    from environment import check_environment
    try:
        check_environment()
    except ValueError as error:
        parser.error(str(error))
    if not 0 <= args.port <= 65535:
        parser.error('Port must be between 0 and 65535 (0 selects an available port).')
    try:
        configure_workspace(args.data_dir)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    try:
        server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    except OSError as error:
        parser.error(f'Cannot start the local server: {error}. Check local network permissions or choose another --port if it is busy.')
    url = f'http://127.0.0.1:{server.server_port}'
    print(f'Review tool started: {url}\nData: {DATA}\nReviews: {OUTPUT}\nPress Ctrl+C to stop.', flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
