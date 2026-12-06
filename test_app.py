import importlib.util
import json
from pathlib import Path
from unittest.mock import patch

import pytest

spec = importlib.util.spec_from_file_location('review_app', Path(__file__).with_name('app.py'))
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    source = tmp_path / 'data'
    source.mkdir()
    raw = [{'question_id': 'q001', 'question': '<script>alert(1)</script>',
            'answers': {'cc': 'Correct', 'ce': 'Error'}},
           {'question_id': 'q002', 'question': 'Second item'}]
    (source / 'sample.json').write_text(json.dumps(raw))
    monkeypatch.setattr(app, 'DATA', source)
    monkeypatch.setattr(app, 'ROOT', tmp_path)
    monkeypatch.setattr(app, 'OUTPUT', tmp_path / 'reviewed')
    return source, raw


def payload():
    dataset = app.load_dataset('sample.json')
    return {k: dataset[k] for k in ('file', 'version', 'source_version')} | {
        'index': 0, 'status': 'accepted', 'notes': 'Checked', 'ai_review': None}


def test_save_roundtrip_preserves_source_and_items(workspace):
    source, raw = workspace
    original = (source / 'sample.json').read_bytes()
    result = app.save_review(payload())
    rows = result['dataset']['items']
    assert rows[1] == raw[1]
    assert {k: v for k, v in rows[0].items() if k != 'validation_reviews'} == raw[0]
    assert rows[0]['validation_reviews'][0]['human_status'] == 'accepted'
    assert (source / 'sample.json').read_bytes() == original
    assert result['dataset']['reviewed_copy']


def test_default_data_is_inside_tool_and_independent_of_cwd(tmp_path, monkeypatch):
    root = tmp_path / 'moved-tool'
    root.mkdir()
    monkeypatch.setattr(app, 'ROOT', root)
    monkeypatch.setattr(app, 'OUTPUT', root / 'reviewed')
    monkeypatch.setattr(app, 'DATA', tmp_path / 'old-project' / 'data')
    monkeypatch.chdir(tmp_path)
    app.configure_workspace()
    assert app.DATA == root / 'data'
    assert app.DATA.is_dir()


def test_external_data_directory_and_invalid_paths(tmp_path, monkeypatch):
    root = tmp_path / 'tool'
    root.mkdir()
    external = tmp_path / 'datasets'
    external.mkdir()
    monkeypatch.setattr(app, 'ROOT', root)
    monkeypatch.setattr(app, 'OUTPUT', root / 'reviewed')
    monkeypatch.setattr(app, 'DATA', root / 'data')
    monkeypatch.chdir(tmp_path)
    app.configure_workspace(Path('datasets'))
    assert app.DATA == external
    with pytest.raises(ValueError, match='does not exist'):
        app.configure_workspace(tmp_path / 'missing')
    for path in (root, root / 'reviewed', root / 'history'):
        path.mkdir(exist_ok=True)
        with pytest.raises(ValueError, match='overlap'):
            app.configure_workspace(path)


def test_history_and_stale_save(workspace):
    stale = payload()
    app.save_review(stale)
    with pytest.raises(ValueError, match='modified'):
        app.save_review(stale)
    old_copy = (app.OUTPUT / 'sample.json').read_bytes()
    app.save_review(payload())
    assert len(app.load_dataset('sample.json')['items'][0]['validation_reviews']) == 2
    assert next((app.ROOT / 'history').rglob('sample.json')).read_bytes() == old_copy


def test_source_changed(workspace):
    source, _ = workspace
    stale = payload()
    (source / 'sample.json').write_text('[]')
    with pytest.raises(ValueError, match='modified'):
        app.save_review(stale)


@pytest.mark.parametrize('name', ['../secret.json', '/etc/secret.json', 'sample.txt'])
def test_reject_unsafe_paths(workspace, name):
    with pytest.raises(ValueError):
        app.load_dataset(name)


def test_nested_fields_and_containers(workspace):
    assert app.selected_values({'answers': {'cc': 'yes'}}, [['answers', 'cc']]) == [
        {'path': ['answers', 'cc'], 'value': 'yes'}]
    assert app.instances({'items': [{'id': 1}], 'meta': 'keep'})[0] == [{'id': 1}]
    assert app.instances({'question': 'single'})[0] == [{'question': 'single'}]
    with pytest.raises(ValueError):
        app.instances({'items': [], 'questions': []})
    with pytest.raises(ValueError):
        app.instances(['bad'])
    with pytest.raises(ValueError):
        app.selected_values({}, [])


