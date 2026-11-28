"""Estado del hilo: Checkpoint -> hechos con subject='hilo' (ver m15)."""
from __future__ import annotations

from .config import THREAD_SUBJECT, norm
from .models import Checkpoint, Fact

MAX_TEXT = 300


def slug(text: str) -> str:
    return norm(text).replace(' ', '_')[:40].strip('_')


def _clean(text: str | None) -> str:
    return ' '.join(str(text or '').split())[:MAX_TEXT]


def _fact(attribute: str, value: str, content: str, cardinality: str, importance: int,
          action: str = 'set') -> Fact:
    kw = list(dict.fromkeys(norm(value).split()[:12] + attribute.split('_')))
    return Fact(subject=THREAD_SUBJECT, attribute=attribute, value=value, content=content, keywords=kw,
                cardinality=cardinality, type='semantic', importance=importance, action=action, evidence='')


def checkpoint_to_facts(cp: Checkpoint) -> list[Fact]:
    facts: list[Fact] = []
    objetivo = _clean(cp.objetivo)
    if objetivo:
        facts.append(_fact('objetivo', objetivo, f'Objetivo: {objetivo}', 'single', 7))
    paso = _clean(cp.paso_actual)
    if paso:
        facts.append(_fact('paso_actual', paso, f'Paso actual: {paso}', 'single', 6))
    for raw in cp.decisiones or []:
        d = _clean(raw)
        if not d:
            continue
        tema, sep, valor = d.partition(':')
        tema, valor = tema.strip(), valor.strip()
        if sep and tema and valor and slug(tema):
            facts.append(_fact(f'decision_{slug(tema)}', valor, f'Decisión sobre {tema}: {valor}', 'single', 7))
        else:
            facts.append(_fact('decision', d, f'Decisión: {d}', 'multi', 7))
    for raw in cp.resueltos or []:          # primero se resuelve, luego se abre
        r = _clean(raw)
        if r:
            facts.append(_fact('pendiente', r, f'Resuelto: {r}', 'multi', 6, action='retract'))
    for raw in cp.pendientes or []:
        p = _clean(raw)
        if p:
            facts.append(_fact('pendiente', p, f'Pendiente: {p}', 'multi', 6))
    return facts
