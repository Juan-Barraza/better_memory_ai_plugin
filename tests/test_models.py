import sys

from memory.config import est_tokens, is_retraction, norm
from memory.models import Checkpoint, Episode, Fact, MemoryRecord, RecallResult, WriteEvent
from conftest import D


def test_norm():
    assert norm('¿Dónde vive Ñandú?') == 'donde vive nandu'
    assert norm('') == ''
    assert norm(None) == ''


def test_est_tokens():
    assert est_tokens('') == 1
    assert est_tokens('a' * 8) == 2


def test_is_retraction():
    assert is_retraction('Ya no fuma')
    assert not is_retraction('yanomami')
    assert not is_retraction('fuma')


def test_dataclasses():
    Fact('usuario', 'a', 'v', 'c', [], 'single', 'semantic', 5)
    MemoryRecord(1, 'u', 'a', 'v', 'c', '', 'single', 'semantic', 5, False, D('2026-01-01'), None, 'active',
                 D('2026-01-01'), 0, '')
    Episode(1, 's', 'x', 'user', 'hola', D('2026-01-01'))
    WriteEvent('ADD', 1, '')
    RecallResult('', 0, [], [], 0.0)
    cp = Checkpoint()
    assert cp.decisiones == [] and cp.pendientes == [] and cp.resueltos == []


def test_import_memory_does_not_load_sdks():
    for mod in [m for m in list(sys.modules) if m.startswith(('anthropic', 'mcp'))]:
        sys.modules.pop(mod)
    import importlib
    import memory.service
    importlib.reload(memory.service)
    assert 'anthropic' not in sys.modules
    assert 'mcp' not in sys.modules
