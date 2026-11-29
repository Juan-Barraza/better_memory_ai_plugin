# Resultados del benchmark

Escenarios: 3 · preguntas: 12 · split: dev

> Cifras generadas automáticamente desde `results/raw.csv`. Con pocas decenas de preguntas, cada una vale varios puntos: no presentar como mejora una diferencia de 1 o 2 aciertos.

> **Corrida sin LLM (`--fake`):** las respuestas son simuladas, así que NO hay exactitud. Lo que sí vale: la cobertura del contexto, los tokens y la latencia. `c3` no extrae hechos en este modo (solo episodios); `c3oracle` usa los hechos correctos de `data/oracle/` y es la referencia de lo que la memoria puede entregar.

## Cobertura del contexto (sin LLM)

¿El texto que recibiría el modelo contiene la respuesta esperada? Excluye `ausente` y `olvido`.

| Config | Presupuesto | Contexto con la respuesta | Valor viejo presentado como vigente | Tokens promedio |
|---|---|---|---|---|
| c0 | - | 0/10 (0 %) | 0/10 (0 %) | 0 |
| c1full | - | 10/10 (100 %) | 4/10 (40 %) | 397 |
| c1trunc | 150 | 6/10 (60 %) | 2/10 (20 %) | 107 |
| c1trunc | 400 | 9/10 (90 %) | 3/10 (30 %) | 232 |
| c2 | 150 | 5/10 (50 %) | 4/10 (40 %) | 51 |
| c2 | 400 | 5/10 (50 %) | 4/10 (40 %) | 51 |
| c3 | 150 | 4/10 (40 %) | 3/10 (30 %) | 39 |
| c3 | 400 | 4/10 (40 %) | 3/10 (30 %) | 39 |
| c3oracle | 150 | 10/10 (100 %) | 0/10 (0 %) | 73 |
| c3oracle | 400 | 10/10 (100 %) | 0/10 (0 %) | 73 |


Latencia mediana de `recall` (C3): 0.7 ms

## Tokens inyectados en una sesión completa (todas las preguntas del escenario seguidas)

| Memoria | Presupuesto | Historial completo | Sin incremental | Incremental | Reducción vs historial | Reducción por el incremental |
|---|---|---|---|---|---|---|
| c3 | 150 | 4764 | 469 | 243 | 95 % | 48 % |
| c3 | 400 | 4764 | 469 | 243 | 95 % | 48 % |
| c3oracle | 150 | 4764 | 872 | 362 | 92 % | 58 % |
| c3oracle | 400 | 4764 | 872 | 362 | 92 % | 58 % |

## Limitaciones

- Escenarios sintéticos escritos por el equipo; benchmark propio, no comparable con LoCoMo ni LongMemEval.
- Pocas preguntas, sin significancia estadística.
- Tokens estimados como `ceil(caracteres / 4)`.
- La calificación es automática por palabras; las filas «para revisar» las revisa una persona.

![Gráfica frente a tokens](tokens_vs_exactitud.png)
