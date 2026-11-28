import json

import pytest

from memory.extractor import SAVE_FACTS_TOOL, Extractor, validate_facts
from memory.fake import FakeLLM
from memory.llm import LLMError
from conftest import D


def raw(**kw):
    base = {'subject': 'usuario', 'attribute': 'ciudad_residencia', 'value': 'Cartagena',
            'content': 'Laura vive en Cartagena', 'keywords': ['vive'], 'cardinality': 'single',
            'type': 'semantic', 'importance': 6, 'action': 'set', 'evidence': 'me mudé a Cartagena'}
    base.update(kw)
    return base


USER = ['Te cuento que me mudé a Cartagena.']


def test_importance_clip():
    f, _ = validate_facts([raw(importance=15), raw(value='X', importance=0)], USER)
    assert [x.importance for x in f] == [10, 1]


def test_evidence():
    f, d = validate_facts([raw(evidence=''), raw(evidence='vivo en Marte')], USER)
    assert f == [] and d == ['sin_evidencia', 'sin_evidencia']
    f, d = validate_facts([raw(evidence='inventado')], None)
    assert len(f) == 1 and d == []


def test_normalize_and_thread_rules():
    f, _ = validate_facts([raw(attribute='Ciudad Residencia', subject='')], USER)
    assert f[0].attribute == 'ciudad_residencia' and f[0].subject == 'usuario'
    f, d = validate_facts([raw(subject='hilo', attribute='color')], None)
    assert f == [] and d == ['atributo_hilo_invalido']
    f, _ = validate_facts([raw(subject='hilo', attribute='decision_timeouts', cardinality='multi')], None)
    assert f[0].cardinality == 'single'


def test_keywords_text_batch_dupes_invalid():
    f, _ = validate_facts([raw(keywords='a, b, c')], None)
    assert f[0].keywords == ['a', 'b', 'c']
    f, d = validate_facts([raw(value=str(i)) for i in range(31)], None)
    assert len(f) == 30 and 'lote_excesivo' in d
    f, _ = validate_facts([raw(), raw(value='cartagena')], None)
    assert len(f) == 1
    f, d = validate_facts([raw(cardinality='muchos'), {'value': 'x'}], None)
    assert f == [] and d == ['campo_invalido', 'campo_invalido']
    assert validate_facts([], USER) == ([], [])


def test_extractor_payload_and_errors():
    llm = FakeLLM(tool_outputs=[{'facts': [raw()]}])
    slots = [{'subject': 'usuario', 'attribute': 'nombre', 'value': 'Laura'}]
    f, d = Extractor(llm).extract([{'role': 'user', 'content': USER[0]}], slots, D('2026-02-20'))
    assert len(f) == 1 and d == []
    sent = json.loads(llm.requests[0][1])
    assert sent['existing_slots'] == slots and sent['session_date'] == '2026-02-20'
    with pytest.raises(LLMError):
        Extractor(FakeLLM(fail_with=LLMError('x'))).extract([{'role': 'user', 'content': 'a'}], [], D('2026-01-01'))


def test_tool_schema_is_strict():
    s = SAVE_FACTS_TOOL['input_schema']
    assert SAVE_FACTS_TOOL['strict'] and s['additionalProperties'] is False
    assert s['properties']['facts']['items']['additionalProperties'] is False
