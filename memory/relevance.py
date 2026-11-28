"""Relevancia por cobertura ponderada, sin motores externos (ver m06)."""
from __future__ import annotations

import math
from functools import lru_cache

from .config import norm

_STOP_RAW = (
    'el la los las un una unos unas de del al en y o que cual donde como cuando quien es son esta estan '
    'tiene tienen con por para sobre mi su se lo usuario antes ahora actual actualmente algun alguna '
    'the and for with that this from are was were has have what where when how which does did')
STOPWORDS = set(norm(_STOP_RAW).split())

SUFFIXES = sorted([
    'arse', 'erse', 'irse', 'ando', 'iendo', 'aron', 'ieron', 'aban', 'aria', 'eria', 'iria', 'anza',
    'cion', 'adora', 'ador', 'icas', 'icos', 'ica', 'ico', 'aba', 'ado', 'ada', 'ido', 'ida', 'ing',
    'ies', 'ed', 'ar', 'er', 'ir', 'ia', 'io', 'an', 'en', 'as', 'es', 'os', 'a', 'e', 'o', 's',
], key=len, reverse=True)


@lru_cache(maxsize=50_000)
def stem(word: str) -> str:
    """Raíz ligera: quita el sufijo más largo que deje al menos 3 letras."""
    for suf in SUFFIXES:
        if word.endswith(suf) and len(word) - len(suf) >= 3:
            return word[:-len(suf)]
    return word


def tokens(text: str) -> list[str]:
    return [stem(w) for w in norm(text).split() if len(w) >= 3 and w not in STOPWORDS]


def coverage_scores(query: str, docs: dict[int, str]) -> dict[int, float]:
    q = list(dict.fromkeys(tokens(query)))
    if not docs:
        return {}
    if not q:
        return {i: 0.0 for i in docs}
    n = len(docs)
    doc_tokens = {i: set(tokens(d)) for i, d in docs.items()}
    qset = set(q)
    df = {t: 0 for t in q}
    for toks in doc_tokens.values():
        for t in qset & toks:
            df[t] += 1
    idf = {t: math.log(1 + n / (1 + df[t])) for t in q}
    total = sum(idf.values())
    ubiq = {t for t in q if n >= 2 and df[t] == n}
    if ubiq and not any(df[t] for t in q if t not in ubiq):
        ubiq = set()   # si solo hay palabras ubicuas, todas cuentan (la consulta no discrimina)
    out = {}
    for i, toks in doc_tokens.items():
        hit = sum(idf[t] for t in qset & toks if t not in ubiq)
        out[i] = min(1.0, max(0.0, hit / total)) if total else 0.0
    return out
