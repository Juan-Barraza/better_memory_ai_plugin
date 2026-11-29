"""Configura un agente en el proyecto, de forma idempotente y sin borrar claves ajenas (ver m20)."""
from __future__ import annotations

import json
import shutil
from importlib import resources
from pathlib import Path

AGENTS = ('claude-code', 'codex', 'opencode', 'antigravity')
START, END = '<!-- agent-memory:start -->', '<!-- agent-memory:end -->'

CODEX_TABLE = '[mcp_servers.agent-memory]\ncommand = "agent-memory"\nargs = ["mcp", "--agent", "codex"]\n'
# "protocol": "legacy": OpenCode sondea primero con el protocolo 2026-07-28 y luego intenta el
# `initialize` clásico en la misma conexión, que el SDK rechaza (visto en su log). Así va directo al clásico.
OPENCODE_ENTRY = {'type': 'local', 'command': ['agent-memory', 'mcp', '--agent', 'opencode'], 'protocol': 'legacy'}
ANTIGRAVITY_ENTRY = {'command': 'agent-memory', 'args': ['mcp', '--agent', 'antigravity']}
ANTIGRAVITY_HOOKS = {'agent-memory': {'PreInvocation': [
    {'type': 'command', 'command': 'agent-memory hook pre-invocation --agent antigravity', 'timeout': 10}]}}
ANTIGRAVITY_PLUGIN = Path('.agents') / 'plugins' / 'agent-memory'
CLAUDE_STEPS = [
    'claude plugin marketplace add Juan-Barraza/better_memory_ai_plugin',
    'claude plugin install agent-memory@agent-memory',
]


def agents_block() -> str:
    return resources.files('agent_memory').joinpath('data/agents_block.md').read_text(encoding='utf-8').strip()


def _backup(path: Path, dry: bool, actions: list[str]) -> None:
    if path.exists() and not dry:
        shutil.copyfile(path, path.with_suffix(path.suffix + '.bak'))


def _write(path: Path, text: str, dry: bool, actions: list[str]) -> None:
    old = path.read_text(encoding='utf-8') if path.exists() else None
    if old == text:
        return
    actions.append(f'{"crear" if old is None else "actualizar"} {path}')
    if not dry:
        _backup(path, dry, actions)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')


def _load_json(path: Path) -> dict:
    text = path.read_text(encoding='utf-8').strip() if path.exists() else ''
    return json.loads(text) if text else {}          # un archivo vacío cuenta como {}


def _dump(data: dict) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + chr(10)


def rules_text() -> str:
    body = agents_block().split(START, 1)[1].split(END, 1)[0].strip()
    return body + chr(10)


def antigravity_plugin(root: Path) -> dict[str, str]:
    """Archivos del plugin de workspace de Antigravity (ruta relativa -> contenido)."""
    entry = {**ANTIGRAVITY_ENTRY, 'env': {'AGENT_MEMORY_PROJECT': str(Path(root).resolve())}}
    return {
        'plugin.json': _dump({'name': 'agent-memory'}),
        'mcp_config.json': _dump({'mcpServers': {'agent-memory': entry}}),
        'hooks.json': _dump(ANTIGRAVITY_HOOKS),
        'rules/agent-memory.md': rules_text(),
    }


def _merge_json(path: Path, top: str, entry: dict, dry: bool, actions: list[str], schema: str | None = None):
    data = _load_json(path)
    if schema and '$schema' not in data:
        data['$schema'] = schema
    data.setdefault(top, {})
    data[top]['agent-memory'] = entry
    _write(path, json.dumps(data, indent=2, ensure_ascii=False) + '\n', dry, actions)


def _agents_md(root: Path, dry: bool, actions: list[str]) -> None:
    path = root / 'AGENTS.md'
    block = agents_block()
    text = path.read_text(encoding='utf-8') if path.exists() else ''
    if START in text and END in text:
        pre, rest = text.split(START, 1)
        post = rest.split(END, 1)[1]
        new = pre + block + post
    else:
        new = (text.rstrip() + '\n\n' if text.strip() else '') + block + '\n'
    _write(path, new, dry, actions)


def _gitignore(root: Path, dry: bool, actions: list[str]) -> None:
    path = root / '.gitignore'
    text = path.read_text(encoding='utf-8') if path.exists() else ''
    if '.agent-memory/' in text.split():
        return
    _write(path, (text.rstrip() + '\n' if text.strip() else '') + '.agent-memory/\n', dry, actions)


def install(agent: str, root: Path, dry_run: bool = False, global_config: bool = False,
            home: Path | None = None) -> list[str]:
    if agent not in AGENTS:
        raise ValueError(f'agente desconocido: {agent} (opciones: {", ".join(AGENTS)})')
    root = Path(root)
    actions: list[str] = []
    if agent == 'claude-code':
        return ['ejecuta en una terminal:'] + CLAUDE_STEPS
    if agent == 'codex':
        path = root / '.codex' / 'config.toml'
        text = path.read_text(encoding='utf-8') if path.exists() else ''
        if '[mcp_servers.agent-memory]' not in text:
            _write(path, (text.rstrip() + '\n\n' if text.strip() else '') + CODEX_TABLE, dry_run, actions)
        actions.append('nota: Codex solo carga .codex/config.toml en proyectos de confianza')
    elif agent == 'opencode':
        _merge_json(root / 'opencode.json', 'mcp', OPENCODE_ENTRY, dry_run, actions,
                    schema='https://opencode.ai/config.json')
    elif agent == 'antigravity':
        # El IDE de Antigravity carga plugins de .agents/plugins/ (MCP + reglas + hooks) del workspace.
        for rel, text in antigravity_plugin(root).items():
            _write(root / ANTIGRAVITY_PLUGIN / rel, text, dry_run, actions)
        if global_config:
            gpath = Path(home or Path.home()) / '.gemini' / 'config' / 'mcp_config.json'
            _merge_json(gpath, 'mcpServers', ANTIGRAVITY_ENTRY, dry_run, actions)
            actions.append('nota: la configuración global aplica a todos los proyectos; el servidor elige '
                           'el proyecto por roots o por la carpeta actual')
        _gitignore(root, dry_run, actions)
        actions.append('reinicia Antigravity y revisa ... > MCP Servers: debe aparecer agent-memory')
        return actions
    _agents_md(root, dry_run, actions)
    _gitignore(root, dry_run, actions)
    return actions or ['sin cambios: ya estaba configurado']
