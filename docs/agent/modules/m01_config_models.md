# m01 — Paquete, constantes, tipos y esqueleto del servicio

Depende de: `docs/agent/shared.md`
Archivos: `pyproject.toml`, `memory/__init__.py`, `memory/config.py`, `memory/models.py`, `memory/service.py` (solo esqueleto), `agent_memory/__init__.py`, `tests/test_models.py`
Además crea, sin lógica: `.gitignore` (incluye `.env`, `.cache/`, `__pycache__/`, `*.db`, `.venv/`, `.agent-memory/`), `.env.example` (`ANTHROPIC_API_KEY=`), carpetas `eval/`, `agent_memory/`, `adapters/`, `scripts/`, `data/scenarios/`, `tests/`, `results/`, y `docs/changelog_tuning.md` con una tabla vacía (fecha, constante, valor anterior, valor nuevo, motivo, resultado dev).

## Tarea
1. `pyproject.toml`:
   - `name = "agent-memory"`, `requires-python = ">=3.11"`.
   - Dependencias: `mcp`, `anthropic`, `python-dotenv`. Extra `dev`: `pytest`, `pandas`, `matplotlib`. Extra `viewer`: `streamlit`.
   - `[project.scripts] agent-memory = "agent_memory.cli:main"`. En Windows esto genera un `.exe` real, que es lo que exigen los hooks en forma exec.
   - Paquetes: `memory`, `agent_memory`.
2. `config.py`: todas las constantes de shared.md como variables de módulo, más `norm(texto)`, `est_tokens(texto)` e `is_retraction(value)`.
3. `models.py`: los dataclasses de shared.md (`Fact`, `MemoryRecord`, `Episode`, `Checkpoint`, `WriteEvent`, `RecallResult`), exactamente con esos nombres y campos.
4. `service.py` ESQUELETO: clase `MemoryService` con las firmas de abajo. Los métodos devuelven datos de prueba fijos para que otros puedan integrarse antes de que exista la lógica real.

```python
class MemoryService:
    def __init__(self, db_path=':memory:', llm=None, extractor=None)
    # escritura
    def remember(self, messages, session_time) -> list[WriteEvent]                  # modo api
    def remember_facts(self, raw_facts: list[dict], session_time,
                       session_id: str = '') -> list[WriteEvent]                     # modo host
    def checkpoint(self, cp: Checkpoint, session_time, session_id: str = '') -> list[WriteEvent]
    def ingest(self, role, content, at_time, session_id='', agent='') -> int | None
    # lectura
    def recall(self, query, token_budget, at_time, reinforce=False, show_history=True,
               session_id: str | None = None, episodes: bool = True) -> RecallResult
    def explain(self, query, token_budget, at_time) -> list[dict]
    def inspect(self, at_time=None) -> list[dict]
    # sesiones y mantenimiento
    def reset_session(self, session_id: str) -> None
    def forget(self, memory_id: int, at_time) -> WriteEvent
    def reset(self) -> None
```

## Reglas
- `norm`: pasar a minúsculas, descomponer Unicode (NFD) y quitar marcas de acento, reemplazar todo lo que no sea letra o número por espacio y colapsar espacios.
- `est_tokens`: `max(1, ceil(len(texto) / 4))`.
- `is_retraction(value)`: `norm(value).startswith(norm(RETRACTED_PREFIX) + ' ')`.
- `import memory` no debe importar `anthropic` ni `mcp` (el modo host funciona sin esos paquetes cargados).

## Pruebas (tests/test_models.py)
- `norm('¿Dónde vive Ñandú?') == 'donde vive nandu'`; `norm('')` no falla.
- `est_tokens('') == 1`; `est_tokens('a' * 8) == 2`.
- `is_retraction('Ya no fuma')` es verdadero; `is_retraction('yanomami')` y `is_retraction('fuma')` son falsos.
- Los dataclasses se pueden instanciar con los campos de shared.md; `Checkpoint()` sin argumentos tiene listas vacías.

## Aceptación
`pytest -q tests/test_models.py` en verde. `pip install -e .` funciona y `from memory.service import MemoryService` también.
