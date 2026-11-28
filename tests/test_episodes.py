from memory.config import MAX_EPISODE_CHARS
from memory.episodes import clean_episode
from memory.service import MemoryService
from conftest import D


def test_clean():
    assert clean_episode('ok') is None
    assert clean_episode('') is None
    long = clean_episode('palabra ' * 200)
    assert len(long) <= MAX_EPISODE_CHARS + 1 and long.endswith('…')
    big = 'mira:\n```\n' + 'x = 1\n' * 100 + '```\nfin del mensaje largo'
    assert '[código omitido]' in clean_episode(big)
    small = 'mira este código ```x = 1``` que falla'
    assert '```x = 1```' in clean_episode(small)


def test_ingest():
    s = MemoryService()
    a = s.ingest('user', 'el reembolso parcial falla con centavos', D('2026-03-12'), 's1')
    b = s.ingest('user', 'el reembolso parcial falla con centavos', D('2026-03-12'), 's1')
    assert a == b and s.store.count_episodes() == 1
    assert s.ingest('system', 'algo bastante largo aquí', D('2026-03-12'), 's1') is None
    s.ingest('user', 'segundo mensaje con contenido útil', D('2026-03-12'), 's1')
    s.ingest('assistant', 'respuesta del asistente bastante larga', D('2026-03-12'), 's1')
    s.ingest('user', 'tercer mensaje con contenido útil', D('2026-03-12'), 's1')
    assert s.store.meta_get('turns_since_checkpoint') == '3'
