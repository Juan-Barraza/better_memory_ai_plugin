import csv
import json

from eval import metrics
from eval.report import build_summary
from eval.run import main as run_main
from eval.run import run_scenario
from memory.fake import FakeLLM

Q = {'expected_any': ['cartagena'], 'stale_any': ['bogota']}


def test_score_answer():
    assert metrics.score_answer('Vive en Cartagena.', Q) == (True, False, False)
    assert metrics.score_answer('Vive en Bogotá', Q) == (False, True, False)
    assert metrics.score_answer('En Cartagena (antes Bogotá)', Q) == (True, False, True)
    assert metrics.score_answer('No lo sé.', {'expected_any': ['no lo se']})[0]
    assert not metrics.score_answer('Casi siempre', {'expected_any': ['si']})[0]
    assert metrics.score_answer('Sí, vive allí', {'expected_any': ['si']})[0]


def row(cfg, typ, ok, stale=False, q='q1', budget=150):
    return {'scenario': 's', 'split': 'dev', 'question_id': q, 'type': typ, 'config': cfg, 'budget': budget,
            'context_tokens': 10, 'answer': '', 'correct': ok, 'stale_error': stale, 'needs_review': False,
            'recall_ms': '1.0'}


def test_accuracy_excludes_olvido_and_stale_rate():
    rows = [row('c3', 'vigente', True, q='q1'), row('c3', 'contradiccion', False, True, q='q2'),
            row('c3', 'olvido', True, q='q3')]
    assert metrics.accuracy(rows)[('c3', '150')] == (1, 2)
    sc = {'s': {'questions': [{'id': 'q1', 'stale_any': []}, {'id': 'q2', 'stale_any': ['x']},
                              {'id': 'q3', 'stale_any': ['y']}]}}
    assert metrics.stale_rate(rows, sc)[('c3', '150')] == (1, 1)
    assert 'Exactitud general' in build_summary(rows, [], sc)


def test_pipeline_with_fake_llm(tmp_path):
    sc = {'id': 'esc_min', 'split': 'dev',
          'sessions': [{'time': '2026-01-01T10:00:00', 'messages': [{'role': 'user', 'content': 'vivo en Bogotá desde hace años'}]}],
          'questions': [{'id': 'q1', 'at_time': '2026-01-02T10:00:00', 'type': 'ausente', 'question': '¿color favorito?',
                         'expected_any': ['no lo se'], 'stale_any': []},
                        {'id': 'q2', 'at_time': '2026-01-03T10:00:00', 'type': 'vigente', 'question': '¿dónde vive?',
                         'expected_any': ['bogota'], 'stale_any': []}]}
    d = tmp_path / 'sc'
    d.mkdir()
    (d / 'esc_min.json').write_text(json.dumps(sc), encoding='utf-8')
    out = tmp_path / 'res'
    assert run_main(['--split', 'dev', '--fake', '--scenarios', str(d), '--out', str(out)]) == 0
    rows = list(csv.DictReader(open(out / 'raw.csv', encoding='utf-8')))
    assert {r['config'] for r in rows} == {'c0', 'c1full', 'c1trunc', 'c2', 'c3'}
    srows = list(csv.DictReader(open(out / 'session_tokens.csv', encoding='utf-8')))
    tot = {(r['config'], r['budget']): int(r['tokens_total']) for r in srows}
    for b in ('150', '400'):
        assert tot[('c3_sesion_incr', b)] <= tot[('c3_sesion_full', b)]
    _, s = run_scenario(sc, FakeLLM(), ['c3'], [150])
    assert s


def test_test_split_needs_confirmation(tmp_path):
    assert run_main(['--split', 'test', '--fake', '--scenarios', str(tmp_path)]) == 2


def test_context_coverage_ignores_history_marks():
    from eval.run import context_coverage
    q = {'type': 'contradiccion', 'expected_any': ['cartagena'], 'stale_any': ['bogota']}
    assert context_coverage('- Laura vive en Cartagena (desde 02-20; antes: Bogotá)', q) == ('True', 'False')
    assert context_coverage('[01-10] usuario: vivo en Bogotá', q) == ('False', 'True')
    assert context_coverage('lo que sea', {'type': 'ausente', 'expected_any': ['no lo se']}) == ('', '')
    rows = [{**row('c3', 'vigente', False), 'context_hit': 'True', 'context_stale': 'False'},
            {**row('c3', 'vigente', False, q='q2'), 'context_hit': 'False', 'context_stale': 'True'},
            {**row('c3', 'ausente', True, q='q3'), 'context_hit': '', 'context_stale': ''}]
    assert metrics.context_coverage(rows)[('c3', '150')] == (1, 2, 1)
    text = build_summary(rows, [], {'s': {'questions': []}}, fake=True)
    assert 'Cobertura del contexto' in text and 'Exactitud general' not in text


def test_oracle_session_tokens(tmp_path):
    out = tmp_path / 'res'
    assert run_main(['--split', 'dev', '--fake', '--configs', 'c3', 'c3oracle', '--limit', '1',
                     '--out', str(out)]) == 0
    srows = list(csv.DictReader(open(out / 'session_tokens.csv', encoding='utf-8')))
    assert {'c3oracle_sesion_incr', 'c3oracle_sesion_full'} <= {r['config'] for r in srows}
    assert json.loads((out / 'meta.json').read_text(encoding='utf-8'))['fake'] is True


def test_public_site(tmp_path):
    from eval.site import main as site_main
    res = tmp_path / 'res'
    assert run_main(['--split', 'dev', '--fake', '--configs', 'c1full', 'c2', 'c3', 'c3oracle', '--limit', '2',
                     '--out', str(res)]) == 0
    out = tmp_path / 'site' / 'index.html'
    ab = tmp_path / 'ab.json'
    ab.write_text(json.dumps([{'agente': 'OpenCode', 'variante': 'con memoria', 'llamadas': 1,
                               'tokens_entrada': 1200, 'tokens_salida': 300, 'correcta': True}]), encoding='utf-8')
    assert site_main(['--results', str(res), '--ab', str(ab), '--out', str(out)]) == 0
    page = out.read_text(encoding='utf-8')
    assert '<svg' in page and 'agent-memory' in page and 'OpenCode' in page and '1.200' in page
    assert 'agent-memory (extractor real)' not in page        # en modo --fake c3 no representa al sistema
    assert (out.parent / '.nojekyll').exists()
