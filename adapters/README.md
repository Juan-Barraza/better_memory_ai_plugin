# Conectar agent-memory a cada agente

Paso común a todos los agentes, una sola vez por máquina:

```bash
uv tool install git+https://github.com/Juan-Barraza/better_memory_ai_plugin   # o pipx install git+…
agent-memory doctor        # debe decir «paquete mcp: instalado»
```

La memoria vive en `<tu-proyecto>/.agent-memory/memory.db` y la comparten todos los agentes que abras en esa carpeta.

## Claude Code (plugin con hooks: recall automático)

```bash
claude plugin marketplace add Juan-Barraza/better_memory_ai_plugin
claude plugin install agent-memory@agent-memory
```

Dentro de Claude Code también funciona `/plugin marketplace add …` seguido de `/plugin install agent-memory@agent-memory`.
Al habilitarlo, Claude Code pide el presupuesto de tokens, el modo incremental, el recall automático y el alcance.

Qué hace el plugin:
- **SessionStart**: inyecta el hilo y las anclas al empezar, y otra vez tras compactar o limpiar el contexto.
- **UserPromptSubmit**: inyecta la memoria relevante para cada prompt (solo lo nuevo) y guarda el prompt como episodio.
- **Stop**: guarda la respuesta del asistente como episodio.
- **Servidor MCP** con `memory_checkpoint`, `memory_remember`, `memory_recall` y `memory_inspect`.
- **Skills**: `memory` (cuándo guardar) y `/agent-memory:inspect`.

## Codex

```bash
cd tu-proyecto
agent-memory install --agent codex
```

Crea `.codex/config.toml` con el servidor (Codex solo lo carga en proyectos de confianza) y agrega el bloque a
`AGENTS.md`. Para que funcione en todos los proyectos, copia [codex/config.toml](codex/config.toml) en `~/.codex/config.toml`.

## OpenCode

```bash
cd tu-proyecto
agent-memory install --agent opencode
```

Fusiona `opencode.json` (clave `mcp`, servidor `local`) y agrega el bloque a `AGENTS.md`. Ejemplo: [opencode/opencode.json](opencode/opencode.json).

## Antigravity

```bash
cd tu-proyecto
agent-memory install --agent antigravity
```

Crea un **plugin de workspace** en `.agents/plugins/agent-memory/` (ejemplo en [antigravity/plugin/](antigravity/plugin/)) con:
- `mcp_config.json`: el servidor, fijado a la ruta de este proyecto;
- `hooks.json`: un hook `PreInvocation` que inyecta el hilo y las reglas al empezar (y solo lo nuevo después);
- `rules/agent-memory.md`: las instrucciones de uso de la memoria.

Reinicia Antigravity y revisa **… > MCP Servers**: debe aparecer `agent-memory`. Si no aparece, usa la configuración
global, que el IDE siempre lee:

```bash
agent-memory install --agent antigravity --global
```

Esto fusiona `~/.gemini/config/mcp_config.json` (ejemplo: [antigravity/global_mcp_config.json](antigravity/global_mcp_config.json))
sin tocar otros servidores y deja una copia `.bak`.

## Comprobación rápida en cualquier agente

1. `agent-memory doctor` en la carpeta del proyecto: muestra la base y qué agentes están conectados.
2. Pídele al agente: «Usa memory_checkpoint para guardar como objetivo *probar la memoria* y como pendiente *escribir el README*».
3. Abre una sesión nueva (o el otro agente) y pregunta: «¿En qué íbamos?».
4. `agent-memory inspect` muestra qué quedó guardado.
