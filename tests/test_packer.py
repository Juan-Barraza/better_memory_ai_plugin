from memory.config import est_tokens
from memory.models import Episode, MemoryRecord
from memory.packer import PackItem, episode_line, fact_line, header, pack, thread_line
from conftest import D

T = D('2026-03-12')


def rec(id, attribute='x', value='v', content='c', cardinality='single', subject='usuario', since='2026-03-01'):
    return MemoryRecord(id, subject, attribute, value, content, '', cardinality, 'semantic', 6, False,
                        D(since), None, 'active', D(since), 0, '')


def items40():
    out = []
    for i in range(40):
        sec = ['HILO', 'HECHOS', 'EPISODIOS'][i % 3]
        out.append(PackItem(f'm{i}', sec, f'- elemento número {i} con algo de texto', float(i), memory_id=i))
    return out


def test_t7_budget_never_exceeded():
    for b in (0, 20, 50, 150):
        r = pack(items40(), b, T)
        assert r.tokens_used <= b
        assert r.tokens_used == (est_tokens(r.context_text) if r.context_text else 0)


def test_empty():
    r = pack([], 150, T)
    assert r.context_text == header(T) + '\n(sin recuerdos relevantes)'
    r = pack([], 150, T, empty_text=None)
    assert r.context_text == '' and r.tokens_used == 0


def test_budget_below_header():
    r = pack(items40(), 5, T)
    assert r.context_text == '' and r.tokens_used == 0


def test_facts_order_and_pinned():
    its = [PackItem('m1', 'HECHOS', '- uno', 0.9, memory_id=1), PackItem('m2', 'HECHOS', '- dos', 0.8, memory_id=2),
           PackItem('m3', 'HECHOS', '- tres', 0.7, memory_id=3), PackItem('m4', 'HECHOS', '- ancla', 0.1, pinned=True,
                                                                          memory_id=4)]
    lines = pack(its, 400, T).context_text.splitlines()
    facts = lines[2:]
    assert facts[0] == '- ancla' and facts[-1] == '- uno'      # ancla 1.º, mejor puntaje 2.º -> al final
    r = pack(its, est_tokens(header(T)) + 1 + est_tokens('HECHOS') + 1 + est_tokens('- ancla') + 1, T)
    assert '- ancla' in r.context_text and '- uno' not in r.context_text


def test_section_cap_and_titles():
    its = [PackItem(f'h{i}', 'HILO', f'pendiente: tarea larga número {i}', 10 - i) for i in range(10)]
    its.append(PackItem('m1', 'HECHOS', '- un hecho', 1.0, memory_id=1))
    r = pack(its, 400, T, section_caps={'HILO': 30})
    hilo = r.context_text.split('HECHOS')[0]
    assert sum(est_tokens(l) + 1 for l in hilo.splitlines()[1:]) <= 30
    assert '- un hecho' in r.context_text
    assert 'EPISODIOS' not in r.context_text
    r = pack(its, 400, T, section_caps={'HILO': 0})
    assert 'HILO' not in r.context_text


def test_giant_line_dropped():
    its = [PackItem('m1', 'HECHOS', '- ' + 'x' * 5000, 1.0, memory_id=1), PackItem('m2', 'HECHOS', '- corto', 0.5, memory_id=2)]
    r = pack(its, 100, T)
    assert '- corto' in r.context_text and (1, 'presupuesto') in r.dropped


def test_fact_line_history():
    cur = rec(2, value='Cartagena', content='Laura vive en Cartagena')
    old = rec(1, value='Bogotá', content='Laura vive en Bogotá')
    lr = lambda s, a: old  # noqa: E731
    assert fact_line(cur, T, lr, True) == '- Laura vive en Cartagena (desde 03-01; antes: Bogotá)'
    assert fact_line(cur, T, lr, False) == '- Laura vive en Cartagena (desde 03-01)'
    gato = rec(3, value='gato', cardinality='multi', content='Tiene un gato')
    assert 'antes' not in fact_line(gato, T, lambda s, a: rec(4, value='perro', cardinality='multi'), True)
    marca = rec(5, value='ya no perro', cardinality='multi', content='Ya no tiene perro')
    assert 'antes: perro' in fact_line(marca, T, lambda s, a: rec(4, value='perro', cardinality='multi'), True)
    other_year = rec(6, since='2025-12-30', content='Algo')
    assert '(desde 2025-12-30)' in fact_line(other_year, T, None, True)


def test_thread_and_episode_lines():
    d = rec(1, attribute='decision_timeouts', value='30 s', subject='hilo', since='2026-03-11')
    assert thread_line(d, T, lambda s, a: rec(0, value='10 s'), True) == \
        'decisión timeouts: 30 s (desde 03-11; antes: 10 s)'
    assert thread_line(rec(2, attribute='objetivo', value='migrar'), T, None, True) == 'objetivo: migrar'
    assert thread_line(rec(3, attribute='paso_actual', value='probar'), T, None, True) == 'paso: probar'
    ep = Episode(1, 's', 'a', 'user', 'falla con centavos', D('2026-03-12'))
    assert episode_line(ep, T) == '- [03-12 usuario] falla con centavos'
