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
