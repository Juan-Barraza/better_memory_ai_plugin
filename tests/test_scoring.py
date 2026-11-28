from datetime import timedelta

from memory.models import MemoryRecord
from memory.scoring import is_archived, recency, score, strength
from conftest import D

T0 = D('2026-01-01')


def rec(importance, type='episodic', pinned=None):
    return MemoryRecord(1, 'u', 'a', 'v', 'c', '', 'single', type, importance,
                        importance >= 9 if pinned is None else pinned, T0, None, 'active', T0, 0, '')


def test_t6_archive():
    r2 = rec(2, 'episodic')
    assert not is_archived(r2, T0 + timedelta(days=5))
    assert is_archived(r2, T0 + timedelta(days=7))
    assert not is_archived(rec(6, 'semantic'), T0 + timedelta(days=100))
    r9 = rec(9)
    assert r9.pinned and not is_archived(r9, T0 + timedelta(days=1000))
    assert strength(r9, T0 + timedelta(days=1000)) == 0.9


def test_recency():
    r = rec(5)
    assert recency(r, T0) == 1
    assert abs(recency(r, T0 + timedelta(days=30)) - 0.5) < 1e-9
    assert recency(r, T0 + timedelta(days=60)) < recency(r, T0 + timedelta(days=30))
    assert recency(r, T0 - timedelta(days=10)) == 1
    assert strength(r, T0 - timedelta(days=10)) == 0.5


def test_score_range():
    r = rec(10)
    for x in (0, 0.5, 1):
        assert 0 <= score(x, r, T0) <= 1
