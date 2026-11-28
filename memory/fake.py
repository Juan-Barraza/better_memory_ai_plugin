"""Dobles de prueba: núcleo sin API (ver m10)."""
from __future__ import annotations

from .models import Fact


class FakeLLM:
    def __init__(self, tool_outputs=None, answers=None, fail_with=None):
        self.tool_outputs = list(tool_outputs or [])
        self.answers = list(answers or ['No lo sé.'])
        self.fail_with = fail_with
        self.calls = 0
        self.requests: list[tuple[str, str]] = []
        self.stats = {'calls': 0, 'cache_hits': 0, 'input_tokens': 0, 'output_tokens': 0}
        self._a = 0
        self._t = 0

    def _hit(self, system, user):
        self.calls += 1
        self.stats['calls'] += 1
        self.requests.append((system, user))
        if self.fail_with is not None:
            raise self.fail_with

    def complete(self, system, user, model=None, max_tokens=150):
        self._hit(system, user)
        ans = self.answers[min(self._a, len(self.answers) - 1)]
        self._a += 1
        return ans(system, user) if callable(ans) else ans

    def call_tool(self, system, user, model=None, tool=None, max_tokens=1500):
        self._hit(system, user)
        if not self.tool_outputs:
            return {'facts': []}
        out = self.tool_outputs[min(self._t, len(self.tool_outputs) - 1)]
        self._t += 1
        return out


class FakeExtractor:
    """Misma interfaz que Extractor; entrega una lista de hechos por llamada."""

    def __init__(self, facts_by_session: list[list[Fact]]):
        self.facts_by_session = list(facts_by_session)
        self.received: list[tuple] = []
        self._i = 0

    def extract(self, messages, existing_slots, session_time):
        self.received.append((messages, existing_slots, session_time))
        if self._i < len(self.facts_by_session):
            out = self.facts_by_session[self._i]
            self._i += 1
            return list(out), []
        return [], []
