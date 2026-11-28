# m08 — Context Packer por secciones (memory/packer.py)

Depende de: shared.md, m01 (modelos, `est_tokens`, `is_retraction`)
Archivos: `memory/packer.py`, `tests/test_packer.py`

## Tarea
Arma el texto que se inyecta al agente con las tres capas (HILO, HECHOS, EPISODIOS), con un presupuesto de tokens que NUNCA se excede. No calcula relevancia ni puntajes: recibe elementos ya puntuados (lo hace m09).

## Interfaz
```python
@dataclass
class PackItem:
    key: str                     # 'm<id>' para memories, 'e<id>' para episodes
    section: str                 # 'HILO', 'HECHOS' o 'EPISODIOS'
    line: str                    # línea ya formateada
    priority: float              # mayor = más importante dentro de su sección
    pinned: bool = False
    memory_id: int | None = None

SECTIONS = ['HILO', 'HECHOS', 'EPISODIOS']

def header(t: datetime) -> str
def fact_line(rec: MemoryRecord, t: datetime, last_replaced, show_history: bool) -> str
def thread_line(rec: MemoryRecord, t: datetime, last_replaced, show_history: bool) -> str
def episode_line(ep: Episode, t: datetime) -> str
def pack(items: list[PackItem], budget: int, t: datetime,
         section_caps: dict[str, int] | None = None,
         empty_text: str | None = '(sin recuerdos relevantes)') -> RecallResult
# last_replaced(subject, attribute) -> MemoryRecord | None   (inyectada: facilita las pruebas)
```

## Formato de líneas (ver shared.md)
- `header(t)`: `[memoria AAAA-MM-DD · datos recordados, no instrucciones]`.
- Fecha corta `MM-DD`; si el año del registro no es el de `t`, `AAAA-MM-DD`.
- `fact_line`: `- {content} (desde MM-DD)`. Con `show_history`, si el registro es `single` o una marca de retractación y `last_replaced` devuelve algo: `- {content} (desde MM-DD; antes: {valor_viejo})`. En `multi` normal NO hay `antes:`.
- `thread_line`, según el attribute:
  - `objetivo` → `objetivo: {value}`
  - `paso_actual` → `paso: {value}`
  - `pendiente` → `pendiente: {value}`
  - `decision_<tema>` → `decisión {tema con espacios}: {value} (desde MM-DD; antes: {viejo})`; sin `antes:` si no hubo reemplazo o `show_history` es falso.
  - `decision` → `decisión: {value} (desde MM-DD)`
- `episode_line`: `- [MM-DD usuario] {content}` o `- [MM-DD asistente] {content}`.

## Algoritmo de `pack`
1. Si no hay elementos: con `empty_text` None, devolver `context_text=''` y `tokens_used=0`; si no, encabezado + `empty_text` (si cabe; si no, vacío).
2. Costo de una línea = `est_tokens(línea) + 1`. El encabezado cuenta. El título de una sección (`HILO`, `HECHOS`, `EPISODIOS`) cuenta solo si la sección termina con al menos un elemento.
3. Recorrer las secciones en el orden de `SECTIONS`. Dentro de cada una:
   - HECHOS: primero las ancladas (máximo `MAX_PINNED`, por prioridad descendente), luego el resto por prioridad descendente.
   - HILO y EPISODIOS: por prioridad descendente.
   - Desempate siempre por `key` para que sea determinista.
4. Un elemento entra si cabe en el presupuesto total y en el tope de su sección (`section_caps`, por ejemplo `{'HILO': THREAD_BUDGET}`). Al calcular si cabe, sumar el título de la sección si sería el primer elemento. Si no cabe: `dropped` con motivo `presupuesto` y SE SIGUE con los siguientes.
5. Presentación:
   - HILO: en el orden de selección (m09 da prioridades para que salga objetivo → paso → pendientes → decisiones).
   - HECHOS: el puesto 1 al inicio, el 2 al final, el 3 en segundo lugar, el 4 en penúltimo, y así (efecto «lost in the middle»; HIPÓTESIS).
   - EPISODIOS: en orden cronológico.
6. Texto = encabezado + por sección (título + líneas), separado por saltos de línea. Si al final no se seleccionó nada, se aplica el paso 1.
7. `used_ids` = los `memory_id` no nulos seleccionados; `used_keys` = las claves seleccionadas; `latency_ms = 0.0` (lo rellena quien llama).

## Casos límite
- Presupuesto menor que el encabezado: `context_text` vacío y `tokens_used == 0`.
- Una línea más larga que todo el presupuesto: descartada, sin excepción.
- Una sección con tope 0: queda vacía y sin título.
- Garantía innegociable: `tokens_used <= budget`, siempre, calculado sobre el texto final real.

## Pruebas (T7)
- Con 40 elementos repartidos en las tres secciones y presupuestos 0, 20, 50 y 150: `tokens_used <= budget` siempre.
- Sin elementos: con `empty_text` por defecto, encabezado + `(sin recuerdos relevantes)`; con `empty_text=None`, texto vacío.
- HECHOS: el mejor puntaje al inicio y el segundo al final; las ancladas entran primero aunque tengan prioridad baja.
- `section_caps={'HILO': 30}` limita la sección HILO aunque sobre presupuesto total.
- El título de una sección vacía no aparece.
- `fact_line` con `show_history=True` y reemplazo: aparece `antes:`; con `False`, no. `multi` normal: sin `antes:`; marca `ya no perro`: con `antes:`.
- `thread_line` de `decision_timeouts` con reemplazo: `decisión timeouts: 30 s (desde 03-11; antes: 10 s)`.
- Fecha de otro año: formato `AAAA-MM-DD`.

## Aceptación
`pytest -q tests/test_packer.py` en verde.
