from types import SimpleNamespace

import pytest

import memory.llm as llm_mod
from memory.llm import LLM, LLMError


class ApiErr(Exception):
    def __init__(self, status, msg='boom'):
        super().__init__(msg)
        self.status_code = status


def text_resp(text, stop='end_turn'):
    return SimpleNamespace(content=[SimpleNamespace(type='text', text=text)], stop_reason=stop,
                           usage=SimpleNamespace(input_tokens=10, output_tokens=5))


class FakeClient:
    def __init__(self, script):
        self.script = list(script)
        self.calls = []
        self.messages = self

    def create(self, **kw):
        self.calls.append(kw)
        item = self.script.pop(0) if len(self.script) > 1 else self.script[0]
        if isinstance(item, Exception):
            raise item
        return item


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(llm_mod, '_sleep', lambda s: None)


def test_cache_hit(tmp_path):
    c = FakeClient([text_resp('hola')])
    llm = LLM(cache_dir=tmp_path, client=c)
    assert llm.complete('s', 'u', 'm') == 'hola'
    assert llm.complete('s', 'u', 'm') == 'hola'
    assert len(c.calls) == 1 and llm.stats['cache_hits'] == 1


def test_request_shape(tmp_path):
    c = FakeClient([text_resp('x')])
    LLM(cache_dir=tmp_path, client=c, use_cache=False).complete('s', 'u', 'm')
    assert 'temperature' not in c.calls[0] and c.calls[0]['thinking'] == {'type': 'disabled'}


def test_retry_then_ok(tmp_path):
    c = FakeClient([ApiErr(429), ApiErr(529), text_resp('ok')])
    assert LLM(cache_dir=tmp_path, client=c).complete('s', 'u', 'm') == 'ok'
    assert len(c.calls) == 3


def test_always_fails(tmp_path):
    c = FakeClient([ApiErr(500)])
    with pytest.raises(LLMError):
        LLM(cache_dir=tmp_path, client=c).complete('s', 'u', 'm')
    assert len(c.calls) == 4


def test_auth_no_retry(tmp_path):
    c = FakeClient([ApiErr(401)])
    with pytest.raises(LLMError):
        LLM(cache_dir=tmp_path, client=c).complete('s', 'u', 'm')
    assert len(c.calls) == 1


def test_tool_without_block(tmp_path):
    c = FakeClient([text_resp('no tool')])
    with pytest.raises(LLMError):
        LLM(cache_dir=tmp_path, client=c).call_tool('s', 'u', 'm', {'name': 't', 'input_schema': {}})


def test_tool_ok(tmp_path):
    resp = SimpleNamespace(content=[SimpleNamespace(type='tool_use', input={'facts': []})], stop_reason='tool_use',
                           usage=None)
    c = FakeClient([resp])
    out = LLM(cache_dir=tmp_path, client=c).call_tool('s', 'u', 'm', {'name': 't', 'input_schema': {}})
    assert out == {'facts': []}
    assert c.calls[0]['tool_choice'] == {'type': 'tool', 'name': 't'}


def test_empty_text_not_cached(tmp_path):
    c = FakeClient([text_resp('', stop='max_tokens'), text_resp('ya')])
    llm = LLM(cache_dir=tmp_path, client=c)
    with pytest.raises(LLMError):
        llm.complete('s', 'u', 'm')
    assert llm.complete('s', 'u', 'm') == 'ya'


def test_key_not_in_error(tmp_path, monkeypatch):
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'sk-secreta-123')
    c = FakeClient([ApiErr(400, 'bad key sk-secreta-123')])
    with pytest.raises(LLMError) as e:
        LLM(cache_dir=tmp_path, client=c).complete('s', 'u', 'm')
    assert 'sk-secreta-123' not in str(e.value)


def test_missing_key(tmp_path, monkeypatch):
    monkeypatch.delenv('ANTHROPIC_API_KEY', raising=False)
    monkeypatch.setattr('dotenv.load_dotenv', lambda *a, **k: False)
    with pytest.raises(LLMError):
        LLM(cache_dir=tmp_path).complete('s', 'u', 'm')
