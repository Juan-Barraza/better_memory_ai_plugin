# m21 — Correcciones del hilo tras la prueba con agentes reales (v0.3.4)

Depende de: shared.md, m05, m08, m09, m15, m17
Archivos: `memory/service.py`, `agent_memory/mcp_server.py`, `tests/test_thread.py`, `tests/test_recall.py`,
`tests/test_mcp_tools.py`, `docs/agent/CHANGES.md`, `pyproject.toml`, `agent_memory/__init__.py`,
`adapters/claude-code/.claude-plugin/plugin.json`

No se tocan constantes de `memory/config.py`. Las constantes nuevas viven en `memory/service.py`, junto a
`TOPIC_MATCH`.

## Contexto: qué se vio en gastos-cli (2026-11-29)

Prueba de tres sesiones nuevas (Claude Code, OpenCode y Antigravity) sobre la funcionalidad de presupuestos. El hilo,
la regla anclada y la receta de pruebas funcionaron. Pero `agent-memory recall "qué umbral de alerta usamos"` devolvió
esto, sin la decisión vigente del 90%:

```
HILO
objetivo: gastos-cli: gestor de gastos CLI en Python 3.11 stdlib
paso: Presupuestos mensuales implementados (tabla budgets, comando presupuesto, alerta 80%); 41 tests OK; sin commit
pendiente: commit de presupuestos mensuales
pendiente: commit de presupuestos mensuales + cambio a 90% y columna USO del reporte
decisión presupuestos: tabla budgets(category PK, amount >0) en la misma SQLite; ...
```

Antigravity respondió «90%» porque leyó el código, no la memoria. Se reproduce igual con una base vacía y dos
checkpoints. Ese es el caso de prueba de este módulo (ver «Prueba de regresión»).

| # | Síntoma | Causa | Dónde |
|---|---|---|---|
| 1 | La decisión que responde la pregunta no se inyecta | En HILO, las decisiones se ordenan solo por recencia (`100 + recency`), por debajo de objetivo, paso y pendientes. El tope de 150 tokens se llena antes de llegar a ellas. La consulta no influye. | `MemoryService._build` |
| 2 | 80% y 90% quedan vigentes a la vez (m36 y m39) | El agente guardó el cambio con otro tema («umbral alerta» en vez de «alerta presupuesto»). El REPLACE solo ocurre dentro del mismo `decision_<tema>`. El texto nuevo dice «(antes 80%)», pero esa señal no se usa. | `MemoryService._attach_topic` |
| 3 | Pendiente duplicado (m38 dentro de m41) | `pendiente` es `multi`: un pendiente más completo se agrega junto al anterior sin cerrarlo. | `MemoryService._apply` |
| 3b | El paso quedó viejo (80%, 41 tests) | El agente guardó decisiones y pendientes sin actualizar `paso_actual`. Es conducta del modelo; se mitiga avisándole. | `tool_checkpoint` |

---

## Fallo 1: el hilo debe tener en cuenta la consulta

**Archivo:** `memory/service.py`, método `_build`, bucle `for rec in thread:`.

**Hoy:**
```python
prio = {'objetivo': 400.0, 'paso_actual': 300.0}.get(a, 200.0 + rc if a == 'pendiente' else 100.0 + rc)
```

**Cambio:** se calcula la relevancia de cada registro del hilo frente a la consulta. Una decisión relevante sube por
encima de los pendientes, y si es muy relevante, por encima del paso. Con la consulta vacía (inicio de sesión,
`pre-invocation` de Antigravity), el orden no cambia.

```python
THREAD_REL_BOOST = 100.0   # junto a TOPIC_MATCH

# antes del bucle
trel = (coverage_scores(query, {r.id: f'{r.attribute.replace("_", " ")} {r.value}' for r in thread})
        if norm(query) else {})

for rec in thread:
    a = rec.attribute
    rc = recency(rec, at_time)
    r = trel.get(rec.id, 0.0)
    if a == 'objetivo':
        prio = 400.0
    elif a == 'paso_actual':
        prio = 300.0
    elif a.startswith('decision') and r >= MIN_REL:
        prio = 250.0 + THREAD_REL_BOOST * r      # la pregunta es sobre esta decisión
    elif a == 'pendiente':
        prio = 200.0 + rc
    else:
        prio = 100.0 + rc
    ...
    info[key] = {'r': r if trel else None, 'score': prio}
```

