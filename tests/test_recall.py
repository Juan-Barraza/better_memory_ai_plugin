from memory.config import THREAD_BUDGET, est_tokens
from memory.fake import FakeExtractor
from memory.models import Checkpoint
from memory.service import MemoryService
from conftest import D, fact

MSG = [{'role': 'user', 'content': 'x'}]


def laura(laura_facts):
    s = MemoryService(extractor=FakeExtractor(laura_facts))
    s.remember(MSG, D('2026-01-10'))
    s.remember(MSG, D('2026-02-20'))
    return s


def test_t10(laura_facts):
    s = laura(laura_facts)
    r = s.recall('¿Dónde vive Laura?', 150, D('2026-03-01'))
    assert 'Cartagena' in r.context_text and 'antes: Bogotá' in r.context_text and 'penicilina' in r.context_text
    assert r.tokens_used <= 150
    r = s.recall('color favorito', 150, D('2026-03-01'))
    assert 'penicilina' in r.context_text and 'Cartagena' not in r.context_text
    r = s.recall('¿Dónde vivía Laura antes de mudarse?', 150, D('2026-03-01'))
    assert 'Bogotá' in r.context_text


def test_t11_reinforce(laura_facts):
    s = laura(laura_facts)
    before = {r.id: (r.last_accessed, r.access_count) for r in s.store.all()}
    s.recall('¿Dónde vive Laura?', 150, D('2026-03-01'))
    assert before == {r.id: (r.last_accessed, r.access_count) for r in s.store.all()}
    s.recall('¿Dónde vive Laura?', 150, D('2026-03-01'), reinforce=True)
    assert before != {r.id: (r.last_accessed, r.access_count) for r in s.store.all()}


def test_explain_and_archive(laura_facts):
    s = laura(laura_facts)
    rows = {r['content']: r for r in s.explain('¿Dónde vive Laura?', 150, D('2026-03-01'))}
    assert rows['Laura vive en Bogotá']['decision'] == 'not_valid_at_time'
    assert rows['Laura vive en Cartagena']['decision'] == 'selected'
    s2 = MemoryService(extractor=FakeExtractor([[fact('almuerzo', 'pasta', type='episodic', importance=2)]]))
    s2.remember(MSG, D('2026-01-01'))
    assert s2.explain('almuerzo', 150, D('2026-01-31'))[0]['decision'] == 'archived'


def test_empty_base():
    s = MemoryService()
    assert s.recall('hola', 150, D('2026-01-01')).context_text.endswith('(sin recuerdos relevantes)')
    assert s.recall('hola', 150, D('2026-01-01'), session_id='s').context_text == ''


def test_t12_retraction():
    s = MemoryService(extractor=FakeExtractor([
        [fact('habito', 'fuma', 'Laura fuma', keywords=['fuma', 'fumar', 'fumaba', 'cigarrillo'])],
        [fact('habito', 'fuma', 'Laura ya no fuma', action='retract', keywords=['fuma', 'fumar', 'fumaba', 'cigarrillo'])]]))
    s.remember(MSG, D('2026-03-02'))
    s.remember(MSG, D('2026-03-05'))
    r = s.recall('¿Laura fuma?', 150, D('2026-03-10'))
    assert 'ya no fuma' in r.context_text and 'antes: fuma' in r.context_text
    assert 'ya no fuma' in s.recall('¿Fumaba Laura antes?', 150, D('2026-03-10')).context_text


def test_t13_multi():
    kw = ['mascota', 'mascotas', 'animal']
    s = MemoryService(extractor=FakeExtractor([
        [fact('mascota', 'perro', 'Tiene un perro', cardinality='multi', keywords=kw),
         fact('mascota', 'gato', 'Tiene un gato', cardinality='multi', keywords=kw)],
        [fact('mascota', 'perro', 'Ya no tiene perro', cardinality='multi', action='retract', keywords=kw)]]))
    s.remember(MSG, D('2026-01-01'))
    s.remember(MSG, D('2026-01-05'))
    txt = s.recall('¿Qué mascotas tiene?', 150, D('2026-01-10')).context_text
    gato = [l for l in txt.splitlines() if 'gato' in l][0]
    assert 'antes' not in gato and 'Ya no tiene perro' in txt