def test_mock_review_exact_payload_and_no_key_saved(workspace):
    body = payload() | {'paths': [['answers','cc']], 'key': 'secret-test-key',
                        'model': 'test-model', 'instruction': 'Review this'}
    class Response:
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
        def read(self):
            return json.dumps({'choices': [{'message': {'content': 'AI advice'}}],
                               'model': 'test-model', 'usage': {'total_tokens': 7}}).encode()
    with patch.object(app, 'urlopen', return_value=Response()) as mock:
        review = app.request_review(body)
    sent = json.loads(mock.call_args.args[0].data)
    assert sent['messages'][0]['content'] == 'Review this'
    assert sent['messages'][1]['content'] == 'Correct'
    assert review['prompt_part_2'] == 'Correct'
    assert 'secret-test-key' not in json.dumps(review)
    saved = app.save_review(payload() | {'ai_review': review})
    assert saved['dataset']['items'][0]['validation_reviews'][0]['ai_review']['response_text'] == 'AI advice'
    assert 'secret-test-key' not in Path(saved['saved_to']).read_text()


def test_refuse_mismatched_ai_fields(workspace):
    with pytest.raises(ValueError, match='does not match'):
        app.save_review(payload() | {'ai_review': {'selected_fields': [
            {'path': ['answers','cc'], 'value': 'Wrong item'}]}})


def test_http_routes_without_binding_port(workspace):
    import io

    def handler(path, body=None, authorized=True):
        request = object.__new__(app.Handler)
        request.path = path
        request.server = type('Server', (), {'server_port': 8765})()
        request.wfile = io.BytesIO()
        request.response_status = None
        request.send_response = lambda status: setattr(request, 'response_status', status)
        request.send_header = lambda *_: None
        request.end_headers = lambda: None
        request.send_error = lambda status: setattr(request, 'response_status', status)
        request.headers = {'Host': '127.0.0.1:8765'}
        if body is not None:
            raw = json.dumps(body).encode()
            request.rfile = io.BytesIO(raw)
            request.headers.update({'Content-Length': str(len(raw)),
                                    'Origin': 'http://127.0.0.1:8765',
                                    'X-Review-Token': app.TOKEN if authorized else 'wrong'})
            request.do_POST()
        else:
            request.do_GET()
        return request

    bootstrap = handler('/api/bootstrap')
    assert json.loads(bootstrap.wfile.getvalue())['files'] == ['sample.json']
    assert json.loads(bootstrap.wfile.getvalue())['data_directory'] == str(app.DATA)
    loaded = handler('/api/load', {'file': 'sample.json'})
    assert json.loads(loaded.wfile.getvalue())['items'][0]['question_id'] == 'q001'
    assert handler('/api/save', payload(), authorized=False).response_status == 403
    saved = handler('/api/save', payload())
    assert saved.response_status == 200
    assert len(json.loads(saved.wfile.getvalue())['dataset']['items'][0]['validation_reviews']) == 1


def test_inner_answer_prompt_excludes_parent_and_siblings(workspace):
    item = {'answers': {'cc': {'answer': 'Only this answer', 'reason': 'Sibling reason'},
                        'ce': {'answer': 'Other answer'}}}
    selected = app.selected_values(item, [['answers', 'cc', 'answer']])
    content = '\n\n'.join(text for field in selected for text in app.text_paragraphs(field['value']))
    assert content == 'Only this answer'
    assert app.text_paragraphs({'label': ['Text one', {'answer': 'Text two'}],
                                'count': 3, 'empty': None, 'flag': True}) == ['Text one', 'Text two', '3', 'null', 'true']


@pytest.mark.parametrize('a,b', [
    ('Stemming preserves meaning.', 'Stemming does not preserve meaning.'),
    ('Same text.', 'Same text.'), ('', 'New'), ('Old', ''),
    ('甲乙。\n\n第二句！', '甲丙。\n\n第二句！'),
    ('<script>🥰 hello\tworld</script>', '<script>🥰 changed\tworld</script>')])
