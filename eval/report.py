"""Reporte: results/summary.md y la gráfica, SOLO desde raw.csv y session_tokens.csv (ver m12b)."""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

from . import metrics
from .run import load_scenarios


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, encoding='utf-8') as fh:
        return list(csv.DictReader(fh))


def _pct(h: int, n: int) -> str:
    return f'{h}/{n} ({100 * h / n:.0f} %)' if n else '-'


def build_summary(rows: list[dict], srows: list[dict], scenarios: dict[str, dict], fake: bool = False) -> str:
    acc = metrics.accuracy(rows)
    toks = metrics.avg_tokens(rows)
    stale = metrics.stale_rate(rows, scenarios)
    review = metrics.needs_review(rows)
    lines = ['# Resultados del benchmark', '',
             f'Escenarios: {len({r["scenario"] for r in rows})} · preguntas: '
             f'{len({(r["scenario"], r["question_id"]) for r in rows})} · split: '
             f'{", ".join(sorted({r["split"] for r in rows}))}', '',
             '> Cifras generadas automáticamente desde `results/raw.csv`. Con pocas decenas de preguntas, '
             'cada una vale varios puntos: no presentar como mejora una diferencia de 1 o 2 aciertos.', '']
    if fake:
        lines += ['> **Corrida sin LLM (`--fake`):** las respuestas son simuladas, así que NO hay exactitud. '
                  'Lo que sí vale: la cobertura del contexto, los tokens y la latencia. `c3` no extrae hechos en '
                  'este modo (solo episodios); `c3oracle` usa los hechos correctos de `data/oracle/` y es la '
                  'referencia de lo que la memoria puede entregar.', '']
    cov = metrics.context_coverage(rows)
    if cov:
        lines += ['## Cobertura del contexto (sin LLM)', '',
                  '¿El texto que recibiría el modelo contiene la respuesta esperada? Excluye `ausente` y `olvido`.', '',
                  '| Config | Presupuesto | Contexto con la respuesta | Valor viejo presentado como vigente | Tokens promedio |',
                  '|---|---|---|---|---|']
        for k in sorted(cov):
            h, n, s = cov[k]
            lines.append(f'| {k[0]} | {k[1]} | {_pct(h, n)} | {_pct(s, n)} | {toks.get(k, 0):.0f} |')
        lines.append('')
    if not fake:
        lines += ['## Exactitud general (sin preguntas `olvido`)', '',
                  '| Config | Presupuesto | Aciertos | Desactualizadas | Tokens promedio | Para revisar |',
                  '|---|---|---|---|---|---|']
        for k in sorted(acc, key=lambda x: (x[0], x[1])):
            s = stale.get(k, (0, 0))
            lines.append(f'| {k[0]} | {k[1]} | {_pct(*acc[k])} | {_pct(*s)} | {toks.get(k, 0):.0f} | '
                         f'{review.get(k, 0)} |')
        by_type = metrics.accuracy_by_type(rows)
        types = sorted({k[2] for k in by_type})
        cfgs = sorted({k[:2] for k in by_type})
        lines += ['', '## Exactitud por tipo de pregunta', '', '| Config | Presupuesto | ' + ' | '.join(types) + ' |',
                  '|---|---|' + '---|' * len(types)]
        for c in cfgs:
            lines.append(f'| {c[0]} | {c[1]} | ' + ' | '.join(_pct(*by_type.get((*c, t), (0, 0))) for t in types)
                         + ' |')
    med = metrics.median_recall_ms(rows)
    if med is not None:
        lines += ['', f'Latencia mediana de `recall` (C3): {med:.1f} ms']
    orc = metrics.oracle_breakdown(rows) if not fake else {}
    if orc:
        lines += ['', '## C3 frente a C3-oráculo (de dónde vienen los errores)', '',
                  '| Presupuesto | Errores de extracción | Errores de recuperación | Ambos bien |', '|---|---|---|---|']
        for b, d in sorted(orc.items()):
            lines.append(f'| {b} | {d["extraccion"]} | {d["recuperacion"]} | {d["ambos_ok"]} |')
    red = metrics.session_reduction(srows)
    if red:
        lines += ['', '## Tokens inyectados en una sesión completa (todas las preguntas del escenario seguidas)', '',
                  '| Memoria | Presupuesto | Historial completo | Sin incremental | Incremental | '
                  'Reducción vs historial | Reducción por el incremental |',
                  '|---|---|---|---|---|---|---|']
        full = red.get('', {}).get('c1full_sesion')
        labels = sorted({k[:-len('_sesion_incr')] for d in red.values() for k in d if k.endswith('_sesion_incr')})
        for label in labels:
            for b, d in sorted((b, d) for b, d in red.items() if b):
                inc, nofull = d.get(f'{label}_sesion_incr'), d.get(f'{label}_sesion_full')
                if inc is None or nofull is None:
                    continue
                r1 = f'{100 * (1 - inc / full):.0f} %' if full else '-'
                r2 = f'{100 * (1 - inc / nofull):.0f} %' if nofull else '-'
                lines.append(f'| {label} | {b} | {full:.0f} | {nofull:.0f} | {inc:.0f} | {r1} | {r2} |' if full
                             else f'| {label} | {b} | - | {nofull:.0f} | {inc:.0f} | - | {r2} |')
    lines += ['', '## Limitaciones', '',
              '- Escenarios sintéticos escritos por el equipo; benchmark propio, no comparable con LoCoMo ni LongMemEval.',
              '- Pocas preguntas, sin significancia estadística.',
              '- Tokens estimados como `ceil(caracteres / 4)`.',
              '- La calificación es automática por palabras; las filas «para revisar» las revisa una persona.']
    return '\n'.join(lines) + '\n'


