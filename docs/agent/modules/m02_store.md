# m02 — Almacén SQLite (memory/store.py)

Depende de: shared.md, m01
Archivos: `memory/store.py`, `tests/test_store.py`

## Tarea
Guardar y consultar registros. Sin lógica de negocio. Sin FTS.

## Esquema
```sql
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

-- qué se inyectó en cada sesión (inyección incremental)
CREATE TABLE IF NOT EXISTS injections (
  session_id TEXT NOT NULL,
  item_key TEXT NOT NULL,          -- 'm<id>' o 'e<id>'
  injected_at TEXT NOT NULL,
  PRIMARY KEY (session_id, item_key)
);

-- contadores y datos sueltos (turnos sin checkpoint, última sesión, etc.)
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
```

## Interfaz
```python
class Store:
    def __init__(self, path=':memory:')
    def add(self, fact: Fact, valid_from: datetime, source_ref: str) -> int
    def active_in_slot(self, subject, attribute) -> list[MemoryRecord]   # valid_until es NULL
    def close(self, memory_id, at: datetime) -> None                     # valid_until=at, status='replaced'
    def valid_at(self, t: datetime) -> list[MemoryRecord]                # valid_from <= t y (valid_until NULL o t < valid_until)
    def replaced_in_slot(self, subject, attribute) -> list[MemoryRecord] # el más reciente primero
    def touch(self, memory_id, t: datetime) -> None                      # last_accessed=t, access_count+1
    def attributes(self) -> list[str]                                    # atributos distintos ya usados
    def active_slots(self) -> list[dict]                                 # [{subject, attribute, value}] con valid_until NULL, orden por subject, attribute, id
    def all(self) -> list[MemoryRecord]
    def get(self, memory_id) -> MemoryRecord | None
    # episodios
    def add_episode(self, session_id, agent, role, content, t: datetime) -> int
    def episodes_until(self, t: datetime) -> list[Episode]              # created_at <= t, más reciente primero
    def last_episode(self, session_id) -> Episode | None
    # inyección incremental
    def injected_keys(self, session_id) -> set[str]
    def mark_injected(self, session_id, keys: list[str], t: datetime) -> None
    def clear_injections(self, session_id) -> None
    # meta
    def meta_get(self, key, default: str | None = None) -> str | None
    def meta_set(self, key, value: str) -> None
    def reset(self) -> None                                              # vacía TODAS las tablas
```

## Reglas
- `pinned = importance >= PIN_IMPORTANCE` al insertar. `last_accessed` inicial = `valid_from`.
- `keywords` se guarda como texto separado por espacios.
- Conexión con `check_same_thread=False`. Commit tras cada escritura.
- Varios procesos usan la MISMA base a la vez (el servidor MCP de un agente, los hooks de otro): al abrir un archivo, `PRAGMA journal_mode=WAL` y `PRAGMA busy_timeout=5000`. Crear la carpeta padre si no existe.
- `mark_injected` usa `INSERT OR IGNORE`.
- Fechas como texto ISO 8601; convertir de y hacia `datetime` en los bordes.

## Casos límite
- Dos hechos en la misma ranura y fecha.
- Reemplazo en el mismo instante en que empezó el registro anterior (`valid_until == valid_from`): el viejo nunca es válido.
- `valid_until` es exclusivo (`t < valid_until`).
- `reset()` deja la base vacía y utilizable.

## Pruebas
- T1: insertar 2 registros; `valid_at` devuelve ambos. `close` fija `valid_until` y estado `replaced`; después `valid_at` ya no devuelve el cerrado.
- Frontera: en `t == valid_until` el registro cerrado NO es válido; en `t` un segundo antes, sí.
- `replaced_in_slot` devuelve el más reciente primero. `touch` actualiza `last_accessed` y `access_count`.
- `active_slots` no incluye registros cerrados y es determinista (mismo orden en dos llamadas).
- Episodios: `episodes_until(t)` excluye los posteriores a `t` y devuelve el más reciente primero.
- Inyecciones: `mark_injected` dos veces con la misma clave no falla; `clear_injections` solo borra esa sesión.
- Concurrencia: dos `Store` sobre el mismo archivo temporal (`tmp_path`) escriben y leen sin `database is locked`.

## Aceptación
`pytest -q tests/test_store.py` en verde.
