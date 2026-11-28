# m06 — Relevancia (memory/relevance.py)

Depende de: shared.md, m01 (`norm`)
Archivos: `memory/relevance.py`, `tests/test_relevance.py`

## Tarea
Medir qué tan relevante es cada documento para una consulta, sin motores externos. La usan C3 y el baseline C2 (la MISMA función).

## Interfaz
```python
def stem(word: str) -> str
def tokens(text: str) -> list[str]
def coverage_scores(query: str, docs: dict[int, str]) -> dict[int, float]
```

## Reglas
- `stem` (raíz ligera para español, sin dependencias): recibe una palabra ya normalizada. Prueba los sufijos de la lista, del MÁS LARGO al más corto, y quita el primero que coincida siempre que queden al menos 3 letras. Si ninguno coincide, devuelve la palabra igual.
  Sufijos: arse, erse, irse, ando, iendo, aron, ieron, aban, aria, eria, iria, anza, cion, adora, ador, icas, icos, ica, ico, aba, ado, ada, ido, ida, ar, er, ir, ia, io, an, en, as, es, os, a, e, o, s.
  Motivo: sin esto «vivía» no coincide con «vive» ni «mudarse» con «mudanza», y las preguntas `historica` caen por debajo de `MIN_REL` (prototipado: r ≈ 0.12 sin raíz, 0.77 con raíz).
- `tokens`: aplica `norm`, separa por espacios, descarta palabras de menos de 3 letras, descarta palabras vacías y aplica `stem` a cada una (reemplaza la antigua regla de quitar una `s` final).
- Palabras vacías (aplicar `norm` también a esta lista): el, la, los, las, un, una, unos, unas, de, del, al, en, y, o, que, cual, donde, como, cuando, quien, es, son, esta, estan, tiene, tienen, con, por, para, sobre, mi, su, se, lo, usuario, antes, ahora, actual, actualmente, algun, alguna.
- `coverage_scores`: para cada palabra `t` de la consulta (sin repetir), `idf(t) = ln(1 + N / (1 + df(t)))`, con N documentos y df documentos que la contienen. `r(doc) = suma de idf de las palabras de la consulta presentes en el doc / suma de idf de todas las palabras de la consulta`. Resultado entre 0 y 1.
- Palabra ubicua: si `N >= 2` y `df(t) == N` (aparece en TODOS los documentos, típicamente el nombre de la persona), suma en el denominador pero NO en el numerador. Sin esta regla, «Laura» sola da r ≈ 0.23 a todos los registros y los mete como candidatos por encima de `MIN_REL`.
- Texto indexable de un registro de memoria (lo arma quien llama): `content` + `attribute` (guiones bajos como espacios) + `keywords`. Para episodios: solo `content`.
- Inglés mínimo (las conversaciones técnicas mezclan idiomas): añadir a las palabras vacías `the, and, for, with, that, this, from, are, was, were, has, have, what, where, when, how, which, does, did` y a los sufijos `ing, ies, ed`. Sigue siendo una raíz ligera, no un analizador por idioma.
- Rendimiento: `coverage_scores` con 2.000 documentos de 400 caracteres debe tardar menos de 200 ms (corre en cada prompt dentro de un hook).

## Casos límite
Consulta vacía o solo símbolos: todos los `r` valen 0. N igual a 0. Unicode, emojis y textos de 5.000 caracteres sin excepciones. Los resultados deben ser deterministas.

## Limitación conocida
Solo coincide vocabulario (ahora con raíces). Se mitiga con las `keywords` del extractor (m04 pide formas en presente y pasado). La raíz ligera produce algunas colisiones (`casa` y `caso` → `cas`); se aceptan.

## Pruebas (T8)
- Consultas `''`, `'???'`, `'¿Dónde vive?'`, con comillas, con emoji y de 5.000 caracteres: sin excepción y todos los `r` entre 0 y 1.
- Documentos {1: 'Laura vive en Cartagena ciudad residencia', 2: 'Laura es alérgica a la penicilina alergia'} y consulta `ciudad donde vive Laura`: `r[1] > r[2]`.
- Misma entrada dos veces da el mismo resultado.
- `stem` iguala familias: vivía, vive, vivo, vivió → `viv`; mudarse, mudanza, mudé → `mud`; fumaba, fuma, fumar → `fum`; alérgica, alergia → `alerg` (aplicar `norm` antes).
- Docs {1: 'Laura vive en Cartagena ciudad residencia vivía mudanza', 2: 'Laura es alérgica a la penicilina alergia medicamento', 3: 'Laura trabaja como diseñadora empleo'} y consulta `¿Dónde vivía Laura antes de mudarse?`: `r[1] >= MIN_REL` y `r[2] == r[3] == 0` (regla de palabra ubicua).
- Consulta `Laura` con esos tres documentos: todos los `r` iguales (si la consulta solo tiene palabras ubicuas, la regla no se aplica: no discrimina). Consulta `mascotas` con dos documentos de mascotas: ambos `r = 1`.
- `stem('testing') == stem('tests')`; la consulta `which package manager` con el documento `The project uses pnpm package manager` da `r >= MIN_REL`.
- 2.000 documentos: termina en menos de 200 ms (medir con `time.perf_counter`; marcar la prueba como lenta si el equipo es muy lento).

## Aceptación
`pytest -q tests/test_relevance.py` en verde.
