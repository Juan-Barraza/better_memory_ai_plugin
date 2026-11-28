import pytest

from memory.fake import FakeExtractor, FakeLLM
from memory.llm import LLMError
from conftest import fact


def test_fake_extractor_order():
    fe = FakeExtractor([[fact('a', '1')], [fact('b', '2')]])
    assert fe.extract([], [], None)[0][0].attribute == 'a'
    assert fe.extract([], [], None)[0][0].attribute == 'b'
    assert fe.extract([], [], None) == ([], [])
    assert len(fe.received) == 3


def test_fake_llm():
    with pytest.raises(LLMError):
        FakeLLM(fail_with=LLMError('x')).complete('s', 'u')
    f = FakeLLM(answers=['a', 'b'])
    assert [f.complete('s', 'u') for _ in range(3)] == ['a', 'b', 'b']
    assert f.calls == 3 and f.requests[0] == ('s', 'u')
