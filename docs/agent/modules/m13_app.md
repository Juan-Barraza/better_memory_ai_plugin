# m13 — Visor web (app/app.py) — OPCIONAL

> **Estado v2:** el producto ahora es la memoria para agentes (m15 a m20). Este visor solo se hace si sobra tiempo después de la demo cruzada de m20. Sirve como plan B para jueces sin Claude Code, Codex ni OpenCode. Si se hace:
> - abre la MISMA base del proyecto (`load_settings().db_path`) en solo lectura para las pestañas 3 y 4;
> - para el despliegue público usa un servicio por sesión (`st.session_state`, base `:memory:`), nunca un `demo.db` compartido entre usuarios;
> - la pestaña 2 compara lado a lado C2 (RAG ingenuo) y C3, y muestra los tokens de cada uno;
> - todo lo de abajo sigue valiendo, salvo lo que contradiga estas notas.

Depende de: shared.md, m09 (servicio real), m12b (lee results/), m18 (`settings`)
Archivos: `app/app.py`

## Estado
El servicio se crea una sola vez con `@st.cache_resource` y una base en archivo (`demo.db`), porque Streamlit vuelve a ejecutar el script en cada interacción. En esta capa SÍ se permite `datetime.now()` solo para valores por defecto de los campos de fecha.

## Pestañas
| Pestaña | Contenido |
|---|---|
| 1. Guardar | Campo de fecha de la sesión, área de texto con los mensajes de la persona (uno por línea) y botón «Guardar en memoria». Muestra los eventos devueltos (ADD, REPLACE, REINFORCE, RETRACT, DROPPED) con su motivo |
| 2. Preguntar | Pregunta, fecha de la consulta y deslizador de presupuesto (50 a 800). Muestra la RESPUESTA, el CONTEXTO EXACTO enviado al LLM, los tokens usados y la tabla de `explain` |
| 3. Memoria | Tabla de `inspect` a la fecha elegida, con color por estado: vigente, reemplazada, archivada, anclada |
| 4. Benchmark | Muestra `results/summary.md` y la gráfica si existen |

## Barra lateral
Botón «Reiniciar memoria», interruptor `show_history`, interruptor «reforzar al recuperar» y botón «Cargar escenario de ejemplo» (las sesiones de `data/scenarios/esc01_*.json`, si existe).

## Respuesta del agente
Para responder en la pestaña 2 usa el MISMO prompt de respuesta de shared.md, con `ANSWER_MODEL`.

## Manejo de errores
Si la API falla (sin red, clave inválida, límite de uso), mostrar un aviso claro y seguir funcionando. Las pestañas 3 y 4 deben abrir aunque no haya red. Mensajes vacíos, solo emojis o de 3.000 caracteres no deben romper la app.

## Aceptación
`streamlit run app/app.py` abre sin errores. Una persona ajena al equipo completa el flujo guardar, preguntar y ver memoria sin ayuda. Si falta tiempo: versión mínima con solo las pestañas 2 y 3.
