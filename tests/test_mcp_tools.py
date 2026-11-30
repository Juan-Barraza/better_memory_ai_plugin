import asyncio
from types import SimpleNamespace

from agent_memory.mcp_server import (DESC_CHECKPOINT, DESC_FORGET, DESC_INSPECT, DESC_RECALL, DESC_REMEMBER,
                                     ServerState, build_server, ensure_project, tool_checkpoint, tool_forget,
                                     tool_inspect, tool_recall, tool_remember, uri_to_path)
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
    assert sum(len(d.split()) for d in (DESC_RECALL, DESC_CHECKPOINT, DESC_REMEMBER, DESC_INSPECT, DESC_FORGET)) < 120


def test_shares_hook_session(tmp_path):
    st = state(tmp_path)
    st.svc.store.meta_set('last_session:codex', f'hook-1|{T.isoformat()}')
    tool_checkpoint(st, T, objetivo='x')
    tool_recall(st, T, '')
    assert st.svc.store.injected_keys('hook-1') and not st.svc.store.injected_keys('mcp-test')


def test_server_builds_with_five_tools(tmp_path):
    server = build_server(state(tmp_path))
    tools = asyncio.run(server.list_tools())
    assert sorted(t.name for t in tools) == ['memory_checkpoint', 'memory_forget', 'memory_inspect', 'memory_recall',
                                             'memory_remember']
    schema = {t.name: getattr(t, 'input_schema', None) or getattr(t, 'inputSchema') for t in tools}
    assert 'ctx' not in schema['memory_recall'].get('properties', {})
    assert 'reglas' in schema['memory_checkpoint']['properties']


def test_forget(tmp_path):
    st = state(tmp_path)
    tool_checkpoint(st, T, objetivo='x', decisiones=['usar algo raro'])
    assert tool_forget(st, T, 'm2').startswith('ok: m2 cerrado')
    assert tool_forget(st, T, 'M2').startswith('error: m2 ya_cerrado')
    assert tool_forget(st, T, 'm99').startswith('error: m99 no_existe')
    assert tool_forget(st, T, 'e1').startswith('error: clave inválida')
    assert 'usar algo raro' not in tool_recall(st, T, 'algo raro')


def test_checkpoint_with_rules_is_pinned(tmp_path):
    st = state(tmp_path)
    tool_checkpoint(st, T, reglas=['nunca borrar datos sin confirmación'])
    assert '🔒' in tool_inspect(st, T)


def test_uri_to_path(tmp_path):
    assert uri_to_path(tmp_path.as_uri()) == tmp_path
    assert uri_to_path('https://x.com/a') is None


class FakeSession:
    def __init__(self, uris):
        self.uris = uris
        self.calls = 0

    async def list_roots(self):
        self.calls += 1
        return SimpleNamespace(roots=[SimpleNamespace(uri=u) for u in self.uris])


def test_roots_selects_project(tmp_path, monkeypatch):
    for k in ('AGENT_MEMORY_PROJECT', 'AGENT_MEMORY_DB', 'CLAUDE_PROJECT_DIR'):
        monkeypatch.delenv(k, raising=False)
    proj = tmp_path / 'proj'
    (proj / '.git').mkdir(parents=True)
    st = state(tmp_path / 'otro')
    sess = FakeSession([proj.as_uri()])
    ctx = SimpleNamespace(client_capabilities=SimpleNamespace(roots=object()), session=sess)
    asyncio.run(ensure_project(st, ctx))
    assert st.settings.db_path == proj.resolve() / '.agent-memory' / 'memory.db'
    asyncio.run(ensure_project(st, ctx))
    assert sess.calls == 1                                 # solo se pregunta una vez


def test_roots_skipped_when_env_fixed_or_unsupported(tmp_path, monkeypatch):
    st = state(tmp_path)
    before = st.settings.db_path
    ctx = SimpleNamespace(client_capabilities=SimpleNamespace(roots=None), session=FakeSession(['file:///x']))
    for k in ('AGENT_MEMORY_PROJECT', 'AGENT_MEMORY_DB', 'CLAUDE_PROJECT_DIR'):
        monkeypatch.delenv(k, raising=False)
    asyncio.run(ensure_project(st, ctx))
    assert st.settings.db_path == before and ctx.session.calls == 0
    st2 = state(tmp_path)
    monkeypatch.setenv('AGENT_MEMORY_DB', str(tmp_path / 'fijo.db'))
    ctx2 = SimpleNamespace(client_capabilities=SimpleNamespace(roots=object()), session=FakeSession(['file:///x']))
    asyncio.run(ensure_project(st2, ctx2))
    assert ctx2.session.calls == 0


def test_checkpoint_avisa_paso_viejo(tmp_path):
    st = state(tmp_path)
    tool_checkpoint(st, T, objetivo='presupuestos', paso_actual='alerta al 80%; 41 tests')
    out = tool_checkpoint(st, T, decisiones=['umbral: 90%'])
    assert 'aviso: paso_actual sigue siendo «alerta al 80%; 41 tests»' in out
    out = tool_checkpoint(st, T, paso_actual='alerta al 90%; 42 tests', decisiones=['umbral: 95%'])
    assert 'aviso' not in out
    assert 'aviso' not in tool_checkpoint(st, T, recetas=['pruebas: python -m pytest -q'])
