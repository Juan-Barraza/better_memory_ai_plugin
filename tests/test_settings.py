from agent_memory.settings import find_project_root, load_settings


def test_budget_clip_and_precedence(tmp_path):
    env = {'AGENT_MEMORY_PROJECT': str(tmp_path), 'AGENT_MEMORY_HOME': str(tmp_path / 'home'),
           'AGENT_MEMORY_RECALL_BUDGET': '5000'}
    assert load_settings(env=env).recall_budget == 2000
    env = {'AGENT_MEMORY_PROJECT': str(tmp_path), 'AGENT_MEMORY_HOME': str(tmp_path / 'home'),
           'CLAUDE_PLUGIN_OPTION_RECALL_BUDGET': '300'}
    assert load_settings(env=env).recall_budget == 300
    env['AGENT_MEMORY_RECALL_BUDGET'] = '250'
    assert load_settings(env=env).recall_budget == 250


def test_project_toml(tmp_path):
    (tmp_path / 'agent-memory.toml').write_text(
        '[memory]\nrecall_budget = 120\nincremental = false\n[extract]\nmode = "api"\n', encoding='utf-8')
    s = load_settings(env={'AGENT_MEMORY_PROJECT': str(tmp_path), 'AGENT_MEMORY_HOME': str(tmp_path / 'h')})
    assert s.recall_budget == 120 and s.incremental is False and s.extract_mode == 'api'
    assert s.db_path == tmp_path / '.agent-memory' / 'memory.db'


def test_root_walks_up(tmp_path):
    (tmp_path / '.git').mkdir()
    deep = tmp_path / 'a' / 'b'
    deep.mkdir(parents=True)
    assert find_project_root(deep) == tmp_path.resolve()


def test_global_scope_and_db_override(tmp_path):
    home = tmp_path / 'home'
    s = load_settings(env={'AGENT_MEMORY_PROJECT': str(tmp_path), 'AGENT_MEMORY_HOME': str(home),
                           'AGENT_MEMORY_SCOPE': 'global'})
    assert s.db_path == home / '.agent-memory' / 'global.db'
    s = load_settings(env={'AGENT_MEMORY_PROJECT': str(tmp_path), 'AGENT_MEMORY_DB': str(tmp_path / 'x.db')})
    assert s.db_path == tmp_path / 'x.db'


def test_bad_values(tmp_path, capsys):
    s = load_settings(env={'AGENT_MEMORY_PROJECT': str(tmp_path), 'AGENT_MEMORY_HOME': str(tmp_path),
                           'AGENT_MEMORY_RECALL_BUDGET': 'mucho', 'AGENT_MEMORY_EPISODES': 'NO',
                           'AGENT_MEMORY_AUTO_RECALL': 'Si'})
    assert s.recall_budget == 400 and s.episodes is False and s.auto_recall is True
    assert 'inválido' in capsys.readouterr().err


def test_missing_fixed_project_is_ignored(tmp_path):
    s = load_settings(cwd=tmp_path, env={'AGENT_MEMORY_PROJECT': str(tmp_path / 'no-existe'),
                                          'AGENT_MEMORY_HOME': str(tmp_path)})
    assert s.project_root == tmp_path.resolve()


def test_update_routes_to_hot_update_when_not_editable(monkeypatch):
    import agent_memory.update as up
    monkeypatch.setattr(up, 'is_editable', lambda: False)
    calls = []
    monkeypatch.setattr(up, 'hot_update', lambda source, check_only: calls.append((source, check_only)) or (0, ['ok']))
    assert up.update(check_only=True) == (0, ['ok'])
    assert calls == [(up.DEFAULT_SOURCE, True)]


def test_perfil_ahorro_cli(tmp_path, monkeypatch, capsys):
    from agent_memory.cli import main
    monkeypatch.setenv('AGENT_MEMORY_DB', str(tmp_path / 'm.db'))
    assert main(['perfil', 'ahorro']) == 0
    assert main(['perfil', 'ahorro']) == 0                        # idempotente: refuerza, no duplica
    from memory.service import MemoryService
    rules = [r for r in MemoryService(tmp_path / 'm.db').store.all() if r.attribute == 'regla' and r.valid_until is None]
    assert len(rules) == 3 and all(r.pinned for r in rules)
    assert main(['perfil', 'ahorro', '--quitar']) == 0
    assert not [r for r in MemoryService(tmp_path / 'm.db').store.all()
                if r.attribute == 'regla' and r.valid_until is None]
