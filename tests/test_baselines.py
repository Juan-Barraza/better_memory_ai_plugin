from memory.config import est_tokens
from eval.baselines import ctx_c0, ctx_c1_full, ctx_c1_trunc, ctx_c2
from conftest import D

H = [(D('2026-01-01'), 'user', 'vivo en Bogotá'), (D('2026-01-01'), 'assistant', 'anotado'),
     (D('2026-01-05'), 'user', 'tengo un perro llamado Rocco'), (D('2026-01-05'), 'assistant', 'qué lindo'),
     (D('2026-02-01'), 'user', 'me mudé a Cartagena'), (D('2026-02-01'), 'assistant', 'genial')]
T = D('2026-03-01')


def cost(text):
    return sum(est_tokens(l) + 1 for l in text.splitlines()) if text else 0


def test_c1_trunc():
    for b in (15, 30, 60):
        ctx = ctx_c1_trunc(H, T, b)
        assert cost(ctx) <= b
    ctx = ctx_c1_trunc(H, T, 30)
    assert 'genial' in ctx and 'Bogotá' not in ctx


def test_c2():
    ctx = ctx_c2(H, '¿Cómo se llama el perro?', T, 100)
    assert 'Rocco' in ctx and 'Cartagena' not in ctx and cost(ctx) <= 100
    assert 'anotado' not in ctx_c2(H, 'anotado', T, 100)


def test_c1_full_c0_and_small_budget():
    full = ctx_c1_full(H, T)
    assert all(h[2] in full for h in H)
    assert ctx_c0() == ''
    assert ctx_c1_trunc(H, T, 3) == '' and ctx_c2(H, 'perro', T, 3) == ''
    assert 'Cartagena' not in ctx_c1_full(H, D('2026-01-10'))
