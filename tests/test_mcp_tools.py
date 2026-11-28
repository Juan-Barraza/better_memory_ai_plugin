from agent_memory.mcp_server import (DESC_CHECKPOINT, DESC_INSPECT, DESC_RECALL, DESC_REMEMBER, ServerState,
                                     build_server, tool_checkpoint, tool_inspect, tool_recall, tool_remember)
from agent_memory.settings import load_settings
from memory.service import MemoryService
from conftest import D

T = D('2026-03-12T10:00:00')


def state(tmp_path, **over):
    s = load_settings(env={'AGENT_MEMORY_PROJECT': str(tmp_path), 'AGENT_MEMORY_HOME': str(tmp_path)})
    for k, v in over.items():
        setattr(s, k, v)
    return ServerState(MemoryService(s.db_path), s, 'mcp-test', 'codex')


FACT = {'subject': 'proyecto', 'attribute': 'gestor_paquetes', 'value': 'pnpm', 'content': 'El proyecto usa pnpm',
        'keywords': ['pnpm'], 'cardinality': 'single', 'type': 'semantic', 'importance': 6, 'action': 'set',
        'evidence': 'usamos pnpm'}


def test_checkpoint_then_recall_incremental(tmp_path):
    st = state(tmp_path)
    assert tool_checkpoint(st, T, objetivo='migrar pagos').startswith('ok: 1 ADD')
    out = tool_recall(st, T, '')
    assert 'objetivo: migrar pagos' in out
    assert tool_recall(st, T, '') == '(sin novedades en la memoria)'


def test_remember(tmp_path):
    st = state(tmp_path)
    assert tool_remember(st, T, [FACT]) == 'ok: 1 ADD'
    bad = dict(FACT)
    bad.pop('value')
    assert 'descartados: campo_invalido' in tool_remember(st, T, [bad])
    st.settings.extract_mode = 'api'
    assert tool_remember(st, T, [FACT]).startswith('error:')


def test_inspect_with_query(tmp_path):
    st = state(tmp_path)
    tool_checkpoint(st, T, objetivo='migrar pagos a v2')
    out = tool_inspect(st, T, query='pagos')
    assert 'm1 vigente hilo [selected] | Objetivo: migrar pagos a v2' in out and 'total:' in out


def test_errors_become_text(tmp_path):
    st = state(tmp_path)

    class Broken:
        def recall(self, *a, **k):
            raise RuntimeError('db rota')
        store = None
    st.svc = Broken()
    assert tool_recall(st, T, 'x').startswith('error:')
    assert tool_inspect(st, T, fecha='no-es-fecha').startswith('error:')


def test_descriptions_short():
    assert sum(len(d.split()) for d in (DESC_RECALL, DESC_CHECKPOINT, DESC_REMEMBER, DESC_INSPECT)) < 120


def test_shares_hook_session(tmp_path):
    st = state(tmp_path)
    st.svc.store.meta_set('last_session:codex', f'hook-1|{T.isoformat()}')
    tool_checkpoint(st, T, objetivo='x')
    tool_recall(st, T, '')
    assert st.svc.store.injected_keys('hook-1') and not st.svc.store.injected_keys('mcp-test')


def test_server_builds_with_four_tools(tmp_path):
    import asyncio
    server = build_server(state(tmp_path))
    tools = asyncio.run(server.list_tools())
    assert sorted(t.name for t in tools) == ['memory_checkpoint', 'memory_inspect', 'memory_recall', 'memory_remember']
