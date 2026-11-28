from datetime import timedelta

from memory.store import Store
from conftest import D, fact


def test_t1_add_valid_close():
    s = Store()
    a = s.add(fact('x', '1'), D('2026-01-01'), 'src')
    b = s.add(fact('y', '2'), D('2026-01-01'), 'src')
    assert {r.id for r in s.valid_at(D('2026-01-02'))} == {a, b}
    s.close(a, D('2026-01-05'))
    rec = s.get(a)
    assert rec.status == 'replaced' and rec.valid_until == D('2026-01-05')
    assert {r.id for r in s.valid_at(D('2026-01-06'))} == {b}


def test_boundary_exclusive():
    s = Store()
    a = s.add(fact('x', '1'), D('2026-01-01'), '')
    s.close(a, D('2026-01-05T10:00:00'))
    assert a not in {r.id for r in s.valid_at(D('2026-01-05T10:00:00'))}
    assert a in {r.id for r in s.valid_at(D('2026-01-05T10:00:00') - timedelta(seconds=1))}


def test_same_instant_never_valid():
    s = Store()
    a = s.add(fact('x', '1'), D('2026-01-01'), '')
    s.close(a, D('2026-01-01'))
    assert s.valid_at(D('2026-01-01')) == []


def test_replaced_order_touch_slots_pinned():
    s = Store()
    a = s.add(fact('x', '1'), D('2026-01-01'), '')
    b = s.add(fact('x', '2'), D('2026-01-02'), '')
    s.close(a, D('2026-01-02'))
    c = s.add(fact('x', '3'), D('2026-01-03'), '')
    s.close(b, D('2026-01-03'))
    assert [r.id for r in s.replaced_in_slot('usuario', 'x')] == [b, a]
    s.touch(c, D('2026-02-01'))
    rec = s.get(c)
    assert rec.access_count == 1 and rec.last_accessed == D('2026-02-01')
    assert s.active_slots() == s.active_slots() == [{'subject': 'usuario', 'attribute': 'x', 'value': '3'}]
    p = s.add(fact('alergia', 'p', importance=9), D('2026-01-01'), '')
    assert s.get(p).pinned


def test_episodes_injections_meta_reset():
    s = Store()
    s.add_episode('s1', 'a', 'user', 'uno', D('2026-01-01'))
    s.add_episode('s1', 'a', 'assistant', 'dos', D('2026-01-02'))
    s.add_episode('s1', 'a', 'user', 'tres', D('2026-01-03'))
    assert [e.content for e in s.episodes_until(D('2026-01-02'))] == ['dos', 'uno']
    assert s.last_episode('s1').content == 'tres'
    s.mark_injected('s1', ['m1', 'e2'], D('2026-01-01'))
    s.mark_injected('s1', ['m1'], D('2026-01-01'))
    s.mark_injected('s2', ['m1'], D('2026-01-01'))
    assert s.injected_keys('s1') == {'m1', 'e2'}
    s.clear_injections('s1')
    assert s.injected_keys('s1') == set() and s.injected_keys('s2') == {'m1'}
    s.meta_set('k', '3')
    assert s.meta_get('k') == '3' and s.meta_get('nope', 'd') == 'd'
    s.add(fact('x', '1'), D('2026-01-01'), '')
    s.reset()
    assert s.all() == [] and s.count_episodes() == 0 and s.meta_get('k') is None
    assert s.add(fact('x', '1'), D('2026-01-01'), '') == 1


def test_two_stores_same_file(tmp_path):
    p = tmp_path / 'sub' / 'm.db'
    a, b = Store(p), Store(p)
    for i in range(20):
        a.add(fact('x', str(i), cardinality='multi'), D('2026-01-01'), '')
        b.add_episode('s', '', 'user', f'mensaje {i}', D('2026-01-01'))
    assert len(b.all()) == 20 and a.count_episodes() == 20
