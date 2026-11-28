import json
import tomllib

from agent_memory.install import agents_block, install


def snapshot(root):
    return {p.relative_to(root).as_posix(): p.read_text(encoding='utf-8')
            for p in root.rglob('*') if p.is_file() and not p.name.endswith('.bak')}


def test_each_agent_idempotent(tmp_path):
    for agent in ('codex', 'opencode', 'antigravity'):
        root = tmp_path / agent
        root.mkdir()
        install(agent, root)
        first = snapshot(root)
        assert install(agent, root) == ['nota: Codex solo carga .codex/config.toml en proyectos de confianza'] \
            if agent == 'codex' else ['sin cambios: ya estaba configurado']
        assert snapshot(root) == first
        assert 'agent-memory:start' in first['AGENTS.md'] and '.agent-memory/' in first['.gitignore']
    codex = tomllib.loads((tmp_path / 'codex' / '.codex' / 'config.toml').read_text(encoding='utf-8'))
    assert codex['mcp_servers']['agent-memory']['command'] == 'agent-memory'


def test_preserves_existing(tmp_path):
    (tmp_path / 'opencode.json').write_text(json.dumps({'model': 'x', 'mcp': {'otro': {'type': 'local'}}}),
                                           encoding='utf-8')
    (tmp_path / 'AGENTS.md').write_text('# Mis reglas\nNo borrar.\n', encoding='utf-8')
    install('opencode', tmp_path)
    data = json.loads((tmp_path / 'opencode.json').read_text(encoding='utf-8'))
    assert data['model'] == 'x' and 'otro' in data['mcp'] and 'agent-memory' in data['mcp']
    text = (tmp_path / 'AGENTS.md').read_text(encoding='utf-8')
    assert text.startswith('# Mis reglas\nNo borrar.') and agents_block() in text
    assert (tmp_path / 'opencode.json.bak').exists()


def test_dry_run_and_claude(tmp_path):
    acts = install('antigravity', tmp_path, dry_run=True)
    assert acts and not (tmp_path / '.agents').exists()
    assert any('claude plugin install' in a for a in install('claude-code', tmp_path))
