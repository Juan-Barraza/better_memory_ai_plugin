# m12b — Runner, métricas y reporte (eval/run.py, metrics.py, report.py)

Depende de: shared.md, m01, m09, m11, m12a (formato de escenarios)
Archivos: `eval/run.py`, `eval/metrics.py`, `eval/report.py`, `tests/test_metrics.py`

## Comando
`python -m eval.run --split dev|test|all --budgets 150 400 --configs c0 c1full c1trunc c2 c3 [c3nohilo c3noep c3oracle] [--limit N] [--no-cache]`
Recordatorio: el agente NO ejecuta `--split test` ni `--split all`.

### Configuración opcional `c3oracle` (si sobra tiempo; muy útil para el pitch)
Igual que `c3`, pero con un segundo servicio `MemoryService(extractor=FakeExtractor(hechos))`, donde `hechos` sale de `data/oracle/{id}.json`: una lista por sesión, en orden, de hechos con los campos de `Fact`, escritos a mano. Si el archivo no existe, se omite esa configuración para ese escenario con un aviso. Con `c3` vs `c3oracle` se separan los errores del extractor (c3oracle acierta y c3 no) de los de recuperación y packer (fallan ambos). `metrics.py` reporta esa descomposición.

## Flujo por escenario (línea de tiempo combinada)
```python
events = sorted(
    [('session', s['time'], s) for s in sessions] +
    [('question', q['at_time'], q) for q in questions],
    key=lambda e: e[1])          # a igual hora, la sesión va antes que la pregunta
svc = MemoryService(llm=llm)      # un servicio nuevo por escenario, base en memoria
history = []
for kind, time, item in events:
    if kind == 'session':
        history += [(time, m['role'], m['content']) for m in item['messages']]
        for m in item['messages']:                       # capa episodios (sin LLM)
            svc.ingest(m['role'], m['content'], parse(time), session_id=item_id(item))
        svc.remember(item['messages'], parse(time))      # hechos + hilo (modo api)
    else:
        for cfg, budget in combinaciones:   # c0 y c1full corren una vez, sin presupuesto
            ctx = construir_contexto(cfg, budget, ...)   # c3 usa svc.recall(..., reinforce=False)
            answer = llm.complete(SYSTEM_RESPUESTA, prompt_usuario, ANSWER_MODEL, MAX_ANSWER_TOKENS)
            correct, stale_error, review = score_answer(answer, item)
            rows.append({...})
```
Cada configuración solo ve lo ocurrido hasta la fecha de la pregunta. El prompt de respuesta está en shared.md y es idéntico para todas. `c3` usa `svc.recall(q, budget, t, reinforce=False, session_id=None, episodes=True)`: sin incremental, para que cada pregunta se califique sola.

### Variantes de C3 (ablaciones baratas, sin código nuevo en el núcleo)
- `c3nohilo`: igual que c3, pero sin la sección HILO (filtrar los registros `subject='hilo'` antes de empaquetar).
- `c3noep`: `episodes=False`.

Así se ve qué aporta cada capa. Son opcionales y se recortan antes que `c3oracle`.

### Simulación de sesión (métrica de tokens, «no gastar tantos tokens»)
Por escenario, después de procesar todo, repetir TODAS sus preguntas en orden dentro de una sola sesión simulada y sumar los tokens inyectados:
- `c1full_sesion`: el historial completo en cada pregunta (lo que hace un agente que lo carga todo);
- `c3_sesion_full`: `recall` sin `session_id`;
- `c3_sesion_incr`: `recall` con `session_id='sim'` (inyección incremental).

No se llama al LLM: solo se mide el contexto. Se guarda en `results/session_tokens.csv` con las columnas `scenario, config, budget, questions, tokens_total`.

## Calificación automática
```python
def has_phrase(text_norm: str, key: str) -> bool:   # coincidencia por palabras completas
    k = norm(key)
    return bool(k) and f' {k} ' in f' {text_norm} '    # «si» NO coincide dentro de «casi»

def score_answer(answer, q):
    a = norm(answer)
    exp = any(has_phrase(a, k) for k in q['expected_any'])
    stale = any(has_phrase(a, k) for k in q.get('stale_any', []))
    correct = exp                       # basta con mencionar el valor esperado
    stale_error = stale and not exp     # respondió con el valor viejo y sin el vigente
    needs_review = exp and stale        # mezcla ambos: la revisa una persona
    return correct, stale_error, needs_review
```

## Salidas
`results/raw.csv` con columnas: `scenario, split, question_id, type, config, budget, context_tokens, answer, correct, stale_error, needs_review, recall_ms`.

