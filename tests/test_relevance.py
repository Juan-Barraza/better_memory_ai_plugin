import time

from memory.config import MIN_REL, norm
from memory.relevance import coverage_scores, stem, tokens


def test_t8_weird_queries():
    docs = {1: 'Laura vive en Cartagena', 2: 'alergia penicilina'}
    for q in ['', '???', '¿Dónde vive?', '"comillas" \'raras\'', '🙂 emoji 🚀 vive', 'x' * 5000]:
        r = coverage_scores(q, docs)
        assert set(r) == {1, 2} and all(0 <= v <= 1 for v in r.values())
    assert coverage_scores('', docs) == {1: 0.0, 2: 0.0}
    assert coverage_scores('hola', {}) == {}


def test_city_beats_allergy():
    docs = {1: 'Laura vive en Cartagena ciudad residencia', 2: 'Laura es alérgica a la penicilina alergia'}
    r = coverage_scores('ciudad donde vive Laura', docs)
    assert r[1] > r[2]


def test_deterministic():
    docs = {1: 'a b c vive', 2: 'vive ciudad'}
    assert coverage_scores('vive ciudad', docs) == coverage_scores('vive ciudad', docs)


def test_stem_families():
    fam = [['vivía', 'vive', 'vivo', 'vivió'], ['mudarse', 'mudanza', 'mudé'], ['fumaba', 'fuma', 'fumar'],
           ['alérgica', 'alergia']]
    for group in fam:
        assert len({stem(norm(w)) for w in group}) == 1, group
    assert stem('testing') == stem('tests')


def test_ubiquitous_word():
    docs = {1: 'Laura vive en Cartagena ciudad residencia vivía mudanza',
            2: 'Laura es alérgica a la penicilina alergia medicamento',
            3: 'Laura trabaja como diseñadora empleo'}
    r = coverage_scores('¿Dónde vivía Laura antes de mudarse?', docs)
    assert r[1] >= MIN_REL and r[2] == r[3] == 0
    # si la consulta solo tiene palabras ubicuas, no discrimina: todos valen lo mismo
    assert len(set(coverage_scores('Laura', docs).values())) == 1
    r = coverage_scores('mascotas', {1: 'tiene un gato mascota', 2: 'ya no tiene perro mascota'})
    assert r[1] == r[2] == 1.0


def test_english_minimum():
    r = coverage_scores('which package manager', {1: 'The project uses pnpm package manager', 2: 'otra cosa'})
    assert r[1] >= MIN_REL
    assert 'the' not in tokens('the project')


def test_performance_2000_docs():
    docs = {i: ('el proyecto usa pnpm y vitest para pruebas de pagos ' * 8)[:400] + f' doc{i}' for i in range(2000)}
    t0 = time.perf_counter()
    coverage_scores('qué gestor de paquetes usa el proyecto', docs)
    assert time.perf_counter() - t0 < 1.0   # objetivo 200 ms; holgura para equipos lentos
