# Cambios a las especificaciones (antes de empezar a programar)

## v0.3.4 (2026-11-29): el hilo responde la pregunta y no deja decisiones viejas vigentes
Prueba de tres sesiones (Claude Code, OpenCode y Antigravity) en un proyecto real: el recall de «qué umbral de alerta usamos» no traía la decisión vigente del 90%.
| Hallazgo | Cambio | Dónde |
|---|---|---|
| En HILO las decisiones se ordenaban solo por recencia, debajo de paso y pendientes; el tope de 150 tokens las dejaba fuera aunque la pregunta fuera sobre ellas | Las decisiones relevantes a la consulta suben por encima de los pendientes (`250 + 100·r`); sin consulta el orden no cambia | m21 (`_build`) |
| El agente guardó el cambio con otro tema («umbral alerta: 90% (antes 80%)») y el 80% siguió vigente | Una decisión de tema nuevo que dice «antes X» reemplaza a la única decisión vigente que contiene X; si hay varias, no hace nada | m21 (`_attach_topic`) |
| Un pendiente más completo se agregaba junto al que lo contiene | Lo reemplaza; uno ya incluido refuerza al existente; menos de 12 caracteres no absorbe | m21 (`_apply`) |
| El agente no actualizó `paso_actual` al cambiar decisiones | `memory_checkpoint` responde con un aviso que muestra el paso vigente | m21 (`tool_checkpoint`) |

## v0.3.3 (2026-11-29): los archivos de agent-memory no se cuelan en git
| Hallazgo | Cambio | Dónde |
|---|---|---|
| En un proyecto real, `AGENTS.md`, `opencode.json` y sus `.bak` seguían visibles para git (venían de una instalación anterior y el modo personal solo ignoraba lo creado en esa vuelta) | El modo personal revisa todos los archivos de agent-memory en cada ejecución e ignora los que son solo suyos; los `.bak` siempre se ignoran y no se crean si no hay nada que proteger | m20 |
| No había dónde verificarlo | `doctor` lista cada archivo y si git lo ignora (con la regla) o lo subiría | m20 |

## v0.3.2 (2026-11-29): actualizar desde GitHub sin cerrar agentes
| Hallazgo | Cambio | Dónde |
|---|---|---|
| `pip install --force-reinstall git+…` falló con los agentes abiertos (exe en uso); `update` solo servía con instalación editable | `agent-memory update` descarga con `pip --target` a una carpeta temporal y copia solo el código; no toca el `.exe`. Arranque de una sola vez para 0.3.0/0.3.1 documentado en el README | m18 |
| El JSON de un hook redirigido desde PowerShell trae BOM y se rechazaba | Se decodifica con `utf-8-sig` | m18 |
| Instalación recomendada | `pip install --user <zip de main>` (sin git ni clon) | README |

## v0.3.1 (2026-11-29): Antigravity MCP, modo personal y aviso por turnos
| Hallazgo | Cambio | Dónde |
|---|---|---|
| Antigravity 2.0 ejecutó el hook del plugin pero no arrancó el MCP declarado en el plugin | El MCP vuelve a `.agents/mcp_config.json`; el plugin queda con hook y reglas | m20 |
| ¿Hay que subir AGENTS.md y la configuración generada? | Modo personal por defecto (`.git/info/exclude`, local); `--equipo` para versionarla | m20 |
| El aviso de sesión larga estimó 2,4 millones de tokens (el transcript incluye imágenes e historia previa a la compactación) | Se cuenta por turnos desde la última compactación | m18 |
| OpenCode: con `"protocol": "legacy"` su log ya registra `mcp connected tools=5` | (sin cambio de código) | — |