def thread_svc():
    s = MemoryService()
    s.checkpoint(Checkpoint(objetivo='migrar pagos a v2', paso_actual='probar reembolsos',
                            decisiones=['timeouts: 10 s'], pendientes=['actualizar docs', 'grabar demo']),
                 D('2026-03-10'))
    s.checkpoint(Checkpoint(decisiones=['timeouts: 30 s']), D('2026-03-11'))
    return s


def test_t14_thread_order():
    txt = thread_svc().recall('', 400, D('2026-03-12')).context_text
    lines = txt.splitlines()
    assert lines[1] == 'HILO' and lines[2] == 'objetivo: migrar pagos a v2' and lines[3] == 'paso: probar reembolsos'
    assert lines[4].startswith('pendiente:') and lines[5].startswith('pendiente:')
    assert lines[6] == 'decisión timeouts: 30 s (desde 03-11; antes: 10 s)'


def test_t15_incremental():
    s = thread_svc()
    a = s.recall('timeouts', 400, D('2026-03-12'), session_id='s1')
    assert 'timeouts' in a.context_text
    b = s.recall('timeouts', 400, D('2026-03-12'), session_id='s1')
    assert b.context_text == '' and b.skipped_known > 0
    s.remember_facts([{'subject': 'proyecto', 'attribute': 'limite_timeouts', 'value': '60 s',
                       'content': 'El proxy corta los timeouts a los 60 s', 'keywords': ['timeouts', 'proxy'],
                       'cardinality': 'single', 'type': 'semantic', 'importance': 6, 'action': 'set',
                       'evidence': ''}], D('2026-03-12'))
    c = s.recall('timeouts', 400, D('2026-03-12'), session_id='s1')
    assert 'proxy' in c.context_text and 'objetivo' not in c.context_text
    s.reset_session('s1')
    assert 'objetivo' in s.recall('timeouts', 400, D('2026-03-12'), session_id='s1').context_text
    assert 'objetivo' in s.recall('timeouts', 400, D('2026-03-12'), session_id='s2').context_text


def test_t16_episodes():
    s = MemoryService()
    for i, m in enumerate(['hola, empecemos con el módulo de pagos', 'el reembolso parcial falla con montos en centavos',
                           'prefiero que las pruebas usen vitest', 'mañana reviso la documentación',
                           'gracias, eso era todo por hoy']):
        s.ingest('user', m, D(f'2026-03-1{i}'), 's')
    txt = s.recall('¿qué fallaba con los centavos del reembolso?', 400, D('2026-03-20')).context_text
    assert 'EPISODIOS' in txt and 'centavos' in txt
    same = 'el reembolso parcial falla con montos en centavos'
    assert '[03-11 usuario] el reembolso' not in s.recall(same, 400, D('2026-03-20')).context_text
    assert 'EPISODIOS' not in s.recall('centavos reembolso', 400, D('2026-03-20'), episodes=False).context_text


def test_t17_thread_cap():
    s = MemoryService()
    s.checkpoint(Checkpoint(pendientes=[f'tarea pendiente número {i} con descripción' for i in range(20)]), D('2026-03-10'))
    s.remember_facts([{'subject': 'proyecto', 'attribute': 'gestor', 'value': 'pnpm', 'content': 'El proyecto usa pnpm',
                       'keywords': ['pnpm', 'paquetes'], 'cardinality': 'single', 'type': 'semantic',
                       'importance': 6, 'action': 'set', 'evidence': ''}], D('2026-03-10'))
    txt = s.recall('gestor de paquetes pnpm', 400, D('2026-03-11')).context_text
    hilo = txt.split('HECHOS')[0].splitlines()[1:]
    assert sum(est_tokens(l) + 1 for l in hilo) <= THREAD_BUDGET
    assert 'pnpm' in txt


def test_inspect(laura_facts):
    s = laura(laura_facts)
    rows = {r['value']: r for r in s.inspect(D('2026-03-01'))}
    assert rows['Bogotá']['estado'] == 'reemplazada' and rows['Cartagena']['estado'] == 'vigente'
    assert rows['penicilina']['pinned']
    assert s.inspect(D('2026-01-01'))[0]['estado'] == 'aun_no_vigente'
    assert s.summary()['memories'] == 3


