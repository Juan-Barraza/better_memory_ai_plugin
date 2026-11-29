from memory.config import CHECKPOINT_NUDGE_TURNS, MAX_HOOK_CHARS
from memory.models import Checkpoint
from memory.service import MemoryService
from agent_memory.hooks import handle_hook
from agent_memory.settings import load_settings
from conftest import D

T = D('2026-03-12T10:00:00')


def setup(tmp_path):
    s = load_settings(env={'AGENT_MEMORY_PROJECT': str(tmp_path), 'AGENT_MEMORY_HOME': str(tmp_path)})
    svc = MemoryService(s.db_path)
    svc.remember_facts([{'subject': 'proyecto', 'attribute': 'gestor_paquetes', 'value': 'pnpm',
                         'content': 'El proyecto usa pnpm', 'keywords': ['pnpm', 'paquetes', 'gestor', 'instalar'],
                         'cardinality': 'single', 'type': 'semantic', 'importance': 6, 'action': 'set',
                         'evidence': ''}], D('2026-03-01'))
    return s, svc


def test_user_prompt_incremental(tmp_path):
    s, svc = setup(tmp_path)
    p = {'session_id': 's1', 'prompt': '¿qué gestor de paquetes usamos?'}
    out = handle_hook('user-prompt', p, s, T, svc, agent='claude-code')
    assert 'pnpm' in out and out.startswith('[memoria')
    assert handle_hook('user-prompt', p, s, T, svc) == ''
    assert svc.store.meta_get('last_session:claude-code').startswith('s1|')


def test_prompt_not_in_own_episodes(tmp_path):
    s, svc = setup(tmp_path)
    p = {'session_id': 's1', 'prompt': 'el reembolso parcial falla con centavos'}
    out = handle_hook('user-prompt', p, s, T, svc)
    assert 'EPISODIOS' not in out
    assert svc.store.count_episodes() == 1


def test_session_start_compact_reinjects(tmp_path):
    s, svc = setup(tmp_path)
    svc.checkpoint(Checkpoint(objetivo='migrar pagos'), D('2026-03-01'))
    a = handle_hook('session-start', {'session_id': 's1', 'source': 'startup'}, s, T, svc)
    assert 'objetivo: migrar pagos' in a
    assert handle_hook('session-start', {'session_id': 's1', 'source': 'resume'}, s, T, svc) == ''
    assert 'objetivo' in handle_hook('session-start', {'session_id': 's1', 'source': 'compact'}, s, T, svc)


def test_nudge(tmp_path):
    s, svc = setup(tmp_path)
    out = ''
    for i in range(CHECKPOINT_NUDGE_TURNS):
        out = handle_hook('user-prompt', {'session_id': 's', 'prompt': f'mensaje número {i} sobre otra cosa'}, s, T, svc)
    assert f'nota de memoria: {CHECKPOINT_NUDGE_TURNS} turnos sin checkpoint.' in out
    svc.checkpoint(Checkpoint(paso_actual='x'), T)
    out = handle_hook('user-prompt', {'session_id': 's', 'prompt': 'otro mensaje más largo'}, s, T, svc)
    assert 'nota de memoria' not in out


def test_stop_and_aliases_and_errors(tmp_path):
    s, svc = setup(tmp_path)
    handle_hook('stop', {'sessionId': 's9', 'last_assistant_message': 'Listo, configuré pnpm en el proyecto'}, s, T, svc)
    assert svc.store.last_episode('s9').role == 'assistant'
    assert 'pnpm' in handle_hook('user-prompt', {'sessionId': 's8', 'user_prompt': 'gestor de paquetes'}, s, T, svc)
    assert handle_hook('evento-raro', {}, s, T, svc) == ''

    class Boom:
        store = None
    assert handle_hook('user-prompt', {'prompt': 'x'}, s, T, Boom()) == ''


def test_output_clipped(tmp_path):
    s, svc = setup(tmp_path)
    s.recall_budget = 2000
    for i in range(60):
        svc.remember_facts([{'subject': 'proyecto', 'attribute': f'regla_{i}', 'value': str(i),
                             'content': f'Regla larga número {i} sobre pnpm ' + 'x' * 150, 'keywords': ['pnpm'],
                             'cardinality': 'single', 'type': 'semantic', 'importance': 6, 'action': 'set',
                             'evidence': ''}], D('2026-03-01'))
    out = handle_hook('user-prompt', {'session_id': 'z', 'prompt': 'pnpm'}, s, T, svc)
    assert 0 < len(out) <= MAX_HOOK_CHARS


def test_pre_invocation_injects_thread_once(tmp_path):
    s, svc = setup(tmp_path)
    svc.checkpoint(Checkpoint(objetivo='migrar pagos'), D('2026-03-01'))
    p = {'conversationId': 'c1', 'workspacePaths': [str(tmp_path)], 'invocationNum': 1}
    assert 'objetivo: migrar pagos' in handle_hook('pre-invocation', p, s, T, svc, agent='antigravity')
    assert handle_hook('pre-invocation', {**p, 'invocationNum': 2}, s, T, svc) == ''
    svc.checkpoint(Checkpoint(paso_actual='probar reembolsos'), T)
    out = handle_hook('pre-invocation', {**p, 'invocationNum': 3}, s, T, svc)
    assert 'paso: probar reembolsos' in out and 'objetivo' not in out


def test_pre_compact_instructions(tmp_path):
    s, svc = setup(tmp_path)
    out = handle_hook('pre-compact', {'session_id': 's'}, s, T, svc)
    assert 'agent-memory' in out and 'no repitas decisiones' in out


def test_long_session_note_by_turns(tmp_path):
    from memory.config import LONG_SESSION_TURNS
    s, svc = setup(tmp_path)
    huge = tmp_path / 't.jsonl'
    huge.write_bytes(b'x' * 50_000_000)                        # el tamaño del transcript ya no cuenta
    outs = []
    for i in range(LONG_SESSION_TURNS):
        svc.store.meta_set('turns_since_checkpoint', '0')       # hilo guardado
        outs.append(handle_hook('user-prompt', {'session_id': 's', 'prompt': f'mensaje {i} sin relación',
                                                'transcript_path': str(huge)}, s, T, svc))
    assert not any('limpiar la sesión' in o for o in outs[:-1])
    assert f'ya lleva {LONG_SESSION_TURNS} turnos' in outs[-1]
    svc.store.meta_set('turns_since_checkpoint', '0')
    assert 'limpiar la sesión' not in handle_hook('user-prompt', {'session_id': 's', 'prompt': 'otro más'}, s, T, svc)
    handle_hook('session-start', {'session_id': 's', 'source': 'compact'}, s, T, svc)   # compactar reinicia
    from agent_memory.hooks import session_turns
    assert session_turns(svc, 's') == 0