## Métricas (metrics.py)
- Exactitud general por configuración y presupuesto, EXCLUYENDO las preguntas tipo `olvido`, mostrada como `aciertos/total` (por ejemplo 21/28), no solo porcentaje.
- Exactitud por tipo de pregunta.
- Tasa de desactualizadas: `stale_error` sobre las preguntas con `stale_any` no vacío.
- Tokens de contexto promedio y latencia mediana de `recall` (solo C3).
- Fila aparte para `olvido`. Para `olvido`, reportar además cuántos tokens de contexto ahorra C3 frente a C1-trunc con el mismo presupuesto: el olvido se vende como menos ruido, no como acierto.
- Número de filas `needs_review` por configuración (con `show_history` el modelo suele nombrar el valor viejo junto al nuevo; esas filas cuentan como correctas, pero una persona las revisa antes de publicar cifras).
- Con `c3oracle`: errores de extracción = preguntas que acierta c3oracle y falla c3; errores de recuperación = las que fallan ambas.
- Exactitud de las preguntas tipo `hilo` en fila propia: es la métrica de «seguir el hilo».
- Tokens por sesión (de `session_tokens.csv`): total y reducción porcentual de `c3_sesion_incr` frente a `c1full_sesion` y frente a `c3_sesion_full`.
- Nota de tamaño: con 28 preguntas de test, cada una vale unos 3,6 puntos. El reporte no debe presentar como mejora una diferencia de 1 o 2 aciertos.

## Reporte (report.py)
Genera `results/summary.md` con esas tablas y una gráfica (tokens promedio de contexto en X, exactitud en Y, un punto por configuración y presupuesto; C1-full como referencia). Las cifras salen SOLO de `raw.csv`.

## Reglas
- Sin `temperature` (ver shared.md): el determinismo sale de la caché, activa por defecto, y de los desempates por `id`. Correr dos veces con caché debe dar el mismo `raw.csv`.
- Si la API falla en una pregunta: registrar la fila con `answer='ERROR: ...'` y `correct=False`, y continuar. No abortar toda la corrida.
- Mostrar progreso (escenario y pregunta) y un resumen de `llm.stats` al final.

## Pruebas (metrics y score_answer, sin API)
- `score_answer`: esperado presente y sin viejo → correcto; solo viejo → `stale_error`; ambos → `needs_review`; «No lo sé» con `expected_any=['no lo se']` → correcto.
- Palabras completas: «Casi siempre» con `expected_any=['si']` → incorrecto; «Sí, vive allí» → correcto. «Vive en Cartagena.» con `['cartagena']` → correcto.
- Las preguntas `olvido` no cuentan en la exactitud general.
- Con filas de ejemplo, `aciertos/total` y la tasa de desactualizadas dan lo esperado.
- Una corrida con `FakeLLM` sobre un escenario mínimo termina y escribe `raw.csv` y `session_tokens.csv`.
- En la simulación de sesión, `c3_sesion_incr <= c3_sesion_full` siempre.

## Aceptación
`pytest -q tests/test_metrics.py` en verde y una corrida `--split dev --limit 1` con `FakeLLM` o con la API real (solo `dev`) termina sin errores.

## Cambios v2.1: benchmark sin API
- **Cobertura del contexto (sin LLM):** columnas nuevas en `raw.csv`, `context_hit` (el contexto contiene alguna palabra de `expected_any`) y `context_stale` (contiene un `stale_any` **presentado como vigente**; lo que va dentro de `antes: …)` no cuenta). Vacías para `ausente` y `olvido`. `metrics.context_coverage` y una tabla propia en el reporte.
- `results/meta.json` registra si la corrida fue `--fake`. En ese caso el reporte oculta la exactitud (las respuestas son simuladas) y la gráfica usa la cobertura.
- `data/oracle/` trae los hechos correctos de los escenarios dev. La simulación de sesión se repite para `c3` y `c3oracle` (`c3oracle_sesion_full` y `c3oracle_sesion_incr`).
- Comando recomendado sin API: `python -m eval.run --split dev --fake --configs c0 c1full c1trunc c2 c3 c3oracle`.

## Cambios v2.2: página pública
`python -m eval.site [--results results] [--ab results/ab_agentes.json] [--out docs/index.html]` genera un HTML autocontenido (sin dependencias, gráficas SVG, modo oscuro, tooltips) con: cifras resumen, cobertura y tokens por configuración, tokens por sesión, mediciones A/B con agentes reales y limitaciones. En modo `--fake` oculta `c3` (no extrae hechos). `results/ab_agentes.json` es una lista de `{agente, variante, llamadas, tokens_entrada, tokens_salida, correcta, nota}`. Es una salida generada: en `main` está en `.gitignore`. Se publica en la rama independiente `benchmark` (solo `index.html`, `.nojekyll` y el resumen de `results/`), que puede servirse con GitHub Pages.
