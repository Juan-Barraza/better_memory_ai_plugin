"""Puntaje y decaimiento calculado al leer (ver m07)."""
from __future__ import annotations

import math
from datetime import datetime

from .config import ARCHIVE_THRESHOLD, HALF_LIFE_DAYS, LAMBDA, W_IMP, W_REC, W_REL
from .models import MemoryRecord


def _days(t: datetime, since: datetime) -> int:
    return max(0, (t - since).days)


def recency(rec: MemoryRecord, t: datetime) -> float:
    return 0.5 ** (_days(t, rec.valid_from) / HALF_LIFE_DAYS)


def strength(rec: MemoryRecord, t: datetime) -> float:
    imp = rec.importance / 10
    if rec.pinned:
        return imp
    return imp * math.exp(-LAMBDA.get(rec.type, LAMBDA['semantic']) * _days(t, rec.last_accessed))


def is_archived(rec: MemoryRecord, t: datetime) -> bool:
    return (not rec.pinned) and strength(rec, t) < ARCHIVE_THRESHOLD


def score(r: float, rec: MemoryRecord, t: datetime) -> float:
    return W_REL * r + W_REC * recency(rec, t) + W_IMP * (rec.importance / 10)
