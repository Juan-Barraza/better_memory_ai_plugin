"""Manejadores de hooks genéricos (Claude Code hoy; cualquier agente que mande JSON por stdin)."""
from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

from memory.config import CHECKPOINT_NUDGE_TURNS, LONG_SESSION_TOKENS, MAX_HOOK_CHARS
from memory.service import MemoryService

from .settings import Settings

ALIASES = {
    'session_id': ('session_id', 'sessionId', 'conversation_id', 'conversationId'),
    'prompt': ('prompt', 'user_prompt', 'input'),
    'assistant': ('last_assistant_message', 'assistant_message'),
    'source': ('source',),
    'transcript': ('transcript_path', 'transcriptPath'),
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


COMPACT_INSTRUCTIONS = (
    'Instrucciones para el resumen: no repitas decisiones, pendientes, reglas ni recetas del proyecto; '
    'ya están guardados en agent-memory y se reinyectan después de compactar. Resume solo el trabajo en curso, '
    'los archivos tocados y los hallazgos que todavía no se guardaron.')


def transcript_tokens(payload: dict) -> int:
    """Tamaño aproximado de la conversación según el archivo de transcript (bytes / 5: el JSONL infla)."""
    path = field(payload, 'transcript')
    try:
        return Path(path).stat().st_size // 5 if path else 0
    except OSError:
        return 0


def long_session_note(svc: MemoryService, payload: dict, sid: str) -> str:
    """Avisa UNA vez por cada umbral cruzado que limpiar la sesión no pierde el hilo (si está guardado)."""
    tokens = transcript_tokens(payload)
    level = tokens // LONG_SESSION_TOKENS
    if level < 1 or _turns(svc) >= CHECKPOINT_NUDGE_TURNS:
        return ''
    key = f'long_note:{sid}'
    if int(svc.store.meta_get(key, '0') or 0) >= level:
        return ''
    svc.store.meta_set(key, str(level))
    return (f'nota de memoria: la conversación ronda {tokens // 1000} mil tokens y el hilo está guardado; '
            'limpiar la sesión no pierde el contexto.')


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
            text = _recall(svc, settings, '', sid, now) if settings.auto_recall else ''
            note = long_session_note(svc, payload, sid)
            return clip('\n'.join(x for x in (text, note) if x))
        if event == 'pre-compact':
            # Claude Code: el texto de este hook se usa como instrucciones del resumen
            return COMPACT_INSTRUCTIONS
        if event == 'user-prompt':
            prompt = field(payload, 'prompt')
            text = _recall(svc, settings, prompt, sid, now) if (settings.auto_recall and prompt) else ''
            if settings.episodes and prompt:
                svc.ingest('user', prompt, now, session_id=sid, agent=agent)   # después del recall
            n = _turns(svc)
            if n >= CHECKPOINT_NUDGE_TURNS:
                text = (text + '\n' if text else '') + f'nota de memoria: {n} turnos sin checkpoint.'
            note = long_session_note(svc, payload, sid)
            if note:
                text = (text + '\n' if text else '') + note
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
