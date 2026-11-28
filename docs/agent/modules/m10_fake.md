# m10 — Dobles de prueba (memory/fake.py)

Depende de: shared.md, m01. Generar TEMPRANO: las pruebas de m05 y m09 lo necesitan.
Archivos: `memory/fake.py`, `tests/test_fake.py`

## Interfaz
```python
class FakeLLM:        # respuestas fijas, cuenta llamadas y puede simular fallos
    def __init__(self, tool_outputs=None, answers=None, fail_with=None)
    # complete(...) devuelve la siguiente respuesta de `answers` (o la última, repetida)
    # call_tool(...) devuelve el siguiente diccionario de `tool_outputs`
    # si fail_with es una excepción, la lanza en cada llamada
    # calls: número de llamadas; requests: lista de (system, user) recibidos
class FakeExtractor:  # misma interfaz que Extractor
    def __init__(self, facts_by_session: list[list[Fact]])
    # extract(messages, existing_slots, session_time) devuelve (facts_by_session[i], []) en la i-ésima llamada; después, ([], [])
    # guarda los argumentos recibidos en self.received (lista) para que las pruebas los revisen
```

## Para qué sirve
Probar el núcleo sin gastar la API, trabajar aunque la API falle y, más adelante, hacer la ejecución «oráculo» con hechos correctos escritos a mano.

## Pruebas
- `FakeExtractor` entrega las listas en orden y luego listas vacías.
- `FakeLLM(fail_with=LLMError('x')).complete(...)` lanza la excepción.
- `FakeLLM` cuenta las llamadas.

## Aceptación
`pytest -q tests/test_fake.py` en verde.