## v2.2 (2026-11-29): OpenCode, actualizar sin cerrar agentes, ahorro de tokens y página pública
| Hallazgo o pedido | Cambio | Dónde |
|---|---|---|
| OpenCode nunca conectó por MCP (usaba la CLI por la terminal). Su log: sondea con el protocolo 2026-07-28 y luego manda `initialize` en la misma conexión, que el SDK `mcp` 2.x rechaza | `install --agent opencode` escribe `"protocol": "legacy"`. Verificado: el servidor acepta el handshake clásico (initialize, 5 herramientas, tools/call) | m20 |
| `pip install --upgrade` falla con los agentes abiertos: `agent-memory.exe` queda bloqueado (medido: tampoco se puede renombrar) | Instalación editable desde un clon y `agent-memory update` (git pull, sin tocar el .exe). `memory_inspect` avisa si el servidor corre una versión más vieja que la instalada. `python -m agent_memory` disponible | m18 |
| La regla guardada como decisión (`decision_regla…`) por versiones anteriores no quedaba anclada | Migración automática al abrir la base: pasa a regla anclada (una sola vez) | m15 |
| Ahorro de salida | `agent-memory perfil ahorro`: 3 reglas ancladas de respuesta compacta (se inyectan una vez por sesión) | m18 |
| Ahorro de historial | Aviso «la conversación ronda N mil tokens y el hilo está guardado; limpiar la sesión no pierde el contexto» (una vez por umbral de `LONG_SESSION_TOKENS`) y hook `PreCompact` en Claude Code con instrucciones para no resumir lo que ya está en la memoria | m18, m19 |
| Ahorro de exploración | Recetas (`'tema: cómo se hace'`) en el checkpoint: hechos procedurales que llegan al inicio de cada sesión | m15, m17 |
| Mostrar resultados al público | `python -m eval.site` genera `docs/index.html` solo desde `results/` y `results/ab_agentes.json`; se publica en la rama `benchmark` (en `main` es una salida ignorada) | m12b |

Versión 0.3.0. Pruebas: 135 en verde, humo de 9 pasos y validador de Claude Code.

## v2.1 (2026-11-29): correcciones tras probar con agentes reales
Prueba manual con OpenCode (modelo gratuito) y Antigravity sobre un proyecto nuevo (`gastos-cli`).

| Hallazgo | Corrección | Dónde |
|---|---|---|
| El IDE de Antigravity no cargó `.agents/mcp_config.json` | `install --agent antigravity` crea un plugin de workspace (`.agents/plugins/agent-memory/`: MCP, reglas y hook `PreInvocation`); `--global` fusiona `~/.gemini/config/mcp_config.json` | m18, m20, `install.py` |
| Con una configuración global el servidor no sabe en qué proyecto está | Si el entorno no fija el proyecto, el servidor lo pide al cliente con MCP «roots» (una vez por proceso). Una ruta fijada que no existe se ignora | m17, m18 |
| Dos decisiones contradictorias vigentes (una sin tema) | Una decisión sin tema se ata a la decisión vigente cuyo tema nombra; alias de temas (`storage` → `almacenamiento`) | m15 |
| La regla crítica se guardó como decisión (sin ancla) | Campo `reglas` en el checkpoint; «Regla …: texto» se convierte en regla anclada (importancia 9) | m15, m17 |
| No había forma de limpiar un registro equivocado | `memory_forget(key)` y `agent-memory forget m12` (cierra, no borra) | m09, m17, m18 |
| El benchmark con `--fake` no medía nada útil | Métrica de cobertura del contexto sin LLM, hechos de oráculo para los escenarios dev y simulación de tokens con el oráculo; el reporte oculta la exactitud en modo `--fake` | m12b, `data/oracle/` |
| La cobertura reveló que los episodios reintroducían valores ya reemplazados («vivo en Bogotá») | Los episodios con un valor ya cerrado no se inyectan (`superseded`) | m09 |

Versión 0.2.0. Pruebas: 127 en verde y humo de punta a punta con 9 pasos.