def chart(rows: list[dict], path: Path, fake: bool = False) -> bool:
    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
    except Exception:  # noqa: BLE001
        return False
    toks = metrics.avg_tokens(rows)
    if fake:      # sin LLM: cobertura del contexto en lugar de exactitud
        acc = {k: (h, n) for k, (h, n, _) in metrics.context_coverage(rows).items()}
        ylabel, title = 'Contexto con la respuesta (%)', 'Cobertura del contexto frente a tokens (sin LLM)'
    else:
        acc = metrics.accuracy(rows)
        ylabel, title = 'Exactitud (%)', 'Exactitud frente a tokens de contexto'
    if not acc:
        return False
    fig, ax = plt.subplots(figsize=(7, 4.5))
    for k, (h, n) in sorted(acc.items()):
        if not n:
            continue
        x, y = toks.get(k, 0), 100 * h / n
        ax.scatter(x, y, s=60, marker='*' if k[0] == 'c1full' else 'o')
        ax.annotate(f'{k[0]} {k[1]}', (x, y), textcoords='offset points', xytext=(5, 5), fontsize=8)
    ax.set_xlabel('Tokens de contexto promedio')
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.grid(alpha=.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return True


def main(argv: list[str] | None = None) -> int:
    out = Path((argv or sys.argv[1:] or ['results'])[0])
    rows = read_csv(out / 'raw.csv')
    if not rows:
        print(f'No hay {out / "raw.csv"}: corre primero python -m eval.run')
        return 1
    scenarios = {s['id']: s for s in load_scenarios(Path('data/scenarios'), 'all')}
    meta_path = out / 'meta.json'
    fake = bool(json.loads(meta_path.read_text(encoding='utf-8')).get('fake')) if meta_path.exists() else False
    text = build_summary(rows, read_csv(out / 'session_tokens.csv'), scenarios, fake=fake)
    if chart(rows, out / 'tokens_vs_exactitud.png', fake=fake):
        text += '\n![Gráfica frente a tokens](tokens_vs_exactitud.png)\n'
    (out / 'summary.md').write_text(text, encoding='utf-8')
    print(f'escrito {out / "summary.md"}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
