# m14 — Pruebas de humo de punta a punta (scripts/smoke.py)

Depende de: m03, m04, m05, m09, m15, m16, m17, m18. Es el único script que puede llamar a la API real, y solo con `--api`.
Archivos: `scripts/smoke.py`

## Uso
- `python scripts/smoke.py`: modo host, SIN API key. Usa una base temporal y el ejecutable `agent-memory` instalado.
- `python scripts/smoke.py --api`: además, prueba el extractor con la API real.

## Pasos en modo host (imprime OK o FALLO por cada uno, con el motivo)
1. `agent-memory doctor` sale con 0 y muestra la ruta de la base temporal (`AGENT_MEMORY_DB` apuntando a una carpeta temporal).
2. `agent-memory checkpoint --objetivo "migrar pagos a v2" --pendiente "probar reembolsos" --decision "timeouts: 10 s"` y luego `--decision "timeouts: 30 s"`.
3. `agent-memory recall ""` contiene `objetivo: migrar pagos a v2` y `antes: 10 s`.
4. Hook simulado: `{"session_id":"s1","prompt":"¿qué timeout usamos?"}` por stdin a `agent-memory hook user-prompt` devuelve el contexto. Repetirlo devuelve vacío (incremental). `session-start` con `source: "compact"` lo vuelve a traer.
5. Servidor MCP: arrancar `agent-memory mcp` como subproceso, hacer el `initialize` y `tools/list` del protocolo con el cliente del SDK `mcp`, y verificar que aparecen las 5 herramientas (v2.1). Llamar a `memory_recall` con `query=""`.
6. Dos procesos a la vez (el servidor MCP del paso 5 y un hook del paso 4) sobre la misma base: sin `database is locked`.

## Pasos con `--api`
7. `LLM.complete` devuelve texto NO vacío (si falla con 400, revisar que no se envíe `temperature` y que `thinking` sea válido para el modelo). Repetir la llamada: acierto de caché.
8. `remember` con «Soy Laura, vivo en Bogotá y soy alérgica a la penicilina» (2026-01-10) y «Me mudé a Cartagena» (2026-02-20). `inspect`: Bogotá reemplazada. `recall('¿Dónde vive Laura?', 150, 2026-03-01)` contiene Cartagena.
9. `remember` de una sesión con «decidimos usar pnpm y queda pendiente actualizar el README»: aparece en el hilo (`subject='hilo'`).

## Reglas
No imprimir la clave. Si un paso falla, indicar la capa probable (instalación, ejecutable, núcleo, protocolo MCP, API) y detenerse. Borrar la base temporal al final.
