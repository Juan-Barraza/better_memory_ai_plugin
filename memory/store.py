"""Almacén SQLite. Sin lógica de negocio (ver docs/agent/modules/m02_store.md)."""
from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

from .config import PIN_IMPORTANCE
from .models import Episode, Fact, MemoryRecord

SCHEMA = """
CREATE TABLE IF NOT EXISTS memories (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  subject TEXT NOT NULL,
  attribute TEXT NOT NULL,
  value TEXT NOT NULL,
  content TEXT NOT NULL,
  keywords TEXT NOT NULL DEFAULT '',
  cardinality TEXT NOT NULL CHECK (cardinality IN ('single','multi')),
  type TEXT NOT NULL CHECK (type IN ('semantic','episodic','procedural')),
  importance INTEGER NOT NULL CHECK (importance BETWEEN 1 AND 10),
  pinned INTEGER NOT NULL DEFAULT 0,
  valid_from TEXT NOT NULL,
  valid_until TEXT,
  status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','replaced')),
  last_accessed TEXT NOT NULL,
  access_count INTEGER NOT NULL DEFAULT 0,
  source_ref TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_slot ON memories(subject, attribute, status);
CREATE TABLE IF NOT EXISTS episodes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id TEXT NOT NULL DEFAULT '',
  agent TEXT NOT NULL DEFAULT '',
  role TEXT NOT NULL CHECK (role IN ('user','assistant')),
  content TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ep_time ON episodes(created_at);
CREATE TABLE IF NOT EXISTS injections (
  session_id TEXT NOT NULL,
  item_key TEXT NOT NULL,
  injected_at TEXT NOT NULL,
  PRIMARY KEY (session_id, item_key)
);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""

_COLS = ('id, subject, attribute, value, content, keywords, cardinality, type, importance, pinned, '
         'valid_from, valid_until, status, last_accessed, access_count, source_ref')


def _iso(t: datetime) -> str:
    return t.replace(microsecond=0).isoformat()


def _dt(s: str | None) -> datetime | None:
    return datetime.fromisoformat(s) if s else None


class Store:
    def __init__(self, path: str | Path = ':memory:'):
        path = str(path)
        if path != ':memory:':
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path, check_same_thread=False, timeout=5.0)
        if path != ':memory:':
            self.conn.execute('PRAGMA journal_mode=WAL')
            self.conn.execute('PRAGMA busy_timeout=5000')
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    # --- memorias -------------------------------------------------------
    def _row(self, r) -> MemoryRecord:
        return MemoryRecord(
            id=r[0], subject=r[1], attribute=r[2], value=r[3], content=r[4], keywords=r[5],
            cardinality=r[6], type=r[7], importance=r[8], pinned=bool(r[9]),
            valid_from=_dt(r[10]), valid_until=_dt(r[11]), status=r[12],
            last_accessed=_dt(r[13]), access_count=r[14], source_ref=r[15])

    def _query(self, where: str = '', args: tuple = (), order: str = 'id') -> list[MemoryRecord]:
        sql = f'SELECT {_COLS} FROM memories {where} ORDER BY {order}'
        return [self._row(r) for r in self.conn.execute(sql, args).fetchall()]

    def add(self, fact: Fact, valid_from: datetime, source_ref: str) -> int:
        kw = fact.keywords if isinstance(fact.keywords, str) else ' '.join(fact.keywords)
        cur = self.conn.execute(
            'INSERT INTO memories (subject, attribute, value, content, keywords, cardinality, type, '
            'importance, pinned, valid_from, valid_until, status, last_accessed, access_count, source_ref) '
            "VALUES (?,?,?,?,?,?,?,?,?,?,NULL,'active',?,0,?)",
            (fact.subject, fact.attribute, fact.value, fact.content, kw, fact.cardinality, fact.type,
             int(fact.importance), int(fact.importance >= PIN_IMPORTANCE), _iso(valid_from),
             _iso(valid_from), source_ref or ''))
        self.conn.commit()
        return int(cur.lastrowid)

    def active_in_slot(self, subject, attribute) -> list[MemoryRecord]:
        return self._query('WHERE subject=? AND attribute=? AND valid_until IS NULL', (subject, attribute))

    def close(self, memory_id, at: datetime) -> None:
        self.conn.execute("UPDATE memories SET valid_until=?, status='replaced' WHERE id=?",
                          (_iso(at), memory_id))
        self.conn.commit()

    def valid_at(self, t: datetime) -> list[MemoryRecord]:
        ts = _iso(t)
        return self._query('WHERE valid_from <= ? AND (valid_until IS NULL OR ? < valid_until)', (ts, ts))

    def replaced_in_slot(self, subject, attribute) -> list[MemoryRecord]:
        return self._query('WHERE subject=? AND attribute=? AND valid_until IS NOT NULL',
                           (subject, attribute), order='valid_until DESC, id DESC')

    def touch(self, memory_id, t: datetime) -> None:
        self.conn.execute('UPDATE memories SET last_accessed=?, access_count=access_count+1 WHERE id=?',
                          (_iso(t), memory_id))
        self.conn.commit()

    def attributes(self) -> list[str]:
        return [r[0] for r in self.conn.execute(
            'SELECT DISTINCT attribute FROM memories ORDER BY attribute').fetchall()]

    def active_slots(self) -> list[dict]:
        rows = self.conn.execute(
            'SELECT subject, attribute, value FROM memories WHERE valid_until IS NULL '
            'ORDER BY subject, attribute, id').fetchall()
        return [{'subject': s, 'attribute': a, 'value': v} for s, a, v in rows]

    def all(self) -> list[MemoryRecord]:
        return self._query()

    def get(self, memory_id) -> MemoryRecord | None:
        rows = self._query('WHERE id=?', (memory_id,))
        return rows[0] if rows else None

    # --- episodios -------------------------------------------------------
    def _ep(self, r) -> Episode:
        return Episode(id=r[0], session_id=r[1], agent=r[2], role=r[3], content=r[4],
                       created_at=_dt(r[5]))

    def add_episode(self, session_id, agent, role, content, t: datetime) -> int:
        cur = self.conn.execute(
            'INSERT INTO episodes (session_id, agent, role, content, created_at) VALUES (?,?,?,?,?)',
            (session_id or '', agent or '', role, content, _iso(t)))
        self.conn.commit()
        return int(cur.lastrowid)

    def episodes_until(self, t: datetime, limit: int = 2000) -> list[Episode]:
        rows = self.conn.execute(
            'SELECT id, session_id, agent, role, content, created_at FROM episodes '
            'WHERE created_at <= ? ORDER BY created_at DESC, id DESC LIMIT ?', (_iso(t), limit)).fetchall()
        return [self._ep(r) for r in rows]

    def session_episodes(self, session_id, limit: int = 20, role: str | None = None) -> list[Episode]:
        sql = 'SELECT id, session_id, agent, role, content, created_at FROM episodes WHERE session_id=?'
        args: tuple = (session_id,)
        if role:
            sql += ' AND role=?'
            args += (role,)
        sql += ' ORDER BY id DESC LIMIT ?'
        rows = self.conn.execute(sql, args + (limit,)).fetchall()
        return [self._ep(r) for r in rows][::-1]

    def last_episode(self, session_id) -> Episode | None:
        eps = self.session_episodes(session_id, limit=1)
        return eps[0] if eps else None

    def count_episodes(self) -> int:
        return int(self.conn.execute('SELECT COUNT(*) FROM episodes').fetchone()[0])

    # --- inyección incremental ---------------------------------------------
    def injected_keys(self, session_id) -> set[str]:
        return {r[0] for r in self.conn.execute(
            'SELECT item_key FROM injections WHERE session_id=?', (session_id,)).fetchall()}

    def mark_injected(self, session_id, keys: list[str], t: datetime) -> None:
        self.conn.executemany('INSERT OR IGNORE INTO injections VALUES (?,?,?)',
                              [(session_id, k, _iso(t)) for k in keys])
        self.conn.commit()

    def clear_injections(self, session_id) -> None:
        self.conn.execute('DELETE FROM injections WHERE session_id=?', (session_id,))
        self.conn.commit()

    # --- meta ------------------------------------------------------------
    def meta_get(self, key, default: str | None = None) -> str | None:
        r = self.conn.execute('SELECT value FROM meta WHERE key=?', (key,)).fetchone()
        return r[0] if r else default

    def meta_set(self, key, value: str) -> None:
        self.conn.execute('INSERT OR REPLACE INTO meta VALUES (?,?)', (key, str(value)))
        self.conn.commit()

    def reset(self) -> None:
        for table in ('memories', 'episodes', 'injections', 'meta'):
            self.conn.execute(f'DELETE FROM {table}')
        self.conn.execute("DELETE FROM sqlite_sequence WHERE name IN ('memories','episodes')")
        self.conn.commit()