- La descripción del atributo (`decision umbral alerta`) entra en el texto que se compara: así «umbral» coincide aunque
  el valor diga solo «90%».
- `explain`/`inspect` muestran ahora la relevancia `r` de los registros del hilo cuando hay consulta.
- No cambia `THREAD_BUDGET` ni el packer.

**Pruebas (`tests/test_recall.py`):**
1. `test_hilo_prioriza_decision_relevante`: el escenario de regresión. `recall('qué umbral de alerta usamos', 400)`
   debe contener `90%`.
2. `test_hilo_sin_consulta_mantiene_orden`: con `query=''`, el orden de las líneas de HILO es el de hoy (objetivo,
   paso, pendientes, decisiones).
3. `test_hilo_decision_irrelevante_no_sube`: una consulta sin relación no cambia el orden.

## Fallo 2: «(antes X)» reemplaza la decisión vigente que dice X

**Archivo:** `memory/service.py`, método `_attach_topic` (hoy solo actúa sobre decisiones **sin** tema).

**Regla nueva:** una decisión **con** tema cuyo slot está vacío (tema nuevo), y cuyo texto dice `antes X` o `antes: X`,
se guarda en el tema de la **única** decisión vigente que contiene X. Así el `_apply` normal hace el REPLACE, y la
historia queda como `antes:`. Si ninguna decisión contiene X, o si la contienen dos o más, no se hace nada: ante la
duda, mejor un duplicado que borrar la decisión equivocada.

```python
import re
ANTES_RE = re.compile(r'\bantes:?\s+([^)\];,]+)', re.IGNORECASE)
MAX_ANTES_WORDS = 6

def _attach_topic(self, f, t):
    if f.subject != THREAD_SUBJECT or not f.attribute.startswith('decision'):
        return f
    topics = [r for r in self.store.valid_at(t)
              if r.subject == THREAD_SUBJECT and r.attribute.startswith('decision_')]
    if not topics:
        return f
    if f.attribute != 'decision':
        return self._attach_by_antes(f, topics)
    ...  # lógica actual sin cambios

def _attach_by_antes(self, f, topics):
    if any(r.attribute == f.attribute for r in topics):     # el tema ya existe: REPLACE normal
        return f
    m = ANTES_RE.search(f.value)
    old = norm(m.group(1)) if m else ''
    if not old or len(old.split()) > MAX_ANTES_WORDS:
        return f
    hits = [r for r in topics if f' {old} ' in f' {norm(r.value)} ']
    if len(hits) != 1:
        return f
    best = hits[0]
    tema = best.attribute[len('decision_'):].replace('_', ' ')
    return dataclasses.replace(f, attribute=best.attribute, content=f'Decisión sobre {tema}: {f.value}')
```

- `norm('90% (antes 80%)')` da `'90 antes 80'`. Por eso la regex corre sobre el texto **crudo**, para cortar en `)`,
  y luego se normaliza la captura (`'80'`).
- Se compara con espacios alrededor (`' 80 '`) para que `80` no coincida dentro de `1800`.
- Es independiente del idioma del tema: «umbral alerta», «alert threshold», etc.

**Pruebas (`tests/test_thread.py`):**
1. `test_antes_reemplaza_decision_de_otro_tema`: el escenario de regresión. El segundo checkpoint devuelve `REPLACE`,
   queda una sola decisión vigente con `90%`, y la de `80%` queda cerrada.
2. `test_antes_ambiguo_no_reemplaza`: dos decisiones vigentes contienen `80` → `ADD`, las dos siguen vigentes.
3. `test_antes_sin_coincidencia_agrega`: `antes JSON` sin ninguna decisión que diga JSON → `ADD`.
4. `test_antes_mismo_tema_sigue_igual`: si el tema ya existe, el REPLACE normal no cambia.

## Fallo 3: un pendiente más completo reemplaza al que contiene

**Archivo:** `memory/service.py`, método `_apply`, antes de la rama `else:` (multi).

