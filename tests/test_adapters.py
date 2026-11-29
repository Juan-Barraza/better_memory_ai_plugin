import json
import tomllib
from pathlib import Path

from agent_memory.install import ANTIGRAVITY_ENTRY, CODEX_TABLE, OPENCODE_ENTRY, agents_block, antigravity_plugin

ROOT = Path(__file__).resolve().parents[1]
AD = ROOT / 'adapters'


def load(p):
    return json.loads((ROOT / p).read_text(encoding='utf-8'))


def test_marketplace_and_plugin_names_match():
    mk = load('.claude-plugin/marketplace.json')
    plugin = load('adapters/claude-code/.claude-plugin/plugin.json')
    assert {'name', 'owner', 'plugins'} <= set(mk)
    entry = mk['plugins'][0]
    assert entry['name'] == plugin['name'] == 'agent-memory'
    assert (ROOT / entry['source'] / '.claude-plugin' / 'plugin.json').exists()


def test_user_config_schema():
    allowed = {'type', 'title', 'description', 'required', 'default', 'options', 'multiple', 'sensitive', 'min', 'max'}
    for key, opt in load('adapters/claude-code/.claude-plugin/plugin.json')['userConfig'].items():
        assert key.isidentifier()
        assert set(opt) <= allowed and {'type', 'title', 'description'} <= set(opt)
        assert opt['type'] in {'string', 'number', 'boolean', 'directory', 'file'}


def test_hooks_exec_form():
    hooks = load('adapters/claude-code/hooks/hooks.json')['hooks']
    assert set(hooks) == {'SessionStart', 'UserPromptSubmit', 'PreCompact', 'Stop'}
    for groups in hooks.values():
        for g in groups:
            for h in g['hooks']:
                assert h['type'] == 'command' and h['command'] == 'agent-memory' and h['args'][0] == 'hook'


def test_other_agents_examples_match_installer():
    assert tomllib.loads((AD / 'codex' / 'config.toml').read_text(encoding='utf-8')) == tomllib.loads(CODEX_TABLE)
    assert load('adapters/opencode/opencode.json')['mcp']['agent-memory'] == OPENCODE_ENTRY
    assert load('adapters/antigravity/global_mcp_config.json')['mcpServers']['agent-memory'] == ANTIGRAVITY_ENTRY


def test_antigravity_plugin_example_matches_installer(tmp_path):
    expected = antigravity_plugin(tmp_path)
    for rel, text in expected.items():
        example = (AD / 'antigravity' / 'plugin' / rel).read_text(encoding='utf-8')
        if rel == 'mcp_config.json':               # la ruta absoluta cambia por máquina
            a, b = json.loads(example), json.loads(text)
            for d in (a, b):
                d['mcpServers']['agent-memory'].pop('env')
            assert a == b
        else:
            assert example == text, rel


def test_agents_block():
    text = (AD / 'AGENTS_BLOCK.md').read_text(encoding='utf-8').strip()
    assert text == agents_block()
    body = text.split('<!-- agent-memory:start -->')[1].split('<!-- agent-memory:end -->')[0]
    assert len(body.split()) < 120


def test_skills_frontmatter():
    for name in ('memory', 'inspect'):
        text = (AD / 'claude-code' / 'skills' / name / 'SKILL.md').read_text(encoding='utf-8')
        assert text.startswith('---\n') and f'name: {name}' in text and 'description:' in text


def test_opencode_uses_legacy_protocol():
    # OpenCode rechaza la conexión si sondea con 2026-07-28 y luego manda initialize (visto en su log)
    assert load('adapters/opencode/opencode.json')['mcp']['agent-memory']['protocol'] == 'legacy'
