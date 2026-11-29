# m18 — Configuración, CLI y hooks genéricos (agent_memory/settings.py, cli.py, hooks.py)

Depende de: shared.md, m01, m05, m09, m15, m16
Archivos: `agent_memory/settings.py`, `agent_memory/cli.py`, `agent_memory/hooks.py`, `tests/test_settings.py`, `tests/test_hooks.py`

## Tarea
1. `settings.py`: resolver una sola configuración desde el entorno, los archivos TOML y las constantes.
2. `cli.py`: el ejecutable `agent-memory` que usan todos los adaptadores.
3. `hooks.py`: manejadores de eventos para agentes CON hooks (Claude Code hoy; otros si los tienen). Reciben JSON por stdin y devuelven texto que el agente inyecta como contexto.

## settings.py
```python
@dataclass
class Settings:
    project_root: Path; db_path: Path
    scope: str = 'project'; recall_budget: int = DEFAULT_RECALL_BUDGET
    incremental: bool = True; show_history: bool = True; episodes: bool = True
    auto_recall: bool = True; extract_mode: str = 'host'; extract_model: str = EXTRACT_MODEL

def find_project_root(start: Path) -> Path
def load_settings(cwd: Path | None = None, env: Mapping[str, str] | None = None) -> Settings
```
- **Raíz del proyecto**, en este orden: `AGENT_MEMORY_PROJECT`, `CLAUDE_PROJECT_DIR`, `cwd` (en los hooks, el `cwd` del JSON) y `os.getcwd()`. Desde ahí se sube hasta encontrar `.git` o `agent-memory.toml`; si no hay ninguno, se usa la carpeta de partida.
- **Base de datos:**
  - `AGENT_MEMORY_DB`, si está definida;
  - con `scope='global'`, `~/.agent-memory/global.db`;
  - si no, `<raíz>/.agent-memory/memory.db`.
- **Precedencia por clave** (gana el primero que la define):
  1. `AGENT_MEMORY_<CLAVE>`
  2. `CLAUDE_PLUGIN_OPTION_<CLAVE>` (lo que el usuario configuró en el plugin de Claude Code)
  3. `<raíz>/agent-memory.toml`
  4. `~/.agent-memory/config.toml`
  5. las constantes de `config.py`

  Leer TOML con `tomllib` (biblioteca estándar).
- Booleanos de entorno: `1`, `true`, `yes` o `si` (sin distinguir mayúsculas) es verdadero. Un número inválido → valor por defecto y aviso en stderr.
- `recall_budget` se recorta a [50, 2000].
- La clave `auto_recall` se suma al bloque `[memory]` de shared.md (por defecto `true`).

## cli.py (`main()` con `argparse`)
| Comando | Qué hace |
|---|---|
| `agent-memory mcp [--agent X]` | Corre el servidor MCP (m17) |
| `agent-memory recall "<consulta>" [--budget N] [--session S]` | Imprime el contexto |
| `agent-memory checkpoint [--objetivo T] [--paso T] [--decision T]... [--pendiente T]... [--resuelto T]...` | Guarda el hilo e imprime el resumen |
| `agent-memory ingest --role user\|assistant --text T [--session S]` | Guarda un episodio |
| `agent-memory inspect [--query Q] [--fecha ISO]` | Tabla compacta (misma salida que `memory_inspect`) |
| `agent-memory hook <evento> [--agent X]` | Lee JSON de stdin, llama a `handle_hook` e imprime el resultado |
| `agent-memory doctor` | Muestra la configuración resuelta, la ruta de la base, los conteos y si `mcp` y `anthropic` están instalados. Útil para jueces y depuración |
| `agent-memory install --agent X [--dry-run]` | Configura un agente (m20) |
| `agent-memory reset --yes` | Vacía la memoria del proyecto; sin `--yes`, no hace nada y lo explica |

- Aquí SÍ se usa `datetime.now()` (sin zona, segundos truncados) para pasar `at_time`/`session_time` al núcleo.
- Código de salida 0 salvo error de uso (2). `hook` SIEMPRE sale con 0: nunca debe bloquear al agente.

## hooks.py
```python
def handle_hook(event: str, payload: dict, settings: Settings, now: datetime, svc: MemoryService | None = None) -> str
```
Alias de campos, para aceptar los JSON de distintos agentes:
- `session_id` | `sessionId` | `conversation_id`
- `prompt` | `user_prompt` | `input`
- `last_assistant_message` | `assistant_message`
- `source`

| Evento | Comportamiento |
|---|---|
| `session-start` | Si `source` es `compact` o `clear`: `svc.reset_session(sid)` (el agente perdió su contexto). Devolver `recall('', recall_budget, now, session_id=sid)`: hilo + ancladas |
| `user-prompt` | Si `auto_recall`: `texto = recall(prompt, …, session_id=sid)`. DESPUÉS, `ingest('user', prompt, …)` (si se ingiere antes, el prompt se recupera a sí mismo). Si `turns_since_checkpoint >= CHECKPOINT_NUDGE_TURNS`, añadir una línea: `nota de memoria: {n} turnos sin checkpoint.` |
| `stop` | `ingest('assistant', last_assistant_message, …)`. En modo api y con `turns_since_checkpoint >= CHECKPOINT_NUDGE_TURNS`: `svc.remember(últimos 2*N episodios de la sesión como mensajes, now)`. Devuelve `''` |
| otro | `''` |

- La nota de checkpoint es un HECHO, no una orden (así lo recomienda la documentación de hooks de Claude Code). La skill o el bloque de instrucciones dicen qué hacer al verla.
- Recortar la salida a `MAX_HOOK_CHARS`, cortando por líneas completas.
- Cualquier excepción, JSON inválido o stdin vacío → `''` y un registro en stderr.