def test_superseded_episodes_not_injected(laura_facts):
    s = MemoryService(extractor=FakeExtractor(laura_facts))
    s.ingest('user', 'Hola, soy Laura. Vivo en Bogotá y soy alérgica a la penicilina.', D('2026-01-10'), 's1')
    s.remember(MSG, D('2026-01-10'))
    s.ingest('user', 'Te cuento que me mudé a Cartagena hace poco.', D('2026-02-20'), 's2')
    s.remember(MSG, D('2026-02-20'))
    txt = s.recall('¿En qué ciudad vive Laura?', 400, D('2026-03-01')).context_text
    ep = txt.split('EPISODIOS')[1] if 'EPISODIOS' in txt else ''
    assert 'Bogotá' not in ep and 'antes: Bogotá' in txt
    rows = {r['key']: r['decision'] for r in s.explain('¿En qué ciudad vive Laura?', 400, D('2026-03-01'))}
    assert rows['e1'] == 'superseded'
    # antes del cambio, el episodio sí vale
    assert 'Bogotá' in s.recall('¿En qué ciudad vive Laura?', 400, D('2026-02-01')).context_text


# --- m21: el hilo tiene en cuenta la consulta ----------------------------------------------------------------

def gastos_svc():
    """El caso real de gastos-cli (2026-11-29) que dejó fuera la decisión del 90%."""
    s = MemoryService()
    s.checkpoint(Checkpoint(
        objetivo='gastos-cli: gestor de gastos CLI en Python 3.11 stdlib',
        paso_actual='Presupuestos mensuales implementados (tabla budgets, comando presupuesto, alerta 80%); '
                    '41 tests OK; sin commit',
        decisiones=['presupuestos: tabla budgets(category PK, amount >0) en la misma SQLite; un monto por categoria '
                    'que aplica a todos los meses; fijar de nuevo lo reemplaza',
                    'alerta presupuesto: al agregar un gasto, aviso por stdout solo cuando el total del mes del gasto '
                    'cruza >80% (no se repite si ya estaba por encima)'],
        pendientes=['commit de presupuestos mensuales']), D('2026-11-29T20:00'))
    ev = s.checkpoint(Checkpoint(
        decisiones=['umbral alerta: 90% (antes 80%) en ALERT_THRESHOLD_PERCENT de gastos/budgets.py'],
        pendientes=['commit de presupuestos mensuales + cambio a 90% y columna USO del reporte']), D('2026-11-29T20:05'))
    return s, ev


def test_regresion_gastos_cli_umbral():
    s, ev = gastos_svc()
    assert [e.kind for e in ev] == ['REPLACE', 'REPLACE']
    txt = s.recall('qué umbral de alerta usamos', 400, D('2026-11-29T20:10')).context_text
    assert any(l.startswith('decisión alerta presupuesto: 90%') for l in txt.splitlines())
    assert txt.count('pendiente:') == 1


def test_hilo_prioriza_decision_relevante():
    s = MemoryService()
    s.checkpoint(Checkpoint(objetivo='migrar pagos a v2', paso_actual='probar reembolsos con montos grandes',
                            decisiones=['timeouts: 30 s en el cliente HTTP', 'moneda: centavos enteros'],
                            pendientes=[f'tarea pendiente número {i} con bastante descripción' for i in range(8)]),
                 D('2026-03-10'))
    txt = s.recall('qué moneda usamos', 400, D('2026-03-11')).context_text
    assert 'decisión moneda: centavos enteros' in txt


def test_hilo_sin_consulta_mantiene_orden():
    lines = thread_svc().recall('', 400, D('2026-03-12')).context_text.splitlines()
    assert [l.split(':')[0] for l in lines[2:7]] == ['objetivo', 'paso', 'pendiente', 'pendiente', 'decisión timeouts']


def test_hilo_decision_irrelevante_no_sube():
    lines = thread_svc().recall('quién hace la demo del viernes', 400, D('2026-03-12')).context_text.splitlines()
    hilo = lines[2:lines.index('HECHOS')] if 'HECHOS' in lines else lines[2:]
    assert hilo[-1].startswith('decisión timeouts')
