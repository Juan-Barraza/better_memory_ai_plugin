# m17 — Servidor MCP universal (agent_memory/mcp_server.py)

Depende de: shared.md, m01, m05, m09, m15, m16, m18 (`settings`)
Archivos: `agent_memory/mcp_server.py`, `tests/test_mcp_tools.py`

## Tarea
La interfaz común a TODOS los agentes (Claude Code, Codex, OpenCode, Antigravity): un servidor MCP por stdio con 5 herramientas (4 en v2; `memory_forget` se añadió en v2.1). Se arranca con `agent-memory mcp [--agent NOMBRE]` (m18).

## Por qué pocas herramientas con descripciones cortas
Los esquemas de las herramientas se envían al modelo en CADA turno. Cada herramienta extra y cada frase de descripción se paga siempre. Presupuesto: las 4 descripciones juntas por debajo de 120 palabras.

## Herramientas
| Herramienta | Parámetros | Devuelve (texto) |
|---|---|---|
| `memory_recall` | `query: str = ""`, `budget: int = 0` (0 = el configurado) | El contexto empaquetado, incremental para esta sesión. `""` si no hay nada nuevo |
| `memory_checkpoint` | `objetivo: str = ""`, `paso_actual: str = ""`, `decisiones: list[str] = []`, `pendientes: list[str] = []`, `resueltos: list[str] = []` | Resumen de eventos: `ok: 2 ADD, 1 REPLACE` |
| `memory_remember` | `facts: list[object]` (esquema de cada hecho = el de `SAVE_FACTS_TOOL`, m04) | Resumen de eventos y motivos de descarte |
| `memory_inspect` | `query: str = ""`, `fecha: str = ""` (ISO; vacía = ahora) | Tabla compacta del estado de la memoria; con `query`, además la decisión de `explain` por elemento |

Descripciones (constantes `DESC_*`, en español):
- recall: `Recupera la memoria del proyecto (hilo, hechos y fragmentos relevantes) para la consulta. Llamar al empezar y cuando se necesite contexto previo. Solo devuelve lo que aún no se envió en esta sesión.`
- checkpoint: `Guarda el estado de la conversación: objetivo, paso actual, decisiones ('tema: valor'), pendientes nuevos y resueltos. Llamar tras cada decisión o cambio de rumbo.`
- remember: `Guarda hechos durables (preferencias, datos, restricciones) con validez temporal. evidence debe ser texto literal del usuario.`
- inspect: `Muestra qué recuerda la memoria y por qué. Para depurar.`

## Diseño (para poder probarlo sin protocolo)
```python
@dataclass
class ServerState:
    svc: MemoryService
    settings: Settings
    session_id: str        # uuid4 al arrancar el proceso: una sesión MCP = una conversación
    agent: str

def tool_recall(st: ServerState, now: datetime, query: str = '', budget: int = 0) -> str
def tool_checkpoint(st: ServerState, now: datetime, **campos) -> str
def tool_remember(st: ServerState, now: datetime, facts: list[dict]) -> str
def tool_inspect(st: ServerState, now: datetime, query: str = '', fecha: str = '') -> str
def build_server(st: ServerState)        # registra las herramientas en el SDK y devuelve el servidor
def run(agent: str = '') -> None         # carga settings, crea el estado y corre por stdio
```
- Las funciones `tool_*` contienen TODA la lógica y reciben `now` por parámetro: las pruebas no necesitan el protocolo ni la hora real.
- `build_server` usa el SDK oficial de Python (`mcp`). Verifica la sintaxis contra el paquete instalado (por ejemplo `FastMCP`, el decorador de herramientas y `run()` por stdio). Si no estás seguro, di qué sintaxis usaste y por qué.
- Cada herramienta captura TODA excepción y devuelve `error: <mensaje breve>`. El servidor nunca se cae por una llamada.
- Nada en stdout que no sea el protocolo. Los registros van a stderr.
- `tool_recall`: `svc.recall(query, budget or settings.recall_budget, now, show_history=settings.show_history, session_id=st.session_id if settings.incremental else None, episodes=settings.episodes)` y devolver `context_text`.
- `tool_inspect`: como mucho 40 filas, una por línea: `m12 vigente 🔒 hechos | El proyecto usa pnpm`. Sin JSON (gasta más tokens).
- `tool_remember`: con `settings.extract_mode == 'api'` responde `error: modo api activo; los hechos se extraen solos` y no guarda nada (evita duplicados).

## Pruebas (sin protocolo, con base en `tmp_path`)
- `tool_checkpoint(objetivo='migrar pagos')` y luego `tool_recall('')`: contiene `objetivo: migrar pagos`. Una segunda `tool_recall('')` devuelve `''` (incremental).
- `tool_remember` con un hecho válido: `ok: 1 ADD`; con uno sin `value`: lo reporta como descartado.
- `tool_inspect(query='pagos')`: incluye la decisión `selected` del objetivo.
- Cualquier `tool_*` con un servicio que lanza una excepción: devuelve un texto que empieza por `error:`.
- Las 4 descripciones suman menos de 120 palabras.
- Prueba manual (no automática): `agent-memory mcp` conectado al inspector MCP o a un agente real lista las 5 herramientas.

## Aceptación
`pytest -q tests/test_mcp_tools.py` en verde y el servidor aparece con sus 5 herramientas en al menos un agente real.

## Cambios v2.1
- **5 herramientas:** se añade `memory_forget(key)`, que cierra un registro (no lo borra) por su clave `m12`. Descripción `DESC_FORGET`. El presupuesto de 120 palabras para todas las descripciones se mantiene.
- `memory_checkpoint` acepta `reglas: list[str]`. Su descripción pide temas cortos en español, un pendiente por tarea y reglas para restricciones críticas.
- **Detección del proyecto por «roots»:** las herramientas son `async` y reciben `ctx: Context` (no aparece en el esquema). En la primera llamada, si no hay `AGENT_MEMORY_PROJECT`, `AGENT_MEMORY_DB` ni `CLAUDE_PROJECT_DIR` y el cliente declara la capacidad `roots`, el servidor pide `roots/list` y usa la primera carpeta que exista (`ensure_project`, `uri_to_path`, `use_project`). Solo se intenta una vez por proceso. En la spec de MCP de 2026-07 `roots` figura como obsoleto: se usa solo si el cliente lo declara y, si falla, se sigue con la carpeta actual.
- Verificado contra `mcp` 2.3: `from mcp.server.mcpserver import Context, MCPServer`; `ctx.client_capabilities`, `ctx.session.list_roots()`.

## Cambios v2.2
- `memory_checkpoint` acepta `recetas: list[str]`.
- `memory_inspect` añade un aviso si la versión en disco (`agent_memory/__init__.py`) es distinta de la que cargó el servidor: hay que reiniciar el agente para que tome el código nuevo.
- Compatibilidad: el SDK `mcp` 2.x sirve las dos eras del protocolo y la primera petición decide. Un cliente que sondea con 2026-07-28 y luego envía `initialize` en la misma conexión es rechazado: hay que configurarlo como `legacy` (caso OpenCode).