## Pruebas
- `load_settings` con `env={'AGENT_MEMORY_RECALL_BUDGET': '5000'}` da 2000; con `CLAUDE_PLUGIN_OPTION_RECALL_BUDGET='300'` y sin `AGENT_MEMORY_*`, da 300; con un TOML de proyecto en `tmp_path`, lo respeta.
- `find_project_root` sube hasta la carpeta con `.git`.
- `scope='global'` apunta a `~/.agent-memory/global.db` (con `HOME` simulado).
- `handle_hook('user-prompt', {...})` con un hecho relevante devuelve el contexto; la segunda vez, con el mismo prompt y la misma sesión, devuelve `''`.
- El prompt se ingiere después del recall: no aparece en su propia sección EPISODIOS.
- `session-start` con `source='compact'` vuelve a inyectar el hilo, aunque ya se hubiera inyectado en esa sesión.
- Tras 8 prompts de usuario sin checkpoint aparece la nota; tras un checkpoint, desaparece.
- JSON inválido: `''` sin excepción. Payload con `sessionId` en vez de `session_id`: funciona igual.
- La salida nunca supera `MAX_HOOK_CHARS`.

## Aceptación
`pytest -q tests/test_settings.py tests/test_hooks.py` en verde. `echo '{"session_id":"s","prompt":"hola"}' | agent-memory hook user-prompt` sale con 0.

## Cambios v2.1
- Nuevos comandos: `agent-memory forget m12 [m13 …]` y `checkpoint --regla T` (repetible).
- `install --agent antigravity [--global]` (ver m20).
- Nuevo evento `hook pre-invocation` (Antigravity): entrada con `conversationId` y `workspacePaths`; sale SIEMPRE un objeto JSON en stdout: `{"injectSteps": [{"ephemeralMessage": "<contexto>"}]}` o `{}` si no hay nada nuevo. Inyecta el hilo y las anclas de forma incremental (no recibe el prompt).
- El `cwd` del hook sale de `cwd` o del primer `workspacePaths`. Alias de sesión: también `conversationId`.
- `settings`: una ruta fija (`AGENT_MEMORY_PROJECT`, `CLAUDE_PROJECT_DIR`) que no existe en esta máquina se ignora.
- `doctor` revisa el plugin de Antigravity en el proyecto y la configuración global `~/.gemini/config/mcp_config.json`.

## Cambios v2.2
- `agent-memory update [--check]` (`agent_memory/update.py`): con instalación editable desde un clon git hace `git fetch` + `git pull --ff-only` (rechaza si hay cambios locales). Si cambió `pyproject.toml`, indica reinstalar. Sin instalación editable, explica cómo migrar. Motivo medido en Windows: el `.exe` en uso no se puede reemplazar ni renombrar; los `.py` sí se actualizan con el servidor corriendo.
- `python -m agent_memory …` equivale al ejecutable.
- `agent-memory perfil ahorro [--quitar]`: tres reglas ancladas de respuesta compacta.
- `checkpoint --receta 'tema: cómo'` (repetible).
- Hook `pre-compact`: devuelve instrucciones para el resumen (no repetir lo que ya está en la memoria).
- Aviso de sesión larga en `user-prompt` y `pre-invocation`: tamaño del transcript (`transcript_path`/`transcriptPath`, bytes / 5) por encima de `LONG_SESSION_TOKENS` (60000) y con el hilo guardado (menos de `CHECKPOINT_NUDGE_TURNS` turnos sin checkpoint). Una vez por umbral y sesión (`meta.long_note:<sesión>`).

## Cambios v0.3.1
- El aviso de sesión larga cuenta **turnos** (prompts del usuario desde el inicio o la última compactación de la sesión, `meta.session_turns:<sesión>`), con umbral `LONG_SESSION_TURNS` (40). El tamaño del transcript no sirve: incluye imágenes e historia anterior a cada compactación (en una sesión real estimó 2,4 millones de tokens). Antigravity ya no recibe este aviso (su hook no trae el prompt).
- `install --equipo` y `doctor` informan si los archivos están ignorados localmente.

## Cambios v0.3.2: `update` en caliente para instalaciones normales
- Antes `update` solo servía con instalación editable desde un clon. Ahora, con instalación normal (pip): `pip install --no-deps --target <temporal> <fuente>` (no toca `agent-memory.exe`) y `sync_packages` copia `agent_memory/`, `memory/` y `eval/` sobre los instalados, borrando módulos que ya no existen. La caché `__pycache__` y el ejecutable no se tocan. Fuente por defecto: `https://github.com/Juan-Barraza/better_memory_ai_plugin/archive/refs/heads/main.zip` (no requiere git); `--from` acepta otra URL, `git+URL` o una carpeta.
- `installed_root()` busca la instalación con `importlib.metadata` y descarta la copia desde la que corre el actualizador (el arranque desde una carpeta temporal).
- Compara los `Requires-Dist` de la versión nueva y la instalada: si cambian, avisa que hace falta `pip` con los agentes cerrados.
- No modifica los metadatos de pip: `pip show` puede mostrar la versión anterior; `agent-memory --version` muestra la del código.
- Con instalación editable desde un clon sigue haciendo `git pull`.
- Probado con el `.exe` en uso por un proceso vivo: 0.3.1 → 0.3.2 (27 archivos), el mismo `.exe` reporta la versión nueva y el proceso siguió vivo.
- Los hooks aceptan JSON con BOM (PowerShell lo antepone al redirigir texto).