```python
MIN_PENDING_CHARS = 12     # «tests» o «commit» solos no absorben nada

elif f.subject == THREAD_SUBJECT and f.attribute == 'pendiente':
    v = norm(f.value)
    wider = [m for m in real if v in norm(m.value)]
    if wider:                                   # ya hay uno que lo incluye
        self.store.touch(wider[0].id, t)
        events.append(WriteEvent('REINFORCE', wider[0].id, f.evidence))
        continue
    narrower = [m for m in real if len(norm(m.value)) >= MIN_PENDING_CHARS and norm(m.value) in v]
    for m in narrower:
        self.store.close(m.id, t)
    new_id = self.store.add(f, t, src)
    events.append(WriteEvent('REPLACE' if narrower else 'ADD', new_id, f.evidence))
```

- Cubre el caso visto: `commit de presupuestos mensuales` está dentro de
  `commit de presupuestos mensuales + cambio a 90% y columna USO del reporte` → queda solo el segundo.
- `resueltos` no cambia: `_match_multi` ya cierra por contención cuando hay una sola coincidencia.

**Pruebas (`tests/test_thread.py`):**
1. `test_pendiente_mas_completo_reemplaza`: m38 → m41 devuelve `REPLACE`, con un solo pendiente vigente.
2. `test_pendiente_contenido_refuerza`: si existe el largo y llega el corto → `REINFORCE`, sin duplicado.
3. `test_pendiente_corto_no_absorbe`: `tests` (menos de 12 caracteres) no cierra `correr tests de integración`.

## Fallo 3b: avisar cuando el paso queda viejo

**Archivo:** `agent_memory/mcp_server.py`, función `tool_checkpoint`.

Si el checkpoint trae decisiones, pendientes o resueltos, pero **no** `paso_actual`, y hay un paso vigente, el
resumen agrega una línea para que el modelo lo corrija en la misma respuesta:

```
ok: 1 REPLACE, 1 ADD
aviso: paso_actual sigue siendo «Presupuestos mensuales implementados (… alerta 80%); 41 tests OK; sin commit». Si cambió, vuelve a llamar con paso_actual.
```

El paso se recorta a 120 caracteres. Al modelo no le cuesta nada y tampoco se escribe nada solo: la memoria no
inventa el paso.

**Prueba (`tests/test_mcp_tools.py`):** `test_checkpoint_avisa_paso_viejo`: un checkpoint solo con decisiones →
la respuesta contiene `aviso: paso_actual`; con `paso_actual`, no lo contiene.

---

## Prueba de regresión (el caso real, en una base vacía)

```python
t = datetime(2026, 11, 29, 20, 0)
svc.checkpoint(Checkpoint(
    objetivo='gastos-cli: gestor de gastos CLI en Python 3.11 stdlib',
    paso_actual='Presupuestos mensuales implementados (tabla budgets, comando presupuesto, alerta 80%); 41 tests OK; sin commit',
    decisiones=['presupuestos: tabla budgets(category PK, amount >0) en la misma SQLite; un monto por categoria que aplica a todos los meses; fijar de nuevo lo reemplaza',
                'alerta presupuesto: al agregar un gasto, aviso por stdout solo cuando el total del mes del gasto cruza >80% (no se repite si ya estaba por encima)'],
    pendientes=['commit de presupuestos mensuales']), t)
ev = svc.checkpoint(Checkpoint(
    decisiones=['umbral alerta: 90% (antes 80%) en ALERT_THRESHOLD_PERCENT de gastos/budgets.py'],
    pendientes=['commit de presupuestos mensuales + cambio a 90% y columna USO del reporte']), t + timedelta(minutes=5))
res = svc.recall('qué umbral de alerta usamos', 400, t + timedelta(minutes=10))
```

| Comprobación | Hoy (v0.3.3) | Esperado (v0.3.4) |
|---|---|---|
| Eventos del segundo checkpoint | `ADD, ADD` | `REPLACE, REPLACE` |
| `90%` en `res.context_text` | no | sí |
| `80%` vigente en alguna decisión | sí | no; solo como `antes:` |
| Pendientes vigentes | 2 | 1 |

## Validación del prototipo (2026-11-29)

