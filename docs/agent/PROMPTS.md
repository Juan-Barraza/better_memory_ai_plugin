# Prompts listos para pegar en el agente (uno por tarea)

Uso: abrir el chat del agente dentro del repo, pegar el prompt de la tarea, revisar la salida REAL de las pruebas y hacer commit cuando estén en verde. Una tarea por mensaje.

## Antes de las 10:40: prueba del agente (tarea pequeña)
```
Lee AGENTS.md. Sin crear archivos del proyecto, resúmeme en 5 líneas las reglas y prohibiciones que vas a respetar, y dime qué comandos puedes ejecutar en este entorno. No toques .env.
```
Si el agente no lee `AGENTS.md` por sí solo, empezar cada sesión pidiéndoselo así. Codex, OpenCode y Antigravity leen `AGENTS.md`. Claude Code lee `CLAUDE.md`: crear uno que diga «Lee AGENTS.md antes de cualquier tarea».

## Plantilla general
```
Lee AGENTS.md y docs/agent/shared.md. Implementa la tarea de docs/agent/modules/{ARCHIVO}.md.
Crea o edita solo los archivos que esa tarea lista. Escribe las pruebas indicadas, ejecuta pytest -q sobre ellas y muéstrame la salida real. No hagas commit. Al final lista qué casos no cubriste y qué supuestos hiciste.
```

## Orden recomendado y reparto (v2: memoria para cualquier agente)
| Orden | Archivo de tarea | Quién | Hora aprox. |
|---|---|---|---|
| 1 | m01_config_models (incluye `pyproject.toml`) | A | 10:40 |
| 2 | m10_fake y m12a_validate | B | 11:00 |
| 3 | m02_store | A | 11:00 |
| 4 | m06_relevance, m07_scoring, m08_packer | B | 11:20 |
| 5 | m03_llm, m04_extractor | A | 11:30 |
| 6 | m05_remember | A | 12:00 |
| 7 | m18_cli (settings, CLI, hooks; contra el esqueleto de m01) | B | 12:10 |
| 8 | m15_thread, m16_episodes | A | 12:20 |
| 9 | m20_adapters (archivos de configuración y bloque de AGENTS.md) | C | 12:15 |
| 10 | m09_service | A | 12:40 |
| 11 | m17_mcp | B | 12:40 |
| 12 | m19_claude_code | B | 13:10 |
| 13 | m11_baselines, m12b_runner | A | 13:10 |
| 14 | m14_smoke | A | 13:40 |
| — | m13_app (visor) y `install.py` | quien termine primero | solo si sobra tiempo |

Notas:
- `m10_fake` va temprano porque las pruebas de m05 y m09 lo usan.
- B escribe m18 y m17 contra el ESQUELETO de `MemoryService` (m01): no espera a que A termine m09.
- C escribe los escenarios de 10:40 a 12:15 y luego los adaptadores (texto y configuración). A partir de las 13:30 prueba la demo cruzada en Claude Code y en un segundo agente.

## Puntos de control v2
| Hora | Debe estar listo |
|---|---|
| 12:15 | T1, T6, T7, T8 y T9 en verde; validador funcionando; 3 escenarios dev |
| 13:30 | `pytest -q` en verde; `agent-memory` instalado; el plugin de Claude Code inyecta memoria en un prompt real |
| 14:00 | Demo cruzada Claude Code → Codex u OpenCode funcionando; benchmark dev corrido; constantes congeladas desde las 13:15 |
| 14:20 | Repo público; instalación desde cero en otra máquina con los comandos del README; video de respaldo grabado |

## Orden de recorte v2 (de lo primero que se corta a lo último)
1. m13 (visor) e `install.py`.
2. `c3oracle`, `c3nohilo` y `c3noep`.
3. Antigravity (se deja solo el archivo de ejemplo, sin probar).
4. Modo api en el hook `stop`.
5. La capa de episodios (queda el hilo y los hechos).

No se recorta nunca: servidor MCP, plugin de Claude Code, un segundo agente probado, preguntas `hilo` en el benchmark, la métrica de tokens por sesión y el README con sus limitaciones.

## Si una prueba falla
```
Corrige solo {archivo}. No cambies firmas ni toques otros archivos. Este es el error completo:
{pegar el error}
Esta es la prueba que falla:
{pegar la prueba}
Ejecuta de nuevo pytest -q {archivo_de_prueba} y muestra la salida real.
```

## Revisión contra la especificación (antes de commit)
```
Compara tu implementación de {archivo} con las secciones Interfaz, Reglas y Casos límite de docs/agent/modules/{tarea}.md. Lista cualquier discrepancia en firmas, nombres o comportamiento, sin modificar nada todavía.
```

## Diagnóstico de una pregunta que C3 responde mal
```
Sin modificar código: para el escenario {id} y la pregunta {qid}, ejecuta inspect y explain con la fecha de la pregunta y dime en cuál de estos puntos falla: (1) el hecho o el elemento del hilo no se extrajo, (2) ranura, capa o estado incorrectos, (3) no era válido en esa fecha, (4) filtrado por relevancia, (5) descartado por presupuesto o por el tope del hilo, (6) estaba en el contexto y el LLM respondió mal. Muestra los datos que lo demuestran.
```

## Diagnóstico de un agente que no recibe la memoria
```
Sin modificar código: ejecuta agent-memory doctor y dime (1) qué base de datos usa y si es la del proyecto, (2) cuántos registros y episodios tiene, (3) si el agente {nombre} tiene el servidor MCP configurado según adapters/{nombre}/ y (4) si AGENTS.md contiene el bloque de agent-memory. Muestra la salida real.
```

## Reglas del líder para cualquier tarea
- Cambio de firma: solo con aprobación y aviso a los tres.
- El agente nunca corre `--split test`.
- Hacer commit después de cada tarea en verde, para poder deshacer.
- Si el agente tarda más de 15 minutos en una tarea, cortar, revisar el error y decidir el recorte.