## Implementación v2 (2026-11-28): desviaciones respecto a las specs
| Qué | Por qué |
|---|---|
| El SDK `mcp` instalado es 2.x: `FastMCP` pasó a ser `mcp.server.mcpserver.MCPServer`. `pyproject.toml` fija `mcp>=2.0,<3` | Verificado contra el paquete instalado |
| El SDK `anthropic` 2.x ya no tiene el parámetro `temperature` en `messages.create` | Confirma el cambio 1 de v1 |
| `userConfig.scope` sin `options` | El validador de Claude Code 2.1.198 lo rechaza; `settings.py` valida el valor |
| Regla de palabra ubicua: no se aplica si la consulta SOLO tiene palabras ubicuas | Con todos los documentos sobre mascotas, «¿qué mascotas tiene?» daba r = 0 a todos |
| `norm` rápido (NFD + ASCII) y `stem` con caché | 2.000 documentos pasaron de 1,35 s a unos 0,2 s (corre en cada prompt) |
| `recall(..., thread=True)` | Para la ablación `c3nohilo` |
| `MemoryService.summary()` y `Store.session_episodes()` / `count_episodes()` | Lo usan inspect, doctor y la evidencia del modo host |
| Los hooks guardan `meta last_session:<agente>`; el servidor MCP del mismo agente usa esa sesión durante 30 min | En Claude Code, hooks y MCP no duplican inyecciones y la evidencia se verifica contra los prompts reales |
| `eval.run` exige `--confirm-test` para `test`/`all` y acepta `--fake` (tubería sin API) | Protección del split de prueba |
| El proyecto vive en la raíz del repo (antes estaba en `agent-memory/`) | El marketplace de Claude Code y `uv tool install git+…` necesitan la raíz |

## v2 — Memoria para cualquier agente (2026-11-28)
Cambio de producto aprobado por el líder: de una demo Streamlit a una memoria local que usan Claude Code, Codex, OpenCode y Antigravity, que sigue el hilo de la conversación en cualquier tema y gasta pocos tokens al leer.

| Qué cambió | Dónde |
|---|---|
| Producto: servidor MCP + CLI `agent-memory` + adaptadores por agente; una base SQLite por proyecto compartida entre agentes | shared, AGENTS.md, m17 a m20 |
| Tres capas: hilo (`subject='hilo'`), hechos y episodios | shared, m08, m09, m15, m16 |
| Inyección incremental por sesión (tabla `injections`); se reinicia al compactar o limpiar | m02, m09, m18 |
| Formato de contexto compacto por secciones (HILO, HECHOS, EPISODIOS) | shared, m08, m11 |
| Modo host (el agente anfitrión extrae, sin API key) por defecto; modo api opcional. `MemoryService` crea el LLM de forma perezosa | shared, m04, m05 |
| `validate_facts` separado del `Extractor`; el prompt del extractor sirve para cualquier tema y también captura el hilo | m04 |
| Nuevos métodos: `remember_facts`, `checkpoint`, `ingest`, `reset_session`, `forget` | m01, m05, m09, m15, m16 |
| Paquete instalable (`pyproject.toml`) con el ejecutable `agent-memory` (`.exe` real en Windows, que exigen los hooks en forma exec) | m01 |
| SQLite en modo WAL con `busy_timeout` (varios procesos a la vez) | m02 |
| Configuración: `agent-memory.toml` + `AGENT_MEMORY_*` + `userConfig` del plugin de Claude Code | shared, m18, m19 |
| Raíz ligera también para inglés y una prueba de rendimiento (corre en cada prompt) | m06 |
| Benchmark: tipo de pregunta `hilo`, variantes `c3nohilo` y `c3noep`, simulación de sesión con tokens totales | m12a, m12b, scenarios |
| Escenarios de varios temas (software, eventos, investigación) | scenarios |
| Humo sin API (modo host, hooks y protocolo MCP) y con `--api` | m14 |
| m13 pasa a ser un visor OPCIONAL | m13, PROMPTS |
| Nuevo reparto, puntos de control y orden de recorte | PROMPTS |
| Nueva dependencia permitida: `mcp`; `streamlit` solo para el visor | AGENTS.md |

Verificado en documentación oficial el 2026-11-28:
- Claude Code: `plugin.json`, `userConfig`, `hooks/hooks.json`, `marketplace.json`, `CLAUDE_PLUGIN_OPTION_*`, tope de 10.000 caracteres por hook.
- Codex: `[mcp_servers.<nombre>]`, lectura de `AGENTS.md`.
- OpenCode: `mcp` con `type: local`.
- Antigravity: `.agents/mcp_config.json` y lectura de `AGENTS.md`.

Sin verificar:
- el formato de los hooks de Codex (queda fuera del MVP);
- la lista completa de campos del frontmatter de `SKILL.md`;
- la sintaxis exacta del SDK `mcp` (se verifica contra el paquete instalado en m17).

Pendiente fuera de estas specs: la guía `.docx` del equipo quedó desactualizada respecto a v1 y v2. Usar estos archivos como fuente de verdad.

