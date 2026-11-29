"""Constantes y utilidades compartidas (ver docs/agent/shared.md)."""
from __future__ import annotations

import math
import re
import unicodedata

ANSWER_MODEL = 'claude-haiku-5-5'
EXTRACT_MODEL = 'claude-haiku-5-5'
THINKING = {'type': 'disabled'}
MAX_ANSWER_TOKENS = 150
BUDGETS = [150, 400]
DEFAULT_RECALL_BUDGET = 400
THREAD_BUDGET = 150
THREAD_SUBJECT = 'hilo'
RETRACTED_PREFIX = 'ya no'
PIN_IMPORTANCE = 9
LAMBDA = {'semantic': 0.01, 'procedural': 0.02, 'episodic': 0.05}
ARCHIVE_THRESHOLD = 0.15
W_REL, W_REC, W_IMP = 0.5, 0.2, 0.3
HALF_LIFE_DAYS = 30
MIN_REL = 0.2
MIN_REL_EPISODE = 0.3
MAX_PINNED = 5
MAX_CANDIDATES = 50
MAX_EPISODES = 3
MAX_EPISODE_CHARS = 400
CHECKPOINT_NUDGE_TURNS = 8
LONG_SESSION_TURNS = 40         # prompts desde la última compactación: se avisa que limpiar la sesión no pierde el hilo
MAX_HOOK_CHARS = 9000

THREAD_ATTRS = {'objetivo': 'single', 'paso_actual': 'single', 'decision': 'multi', 'pendiente': 'multi'}

_NON_ALNUM = re.compile(r'[^a-z0-9]+')


def norm(text: str | None) -> str:
    """Minúsculas, sin tildes, solo letras y números, espacios colapsados."""
    if not text:
        return ''
    t = str(text).lower()
    if not t.isascii():
        # NFD separa la tilde de la letra; lo no ASCII (tildes, emojis) se descarta,
        # igual que haría la regex de abajo, pero mucho más rápido.
        t = unicodedata.normalize('NFD', t).encode('ascii', 'ignore').decode('ascii')
    return ' '.join(_NON_ALNUM.sub(' ', t).split())


def est_tokens(text: str | None) -> int:
    return max(1, math.ceil(len(text or '') / 4))


def is_retraction(value: str | None) -> bool:
    return norm(value).startswith(norm(RETRACTED_PREFIX) + ' ')


def thread_cardinality(attribute: str) -> str | None:
    """Cardinalidad de un atributo del hilo, o None si no es válido."""
    if attribute in THREAD_ATTRS:
        return THREAD_ATTRS[attribute]
    if attribute.startswith('decision_') and len(attribute) > len('decision_'):
        return 'single'
    return None
