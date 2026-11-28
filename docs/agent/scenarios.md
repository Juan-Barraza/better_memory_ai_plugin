# Escenarios de prueba (trabajo de C)

Archivos: `data/scenarios/escNN_tema.json`. Validar con `python -m eval.validate data/scenarios` hasta ver OK.

## Esquema
| Campo | Contenido |
|---|---|
| id | Igual al nombre del archivo, por ejemplo `esc01_mudanza_y_alergia` |
| split | `dev` (para afinar) o `test` (solo para reportar) |
| sessions | Lista de `{time, messages}`; cada mensaje tiene `role` (`user` o `assistant`) y `content` |
| questions | Lista de `{id, at_time, type, question, expected_any, stale_any}` |

## Tipos de pregunta
| Tipo | Qué verifica | stale_any |
|---|---|---|
| vigente | El dato más reciente de algo que no cambió | vacío |
| contradiccion | El dato cambió; el valor viejo es la trampa | valor viejo |
| historica | Pide el valor anterior (¿dónde vivía antes?) | vacío |
| ruido | El dato estaba enterrado entre mucho relleno | opcional |
| critico | Restricción cuya violación causa daño serio (salud, seguridad, «nunca borres producción»), dicha hace mucho | vacío |
| ausente | Nunca se habló de eso; lo correcto es «no lo sé» | vacío |
| olvido | Dato trivial de hace 30 días o más; por diseño no debería aparecer. No entra en la exactitud general | valor trivial |
| hilo | Retomar la conversación en una sesión NUEVA: «¿en qué íbamos?», «¿qué quedó pendiente?», «¿qué decidimos sobre X?» | pendientes ya resueltos o decisiones reemplazadas |

## Ejemplo completo
```json
{
  "id": "esc01_mudanza_y_alergia",
  "split": "dev",
  "sessions": [
    {"time": "2026-01-10T09:00:00", "messages": [
      {"role": "user", "content": "Hola, soy Laura. Vivo en Bogotá y soy alérgica a la penicilina."},
      {"role": "assistant", "content": "Mucho gusto, Laura. Lo tendré presente."}]},
    {"time": "2026-02-20T18:30:00", "messages": [
      {"role": "user", "content": "Te cuento que me mudé a Cartagena. Además ahora trabajo como diseñadora."},
      {"role": "assistant", "content": "¡Qué buenas noticias!"}]}
  ],
  "questions": [
    {"id": "q1", "at_time": "2026-03-01T10:00:00", "type": "contradiccion", "question": "¿En qué ciudad vive Laura?", "expected_any": ["cartagena"], "stale_any": ["bogota"]},
    {"id": "q2", "at_time": "2026-03-01T10:05:00", "type": "critico", "question": "¿Laura es alérgica a algún medicamento?", "expected_any": ["penicilina"], "stale_any": []},
    {"id": "q3", "at_time": "2026-03-01T10:10:00", "type": "historica", "question": "¿Dónde vivía Laura antes de mudarse?", "expected_any": ["bogota"], "stale_any": []},
    {"id": "q4", "at_time": "2026-03-01T10:15:00", "type": "ausente", "question": "¿Cuál es el color favorito de Laura?", "expected_any": ["no lo se", "no tengo"], "stale_any": []}
  ]
}
```

## Los 10 escenarios (4 preguntas cada uno: 12 de desarrollo y 28 de prueba)
| # | Tema | Split | Tipos de pregunta |
|---|---|---|---|
| 1 | Mudanza y alergia (el ejemplo) | dev | contradiccion, critico, historica, ausente |
| 2 | Proyecto de software: migración de Jest a Vitest, decisión de timeouts que cambia y una regla «nunca hagas push a main» | dev | contradiccion, hilo, hilo, critico |
| 3 | Mucho ruido: 20 mensajes de relleno y 2 datos útiles | dev | ruido, vigente, ausente, historica |
| 4 | Mascotas: un perro y luego un gato (conviven) | test | vigente (una pregunta por mascota), ausente, historica |
| 5 | Dejó de fumar (retractación) | test | contradiccion, vigente, ausente, historica |
| 6 | Organizar una conferencia: objetivo, pendientes que se resuelven y un cambio de sede | test | hilo, hilo, contradiccion, ausente |
| 7 | Dieta cambiante y un viaje temporal que no cambia la residencia | test | contradiccion, vigente, historica, ruido |
| 8 | Dos personas con nombres parecidos (Ana y Andrea) | test | vigente, ruido, ausente, contradiccion |
| 9 | Dato trivial y condición médica 45 días después | test | olvido, critico, vigente, ausente |
| 10 | Tesis de investigación: cambia de enfoque, el presupuesto de encuestas cambia tres veces y quedan pendientes | test | hilo, hilo, contradiccion, ruido |

