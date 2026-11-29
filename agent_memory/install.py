"""Configura un agente en el proyecto, de forma idempotente y sin borrar claves ajenas (ver m20).

Modo personal (por defecto): lo que genera la instalación se ignora en `.git/info/exclude`, que es
local y no se comparte; no se toca el `.gitignore` del proyecto. Modo equipo (`team=True`): la
configuración queda para versionarse y solo `.agent-memory/` (la base) va al `.gitignore`.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from importlib import resources
from pathlib import Path

AGENTS = ('claude-code', 'codex', 'opencode', 'antigravity')
START, END = '<!-- agent-memory:start -->', '<!-- agent-memory:end -->'
DB_IGNORE = '.agent-memory/'
EXCLUDE_HEADER = '# agent-memory (archivos personales, no se comparten)'

CODEX_TABLE = '[mcp_servers.agent-memory]\ncommand = "agent-memory"\nargs = ["mcp", "--agent", "codex"]\n'
# "protocol": "legacy": OpenCode sondea primero con el protocolo 2026-07-28 y luego intenta el
# `initialize` clásico en la misma conexión, que el SDK rechaza (visto en su log). Así va directo al clásico.
OPENCODE_ENTRY = {'type': 'local', 'command': ['agent-memory', 'mcp', '--agent', 'opencode'], 'protocol': 'legacy'}
ANTIGRAVITY_ENTRY = {'command': 'agent-memory', 'args': ['mcp', '--agent', 'antigravity']}
ANTIGRAVITY_HOOKS = {'agent-memory': {'PreInvocation': [
    {'type': 'command', 'command': 'agent-memory hook pre-invocation --agent antigravity', 'timeout': 10}]}}
ANTIGRAVITY_PLUGIN = Path('.agents') / 'plugins' / 'agent-memory'
ANTIGRAVITY_MCP = Path('.agents') / 'mcp_config.json'
CLAUDE_STEPS = [
    'claude plugin marketplace add Juan-Barraza/better_memory_ai_plugin',
    'claude plugin install agent-memory@agent-memory',
]


def agents_block() -> str:
    return resources.files('agent_memory').joinpath('data/agents_block.md').read_text(encoding='utf-8').strip()


def _backup(path: Path, dry: bool) -> None:
    if path.exists() and not dry:
        shutil.copyfile(path, path.with_suffix(path.suffix + '.bak'))


def _write(path: Path, text: str, dry: bool, actions: list[str]) -> bool:
    """Escribe si cambió. Devuelve True si el archivo NO existía (lo creó la instalación)."""
    old = path.read_text(encoding='utf-8') if path.exists() else None
    if old == text:
        return False
    actions.append(f'{"crear" if old is None else "actualizar"} {path}')
    if not dry:
        _backup(path, dry)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')
    return old is None


def _load_json(path: Path) -> dict:
    text = path.read_text(encoding='utf-8').strip() if path.exists() else ''
    return json.loads(text) if text else {}          # un archivo vacío cuenta como {}


def _dump(data: dict) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + chr(10)


def rules_text() -> str:
    body = agents_block().split(START, 1)[1].split(END, 1)[0].strip()
    return body + chr(10)


def antigravity_plugin(root: Path) -> dict[str, str]:
    """Plugin de workspace de Antigravity: hook PreInvocation y reglas.

    El MCP NO va en el plugin: en la prueba real Antigravity 2.0 ejecutó el hook del plugin pero no
    arrancó su mcp_config.json; sí arrancó el de `.agents/mcp_config.json` (ver antigravity_mcp_entry).
    """
    return {
        'plugin.json': _dump({'name': 'agent-memory'}),
        'hooks.json': _dump(ANTIGRAVITY_HOOKS),
        'rules/agent-memory.md': rules_text(),
    }


def antigravity_mcp_entry(root: Path) -> dict:
    return {**ANTIGRAVITY_ENTRY, 'env': {'AGENT_MEMORY_PROJECT': str(Path(root).resolve())}}


def _merge_json(path: Path, top: str, entry: dict, dry: bool, actions: list[str], schema: str | None = None) -> bool:
    data = _load_json(path)
    if schema and '$schema' not in data:
        data['$schema'] = schema
    data.setdefault(top, {})
    data[top]['agent-memory'] = entry
    return _write(path, _dump(data), dry, actions)


def _agents_md(root: Path, dry: bool, actions: list[str]) -> bool:
    path = root / 'AGENTS.md'
    block = agents_block()
    text = path.read_text(encoding='utf-8') if path.exists() else ''
    if START in text and END in text:
        pre, rest = text.split(START, 1)
        post = rest.split(END, 1)[1]
        new = pre + block + post
    else:
        new = (text.rstrip() + '\n\n' if text.strip() else '') + block + '\n'
    return _write(path, new, dry, actions)


def _git(root: Path, *args: str) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run(['git', '-C', str(root), *args], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None


def is_tracked(root: Path, rel: str) -> bool:
    r = _git(root, 'ls-files', '--error-unmatch', '--', rel)
    return bool(r and r.returncode == 0)


def _append_lines(path: Path, lines: list[str], header: str | None, dry: bool, actions: list[str]) -> None:
    text = path.read_text(encoding='utf-8') if path.exists() else ''
    present = set(text.split())
    missing = [ln for ln in lines if ln not in present]
    if not missing:
        return
    chunk = ([header] if header and header not in text else []) + missing
    _write(path, (text.rstrip() + '\n' if text.strip() else '') + '\n'.join(chunk) + '\n', dry, actions)


def _ignore(root: Path, generated: list[str], team: bool, dry: bool, actions: list[str]) -> None:
    if team:
        _append_lines(root / '.gitignore', [DB_IGNORE], None, dry, actions)
        return
    if not (root / '.git').is_dir():
        if generated:
            actions.append('nota: no es un repositorio git; nada que ignorar')
        return
    personal = [DB_IGNORE] + [g for g in generated if not is_tracked(root, g.rstrip('/'))]
    _append_lines(root / '.git' / 'info' / 'exclude', personal, EXCLUDE_HEADER, dry, actions)


def install(agent: str, root: Path, dry_run: bool = False, global_config: bool = False,
            home: Path | None = None, team: bool = False) -> list[str]:
    if agent not in AGENTS:
        raise ValueError(f'agente desconocido: {agent} (opciones: {", ".join(AGENTS)})')
    root = Path(root)
    actions: list[str] = []
    generated: list[str] = []      # rutas relativas que la instalación crea (candidatas a ignorar)
    if agent == 'claude-code':
        return ['ejecuta en una terminal:'] + CLAUDE_STEPS
    if agent == 'codex':
        path = root / '.codex' / 'config.toml'
        text = path.read_text(encoding='utf-8') if path.exists() else ''
        if '[mcp_servers.agent-memory]' not in text:
            if _write(path, (text.rstrip() + '\n\n' if text.strip() else '') + CODEX_TABLE, dry_run, actions):
                generated.append('.codex/config.toml')
        actions.append('nota: Codex solo carga .codex/config.toml en proyectos de confianza')
    elif agent == 'opencode':
        if _merge_json(root / 'opencode.json', 'mcp', OPENCODE_ENTRY, dry_run, actions,
                       schema='https://opencode.ai/config.json'):
            generated.append('opencode.json')
    elif agent == 'antigravity':
        for rel, text in antigravity_plugin(root).items():
            _write(root / ANTIGRAVITY_PLUGIN / rel, text, dry_run, actions)
        generated.append(ANTIGRAVITY_PLUGIN.as_posix() + '/')
        old = root / ANTIGRAVITY_PLUGIN / 'mcp_config.json'          # v0.2/v0.3: el MCP estaba en el plugin
        if old.exists():
            actions.append(f'quitar {old} (el MCP ahora va en {ANTIGRAVITY_MCP.as_posix()})')
            if not dry_run:
                old.unlink()
        if _merge_json(root / ANTIGRAVITY_MCP, 'mcpServers', antigravity_mcp_entry(root), dry_run, actions):
            generated.append(ANTIGRAVITY_MCP.as_posix())
        if global_config:
            gpath = Path(home or Path.home()) / '.gemini' / 'config' / 'mcp_config.json'
            _merge_json(gpath, 'mcpServers', ANTIGRAVITY_ENTRY, dry_run, actions)
            actions.append('nota: la configuración global aplica a todos los proyectos; el servidor elige '
                           'el proyecto por roots o por la carpeta actual')
        _ignore(root, generated, team, dry_run, actions)
        actions.append('reinicia Antigravity y revisa ... > MCP Servers: debe aparecer agent-memory')
        return actions
    if _agents_md(root, dry_run, actions):
        generated.append('AGENTS.md')
    elif not team and is_tracked(root, 'AGENTS.md'):
        actions.append('nota: AGENTS.md está versionado; el bloque de agent-memory aparecerá en git diff '
                       '(usa --equipo si quieres compartirlo)')
    _ignore(root, generated, team, dry_run, actions)
    return actions or ['sin cambios: ya estaba configurado']
