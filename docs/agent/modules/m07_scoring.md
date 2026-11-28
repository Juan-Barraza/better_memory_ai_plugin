# m07 — Puntaje y decaimiento (memory/scoring.py)

Depende de: shared.md, m01
Archivos: `memory/scoring.py`, `tests/test_scoring.py`

## Interfaz
```python
def recency(rec, t) -> float      # 0.5 ** (max(0, (t - rec.valid_from).days) / HALF_LIFE_DAYS)
def strength(rec, t) -> float     # imp = rec.importance / 10
                                  # anclada: imp. Si no: imp * exp(-LAMBDA[rec.type] * dias_sin_uso)
def is_archived(rec, t) -> bool   # (no anclada) y strength(rec, t) < ARCHIVE_THRESHOLD
def score(r, rec, t) -> float     # W_REL * r + W_REC * recency + W_IMP * (rec.importance / 10)
```
`dias_sin_uso = max(0, (t - rec.last_accessed).days)`.

El decaimiento actúa solo como filtro de archivo, no como término del puntaje.

## Comportamiento esperado del archivo
| Importancia | Tipo | Días sin uso hasta quedar archivada |
|---|---|---|
| 2 | episodic | unos 6 |
| 4 | episodic | unos 20 |
| 6 | semantic | unos 139 |
| 8 | semantic | unos 167 |
| 9 o más | cualquiera | nunca (anclada) |

## Pruebas (T6)
- Episódico de importancia 2: no archivado a los 5 días, archivado a los 7.
- Semántico de importancia 6: no archivado a los 100 días.
- Importancia 9: anclado y nunca archivado a los 1000 días.
- La recencia disminuye al aumentar la edad; con edad 0 vale 1; con 30 días vale 0.5.
- Con `t` anterior a `valid_from` o a `last_accessed`, los días valen 0 (sin valores negativos).
- `score` está entre 0 y 1 con `r` entre 0 y 1.

## Aceptación
`pytest -q tests/test_scoring.py` en verde.