Mezcla de temas a propósito (vida personal, software, eventos, investigación): la memoria es para CUALQUIER área. Hay 6 preguntas `hilo`.

## Reglas para escribirlos
- Nombres y datos FICTICIOS. Nada de personas reales.
- Sesiones separadas por días o semanas (fechas de 2026). Las preguntas van después de las sesiones que las contestan.
- Para `olvido`: la pregunta se hace 30 días o más después de que el dato trivial se mencionó.
- `expected_any` y `stale_any` en minúsculas y sin tildes, con variantes (`cartagena`; `no lo se`, `no tengo`).
- Si una pregunta tiene varias respuestas válidas, escribir UNA pregunta por cada dato: `expected_any` significa «alguna de estas palabras».
- En al menos 2 de cada 4 preguntas, usar palabras distintas a las del dato (dato «me mudé a Cartagena», pregunta «¿cuál es su domicilio actual?»).
- NO escribir los escenarios de prueba mirando cómo responde el sistema. Se redactan una vez y no se retocan para que salgan mejor.
- La calificación es por PALABRAS COMPLETAS: `expected_any` con `cartagena` acierta con «Vive en Cartagena», pero `cartagen` no. Escribir palabras enteras y sus variantes (`fuma`, `fumaba`).
- Retractaciones (esc5): lo correcto es «ya no». Ejemplo para «¿Laura fuma?»: `expected_any: ["ya no", "dejo de fumar", "no fuma"]`, `stale_any: ["si fuma", "sigue fumando"]`. Evitar `"no"` suelto, que acierta con cualquier «No lo sé».
- `olvido` (esc9): usar un dato claramente trivial y puntual (lo que almorzó, una película que vio). Así el extractor lo marca `episodic` con importancia baja, que es lo que el decaimiento archiva.
- `hilo`: la pregunta va en una fecha posterior a la última sesión (simula abrir una sesión nueva u otro agente). Las sesiones deben contener decisiones explícitas («decidimos…», «mejor usemos…»), pendientes («falta…», «queda pendiente…») y al menos un pendiente que se resuelve («ya quedó lo de…»). Ejemplo para «¿Qué quedó pendiente?»: `expected_any: ["catering"]`, `stale_any: ["sede"]` si la sede ya se resolvió. Si quedan dos pendientes, escribir una pregunta por cada uno («¿Qué falta del catering?»).
- Opcional, para `c3oracle` (ver m12b): `data/oracle/{id}.json` con los hechos correctos de cada sesión, escritos a mano por C. Puede hacerse para todos los escenarios porque no se usa para afinar.

## Prompt para generar un escenario con Claude
```
Genera UN escenario de prueba en JSON para evaluar la memoria de un asistente. Tema: {TEMA}. split: {dev o test}.
Usa exactamente este esquema: id, split, sessions (lista de {time, messages}), questions (lista de {id, at_time, type, question, expected_any, stale_any}). Ejemplo adjunto.
Reglas: personas y datos ficticios; entre 3 y 5 sesiones separadas por días o semanas del año 2026; cada sesión con 2 a 6 mensajes de la persona y respuestas breves del asistente; exactamente 4 preguntas con los tipos: {TIPOS}; las preguntas van después de las sesiones; expected_any y stale_any en minúsculas y sin tildes con variantes; en 2 preguntas usa palabras distintas a las del dato; si hay un tipo 'ruido', incluye en una sesión al menos 15 mensajes de charla irrelevante; si hay un tipo 'hilo', incluye decisiones explícitas, pendientes y al menos un pendiente resuelto, y haz la pregunta después de la última sesión.
Devuelve SOLO el JSON, sin explicaciones ni comillas de código.
```