---

## v1 — Correcciones tras la revisión inicial (2026-11-28)
Aprobados por el líder. Avisar a A, B y C antes de las 10:40.

| # | Qué cambió | Archivos | Por qué | Dueño afectado |
|---|---|---|---|---|
| 1 | Se elimina `TEMPERATURE`; no se envía `temperature` a la API | shared, m01, m03, m12b, m14 | Haiku 5.5 rechaza con 400 cualquier valor no predeterminado (y la API `2026-10-21` en todos los modelos). El determinismo lo da la caché | A, B |
| 2 | Nueva constante `THINKING = {'type': 'disabled'}` en todas las llamadas | shared, m01, m03 | Haiku 5.5 piensa por defecto y el pensamiento consume `max_tokens`: con 150 la respuesta podía salir vacía | A |
| 3 | `complete` lanza `LLMError` si la respuesta no trae texto; los errores no se guardan en caché | m03, m14 | Nunca evaluar una cadena vacía como si fuera respuesta | A |
| 4 | `save_facts` con `strict: True` y esquema cerrado | m03, m04 | Esquema garantizado; la validación en Python queda para evidencia y normalización | A |
| 5 | **Cambio de firma:** `extract(messages, existing_slots, session_time)` con `existing_slots = store.active_slots()` (`[{subject, attribute, value}]`) | m02, m04, m05, m10 | Reutilizar el mismo `subject` entre sesiones (esc8), conocer el nombre para el `content` y el valor vigente para decidir `retract` | A, B (fake) |
| 6 | Nuevo método `Store.active_slots()` | m02 | Lo necesita el cambio 5 | A |
| 7 | La retractación inserta una **marca vigente** `ya no {valor}` (`RETRACTED_PREFIX`, `is_retraction`) | shared, m01, m05, m09, m14 | Antes no quedaba nada vigente y «¿Laura fuma?» daba «No lo sé» en vez de «ya no» (esc5) | A |
| 8 | Retractar en una ranura `multi` cierra SOLO ese valor | m05 | Antes «ya no tengo el perro» cerraba también al gato | A |
| 9 | `antes:` solo en registros `single` o marcas de retractación | m08 | En `multi`, «tiene un gato (antes: perro)» es falso | B |
| 10 | Raíz ligera para español (`stem`) en `tokens` | m06 | «vivía» no coincidía con «vive»: las preguntas `historica` quedaban en r ≈ 0.12 < `MIN_REL` (prototipado: pasan a 0.77) | B |
| 11 | Regla de palabra ubicua: si aparece en todos los documentos, no suma en el numerador | m06 | El nombre «Laura» solo daba r ≈ 0.23 a todo y metía ruido como candidato | B |
| 12 | Más palabras vacías: antes, ahora, actual, actualmente, algun, alguna | m06 | Son palabras de la pregunta, no del dato | B |
| 13 | Keywords del extractor: 8 a 14, con formas en presente y pasado | m04 | Refuerza el cambio 10 | A |
| 14 | `score_answer` compara por palabras completas | m12b, scenarios | «si» acertaba dentro de «casi» | B, C |
| 15 | Configuración opcional `c3oracle` con hechos escritos a mano en `data/oracle/` | m12b, scenarios | Separa errores del extractor de errores de recuperación: dato fuerte para el jurado | B, C |
| 16 | Métricas nuevas: conteo de `needs_review`, ahorro de tokens en `olvido` y nota de tamaño de muestra | m12b | Honestidad del reporte | B |
| 17 | Guía para C: retractaciones (`ya no`), datos triviales para `olvido`, palabras completas | scenarios | Que los escenarios midan lo que deben medir | C |

## Qué NO cambió
- Las constantes calibrables (`LAMBDA`, `MIN_REL`, pesos, presupuestos) siguen igual. Su ajuste va en `docs/changelog_tuning.md` con escenarios `dev`.
- C2 usa la misma `coverage_scores`: el stemming también la beneficia, así que la comparación C2 vs C3 sigue siendo justa.

## Pendiente de verificar con la API real (m14)
- Que `thinking={'type': 'disabled'}` y `tool_choice` forzado sean aceptados por `claude-haiku-5-5` con la versión de SDK instalada.


