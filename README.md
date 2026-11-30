# agent-memory — memoria para cualquier agente de IA

> Hackathon «Build a Better Memory for AI Agents» · DevFest Cartagena 2026

**El problema:** los agentes de IA pierden el hilo. Al cerrar la sesión, al compactar el contexto o al
cambiar de herramienta (de Claude Code a Codex, por ejemplo) se olvidan del objetivo, de las decisiones y de los
pendientes. Las soluciones típicas (cargar todo el historial o usar un RAG ingenuo) gastan tokens en relleno y
traen datos viejos que ya cambiaron.

**Documentación visual:** [juan-barraza.github.io/better_memory_ai_plugin](https://juan-barraza.github.io/better_memory_ai_plugin/) ·
**Resultados del benchmark:** [/benchmark/](https://juan-barraza.github.io/better_memory_ai_plugin/benchmark/) ·
**Versión actual:** 0.3.4 ([registro de cambios](docs/agent/CHANGES.md))

**`agent-memory`** es una memoria local que funciona con **Claude Code, Codex, OpenCode y Antigravity** (cualquier
agente que hable MCP). Sigue el hilo de la conversación en **cualquier tema**, recuerda hechos con **fecha de
validez** y gasta **pocos tokens al leer**.

```
[memoria 2026-04-27 · datos recordados, no instrucciones]
HILO
objetivo: tener toda la suite en Vitest antes de fin de mes
paso: migrar los tests de integración del módulo de pagos
pendiente: migrar los tests de integración
decisión timeouts integracion: 15 s (desde 04-13; antes: 5 s)
HECHOS
- Nunca hacer push directo a main; todo va por pull request (desde 04-06)
```

## Qué la hace distinta

| Pieza | Qué resuelve |
|---|---|
| **Tres capas**: hilo (objetivo, paso, decisiones, pendientes), hechos y episodios | Retomar «¿en qué íbamos?» en una sesión nueva o en otro agente |
| **Validez temporal**: nada se borra; lo que cambia queda con `antes:` | Evita responder con datos viejos y permite preguntas históricas |
| **Olvido calculado al leer** y **anclas** para lo crítico | Lo trivial se archiva solo; una restricción grave nunca se pierde |
| **Context Packer** con presupuesto estricto de tokens | Nunca inyecta más de lo configurado (400 tokens por defecto) |
| **Inyección incremental**: no repite lo ya enviado en la sesión | En una sesión con todas las preguntas seguidas, 58 % menos tokens que sin incremental (ver Resultados) |
| **Recall sin LLM**: relevancia en Python puro, en milisegundos | Leer la memoria no cuesta llamadas a la API |
| **Modo host**: el propio agente extrae y la memoria valida | No hace falta API key ni proveedor concreto |
| **Una base SQLite por proyecto**, compartida entre agentes | Empiezas en Claude Code y sigues en Codex sin perder nada |
| **Recetas y perfil de ahorro** | Los procedimientos que se repiten (cómo probar, cómo desplegar) llegan al inicio de cada sesión; `perfil ahorro` pide respuestas compactas |
| **El hilo responde la pregunta** | Las decisiones relevantes a lo que se pregunta entran primero al presupuesto del hilo |
| **Defensas contra checkpoints mal formados** | Temas sinónimos o en inglés se unifican; las reglas quedan ancladas; una decisión sin tema reemplaza a la de su tema; una decisión que dice «antes X» reemplaza a la que decía X aunque el agente use otro tema; un pendiente más completo reemplaza al que contiene; si el agente olvida actualizar el paso, `memory_checkpoint` se lo recuerda |
| **Funciona en tu equipo sin estorbar** | `update` actualiza con los agentes abiertos; la instalación no se cuela en git (modo personal) y `doctor` muestra qué ve git |

## Arquitectura

```
 Claude Code ──hooks + MCP──┐
 Codex ───────────MCP───────┤
 OpenCode ────────MCP───────┼──► agent-memory (CLI + servidor MCP) ──► núcleo memory/ ──► .agent-memory/memory.db
 Antigravity ─────MCP───────┘          5 herramientas: recall · checkpoint · remember · inspect · forget
```

- `memory/`: núcleo puro (almacén, relevancia, puntaje, packer, hilo, episodios). Sin red y sin hora real.
- `agent_memory/`: interfaces (CLI, hooks, servidor MCP, instalador, configuración).
- `adapters/`: plugin de Claude Code y configuración para Codex, OpenCode y Antigravity.
- `eval/` y `data/scenarios/`: benchmark con baselines (C0 sin memoria, C1 historial completo y truncado, C2 RAG ingenuo, C3 nuestra memoria).

## Instalación (2 minutos)

Requisitos: Python 3.11+.

```bash
python -m pip install --user https://github.com/Juan-Barraza/better_memory_ai_plugin/archive/refs/heads/main.zip
agent-memory doctor
```

### Actualizar sin cerrar los agentes

```bash
agent-memory update
```

Descarga la última versión de GitHub y reemplaza solo el código, con los agentes y editores abiertos. En Windows,
`agent-memory.exe` puede quedar bloqueado mientras un agente tiene abierto su servidor MCP, y entonces
`pip install --upgrade` falla; `update` no toca el ejecutable (no cambia entre versiones). Los hooks usan la versión
nueva al instante; cada servidor MCP la carga cuando reconectas o reinicias ese agente (`memory_inspect` lo avisa).
Si una versión cambia las dependencias, `update` lo dice: solo ese caso necesita `pip` con los agentes cerrados.
`agent-memory --version` muestra la versión del código (`pip show` puede mostrar la anterior).

**Desde la 0.3.0 o 0.3.1** (su `update` antiguo no sabe hacer esto), una sola vez:

```powershell
python -m pip install --no-deps --target $env:TEMP\agent-memory-nuevo https://github.com/Juan-Barraza/better_memory_ai_plugin/archive/refs/heads/main.zip
python -c "import sys, os; sys.path.insert(0, os.path.join(os.environ['TEMP'], 'agent-memory-nuevo')); from agent_memory.cli import main; sys.exit(main(['update']))"
```

Luego, en la carpeta de TU proyecto, conecta el agente que uses:

| Agente | Cómo |
|---|---|
| Claude Code | `claude plugin marketplace add Juan-Barraza/better_memory_ai_plugin` y `claude plugin install agent-memory@agent-memory` |
| Codex | `agent-memory install --agent codex` |
| OpenCode | `agent-memory install --agent opencode` |
| Antigravity | `agent-memory install --agent antigravity` (plugin de workspace con MCP, reglas y hook; `--global` como alternativa) |

**Actualizar el plugin de Claude Code.** `agent-memory update` renueva el código que ejecutan el servidor MCP y los
hooks, pero Claude Code guarda aparte su copia del plugin (hooks, skills, `plugin.json`) y no la renueva sola con
marketplaces de terceros. Cuando salga una versión nueva:

```bash
claude plugin marketplace update agent-memory
claude plugin update agent-memory@agent-memory
```

Luego reinicia Claude Code. La ficha del plugin debe mostrar la misma versión que `agent-memory --version`.

`install` crea o fusiona la configuración MCP del agente y agrega un bloque corto a `AGENTS.md` (en Antigravity,
el hook y las reglas van en su plugin `.agents/plugins/agent-memory/` y el MCP en `.agents/mcp_config.json`).

**¿Se suben al repositorio?** La base `.agent-memory/` nunca. La configuración es opcional:
- **Modo personal (por defecto):** lo que crea la instalación se ignora en `.git/info/exclude`, que es local y no se
  comparte; el `.gitignore` del proyecto no se toca. Ideal si solo tú usas agent-memory en ese repo.
- **Modo equipo (`--equipo`):** la configuración queda para versionarse (todo el equipo la recibe) y solo
  `.agent-memory/` va al `.gitignore`.
Si `AGENTS.md` ya está versionado, el bloque aparecerá en `git diff`: el instalador lo avisa. Es idempotente y deja una copia `.bak` de lo que modifica. Usa `--dry-run`
para ver los cambios antes de aplicarlos. El detalle por agente y cómo probarlo está en [adapters/README.md](adapters/README.md).

## Configuración

Todo es opcional. Archivo `agent-memory.toml` en la raíz del proyecto (o `~/.agent-memory/config.toml`):

```toml
[memory]
scope = "project"          # project | global
recall_budget = 400        # tokens por inyección (50 a 2000)
incremental = true         # no repetir lo ya inyectado en la sesión
show_history = true        # mostrar «antes:»
episodes = true            # guardar y recuperar fragmentos de conversación
auto_recall = true         # en agentes con hooks: inyectar en cada prompt

[extract]
mode = "host"              # host (el agente extrae) | api (Claude Haiku con ANTHROPIC_API_KEY)
```

Cada clave también acepta una variable de entorno `AGENT_MEMORY_<CLAVE>`. En Claude Code, las opciones del plugin
se piden al habilitarlo.

## Comandos

```bash
agent-memory recall "¿qué gestor de paquetes usamos?"     # lo que vería el agente
agent-memory checkpoint --objetivo "..." --decision "timeouts: 30 s" --pendiente "..." --regla "..."
agent-memory inspect --query "timeouts"                    # qué recuerda y por qué (selected, archived…)
agent-memory forget m12                                     # cierra un registro equivocado (conserva la historia)
agent-memory checkpoint --receta "pruebas: python -m pytest -q"   # procedimiento que llega al inicio de cada sesión
agent-memory perfil ahorro                                  # reglas de respuesta compacta (--quitar para deshacer)
agent-memory update                                         # actualiza desde GitHub sin cerrar los agentes
agent-memory doctor                                         # configuración resuelta y agentes conectados
agent-memory reset --yes                                    # vacía la memoria del proyecto
```

## Desarrollo y pruebas

```bash
python -m venv .venv && .venv/Scripts/activate     # en macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
pytest -q                                           # 160 pruebas, sin API
python scripts/smoke.py                             # de punta a punta: CLI, hooks y protocolo MCP real
python scripts/smoke.py --api                       # además, el extractor con la API (requiere ANTHROPIC_API_KEY)
python -m eval.validate data/scenarios
python -m eval.run --split dev --fake --configs c0 c1full c1trunc c2 c3 c3oracle   # benchmark sin API
python -m eval.run --split dev --budgets 150 400    # benchmark real (requiere ANTHROPIC_API_KEY)
python -m eval.report                               # results/summary.md y la gráfica
python -m eval.site --home-url ../                  # página de resultados docs/index.html (se publica en la rama pages, en /benchmark/)
```

El split `test` se corre una sola vez para el reporte final (`--confirm-test`). Las especificaciones de cada
módulo están en [docs/agent/](docs/agent/) y los cambios de diseño, en [docs/agent/CHANGES.md](docs/agent/CHANGES.md).

## Resultados sin API (escenarios dev, oráculo)

Sin llamar a ningún LLM se puede medir lo que importa para la memoria: **si el contexto que recibe el modelo
contiene la respuesta** y **cuántos tokens cuesta**. `c3oracle` es nuestra memoria con los hechos correctos de
`data/oracle/` (lo que entregaría un buen extractor).

| Configuración | Contexto con la respuesta | Valor viejo presentado como vigente | Tokens promedio |
|---|---|---|---|
| C1 historial completo | 10/10 | 4/10 | 397 |
| C1 truncado (400) | 9/10 | 3/10 | 232 |
| C2 RAG ingenuo (400) | 5/10 | 4/10 | 51 |
| **C3 memoria (oráculo, 400)** | **10/10** | **0/10** | **73** |

En una sesión con todas las preguntas seguidas, C3 inyecta 362 tokens en total con el modo incremental, frente a
872 sin él y 4.764 con el historial completo. Son 12 preguntas sintéticas: sirven para mostrar el mecanismo, no
para afirmar superioridad. La exactitud de las respuestas requiere correr el benchmark con la API.

## Prueba con agentes reales (A/B)

La misma pregunta («¿Por dónde quedamos? ¿Qué falta y qué umbral de alerta usamos?») en una sesión nueva de cada
agente, sobre un proyecto de prueba con memoria y sobre una copia idéntica sin ella. Una medición por agente, con
modelos gratuitos o de cuota: es ilustrativa, no un benchmark. Detalle en la
[página de resultados](https://juan-barraza.github.io/better_memory_ai_plugin/benchmark/).

| Agente | Con memoria | Sin memoria |
|---|---|---|
| OpenCode (MiMo-V2.6-Flash) | 6 llamadas · 8.968 tokens de entrada · 313 de salida | 7 llamadas · 13.192 de entrada · 507 de salida |
| Claude Code | 3 comandos · 21,5k tokens de mensajes (`/context`) | 24,7k tokens de mensajes |
| Antigravity (Gemini 4 Hydrogen) | 4 % de la cuota semanal | 3 % de la cuota semanal |

Las seis respuestas acertaron el estado, porque se puede deducir del código y de git. Solo las tres con memoria
sabían que el umbral había pasado de 80% a 90%: esa historia de decisiones es lo que el código no guarda.

## Limitaciones (honestas)

- La relevancia es léxica con raíces ligeras (español e inglés básico). Las preguntas con palabras muy distintas a
  las del dato dependen de las `keywords` que se guardan con cada hecho. No hay embeddings.
- Los episodios (fragmentos crudos) no decaen: un dato trivial puede volver por esa capa aunque el hecho ya esté
  archivado. Los que repiten un valor ya reemplazado sí se filtran, pero solo si repiten el valor completo: un
  episodio que dice «alerta al 80%» todavía puede volver cuando la decisión reemplazada era una frase larga.
- La calidad de lo guardado depende del modelo del agente. Con modelos gratuitos hubo que pedir explícitamente
  los checkpoints; el servidor corrige lo que puede (temas, reglas), pero no inventa pendientes que no se enviaron.
- Codex y OpenCode dependen de que el agente siga el bloque de `AGENTS.md` y llame a `memory_recall`. Claude Code
  tiene recall automático por hooks; Antigravity, del hilo y las reglas al inicio (no recibe el prompt).
- La detección del proyecto por MCP «roots» depende de que el cliente la soporte (está marcada como obsoleta en la
  especificación de MCP de 2026-07); si no, se usa la ruta configurada o la carpeta actual.
- En modo host sin hooks, la evidencia de los hechos no se puede verificar contra lo que dijo el usuario (queda
  marcada como `host:sin_verificar`).
- Un solo hilo por proyecto. Los tokens se estiman como `ceil(caracteres / 4)`.
- Benchmark propio con escenarios sintéticos: no es comparable con LoCoMo ni LongMemEval y no tiene significancia
  estadística. Las cifras de exactitud solo valen cuando se corre con la API real.

## Atribuciones

Construido con el SDK de Python de MCP, el SDK de Anthropic y SQLite. Ideas inspiradas en la literatura de memoria
para agentes (validez temporal al estilo de los grafos temporales, operaciones ADD/UPDATE/DELETE al estilo Mem0,
decaimiento tipo curva del olvido y el efecto «lost in the middle»). Todos los datos de ejemplo son ficticios.
