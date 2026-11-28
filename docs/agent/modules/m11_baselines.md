# m11 — Baselines (eval/baselines.py)

Depende de: shared.md, m01, m06
Archivos: `eval/__init__.py`, `eval/baselines.py`, `tests/test_baselines.py`

## Entrada común
`history`: lista de tuplas `(session_time, role, content)` ordenada por fecha, solo con lo ocurrido hasta `at_time`. Formato de línea y encabezado: ver shared.md.

## Interfaz
| Función | Comportamiento |
|---|---|
| `ctx_c0()` | Devuelve texto vacío |
| `ctx_c1_full(history, at_time)` | Encabezado más todas las líneas, sin límite |
| `ctx_c1_trunc(history, at_time, budget)` | Recorre el historial desde el final y toma líneas hasta llenar el presupuesto (el encabezado cuenta); las presenta en orden cronológico |
| `ctx_c2(history, query, at_time, budget)` | Fragmentos = solo mensajes de la persona (`user`). Relevancia con `coverage_scores` (la misma de C3). Se aceptan los de `r >= MIN_REL`, ordenados por `r` descendente (empate: el más reciente primero), llenando el presupuesto. Sin validez, sin decaimiento y sin deduplicación |

Todas devuelven `str`. Costo de línea = `est_tokens(línea) + 1`, igual que el packer. Encabezado y líneas con el formato compacto v2 de shared.md (`[historial AAAA-MM-DD · …]`, `[MM-DD] usuario: texto`).

Nota de justicia (v2): C3 ahora también recupera episodios (fragmentos crudos). La diferencia entre C2 y C3 viene de lo que C3 añade encima: hilo, hechos con validez, anclaje y packer por secciones. Las variantes `c3noep` y `c3nohilo` (m12b) muestran cuánto aporta cada capa.

## Pruebas
Con un historial de 6 mensajes:
- C1-trunc nunca excede el presupuesto y conserva los mensajes más recientes.
- C2 excluye mensajes sin ninguna palabra de la consulta y no excede el presupuesto.
- C1-full incluye todos los mensajes.
- C0 devuelve cadena vacía.
- Presupuesto menor que el encabezado: cadena vacía.

## Aceptación
`pytest -q tests/test_baselines.py` en verde.
