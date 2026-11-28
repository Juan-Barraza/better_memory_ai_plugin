"""Adaptador LLM: única salida hacia la API de Anthropic (ver m03).

Solo lo usan el modo api y el benchmark. No envía `temperature` (Haiku 5.5 lo rechaza)
y apaga el pensamiento para que no consuma `max_tokens`.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

from .config import THINKING

TIMEOUT_S = 30
BACKOFF = (1, 2, 4)


class LLMError(Exception):
    """Fallo de la API con mensaje claro y sin secretos."""


def _sleep(seconds: float) -> None:      # parcheable en pruebas
    time.sleep(seconds)


def _scrub(msg: str) -> str:
    key = os.environ.get('ANTHROPIC_API_KEY')
    return msg.replace(key, '***') if key else msg


def _retryable(e: Exception) -> bool:
    name = type(e).__name__
    if name in ('APITimeoutError', 'APIConnectionError') or isinstance(e, TimeoutError):
        return True
    status = getattr(e, 'status_code', None)
    return status == 429 or (isinstance(status, int) and status >= 500)


class LLM:
    def __init__(self, cache_dir: str | Path = '.cache/llm', use_cache: bool = True, client=None):
        self.cache_dir = Path(cache_dir)
        self.use_cache = use_cache
        self._client = client
        self.stats = {'calls': 0, 'cache_hits': 0, 'input_tokens': 0, 'output_tokens': 0}

    # --- cliente perezoso ----------------------------------------------------
    def client(self):
        if self._client is None:
            try:
                from dotenv import load_dotenv
                load_dotenv()
            except Exception:
                pass
            if not os.environ.get('ANTHROPIC_API_KEY'):
                raise LLMError('falta ANTHROPIC_API_KEY (solo se necesita en modo api o benchmark)')
            import anthropic
            self._client = anthropic.Anthropic(timeout=TIMEOUT_S, max_retries=0)
        return self._client

    # --- caché -------------------------------------------------------------
    def _key(self, **parts) -> str:
        raw = json.dumps({**parts, 'thinking': THINKING}, ensure_ascii=False, sort_keys=True)
        return hashlib.sha256(raw.encode('utf-8')).hexdigest()

    def _cache_get(self, key: str):
        if not self.use_cache:
            return None
        p = self.cache_dir / f'{key}.json'
        if p.exists():
            try:
                return json.loads(p.read_text(encoding='utf-8'))
            except Exception:
                return None
        return None

    def _cache_put(self, key: str, value) -> None:
        if not self.use_cache:
            return
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        (self.cache_dir / f'{key}.json').write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')

    # --- llamada con reintentos -----------------------------------------------
    def _create(self, **kwargs):
        last = None
        for attempt in range(len(BACKOFF) + 1):
            try:
                self.stats['calls'] += 1
                resp = self.client().messages.create(**kwargs)
                usage = getattr(resp, 'usage', None)
                if usage is not None:
                    self.stats['input_tokens'] += getattr(usage, 'input_tokens', 0) or 0
                    self.stats['output_tokens'] += getattr(usage, 'output_tokens', 0) or 0
                return resp
            except LLMError:
                raise
            except Exception as e:  # noqa: BLE001 - se clasifica abajo
                last = e
                if not _retryable(e) or attempt == len(BACKOFF):
                    break
                _sleep(BACKOFF[attempt])
        status = getattr(last, 'status_code', None)
        detail = f'{type(last).__name__}' + (f' {status}' if status else '') + f': {last}'
        raise LLMError(_scrub(detail)[:300])

    def complete(self, system: str, user: str, model: str, max_tokens: int = 150) -> str:
        key = self._key(kind='complete', model=model, system=system, user=user, max_tokens=max_tokens)
        hit = self._cache_get(key)
        if hit is not None:
            self.stats['cache_hits'] += 1
            return hit['text']
        resp = self._create(model=model, max_tokens=max_tokens, system=system, thinking=THINKING,
                            messages=[{'role': 'user', 'content': user}])
        text = ''.join(getattr(b, 'text', '') for b in resp.content if getattr(b, 'type', '') == 'text').strip()
        if not text:
            raise LLMError(f'respuesta_vacia: {getattr(resp, "stop_reason", "?")}')
        self._cache_put(key, {'text': text})
        return text

    def call_tool(self, system: str, user: str, model: str, tool: dict, max_tokens: int = 1500) -> dict:
        key = self._key(kind='tool', model=model, system=system, user=user, tool=tool, max_tokens=max_tokens)
        hit = self._cache_get(key)
        if hit is not None:
            self.stats['cache_hits'] += 1
            return hit['input']
        resp = self._create(model=model, max_tokens=max_tokens, system=system, thinking=THINKING,
                            tools=[tool], tool_choice={'type': 'tool', 'name': tool['name']},
                            messages=[{'role': 'user', 'content': user}])
        for b in resp.content:
            if getattr(b, 'type', '') == 'tool_use':
                data = b.input if isinstance(b.input, dict) else json.loads(b.input)
                self._cache_put(key, {'input': data})
                return data
        raise LLMError(f'sin bloque tool_use (stop_reason={getattr(resp, "stop_reason", "?")})')
