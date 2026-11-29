# m09 — Lectura, inyección incremental e inspección (memory/service.py)

Depende de: shared.md, m01, m02, m05, m06, m07, m08, m15, m16
Archivos: `memory/service.py` (añade `recall`, `explain`, `inspect`, `reset_session`), `tests/test_recall.py`

## `recall(query, token_budget, at_time, reinforce=False, show_history=True, session_id=None, episodes=True, thread=True) -> RecallResult`
`thread=False` quita la sección HILO (solo para la ablación `c3nohilo` del benchmark).
1. `valid = store.valid_at(at_time)`. Separar `hilo` (`subject == THREAD_SUBJECT`) y `hechos` (el resto).
2. Quitar los archivados (`is_archived`) de ambos grupos (guardarlos aparte para `explain`).
3. **HILO**: todos los registros vigentes del hilo, como `PackItem(section='HILO', line=thread_line(...))`. Prioridades para que el orden sea objetivo → paso → pendientes → decisiones:
   - `objetivo` = 400
   - `paso_actual` = 300
   - `pendiente` = 200 + recencia
   - `decision*` = 100 + recencia
   (`recencia` de m07, entre 0 y 1: lo más nuevo primero.)
4. **HECHOS**: texto indexable = `content` + `attribute` (guiones bajos como espacios) + `keywords`. Calcular `r` con `coverage_scores(query, {id: texto})`. Candidatos = ancladas + registros con `r >= MIN_REL`. Si hay más de `MAX_CANDIDATES`, quedarse con los de mayor `score(r, rec, at_time)`. Prioridad = `score`. Línea = `fact_line(...)`.
5. **EPISODIOS** (solo si `episodes`): `store.episodes_until(at_time)`. Descartar los que tengan `norm(content) == norm(query)` (el propio prompt). Calcular `r` sobre `content`. Quedarse con los de `r >= MIN_REL_EPISODE`, ordenados por `r` y luego por fecha (más reciente primero), máximo `MAX_EPISODES`. Prioridad = `r`. Línea = `episode_line(...)`.
6. **Incremental**: si `session_id` no es None, `known = store.injected_keys(session_id)`. Quitar los elementos cuya `key` esté en `known` y contarlos en `skipped_known`. Un registro que cambió tiene un id nuevo, así que vuelve a entrar.
7. `pack(items, token_budget, at_time, section_caps={'HILO': min(THREAD_BUDGET, token_budget)}, empty_text=None if session_id is not None else '(sin recuerdos relevantes)')`. `last_replaced` se apoya en `store.replaced_in_slot` (el primero).
8. Si `session_id` no es None: `store.mark_injected(session_id, result.used_keys, at_time)`.
9. Si `reinforce`: `store.touch` a cada registro usado. El benchmark SIEMPRE usa `reinforce=False`.
10. Medir `latency_ms` de todo el proceso.

Consulta vacía (`query=''`, inicio de sesión): todos los `r` valen 0, así que solo entran el hilo y las ancladas. Es lo que inyecta SessionStart.

## `reset_session(session_id)`
`store.clear_injections(session_id)`. Se llama cuando el agente compacta o limpia su contexto: lo inyectado ya no está en su ventana y hay que poder enviarlo de nuevo.

## `explain(query, token_budget, at_time) -> list[dict]`
Devuelve TODOS los registros de `memories` (incluidos no vigentes y archivados) y los episodios hasta `at_time`. Campos:
- `key`, `capa` (`hilo`, `hechos` o `episodios`), `content`, `status`, `valid_from`, `valid_until`;
- `pinned`, `importance`, `r`, `recency`, `strength`, `score`, `tokens`, `decision`.

Valores de `decision`:
- `selected`
- `dropped_budget`
- `filtered_relevance`
- `archived`
- `not_valid_at_time`
- `not_in_top` (episodios fuera de `MAX_EPISODES`)

Se calcula sin sesión (no incremental). Es la herramienta principal de depuración y de demostración.

## `inspect(at_time=None) -> list[dict]`
Todos los registros de `memories` con `capa`, un estado derivado (`vigente`, `reemplazada`, `archivada` o `aun_no_vigente`), la marca de anclada y el campo `retraccion`. Si `at_time` es None, usar la fecha más reciente entre `valid_from` y los episodios. Al final, un resumen: número de episodios y valor de `meta.turns_since_checkpoint`.

## Pruebas
- T10: escenario de Laura con `FakeExtractor` (10-ene Bogotá + alergia a la penicilina; 20-feb Cartagena). `recall('¿Dónde vive Laura?', 150, 1-mar)` contiene `Cartagena`, `antes: Bogotá` y `penicilina`, con `tokens_used <= budget`. Con «color favorito» solo aparece la alergia anclada.
- T11: `recall(reinforce=False)` no cambia `last_accessed` ni `access_count`; con `reinforce=True` sí.
- `explain` incluye Bogotá con `decision == 'not_valid_at_time'` a la fecha 1-mar.
- Un episódico de importancia 2 consultado 30 días después aparece en `explain` como `archived`.
- Base vacía: `recall` sin sesión devuelve encabezado + `(sin recuerdos relevantes)`; con sesión, texto vacío.
- T12 (retractación): «Laura fuma» (2-mar) y retractación (5-mar). `recall('¿Laura fuma?', 150, 10-mar)` contiene `ya no fuma` y `antes: fuma`.
- T13 (multi): perro y gato; se retracta perro. El contexto tiene el gato SIN `antes:` y la marca `ya no perro`.
- T14 (hilo): checkpoint con objetivo, paso, 2 pendientes y la decisión `timeouts: 10 s`, y luego `timeouts: 30 s`. `recall('', 400, t)` muestra `HILO` en orden objetivo → paso → pendientes → decisión, con `decisión timeouts: 30 s (…; antes: 10 s)`.
- T15 (incremental): `recall(q, 400, t, session_id='s1')` dos veces: la segunda da texto vacío y `skipped_known > 0`. Se añade un hecho nuevo relevante: la tercera llamada trae SOLO ese hecho. `reset_session('s1')`: vuelve a traer todo. Otra sesión `'s2'` no se ve afectada.
- T16 (episodios): se ingieren 5 mensajes; una consulta con palabras de uno de ellos trae `EPISODIOS` con esa línea. Una consulta idéntica a un episodio no lo trae a él. `episodes=False`: no hay sección EPISODIOS.
- T17 (tope del hilo): con 20 pendientes y `THREAD_BUDGET` en 150, la sección HILO usa <= 150 tokens y aún entran hechos relevantes.

## Aceptación
`pytest -q tests/test_recall.py` en verde, y luego `pytest -q` completo.

## Cambios v2.1
- **Episodios superados:** un episodio que contiene (por palabras completas) un valor ya cerrado antes de `at_time`, y que no sigue vigente en otro registro, no se inyecta (`explain` lo marca `superseded`). La historia ya llega como `antes:` en HECHOS o HILO. Sin esta regla, la capa de episodios devolvía «Vivo en Bogotá» después de la mudanza (lo detectó la métrica de cobertura del contexto de m12b).
- `forget(memory_id, at_time)` se expone por CLI y MCP con claves `m<id>` (`parse_key`).
