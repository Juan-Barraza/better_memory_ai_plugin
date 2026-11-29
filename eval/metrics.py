"""Calificación y métricas del benchmark: todas las cifras salen de raw.csv (ver m12b)."""
from __future__ import annotations

import statistics
from collections import defaultdict

from memory.config import norm


def has_phrase(text_norm: str, key: str) -> bool:
    k = norm(key)
    return bool(k) and f' {k} ' in f' {text_norm} '


def score_answer(answer: str, q: dict) -> tuple[bool, bool, bool]:
    a = norm(answer)
    exp = any(has_phrase(a, k) for k in q['expected_any'])
    stale = any(has_phrase(a, k) for k in q.get('stale_any', []) or [])
    return exp, stale and not exp, exp and stale


def _b(v) -> bool:
    return v is True or str(v).lower() in ('true', '1')


def _cfg(row) -> tuple[str, str]:
    return row['config'], str(row.get('budget') or '-')


def accuracy(rows: list[dict]) -> dict[tuple[str, str], tuple[int, int]]:
    out: dict = defaultdict(lambda: [0, 0])
    for r in rows:
        if r['type'] == 'olvido':
            continue
        k = _cfg(r)
        out[k][0] += _b(r['correct'])
        out[k][1] += 1
    return {k: tuple(v) for k, v in out.items()}


def accuracy_by_type(rows: list[dict]) -> dict[tuple[str, str, str], tuple[int, int]]:
    out: dict = defaultdict(lambda: [0, 0])
    for r in rows:
        k = (*_cfg(r), r['type'])
        out[k][0] += _b(r['correct'])
        out[k][1] += 1
    return {k: tuple(v) for k, v in out.items()}


def stale_rate(rows: list[dict], scenarios: dict[str, dict]) -> dict[tuple[str, str], tuple[int, int]]:
    has_stale = {(sid, q['id']) for sid, sc in scenarios.items() for q in sc['questions'] if q.get('stale_any')}
    out: dict = defaultdict(lambda: [0, 0])
    for r in rows:
        if (r['scenario'], r['question_id']) in has_stale and r['type'] != 'olvido':
            out[_cfg(r)][0] += _b(r['stale_error'])
            out[_cfg(r)][1] += 1
    return {k: tuple(v) for k, v in out.items()}


def avg_tokens(rows: list[dict]) -> dict[tuple[str, str], float]:
    acc: dict = defaultdict(list)
    for r in rows:
        acc[_cfg(r)].append(float(r['context_tokens'] or 0))
    return {k: sum(v) / len(v) for k, v in acc.items()}


def median_recall_ms(rows: list[dict]) -> float | None:
    vals = [float(r['recall_ms']) for r in rows if r['config'].startswith('c3') and r.get('recall_ms') not in ('', None)]
    return statistics.median(vals) if vals else None


def needs_review(rows: list[dict]) -> dict[tuple[str, str], int]:
    out: dict = defaultdict(int)
    for r in rows:
        out[_cfg(r)] += _b(r['needs_review'])
    return dict(out)


def oracle_breakdown(rows: list[dict]) -> dict[str, dict[str, int]]:
    """Por presupuesto: errores de extracción (oráculo acierta, c3 falla) y de recuperación (fallan ambos)."""
    by = {(r['scenario'], r['question_id'], str(r['budget']), r['config']): _b(r['correct']) for r in rows}
    out: dict = {}
    for (sc, q, b, cfg), ok in by.items():
        if cfg != 'c3' or (sc, q, b, 'c3oracle') not in by:
            continue
        o = by[(sc, q, b, 'c3oracle')]
        d = out.setdefault(b, {'extraccion': 0, 'recuperacion': 0, 'ambos_ok': 0})
        if o and not ok:
            d['extraccion'] += 1
        elif not o and not ok:
            d['recuperacion'] += 1
        elif ok:
            d['ambos_ok'] += 1
    return out


def context_coverage(rows: list[dict]) -> dict[tuple[str, str], tuple[int, int, int]]:
    """Sin LLM: (preguntas cuyo contexto contiene la respuesta, total, contextos con el valor viejo)."""
    out: dict = defaultdict(lambda: [0, 0, 0])
    for r in rows:
        if r.get('context_hit') in ('', None):
            continue
        k = _cfg(r)
        out[k][0] += _b(r['context_hit'])
        out[k][1] += 1
        out[k][2] += _b(r.get('context_stale'))
    return {k: tuple(v) for k, v in out.items()}


def session_reduction(session_rows: list[dict]) -> dict[str, dict[str, float]]:
    """Totales por configuración y reducción de c3_sesion_incr frente a las otras."""
    tot: dict = defaultdict(float)
    for r in session_rows:
        tot[(r['config'], str(r['budget']))] += float(r['tokens_total'])
    out = {}
    for (cfg, b), v in tot.items():
        out.setdefault(b, {})[cfg] = v
    for b, d in out.items():
        inc = d.get('c3_sesion_incr')
        for ref in ('c1full_sesion', 'c3_sesion_full'):
            if inc is not None and d.get(ref):
                d[f'reduccion_vs_{ref}'] = 1 - inc / d[ref]
    return out
