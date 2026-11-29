"""Estado del hilo: Checkpoint -> hechos con subject='hilo' (ver m15).

Defensas contra checkpoints mal formados (vistas en pruebas con modelos reales):
- temas en otro idioma o con sinónimos se normalizan (storage -> almacenamiento);
- una «decisión» cuyo tema empieza por «regla» se guarda como regla anclada;
- las reglas van al sujeto 'proyecto' con importancia 9: no decaen y siempre se inyectan.
"""
from __future__ import annotations

from .config import THREAD_SUBJECT, norm
from .models import Checkpoint, Fact

MAX_TEXT = 300
RULE_SUBJECT = 'proyecto'
RULE_IMPORTANCE = 9

# Sinónimos frecuentes (sobre todo inglés) -> tema canónico en español.
TEMA_ALIASES = {
    'storage': 'almacenamiento', 'persistence': 'almacenamiento', 'persistencia': 'almacenamiento',
    'database': 'almacenamiento', 'db': 'almacenamiento', 'bd': 'almacenamiento',
    'base_de_datos': 'almacenamiento', 'almacenamiento_de_datos': 'almacenamiento',
    'currency': 'moneda', 'language': 'lenguaje', 'lenguaje_de_programacion': 'lenguaje',
    'tests': 'pruebas', 'testing': 'pruebas', 'test': 'pruebas', 'test_framework': 'pruebas',
    'ui': 'interfaz', 'interface': 'interfaz', 'deploy': 'despliegue', 'deployment': 'despliegue',
    'timeout': 'timeouts', 'auth': 'autenticacion', 'authentication': 'autenticacion',
}


def slug(text: str) -> str:
    return norm(text).replace(' ', '_')[:40].strip('_')


def tema_slug(tema: str) -> str:
    s = slug(tema)
    return TEMA_ALIASES.get(s, s)


def _clean(text: str | None) -> str:
    return ' '.join(str(text or '').split())[:MAX_TEXT]


def _fact(attribute: str, value: str, content: str, cardinality: str, importance: int,
          action: str = 'set', subject: str = THREAD_SUBJECT, type: str = 'semantic') -> Fact:
    kw = list(dict.fromkeys(norm(value).split()[:12] + attribute.split('_')))
    return Fact(subject=subject, attribute=attribute, value=value, content=content, keywords=kw,
                cardinality=cardinality, type=type, importance=importance, action=action, evidence='')


def rule_fact(text: str) -> Fact:
    return _fact('regla', text, f'Regla: {text}', 'multi', RULE_IMPORTANCE, subject=RULE_SUBJECT,
                 type='procedural')


RECIPE_PREFIX = 'receta_'
RECIPE_IMPORTANCE = 7


def recipe_fact(text: str) -> Fact | None:
    """'pruebas: python -m pytest -q' -> hecho procedural reutilizable (una ranura por tema)."""
    tema, sep, como = text.partition(':')
    tema, como = tema.strip(), como.strip()
    if not (sep and tema and como and slug(tema)):
        return None
    t = tema_slug(tema)
    return _fact(f'{RECIPE_PREFIX}{t}', como, f'Receta {t.replace("_", " ")}: {como}', 'single', RECIPE_IMPORTANCE,
                 subject=RULE_SUBJECT, type='procedural')


def checkpoint_to_facts(cp: Checkpoint) -> list[Fact]:
    facts: list[Fact] = []
    for raw in cp.recetas or []:
        r = recipe_fact(_clean(raw))
        if r:
            facts.append(r)
    objetivo = _clean(cp.objetivo)
    if objetivo:
        facts.append(_fact('objetivo', objetivo, f'Objetivo: {objetivo}', 'single', 7))
    paso = _clean(cp.paso_actual)
    if paso:
        facts.append(_fact('paso_actual', paso, f'Paso actual: {paso}', 'single', 6))
    for raw in cp.reglas or []:
        r = _clean(raw)
        if r:
            facts.append(rule_fact(r))
    for raw in cp.decisiones or []:
        d = _clean(raw)
        if not d:
            continue
        tema, sep, valor = d.partition(':')
        tema, valor = tema.strip(), valor.strip()
        if sep and tema and valor and slug(tema):
            if slug(tema).startswith('regla'):          # «Regla crítica: …» es una regla, no una decisión
                facts.append(rule_fact(valor))
                continue
            t = tema_slug(tema)
            facts.append(_fact(f'decision_{t}', valor, f'Decisión sobre {t.replace("_", " ")}: {valor}', 'single', 7))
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
