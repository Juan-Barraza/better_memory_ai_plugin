# m15 — Estado del hilo (memory/thread.py + MemoryService.checkpoint)

Depende de: shared.md, m01, m02, m05
Archivos: `memory/thread.py`, `memory/service.py` (añade `checkpoint`), `tests/test_thread.py`

## Tarea
Traducir un `Checkpoint` (lo que el agente anfitrión envía para decir «en qué vamos») a hechos del hilo (`subject='hilo'`) y guardarlos con la ruta común de escritura (`_apply`, m05). Reutiliza toda la validez temporal: un objetivo nuevo reemplaza al anterior y queda como `antes:`.

## Interfaz
```python
def slug(text: str) -> str                         # norm + espacios a '_', máximo 40 caracteres
def checkpoint_to_facts(cp: Checkpoint) -> list[Fact]

# en MemoryService
def checkpoint(self, cp: Checkpoint, session_time, session_id: str = '') -> list[WriteEvent]
```

## Reglas de `checkpoint_to_facts`
Todos con `subject='hilo'`, `type='semantic'`, `evidence=''`, `keywords` = palabras de `value` más el nombre del attribute.
| Campo del checkpoint | attribute | cardinality | action | importance | content |
|---|---|---|---|---|---|
| `objetivo` (si no es None ni vacío) | `objetivo` | single | set | 7 | `Objetivo: {valor}` |
| `paso_actual` | `paso_actual` | single | set | 6 | `Paso actual: {valor}` |
| cada `decisiones[i]` con `:` | `decision_{slug(tema)}` | single | set | 7 | `Decisión sobre {tema}: {valor}` |
| cada `decisiones[i]` sin `:` | `decision` | multi | set | 7 | `Decisión: {texto}` |
| cada `pendientes[i]` | `pendiente` | multi | set | 6 | `Pendiente: {texto}` |
| cada `resueltos[i]` | `pendiente` | multi | retract | 6 | `Resuelto: {texto}` |

- En `decisiones`, el tema es lo que está antes del PRIMER `:`; el valor, lo de después, sin espacios sobrantes. Tema o valor vacío → tratar como decisión sin tema.
- Textos de más de 300 caracteres se recortan a 300.
- Entradas vacías o solo con espacios se ignoran.
- Primero los `resueltos` y después los `pendientes`, para que «resolver A y abrir B» en un mismo checkpoint funcione.

## `checkpoint(cp, session_time, session_id='')`
`self._apply(checkpoint_to_facts(cp), session_time, f'host:checkpoint:{session_id}')`. `_apply` ya reinicia `turns_since_checkpoint`. Un checkpoint vacío devuelve `[]`.

## Pruebas
- Checkpoint con todo: crea objetivo, paso, una `decision_timeouts`, una `decision` sin tema y 2 pendientes, con los eventos ADD correspondientes.
- Segundo checkpoint con otro objetivo: REPLACE; `replaced_in_slot('hilo', 'objetivo')` devuelve el viejo.
- `decisiones=['timeouts: 30 s']` después de `['timeouts: 10 s']`: REPLACE en `decision_timeouts`.
- `resueltos=['actualizar docs']` cierra el pendiente «actualizar la documentación»: coincidencia por contención única de m05. Si `norm` no lo contiene, DROPPED `retract_sin_registro` (anotar como limitación).
- `Checkpoint()` vacío: `[]` y nada escrito.
- `slug('Base de Datos!')` da `base_de_datos`.
- Tras un checkpoint, `meta_get('turns_since_checkpoint') == '0'`.

## Aceptación
`pytest -q tests/test_thread.py` en verde.

## Cambios v2.1 (tras la prueba con modelos reales)
En una prueba con OpenCode el modelo guardó decisiones sin tema, mezcló inglés y español y puso una regla como decisión. Defensas del lado del servidor:
- `Checkpoint.reglas`: cada regla se guarda como hecho `subject='proyecto'`, `attribute='regla'`, `multi`, `procedural`, importancia 9 (anclada: nunca decae y siempre se inyecta).
- Una decisión `'Regla …: texto'` (tema que empieza por «regla») se convierte en regla.
- `tema_slug`: alias de temas frecuentes a un nombre canónico en español (`storage`, `database`, `db` → `almacenamiento`; `tests` → `pruebas`; etc.). Así «storage: JSON» y luego «almacenamiento: SQLite» reemplazan la misma ranura.
- `MemoryService.checkpoint` ata una decisión SIN tema a una decisión vigente con tema: (1) si el texto contiene todas las palabras del tema (gana el tema más específico); (2) si no, si la cobertura con «tema + valor» es al menos `TOPIC_MATCH` (0.5). Si nada coincide, queda como `decision` multi.
- Pruebas: reglas ancladas (incluida la forma «Regla crítica: …»), alias entre idiomas con REPLACE y decisión sin tema atada a su tema.

## Cambios v2.2
- `Checkpoint.recetas`: `'tema: cómo se hace'` → hecho `subject='proyecto'`, `attribute='receta_<tema>'` (alias de tema como en decisiones), `single`, `procedural`, importancia 7. En un recall con consulta vacía (inicio de sesión) las recetas entran como candidatas aunque no haya relevancia; con consulta, solo si son relevantes.
- Migración al abrir la base (`MemoryService._migrate`, marca `meta.migration_rules_v1`): las decisiones vigentes del hilo con atributo `decision_regla…` se cierran desde su inicio y se convierten en reglas ancladas.