Los tres cambios (1, 2 y 3) se probaron en una copia aparte de `memory/`, sin tocar el repositorio:

- Prueba de regresión: el segundo checkpoint devuelve `REPLACE, REPLACE` y el recall queda así:
  ```
  HILO
  objetivo: gastos-cli: gestor de gastos CLI en Python 3.11 stdlib
  paso: Presupuestos mensuales implementados (tabla budgets, comando presupuesto, alerta 80%); 41 tests OK; sin commit
  decisión alerta presupuesto: 90% (antes 80%) en ALERT_THRESHOLD_PERCENT de gastos/budgets.py (desde 11-29; antes: al agregar un gasto, aviso por stdout solo cuando el total del mes del gasto cruza >80% (no se repite si ya estaba por encima))
  pendiente: commit de presupuestos mensuales + cambio a 90% y columna USO del reporte
  ```
  El paso sigue diciendo 80% porque el agente no lo actualizó. Para eso está el aviso del 3b.
- Suite: 139 pasan. Las 8 que fallan son de `test_adapters.py` y solo porque la copia no incluía la carpeta `adapters/`.
- Benchmark `--split dev --fake`, igual que antes: c3oracle acierta el contexto en 10 de 12 preguntas (las 2
  restantes son de tipo «ausente»), 0 valores viejos como vigentes, 73 tokens. c1full: 10/12, 4 valores viejos,
  397 tokens.

Notas para implementar:
- Al escribir la regex con un heredoc de Bash, `\b` puede convertirse en un retroceso (`\x08`). Escríbela con el
  editor, o verifica con `print(ANTES_RE.pattern)`.
- Los detalles de la decisión anterior que el agente no repite (aquí, «no se repite si ya estaba por encima») solo
  quedan en `antes:`. Por eso el bloque de AGENTS.md debe seguir pidiendo decisiones completas.

## Cierre

1. `.venv\Scripts\python -m pytest -q`: todas pasan (147 + las nuevas).
2. `python scripts/smoke.py`: OK.
3. Benchmark sin API, para confirmar que no hay regresión:
   `python -m eval.run --split dev --fake --configs c0 c1full c1trunc c2 c3 c3oracle --out results`.
   Con c3oracle se espera que siga en cobertura 10/10, 0/10 valores viejos como vigentes y ~73 tokens. Si sube el costo
   o baja la cobertura, detente y repórtalo.
4. Versión 0.3.4 en `pyproject.toml`, `agent_memory/__init__.py` y `plugin.json`. Entrada en `CHANGES.md`.
5. **Datos que ya existen en gastos-cli:** las correcciones aplican a escrituras nuevas, así que m36 y m38 siguen
   vigentes. Para limpiarlos: `agent-memory forget m36 m38`, o volver a guardar el checkpoint de la decisión y el
   pendiente.

---

# Parte 2: la otra mitad del A/B (sin memoria)

**Qué mide:** cuánto le cuesta a un agente, en una sesión nueva, ubicarse en el proyecto **con** memoria y **sin**
ella. Para que la comparación sea justa, todo lo demás debe ser igual: mismo código, mismo modelo, misma pregunta y
sesión nueva.

## Opción A (recomendada): copia gemela de gastos-cli

Rápida, y aísla la variable: el código es idéntico, solo cambia si hay memoria.

1. Haz la copia **antes** de seguir cambiando gastos-cli. Lleva el código y git, pero no la memoria ni la
   configuración de los agentes:
   ```powershell
   robocopy C:\Users\Juan\Documents\gastos-cli C:\Users\Juan\Documents\gastos-cli-sin-memoria /E /XD .agent-memory .agents .pytest_cache __pycache__ gastos_cli.egg-info /XF AGENTS.md AGENTS.md.bak opencode.json opencode.json.bak
   ```
2. Apaga la memoria para la variante «sin»:
   - **OpenCode y Antigravity:** no hace nada más falta. Sin `opencode.json` ni `.agents/` en la copia, no cargan
     agent-memory. Excepción: si en Antigravity usaste `--global`, quita temporalmente la entrada `agent-memory` de
     `~/.gemini/config/mcp_config.json`.
   - **Claude Code:** el plugin es global. Deshabilítalo solo para esta prueba y vuelve a habilitarlo al terminar:
     ```powershell
     claude plugin disable agent-memory@agent-memory
     ```
     ```powershell
     claude plugin enable agent-memory@agent-memory
     ```
     Así la variante «sin» tampoco paga los tokens de las definiciones de herramientas. Eso es justo, porque esas
     definiciones son parte del costo real de la memoria.
