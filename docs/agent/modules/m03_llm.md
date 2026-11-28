# m03 — Adaptador LLM (memory/llm.py)

Depende de: shared.md, m01
Archivos: `memory/llm.py`, `tests/test_llm.py`

## Tarea
Única puerta de salida hacia la API. Si algo falla aquí, el resto del sistema debe seguir vivo.

## Interfaz
```python
class LLMError(Exception): ...

class LLM:
    def __init__(self, cache_dir='.cache/llm', use_cache=True, client=None)
    def complete(self, system: str, user: str, model: str, max_tokens: int = 150) -> str
    def call_tool(self, system: str, user: str, model: str, tool: dict, max_tokens: int = 1500) -> dict
    stats: dict   # calls, cache_hits, input_tokens, output_tokens
```
`client=None` es opcional y sirve para inyectar un cliente falso en las pruebas.

## Reglas
- La clave sale de la variable de entorno `ANTHROPIC_API_KEY` (cargar `.env` con python-dotenv). Nunca imprimirla ni registrarla.
- NO enviar `temperature`, `top_p` ni `top_k` (dan 400 con Haiku 5.5; ver shared.md). Enviar `thinking=THINKING` en todas las llamadas. Timeout de 30 segundos.
- `complete`: concatenar los bloques `text` de la respuesta. Si el texto queda vacío (por ejemplo `stop_reason == 'max_tokens'` sin texto, o `stop_reason == 'refusal'`), lanzar `LLMError('respuesta_vacia: <stop_reason>')`. Nunca devolver cadena vacía en silencio.
- Tres reintentos con espera de 1, 2 y 4 segundos ante límite de uso (429), errores 5xx y timeouts. Después lanzar `LLMError` con mensaje claro. Un error de autenticación (401) NO se reintenta: lanza `LLMError` de inmediato.
- La espera debe poder parchearse en pruebas (por ejemplo, usando `time.sleep` desde el módulo) para que las pruebas no tarden.
- Caché en disco: clave = sha256 de (modelo, system, user, herramienta, max_tokens, THINKING). `use_cache=False` la desactiva. Las respuestas con error NO se guardan en caché.
- `call_tool` fuerza el uso de la herramienta con `tool_choice={'type': 'tool', 'name': tool['name']}` (Haiku 5.5 lo acepta; Opus 5.5 y Sonnet 5.5 no: si se cambia de modelo, usar `{'type': 'auto'}` y nombrar la herramienta en el prompt). Añadir `strict: True` a la definición de la herramienta (requiere `additionalProperties: false` y `required` en el esquema). Devuelve el diccionario de entrada del bloque `tool_use`. Si no hay bloque `tool_use`, lanza `LLMError`.
- Verifica la sintaxis exacta del SDK (creación del cliente, `tools`, `tool_choice`, bloques de respuesta) contra la documentación o el código instalado. Si no estás seguro, di qué sintaxis usaste y por qué.
- Actualiza `stats` en cada llamada (los aciertos de caché cuentan aparte).

## Pruebas (con un cliente falso; NO usar la API real)
- Una segunda llamada idéntica no llama al cliente (acierto de caché) y `stats['cache_hits']` sube.
- Cliente que falla con error de límite dos veces y luego responde: devuelve la respuesta tras 2 reintentos.
- Cliente que falla siempre: lanza `LLMError` tras 3 reintentos, sin colgarse.
- Error de autenticación: lanza `LLMError` sin reintentos.
- Respuesta de `call_tool` sin bloque `tool_use`: lanza `LLMError`.
- La petición enviada al cliente falso NO contiene `temperature` y SÍ contiene `thinking`.
- `complete` con respuesta sin texto: lanza `LLMError` y no se guarda en caché.
- La clave no aparece en ningún mensaje de error.

## Aceptación
`pytest -q tests/test_llm.py` en verde. El script de humo con la API real lo escribe y ejecuta el líder.
