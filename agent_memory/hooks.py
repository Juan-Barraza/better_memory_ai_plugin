"""Manejadores de hooks genéricos (Claude Code hoy; cualquier agente que mande JSON por stdin)."""
from __future__ import annotations

import sys
from datetime import datetime

from memory.config import CHECKPOINT_NUDGE_TURNS, MAX_HOOK_CHARS
from memory.service import MemoryService

from .settings import Settings

ALIASES = {
    'session_id': ('session_id', 'sessionId', 'conversation_id', 'conversationId'),
    'prompt': ('prompt', 'user_prompt', 'input'),
    'assistant': ('last_assistant_message', 'assistant_message'),
    'source': ('source',),
}


def field(payload: dict, name: str, default: str = '') -> str:
    for k in ALIASES[name]:
        v = payload.get(k)
        if isinstance(v, str) and v:
            return v
    return default


def clip(text: str, limit: int = MAX_HOOK_CHARS) -> str:
    if len(text) <= limit:
        return text
    out, size = [], 0
    for line in text.splitlines():
        if size + len(line) + 1 > limit:
            break
        out.append(line)
        size += len(line) + 1
    return '\n'.join(out)


def _recall(svc: MemoryService, settings: Settings, query: str, sid: str, now: datetime) -> str:
    res = svc.recall(query, settings.recall_budget, now, show_history=settings.show_history,
                     session_id=sid if settings.incremental else None, episodes=settings.episodes)
    return res.context_text if res.used_keys else ''


def _turns(svc: MemoryService) -> int:
    return int(svc.store.meta_get('turns_since_checkpoint', '0') or 0)


def handle_hook(event: str, payload: dict, settings: Settings, now: datetime,
                svc: MemoryService | None = None, agent: str = '') -> str:
    try:
        svc = svc or MemoryService(settings.db_path)
        sid = field(payload, 'session_id', 'default')
        if agent:
            svc.store.meta_set(f'last_session:{agent}', f'{sid}|{now.isoformat()}')
        if event == 'session-start':
            if field(payload, 'source') in ('compact', 'clear'):
                svc.reset_session(sid)
            return clip(_recall(svc, settings, '', sid, now))
        if event == 'pre-invocation':
            # Antigravity: antes de cada llamada al modelo. No trae el prompt: se inyecta el hilo
            # y las anclas, y el modo incremental hace que solo salga lo nuevo.
            return clip(_recall(svc, settings, '', sid, now)) if settings.auto_recall else ''
        if event == 'user-prompt':
            prompt = field(payload, 'prompt')
            text = _recall(svc, settings, prompt, sid, now) if (settings.auto_recall and prompt) else ''
            if settings.episodes and prompt:
                svc.ingest('user', prompt, now, session_id=sid, agent=agent)   # después del recall
            n = _turns(svc)
            if n >= CHECKPOINT_NUDGE_TURNS:
                text = (text + '\n' if text else '') + f'nota de memoria: {n} turnos sin checkpoint.'
            return clip(text)
        if event == 'stop':
            msg = field(payload, 'assistant')
            if settings.episodes and msg:
                svc.ingest('assistant', msg, now, session_id=sid, agent=agent)
            if settings.extract_mode == 'api' and _turns(svc) >= CHECKPOINT_NUDGE_TURNS:
                eps = svc.store.session_episodes(sid, 2 * CHECKPOINT_NUDGE_TURNS)
                svc.remember([{'role': e.role, 'content': e.content} for e in eps], now)
                svc.store.meta_set('turns_since_checkpoint', '0')
            return ''
        return ''
    except Exception as e:  # noqa: BLE001 - un hook nunca debe romper al agente
        print(f'agent-memory hook {event}: {type(e).__name__}: {e}', file=sys.stderr)
        return ''
