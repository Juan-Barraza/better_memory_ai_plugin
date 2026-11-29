"""Tipos compartidos (ver docs/agent/shared.md)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class Fact:
    subject: str
    attribute: str
    value: str
    content: str
    keywords: list[str]
    cardinality: str
    type: str
    importance: int
    action: str = 'set'
    evidence: str = ''


@dataclass
class MemoryRecord:
    id: int
    subject: str
    attribute: str
    value: str
    content: str
    keywords: str
    cardinality: str
    type: str
    importance: int
    pinned: bool
    valid_from: datetime
    valid_until: datetime | None
    status: str
    last_accessed: datetime
    access_count: int
    source_ref: str


@dataclass
class Episode:
    id: int
    session_id: str
    agent: str
    role: str
    content: str
    created_at: datetime


@dataclass
class Checkpoint:
    objetivo: str | None = None
    paso_actual: str | None = None
    decisiones: list[str] = field(default_factory=list)
    pendientes: list[str] = field(default_factory=list)
    resueltos: list[str] = field(default_factory=list)
    reglas: list[str] = field(default_factory=list)     # restricciones críticas -> hechos anclados
    recetas: list[str] = field(default_factory=list)    # 'tema: cómo se hace' -> procedimientos reutilizables


@dataclass
class WriteEvent:
    kind: str
    memory_id: int | None
    detail: str


@dataclass
class RecallResult:
    context_text: str
    tokens_used: int
    used_ids: list[int]
    dropped: list[tuple[int, str]]
    latency_ms: float
    used_keys: list[str] = field(default_factory=list)
    skipped_known: int = 0
