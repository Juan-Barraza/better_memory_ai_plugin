"""Episodios: fragmentos de conversación, sin LLM (ver m16)."""
from __future__ import annotations

import re

from .config import MAX_EPISODE_CHARS, norm

_CODE = re.compile(r'```.*?```', re.DOTALL)
MIN_USEFUL = 12


def clean_episode(content: str | None) -> str | None:
    if not content:
        return None
    text = _CODE.sub(lambda m: '[código omitido]' if len(m.group(0)) > 200 else m.group(0), str(content))
    text = ' '.join(text.split())
    if len(norm(text)) < MIN_USEFUL:
        return None
    if len(text) > MAX_EPISODE_CHARS:
        text = text[:MAX_EPISODE_CHARS].rstrip() + '…'
    return text
