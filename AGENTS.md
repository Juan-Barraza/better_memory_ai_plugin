# AGENTS.md — Instrucciones permanentes para el agente de código

## Proyecto
`agent-memory`: memoria local para cualquier agente de IA (Claude Code, Codex, OpenCode, Antigravity)
que sigue el hilo de la conversación en cualquier tema y gasta pocos tokens al leer
(hackathon «Build a Better Memory for AI Agents»).
Stack: Python 3.11+, SQLite, servidor MCP (SDK `mcp`), SDK de Anthropic (solo modo api y benchmark), pytest.

Idea central (es una HIPÓTESIS que el benchmark debe medir, no un hecho): memoria en tres capas
(hilo, hechos con validez temporal, episodios), olvido por decaimiento calculado al leer, un Context
Packer con presupuesto de tokens y una inyección incremental que no repite lo ya enviado.

## Cómo trabajar (obligatorio)
1. Lee este archivo y `docs/agent/shared.md` antes de cualquier tarea. Los cambios aprobados sobre las specs originales están en `docs/agent/CHANGES.md`.
2. Cada tarea apunta a UN archivo `docs/agent/modules/*.md`. Lee solo ese y los que liste en «Depende de».
3. Crea o edita SOLO los archivos de la sección «Archivos» de la tarea. Si necesitas tocar otro, detente y pregunta.
4. Respeta nombres, firmas y tipos exactos. No cambies una firma sin aprobación explícita del líder.
5. Escribe las pruebas indicadas, ejecuta `pytest -q <archivo>` y muestra la salida REAL.
   Nunca digas «pasan» sin haberlas ejecutado.
6. Al terminar, lista: (a) casos que NO cubriste, (b) supuestos que hiciste.
7. No hagas commit: lo hace el líder.
8. Si algo es ambiguo y menor, elige la opción más simple, anótala en tus supuestos y sigue. Pregunta solo por cambios de firma o de alcance.

## Prohibiciones
- No leer, imprimir ni modificar `.env`. Nunca escribir claves en código, logs ni documentos.
- No ejecutar `python -m eval.run --split test` ni `--split all`. Solo el líder lo hace, una vez.
- No cambiar constantes de `memory/config.py` sin orden explícita (se ajustan con escenarios `dev` y se registran en `docs/changelog_tuning.md`).
- No usar `datetime.now()` dentro de `memory/` ni de `eval/`: el tiempo llega por parámetro. Solo se permite en `agent_memory/` y `app/`.
- No agregar dependencias fuera de: biblioteca estándar, mcp, anthropic, python-dotenv, pytest, pandas, matplotlib (y streamlit solo para el visor opcional).
- No llamar a la API real en pruebas unitarias: usar `FakeLLM` o `FakeExtractor`.
- El núcleo no supone ningún dominio: nada de reglas específicas de salud, código u otro tema.
- Nada de lo que escriba un hook o el servidor MCP en stdout puede ser texto de depuración: stdout es el canal hacia el agente. Los registros van a stderr o a `.agent-memory/log.txt`.
- Todos los datos de ejemplo son ficticios. Nada de personas reales.
- No `git push --force` ni reescribir historial.
- No inventar resultados: toda cifra sale de `results/raw.csv`.

## Comandos
- Instalar para desarrollo: `pip install -e .[dev]`
- Instalar como herramienta: `uv tool install git+https://github.com/<org>/agent-memory` (o `pipx install …`)
- Pruebas: `pytest -q`
- Humo sin API (modo host): `python scripts/smoke.py`
- Humo con API real: `python scripts/smoke.py --api`
- Servidor MCP: `agent-memory mcp`
- Validar escenarios: `python -m eval.validate data/scenarios`
- Benchmark de desarrollo: `python -m eval.run --split dev --budgets 150 400`
- Benchmark sin API: `python -m eval.run --split dev --fake --configs c0 c1full c1trunc c2 c3 c3oracle`
- Página pública: `python -m eval.site` (escribe `docs/index.html`)

## Mapa de tareas
| Tarea | Archivos que crea | Dueño |
|---|---|---|
| m01_config_models | pyproject.toml, memory/config.py, memory/models.py, memory/service.py (esqueleto) | A |
| m10_fake | memory/fake.py | B (generar temprano) |
| m02_store | memory/store.py | A |
| m03_llm | memory/llm.py | A |
| m04_extractor | memory/extractor.py | A |
| m05_remember | memory/service.py (escritura) | A |
| m15_thread | memory/thread.py | A |
| m16_episodes | memory/episodes.py | A |
| m06_relevance | memory/relevance.py | B |
| m07_scoring | memory/scoring.py | B |
| m08_packer | memory/packer.py | B |
| m09_service | memory/service.py (lectura, incremental, inspect) | A |
| m17_mcp | agent_memory/mcp_server.py | B |
| m18_cli | agent_memory/settings.py, agent_memory/cli.py, agent_memory/hooks.py | B |
| m19_claude_code | adapters/claude-code/**, .claude-plugin/marketplace.json | B |
| m20_adapters | adapters/{codex,opencode,antigravity}/**, adapters/AGENTS_BLOCK.md, agent_memory/install.py | C |
| m21_correcciones_hilo | memory/service.py (hilo: relevancia, «antes X», pendientes), agent_memory/mcp_server.py (aviso de paso viejo) | A |
| m12a_validate | eval/validate.py | B |
| m11_baselines | eval/baselines.py | A (tras m09) |
| m12b_runner | eval/run.py, metrics.py, report.py | A (tras m09) |
| m13_app (OPCIONAL) | app/app.py | B, solo si sobra tiempo |
| m14_smoke | scripts/smoke.py | A |
| scenarios | data/scenarios/*.json | C |
| oracle (opcional) | data/oracle/*.json | C |

## Estilo
Type hints, funciones cortas, comentarios breves en español, nombres de código en inglés, textos de
usuario y prompts en español. Ninguna excepción sin capturar debe llegar al agente: el servidor MCP y
los hooks devuelven un mensaje de error breve y siguen vivos.
