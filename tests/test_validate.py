import json

from eval.validate import validate_file


def good(**over):
    sc = {'id': 'esc99', 'split': 'dev',
          'sessions': [{'time': '2026-01-01T10:00:00', 'messages': [{'role': 'user', 'content': 'hola, vivo en Cali'}]},
                       {'time': '2026-01-02T10:00:00', 'messages': [{'role': 'user', 'content': 'decidimos algo'}]}],
          'questions': [{'id': f'q{i}', 'at_time': '2026-01-03T10:00:00', 'type': t, 'question': '¿?',
                         'expected_any': ['no lo se'] if t == 'ausente' else ['cali'], 'stale_any': []}
                        for i, t in enumerate(['vigente', 'hilo', 'ausente'])]}
    sc.update(over)
    return sc


def write(tmp_path, data, name='esc99.json', raw=None):
    p = tmp_path / name
    p.write_text(raw if raw is not None else json.dumps(data), encoding='utf-8')
    return p


def errs(tmp_path, data, **kw):
    return validate_file(write(tmp_path, data, **kw))[0]


def test_valid_with_hilo(tmp_path):
    assert errs(tmp_path, good()) == []


def test_errors(tmp_path):
    assert 'JSON inválido' in errs(tmp_path, None, raw='{roto')[0]
    assert any('split' in e for e in errs(tmp_path, good(split='prod')))
    sc = good()
    sc['sessions'].reverse()
    assert any('orden creciente' in e for e in errs(tmp_path, sc))
    sc = good()
    sc['questions'][2]['expected_any'] = ['nada']
    assert any('no lo se' in e for e in errs(tmp_path, sc))
    sc = good()
    sc['questions'] = sc['questions'][:2]
    assert any('mínimo 3 preguntas' in e for e in errs(tmp_path, sc))
    sc = good()
    sc['questions'][0]['type'] = 'raro'
    assert any('no válido' in e for e in errs(tmp_path, sc))
    assert any('no coincide' in e for e in errs(tmp_path, good(), name='otro.json'))


def test_warning_on_accents(tmp_path):
    sc = good()
    sc['questions'][0]['expected_any'] = ['Bogotá']
    e, w, _ = validate_file(write(tmp_path, sc))
    assert e == [] and w and 'bogota' in w[0]
