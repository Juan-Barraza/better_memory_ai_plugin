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


def test_rules_are_pinned_facts():
    s = MemoryService()
    s.checkpoint(Checkpoint(reglas=['nunca borrar datos sin confirmación'],
                            decisiones=['Regla crítica: nunca hacer push a main']), D('2026-03-10'))
    rules = [r for r in s.store.all() if r.attribute == 'regla']
    assert len(rules) == 2 and all(r.pinned and r.subject == 'proyecto' for r in rules)
    assert not [r for r in s.store.all() if r.attribute.startswith('decision')]
    txt = s.recall('algo sin relación', 400, D('2026-06-01')).context_text
    assert 'nunca borrar datos' in txt and 'push a main' in txt


def test_topic_aliases_replace_across_languages():
    s = MemoryService()
    s.checkpoint(Checkpoint(decisiones=['storage: archivo JSON']), D('2026-03-10'))
    e = s.checkpoint(Checkpoint(decisiones=['almacenamiento: SQLite']), D('2026-03-11'))
    assert e[0].kind == 'REPLACE'
    vig = [r for r in s.store.valid_at(D('2026-03-12')) if r.attribute.startswith('decision')]
    assert [(r.attribute, r.value) for r in vig] == [('decision_almacenamiento', 'SQLite')]


def test_untopic_decision_attaches_to_existing_topic():
    s = MemoryService()
    s.checkpoint(Checkpoint(decisiones=['almacenamiento: archivo JSON']), D('2026-03-10'))
    e = s.checkpoint(Checkpoint(decisiones=['cambiar el almacenamiento a SQLite']), D('2026-03-11'))
    assert e[0].kind == 'REPLACE'
    s.checkpoint(Checkpoint(decisiones=['usar argparse para la interfaz']), D('2026-03-12'))
    attrs = sorted(r.attribute for r in s.store.valid_at(D('2026-03-13')) if r.attribute.startswith('decision'))
    assert attrs == ['decision', 'decision_almacenamiento']


def test_recipes_replace_by_topic_and_show_at_start():
    s = MemoryService()
    s.checkpoint(Checkpoint(recetas=['pruebas: python -m pytest', 'sin dos puntos se ignora']), D('2026-03-10'))
    e = s.checkpoint(Checkpoint(recetas=['tests: python -m pytest -q']), D('2026-03-11'))
    assert e[0].kind == 'REPLACE'                       # 'tests' es alias de 'pruebas'
    rec = [r for r in s.store.valid_at(D('2026-03-12')) if r.attribute.startswith('receta_')]
    assert [(r.attribute, r.value) for r in rec] == [('receta_pruebas', 'python -m pytest -q')]
    assert 'python -m pytest -q' in s.recall('', 400, D('2026-03-12')).context_text        # inicio de sesión
    assert 'pytest' not in s.recall('color favorito', 400, D('2026-03-12')).context_text   # no relevante


def test_old_rule_decisions_are_migrated(tmp_path):
    db = tmp_path / 'm.db'
    s = MemoryService(db)
    s.store.add(checkpoint_to_facts(Checkpoint(decisiones=['estilo: x']))[0], D('2026-03-01'), 'viejo')
    from memory.models import Fact
    s.store.add(Fact('hilo', 'decision_regla_critica', 'nunca borrar sin confirmación', 'Decisión sobre regla',
                     [], 'single', 'semantic', 7), D('2026-03-01'), 'viejo')
    s.store.meta_set('migration_rules_v1', '')          # simula una base de la v0.2
    s2 = MemoryService(db)
    vig = {(r.subject, r.attribute): r for r in s2.store.valid_at(D('2026-03-02'))}
    assert ('hilo', 'decision_regla_critica') not in vig
    assert vig[('proyecto', 'regla')].pinned and vig[('proyecto', 'regla')].value == 'nunca borrar sin confirmación'
    assert ('hilo', 'decision_estilo') in vig
    n = len(s2.store.all())
    MemoryService(db)                                    # idempotente
    assert len(MemoryService(db).store.all()) == n
