import json
import tomllib

from agent_memory.install import agents_block, install


def snapshot(root):
    return {p.relative_to(root).as_posix(): p.read_text(encoding='utf-8')
            for p in root.rglob('*') if p.is_file() and not p.name.endswith('.bak')}


def test_each_agent_idempotent(tmp_path):
    for agent in ('codex', 'opencode'):
        root = tmp_path / agent
        root.mkdir()
        install(agent, root)
        first = snapshot(root)
        assert install(agent, root) == ['nota: Codex solo carga .codex/config.toml en proyectos de confianza'] \
            if agent == 'codex' else ['sin cambios: ya estaba configurado']
        assert snapshot(root) == first
        assert 'agent-memory:start' in first['AGENTS.md'] and '.gitignore' not in first   # modo personal
    codex = tomllib.loads((tmp_path / 'codex' / '.codex' / 'config.toml').read_text(encoding='utf-8'))
    assert codex['mcp_servers']['agent-memory']['command'] == 'agent-memory'


def test_antigravity_workspace_plugin(tmp_path):
    root = tmp_path / 'proj'
    root.mkdir()
    old = root / '.agents' / 'plugins' / 'agent-memory' / 'mcp_config.json'     # instalación v0.3
    old.parent.mkdir(parents=True)
    old.write_text('{}', encoding='utf-8')
    install('antigravity', root, home=tmp_path / 'home')
    first = snapshot(root)
    base = '.agents/plugins/agent-memory/'
    assert {base + f for f in ('plugin.json', 'hooks.json', 'rules/agent-memory.md')} <= set(first)
    assert base + 'mcp_config.json' not in first           # el MCP del plugin no lo arranca Antigravity
    mcp = json.loads(first['.agents/mcp_config.json'])['mcpServers']['agent-memory']
    assert mcp['command'] == 'agent-memory' and mcp['env']['AGENT_MEMORY_PROJECT'] == str(root.resolve())
    hooks = json.loads(first[base + 'hooks.json'])['agent-memory']['PreInvocation'][0]
    assert 'hook pre-invocation' in hooks['command']
    assert 'AGENTS.md' not in first                      # las reglas van dentro del plugin
    assert not (tmp_path / 'home').exists()              # sin --global no toca la configuración global
    install('antigravity', root, home=tmp_path / 'home')
    assert snapshot(root) == first


def test_antigravity_global_merges_empty_file(tmp_path):
    gpath = tmp_path / 'home' / '.gemini' / 'config' / 'mcp_config.json'
    gpath.parent.mkdir(parents=True)
    gpath.write_text('', encoding='utf-8')               # Antigravity lo crea vacío
    install('antigravity', tmp_path / 'p', global_config=True, home=tmp_path / 'home')
    assert json.loads(gpath.read_text(encoding='utf-8'))['mcpServers']['agent-memory']['command'] == 'agent-memory'
    gpath.write_text(json.dumps({'mcpServers': {'otro': {'command': 'x'}}}), encoding='utf-8')
    install('antigravity', tmp_path / 'p', global_config=True, home=tmp_path / 'home')
    assert set(json.loads(gpath.read_text(encoding='utf-8'))['mcpServers']) == {'otro', 'agent-memory'}


def git_init(path):
    import subprocess
    subprocess.run(['git', 'init', '-q', str(path)], check=True)


def test_personal_mode_uses_git_exclude(tmp_path):
    root = tmp_path / 'p'
    root.mkdir()
    git_init(root)
    (root / '.gitignore').write_text('node_modules/\n', encoding='utf-8')
    install('opencode', root)
    install('antigravity', root)
    exclude = (root / '.git' / 'info' / 'exclude').read_text(encoding='utf-8').split()
    for item in ('.agent-memory/', 'opencode.json', 'AGENTS.md', '.agents/plugins/agent-memory/',
                 '.agents/mcp_config.json'):
        assert item in exclude, item
    assert (root / '.gitignore').read_text(encoding='utf-8') == 'node_modules/\n'     # no se toca
    before = (root / '.git' / 'info' / 'exclude').read_text(encoding='utf-8')
    install('opencode', root)
    assert (root / '.git' / 'info' / 'exclude').read_text(encoding='utf-8') == before  # idempotente


