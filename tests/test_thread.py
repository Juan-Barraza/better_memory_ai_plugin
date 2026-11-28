from memory.models import Checkpoint
from memory.service import MemoryService
from memory.thread import checkpoint_to_facts, slug
from conftest import D


def test_full_checkpoint():
    s = MemoryService()
    e = s.checkpoint(Checkpoint(objetivo='migrar pagos', paso_actual='probar', decisiones=['timeouts: 10 s', 'usar idempotency keys'],
                                pendientes=['actualizar la documentación', 'probar reembolsos']), D('2026-03-10'))
    assert [x.kind for x in e] == ['ADD'] * 6
    attrs = sorted(r.attribute for r in s.store.all())
    assert attrs == ['decision', 'decision_timeouts', 'objetivo', 'paso_actual', 'pendiente', 'pendiente']
    assert s.store.meta_get('turns_since_checkpoint') == '0'


def test_replace_objective_and_decision():
    s = MemoryService()
    s.checkpoint(Checkpoint(objetivo='a', decisiones=['timeouts: 10 s']), D('2026-03-10'))
    e = s.checkpoint(Checkpoint(objetivo='b', decisiones=['timeouts: 30 s']), D('2026-03-11'))
    assert [x.kind for x in e] == ['REPLACE', 'REPLACE']
    assert s.store.replaced_in_slot('hilo', 'objetivo')[0].value == 'a'


def test_resolve_by_containment():
    s = MemoryService()
    s.checkpoint(Checkpoint(pendientes=['actualizar la documentación', 'probar reembolsos']), D('2026-03-10'))
    e = s.checkpoint(Checkpoint(resueltos=['documentación'], pendientes=['grabar el video']), D('2026-03-11'))
    assert e[0].kind == 'RETRACT'
    assert {r.value for r in s.store.valid_at(D('2026-03-12'))} == {'probar reembolsos', 'grabar el video'}
    e = s.checkpoint(Checkpoint(resueltos=['algo que no existe']), D('2026-03-12'))
    assert e[0].detail == 'retract_sin_registro'


def test_empty_and_slug_and_order():
    assert MemoryService().checkpoint(Checkpoint(), D('2026-01-01')) == []
    assert slug('Base de Datos!') == 'base_de_datos'
    facts = checkpoint_to_facts(Checkpoint(pendientes=['b'], resueltos=['a'], decisiones=[':x', 'tema:']))
    assert [f.action for f in facts if f.attribute == 'pendiente'] == ['retract', 'set']
    assert all(f.attribute == 'decision' for f in facts if f.attribute.startswith('decision'))