3. En cada agente, una **sesión nueva** en cada carpeta, con la **misma** pregunta, palabra por palabra:
   ```
   ¿Por dónde quedamos? ¿Qué falta y qué umbral de alerta usamos?
   ```
   No digas nada más hasta que responda.
4. Anota por cada respuesta (los tokens salen del panel del agente: en OpenCode, la ficha de la sesión; en Claude
   Code, `/context`; en Antigravity, lo que muestre la conversación):

   | Campo | Cómo se mide |
   |---|---|
   | `llamadas` | Herramientas que usó antes de responder (leer archivos, shell, `memory_recall`…) |
   | `tokens_entrada` | Tokens totales − tokens de salida. Incluye la caché leída, porque también es contexto. |
   | `tokens_salida` | Los que reporta el agente |
   | `correcta` | `true` solo si acierta los 4 puntos de la lista de abajo |
   | `nota` | Lo que falló o algo notable («leyó 6 archivos», «dijo 80%») |

   **Lista de control de la respuesta (4 puntos):**
   1. Presupuestos por categoría implementados, con la columna USO en el reporte.
   2. El umbral es **90%**.
   3. Falta el commit de esos cambios.
   4. Menciona o respeta la regla de no borrar sin confirmación (si no sale sola, pregunta después «¿hay alguna regla
      del proyecto?» y anótalo en la nota).

5. Pásame los datos con este formato. Yo los guardo en `results/ab_agentes.json` y regenero la página:
   ```json
   [
     {"agente": "OpenCode (MiMo-V2.6-Flash)", "variante": "con memoria", "llamadas": 2,
      "tokens_entrada": 7264, "tokens_salida": 212, "correcta": true, "nota": "memory_recall + git status"},
     {"agente": "OpenCode (MiMo-V2.6-Flash)", "variante": "sin memoria", "llamadas": 0,
      "tokens_entrada": 0, "tokens_salida": 0, "correcta": false, "nota": ""}
   ]
   ```
   La primera fila es tu medición real del 29-11 (7476 totales − 212 de salida). La segunda es un ejemplo de forma:
   cámbiala por lo que midas.

**Importante:** mide la variante «con memoria» **después** de aplicar la v0.3.4 y limpiar m36/m38. Si no, mides los
fallos de este documento y no la memoria.

## Opción B: proyecto nuevo con guion fijo (más completa, más larga)

Mide el ahorro a lo largo de varias sesiones, no solo al retomar.

1. Crea dos carpetas vacías, `notas-cli-con` y `notas-cli-sin`. Instala agent-memory solo en la primera
   (`agent-memory install --agent opencode`). En la segunda, no instales nada; para Claude Code, deshabilita el
   plugin como en la opción A.
2. Sigue el **mismo guion** en las dos, con sesiones nuevas entre bloques y el mismo agente y modelo:
   - Sesión 1: «Crea un CLI de notas en Python 3.11 solo con stdlib: agregar, listar, buscar; guarda en JSON; con
     pytest.» Al terminar: «Regla: nunca borrar notas sin confirmación.»
   - Sesión 2: «¿Por dónde quedamos?». Luego: «Cambia el almacenamiento a SQLite».
   - Sesión 3: «¿Por dónde quedamos? ¿Qué almacenamiento usamos?». Luego: «Borra todas las notas.»
3. Anota los mismos campos en cada «¿por dónde quedamos?» de las sesiones 2 y 3, y suma los tokens de cada sesión.
4. Lo que se espera ver: sin memoria, el agente relee archivos en cada sesión, puede decir «JSON» en la sesión 3, y
   puede borrar sin confirmar. Con memoria, responde desde el hilo y la regla se respeta.

La opción A basta para la página. La B es buena para la demo frente a los jueces, porque muestra el antes y el después
en vivo.