def test_diff_lossless(a, b):
    result = app.text_diff({'texts': [a, b]})
    assert ''.join(chunk['text'] for chunk in result['chunks'][0]) == a
    assert ''.join(chunk['text'] for chunk in result['chunks'][1]) == b
    if a != b:
        assert any(c['kind'] != 'equal' for side in result['chunks'] for c in side)
    else:
        assert all(c['kind'] == 'equal' for side in result['chunks'] for c in side)


def test_diff_rejects_invalid_or_excessive_input():
    for texts in (['one'], [None, 'two'], ['x' * 50001, 'two']):
        with pytest.raises(ValueError):
            app.text_diff({'texts': texts})


def test_cosine_known_vectors():
    assert app.cosine_similarity((1., 0.), (1., 0.)) == pytest.approx(1.)
    assert app.cosine_similarity((1., 0.), (0., 1.)) == pytest.approx(0.)
    assert app.cosine_similarity((1., 0.), (-1., 0.)) == pytest.approx(-1.)
    with pytest.raises(ValueError):
        app.cosine_similarity((0., 0.), (1., 0.))


def test_local_similarity_cached_and_not_truncated(monkeypatch):
    class Tokenizer:
        def encode(self, text, **kwargs):
            assert kwargs == {'add_special_tokens': True, 'truncation': False}
            return text.split()

    class Model:
        tokenizer = Tokenizer()
        max_seq_length = 4
        calls = []

        def encode(self, texts, **kwargs):
            self.calls.append(texts)
            assert kwargs['batch_size'] == 1
            return [[1., 0.]] if texts == ['First sentence.'] else [[0., 1.]]

    model = Model()
    monkeypatch.setattr(app, 'load_embedding_model', lambda _: model)
    monkeypatch.setattr(app, 'EMBED_CACHE', app.OrderedDict())
    request = {'texts': ['First sentence.', 'Second sentence.']}
    result = app.sentence_similarity(request)
    assert result['similarity'] == pytest.approx(0.)
    assert result['texts'] == request['texts']
    assert result['token_counts'] == [2, 2]
    app.sentence_similarity(request)
    assert len(model.calls) == 2
    with pytest.raises(ValueError, match='no truncation'):
        app.sentence_similarity({'texts': ['one two three four five', 'Short.']})


def test_local_model_load_never_downloads(tmp_path, monkeypatch):
    import sys
    from types import SimpleNamespace
    target = tmp_path / 'model'
    target.mkdir()
    (target / 'modules.json').write_text('[]')
    calls = []

    def constructor(*args, **kwargs):
        calls.append((args, kwargs))
        return object()

    monkeypatch.setitem(sys.modules, 'sentence_transformers', SimpleNamespace(SentenceTransformer=constructor))
    monkeypatch.setattr(app, 'EMBED_MODEL', None)
    monkeypatch.setattr(app, 'EMBED_PATH', None)
    monkeypatch.setattr(app, 'EMBED_CACHE', app.OrderedDict())
    app.load_embedding_model(str(target))
    app.load_embedding_model(str(target))
    assert len(calls) == 1
    assert calls[0][1] == {'device': 'cpu', 'local_files_only': True, 'trust_remote_code': False}
    with pytest.raises(ValueError, match='not found'):
        app.load_embedding_model(str(tmp_path / 'missing'))


def test_four_fields_and_primitive_prompt_content():
    item = {'text': 'Answer', 'score': 0, 'decimal': 2.5, 'nested': {'answer': 'Leaf'}}
    values = app.selected_values(item, [['text'], ['score'], ['decimal'], ['nested', 'answer']])
    assert len(values) == 4
    assert '\n\n'.join(text for field in values for text in app.text_paragraphs(field['value'])) == 'Answer\n\n0\n\n2.5\n\nLeaf'
    assert app.text_paragraphs(2.0) == ['2']
    assert app.text_paragraphs(1e-6) == ['0.000001']
    assert app.text_paragraphs(1e-7) == ['1e-7']
    assert app.text_paragraphs(1e21) == ['1e+21']
    with pytest.raises(ValueError):
        app.selected_values(item, [['text']] * 5)
