from memory.fake import FakeExtractor, FakeLLM
from memory.extractor import Extractor
from memory.llm import LLMError
from memory.service import MemoryService
from conftest import D, fact

MSG = [{'role': 'user', 'content': 'x'}]


def svc_with(sessions):
    return MemoryService(extractor=FakeExtractor(sessions))


def test_t2_replace(laura_facts):
    s = svc_with(laura_facts)
    e1 = s.remember(MSG, D('2026-01-10'))
    e2 = s.remember(MSG, D('2026-02-20'))
    assert [e.kind for e in e1] == ['ADD', 'ADD'] and [e.kind for e in e2] == ['REPLACE']
    vals = lambda t: {r.value for r in s.store.valid_at(D(t)) if r.attribute == 'ciudad_residencia'}  # noqa: E731
    assert vals('2026-02-01') == {'Bogotá'} and vals('2026-03-01') == {'Cartagena'}
    bog = [r for r in s.store.all() if r.value == 'Bogotá'][0]
    assert bog.valid_until == D('2026-02-20')


def test_t3_reinforce():
    s = svc_with([[fact('x', 'v')], [fact('x', 'V')]])
    s.remember(MSG, D('2026-01-01'))
    e = s.remember(MSG, D('2026-01-05'))
    assert e[0].kind == 'REINFORCE' and len(s.store.all()) == 1 and s.store.all()[0].access_count == 1


def test_t4_multi():
    s = svc_with([[fact('mascota', 'perro', cardinality='multi')], [fact('mascota', 'gato', cardinality='multi')]])
    s.remember(MSG, D('2026-01-01'))
    s.remember(MSG, D('2026-01-02'))
    assert {r.value for r in s.store.valid_at(D('2026-01-03'))} == {'perro', 'gato'}


def test_t5_retract_marker_and_reset():
    s = svc_with([[fact('habito', 'fuma', content='Laura fuma')],
                  [fact('habito', 'fuma', content='Laura ya no fuma', action='retract')],
                  [fact('habito', 'fuma', content='Laura fuma')]])
    s.remember(MSG, D('2026-03-02'))
    e = s.remember(MSG, D('2026-03-05'))
    assert e[0].kind == 'RETRACT' and 'marca=' in e[0].detail
    vig = s.store.valid_at(D('2026-03-06'))
    assert [r.value for r in vig] == ['ya no fuma']
    e = s.remember(MSG, D('2026-03-08'))          # T5c
    assert e[0].kind == 'REPLACE'
    assert [r.value for r in s.store.valid_at(D('2026-03-09'))] == ['fuma']


def test_retract_without_record():
    s = svc_with([[fact('habito', 'fuma', action='retract')]])
    e = s.remember(MSG, D('2026-01-01'))
    assert e[0].kind == 'DROPPED' and e[0].detail == 'retract_sin_registro' and s.store.all() == []


def test_t5b_multi_retract():
    s = svc_with([[fact('mascota', 'perro', cardinality='multi'), fact('mascota', 'gato', cardinality='multi')],
                  [fact('mascota', 'perro', cardinality='multi', action='retract', content='Ya no tiene perro')]])
    s.remember(MSG, D('2026-01-01'))
    s.remember(MSG, D('2026-01-05'))
    assert {r.value for r in s.store.valid_at(D('2026-01-06'))} == {'gato', 'ya no perro'}


def test_t5d_thread_retract_no_marker_and_ambiguous():
    s = svc_with([[fact('pendiente', 'actualizar la documentación', subject='hilo', cardinality='multi'),
                   fact('pendiente', 'probar reembolsos', subject='hilo', cardinality='multi')],
                  [fact('pendiente', 'documentación', subject='hilo', cardinality='multi', action='retract')],
                  [fact('pendiente', 'r', subject='hilo', cardinality='multi', action='retract')]])
    s.remember(MSG, D('2026-01-01'))
    e = s.remember(MSG, D('2026-01-02'))
    assert e[0].kind == 'RETRACT'
    assert [r.value for r in s.store.valid_at(D('2026-01-03'))] == ['probar reembolsos']
    e = s.remember(MSG, D('2026-01-04'))         # «r» contenido en uno solo -> sí cierra
    assert e[0].kind in ('RETRACT', 'DROPPED')
    s2 = svc_with([[fact('pendiente', 'tarea a', subject='hilo', cardinality='multi'),
                    fact('pendiente', 'tarea b', subject='hilo', cardinality='multi')],
                   [fact('pendiente', 'tarea', subject='hilo', cardinality='multi', action='retract')]])
    s2.remember(MSG, D('2026-01-01'))
    e = s2.remember(MSG, D('2026-01-02'))
    assert e[0].detail == 'retract_sin_registro' and len(s2.store.valid_at(D('2026-01-03'))) == 2


def raw(**kw):
    base = {'subject': 'proyecto', 'attribute': 'gestor_paquetes', 'value': 'pnpm', 'content': 'El proyecto usa pnpm',
            'keywords': ['pnpm'], 'cardinality': 'single', 'type': 'semantic', 'importance': 6, 'action': 'set',
            'evidence': 'usamos pnpm'}
    base.update(kw)
    return base


def test_host_mode_without_api(monkeypatch):
    monkeypatch.delenv('ANTHROPIC_API_KEY', raising=False)
    s = MemoryService()
    e = s.remember_facts([raw()], D('2026-01-01'), session_id='s1')
    assert e[0].kind == 'ADD' and s.store.all()[0].source_ref.startswith('host:sin_verificar')
    assert s._extractor is None and s._llm is None
    s.ingest('user', 'en este proyecto usamos pnpm siempre', D('2026-01-02'), session_id='s2')
    e = s.remember_facts([raw(value='yarn', evidence='usamos yarn')], D('2026-01-02'), session_id='s2')
    assert e[0].detail == 'sin_evidencia'


def test_empty_messages_and_llm_error():
    fe = FakeExtractor([[fact('x', 'v')]])
    s = MemoryService(extractor=fe)
    assert s.remember([], D('2026-01-01')) == [] and fe.received == []
    s = MemoryService(extractor=Extractor(FakeLLM(fail_with=LLMError('caída'))))
    e = s.remember(MSG, D('2026-01-01'))
    assert e[0].kind == 'DROPPED' and e[0].detail.startswith('fallo_llm')


def test_forget():
    s = svc_with([[fact('x', 'v')]])
    s.remember(MSG, D('2026-01-01'))
    assert s.forget(99, D('2026-01-02')).detail == 'no_existe'
    assert s.forget(1, D('2026-01-02')).kind == 'RETRACT'
    assert s.forget(1, D('2026-01-03')).detail == 'ya_cerrado'