def test_team_mode_only_ignores_db(tmp_path):
    root = tmp_path / 't'
    root.mkdir()
    git_init(root)
    install('opencode', root, team=True)
    assert (root / '.gitignore').read_text(encoding='utf-8').split() == ['.agent-memory/']
    exclude = root / '.git' / 'info' / 'exclude'
    assert 'opencode.json' not in (exclude.read_text(encoding='utf-8') if exclude.exists() else '')


def test_tracked_agents_md_is_not_hidden(tmp_path):
    import subprocess
    root = tmp_path / 'r'
    root.mkdir()
    git_init(root)
    (root / 'AGENTS.md').write_text('# Reglas del equipo\n', encoding='utf-8')
    subprocess.run(['git', '-C', str(root), 'add', 'AGENTS.md'], check=True)
    acts = install('codex', root)
    assert any('AGENTS.md está versionado' in a for a in acts)
    assert 'AGENTS.md' not in (root / '.git' / 'info' / 'exclude').read_text(encoding='utf-8').split()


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


def test_existing_agent_memory_files_are_hidden_on_rerun(tmp_path):
    # caso real: AGENTS.md y opencode.json de una instalación anterior, más sus .bak, sin ignorar
    from agent_memory.install import OPENCODE_ENTRY
    root = tmp_path / 'g'
    root.mkdir()
    git_init(root)
    (root / 'AGENTS.md').write_text(agents_block() + '\n', encoding='utf-8')
    (root / 'AGENTS.md.bak').write_text('viejo', encoding='utf-8')
    (root / 'opencode.json').write_text(json.dumps({'mcp': {'agent-memory': OPENCODE_ENTRY}}), encoding='utf-8')
    (root / 'opencode.json.bak').write_text('{}', encoding='utf-8')
    install('opencode', root)
    exclude = (root / '.git' / 'info' / 'exclude').read_text(encoding='utf-8').split()
    for item in ('AGENTS.md', 'opencode.json', 'AGENTS.md.bak', 'opencode.json.bak', '.agent-memory/'):
        assert item in exclude, item
    import subprocess
    status = subprocess.run(['git', '-C', str(root), 'status', '--porcelain', '--untracked-files=all'],
                            capture_output=True, text=True).stdout
    assert status.strip() == ''                      # git ya no ve ningún archivo de agent-memory


def test_no_backup_when_file_is_only_ours(tmp_path):
    root = tmp_path / 'b'
    root.mkdir()
    install('opencode', root)
    (root / 'AGENTS.md').write_text(agents_block().replace('memory_recall', 'memory_recall ') + '\n', encoding='utf-8')
    install('opencode', root)                         # actualiza un AGENTS.md que es solo nuestro
    assert not (root / 'AGENTS.md.bak').exists()


def test_project_content_is_not_hidden(tmp_path):
    root = tmp_path / 'c'
    root.mkdir()
    git_init(root)
    (root / 'AGENTS.md').write_text('# Reglas del proyecto\nUsa pnpm.\n', encoding='utf-8')
    acts = install('codex', root)
    exclude = (root / '.git' / 'info' / 'exclude').read_text(encoding='utf-8').split()
    assert 'AGENTS.md' not in exclude and 'AGENTS.md.bak' in exclude
    assert any('AGENTS.md tiene contenido propio' in a for a in acts)


def test_git_visibility_for_doctor(tmp_path):
    from agent_memory.install import git_visibility
    root = tmp_path / 'd'
    root.mkdir()
    git_init(root)
    install('opencode', root)
    (root / 'AGENTS.md.bak').write_text('x', encoding='utf-8')
    states = dict(git_visibility(root))
    assert states['opencode.json'].startswith('ignorado (.git/info/exclude')
    assert states['AGENTS.md.bak'].startswith('VISIBLE')       # aún no se volvió a instalar
    install('opencode', root)
    assert dict(git_visibility(root))['AGENTS.md.bak'].startswith('ignorado')
