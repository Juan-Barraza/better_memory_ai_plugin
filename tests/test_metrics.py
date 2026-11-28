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
