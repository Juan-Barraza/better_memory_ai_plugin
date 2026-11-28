# m12a — Validador de escenarios (eval/validate.py)

Depende de: shared.md. Es lo PRIMERO de B (a las 11:00): C lo necesita para validar sus escenarios sin saber programar.
Archivos: `eval/__init__.py`, `eval/validate.py`, `tests/test_validate.py`

## Uso
`python -m eval.validate data/scenarios` (acepta una carpeta o archivos). Termina con código de salida 1 si hay errores; imprime `OK` por cada archivo válido.

## Reglas
1. El archivo es JSON válido y `id` coincide con el nombre del archivo (sin extensión).
2. `split` es `dev` o `test`.
3. Las sesiones tienen `time` ISO y en orden creciente, y mensajes con `role` (`user` o `assistant`) y contenido no vacío.
4. Las preguntas tienen `id` único, `at_time` ISO igual o posterior a la primera sesión, `type` válido (`vigente`, `contradiccion`, `historica`, `ruido`, `critico`, `ausente`, `olvido`, `hilo`) y `expected_any` no vacío.
8. Aviso (no error) si en todo el conjunto hay menos de 6 preguntas tipo `hilo` o menos de 3 escenarios con un tema que no sea de vida personal (la memoria debe probarse en cualquier tema).
5. Aviso (no error) si `expected_any` o `stale_any` no están en minúsculas y sin tildes.
6. Las preguntas tipo `ausente` incluyen `no lo se` en `expected_any`.
7. Mínimo 3 preguntas por escenario.

## Mensajes
En español, indicando archivo y pregunta (por ejemplo: `esc03.json, pregunta q2: falta expected_any`). Sin trazas de Python para errores de datos.

## Pruebas
Un escenario válido pasa (también con preguntas tipo `hilo`); un JSON roto, un `split` inválido, sesiones desordenadas, `ausente` sin `no lo se`, un `type` desconocido y menos de 3 preguntas producen errores con el mensaje esperado.

## Aceptación
`pytest -q tests/test_validate.py` en verde y `python -m eval.validate data/scenarios` funciona.
