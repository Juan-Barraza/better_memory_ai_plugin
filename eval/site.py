"""Página pública de resultados: python -m eval.site [--results results] [--out docs/index.html]

La salida no se versiona en main: se publica en la rama `benchmark` (GitHub Pages).

Lee SOLO archivos generados (raw.csv, session_tokens.csv, meta.json) y, si existe, las mediciones
manuales con agentes reales (results/ab_agentes.json). Escribe un HTML autocontenido, sin dependencias.
"""
from __future__ import annotations

import argparse
import html
import json
import sys
from datetime import date
from pathlib import Path

from . import metrics
from .report import read_csv

REPO = 'https://github.com/Juan-Barraza/better_memory_ai_plugin'
NAMES = {
    'c0': 'Sin memoria',
    'c1full': 'Historial completo',
    'c1trunc': 'Últimos mensajes',
    'c2': 'RAG ingenuo',
    'c3': 'agent-memory (extractor real)',
    'c3oracle': 'agent-memory',
}
OURS = {'c3', 'c3oracle'}


def esc(x) -> str:
    return html.escape(str(x), quote=True)


def fmt(n: float) -> str:
    return f'{n:,.0f}'.replace(',', '.')


def bars(title: str, rows: list[tuple[str, float, str, bool]], unit: str, max_value: float | None = None) -> str:
    """Barras horizontales SVG. rows = (etiqueta, valor, texto del valor, es_nuestro)."""
    if not rows:
        return ''
    top = max_value or max(v for _, v, _, _ in rows) or 1
    label_w, bar_w, row_h = 210, 430, 34
    h = row_h * len(rows) + 8
    out = [f'<figure class="chart"><figcaption>{esc(title)}</figcaption>',
           f'<svg viewBox="0 0 {label_w + bar_w + 90} {h}" role="img" aria-label="{esc(title)}">']
    for i, (label, value, text, ours) in enumerate(rows):
        y = 4 + i * row_h
        w = max(2.0, bar_w * value / top)
        cls = 'bar ours' if ours else 'bar'
        tip = esc(f'{label}: {text} {unit}'.strip())
        out.append(f'<g class="row" data-tip="{tip}"><rect class="hit" x="0" y="{y}" width="{label_w + bar_w + 90}" '
                   f'height="{row_h}"/>'
                   f'<text class="lbl{" strong" if ours else ""}" x="{label_w - 10}" y="{y + 21}" '
                   f'text-anchor="end">{esc(label)}</text>'
                   f'<rect class="{cls}" x="{label_w}" y="{y + 7}" width="{w:.1f}" height="18" rx="4"/>'
                   f'<text class="val" x="{label_w + w + 8:.1f}" y="{y + 21}">{esc(text)}</text></g>')
    out.append('</svg></figure>')
    return ''.join(out)


def table(head: list[str], rows: list[list[str]], strong_rows: set[int] = frozenset()) -> str:
    th = ''.join(f'<th>{esc(h)}</th>' for h in head)
    body = ''.join(f'<tr{" class=strong" if i in strong_rows else ""}>' + ''.join(f'<td>{esc(c)}</td>' for c in r)
                   + '</tr>' for i, r in enumerate(rows))
    return f'<div class="tbl"><table><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>'


def coverage_section(rows: list[dict], fake: bool, budget: str) -> tuple[str, dict]:
    cov = metrics.context_coverage(rows)
    toks = metrics.avg_tokens(rows)
    order = ['c1full', 'c1trunc', 'c2', 'c3', 'c3oracle']
    picked = []
    for cfg in order:
        if fake and cfg == 'c3':
            continue              # sin LLM, c3 no extrae hechos: no representa al sistema
        key = (cfg, '-') if cfg == 'c1full' else (cfg, budget)
        if key in cov:
            h, n, s = cov[key]
            name = NAMES[cfg] + ('' if cfg == 'c1full' else f' ({budget})')
            picked.append((cfg, name, h, n, s, toks.get(key, 0.0)))
    if not picked:
        return '', {}
    t_rows = [(name, tok, fmt(tok), cfg in OURS) for cfg, name, h, n, s, tok in picked]
    c_rows = [(name, 100 * h / n if n else 0, f'{h}/{n}', cfg in OURS) for cfg, name, h, n, s, tok in picked]
    table_rows = [[name, f'{h}/{n}', f'{s}/{n}', fmt(tok)] for cfg, name, h, n, s, tok in picked]
    strong = {i for i, p in enumerate(picked) if p[0] in OURS}
    ours = next((p for p in picked if p[0] in OURS), None)
    full = next((p for p in picked if p[0] == 'c1full'), None)
    hero = {}
    if ours and full and full[5]:
        hero = {'cov': f'{ours[2]}/{ours[3]}', 'tokens': fmt(ours[5]), 'full_tokens': fmt(full[5]),
                'ratio': f'{100 * (1 - ours[5] / full[5]):.0f} %', 'stale': f'{ours[4]}/{ours[3]}',
                'full_stale': f'{full[4]}/{full[3]}'}
    html_ = ('<h2>¿El contexto contiene la respuesta, y cuánto cuesta?</h2>'
             '<p>Para cada pregunta medimos el texto que recibiría el modelo: si incluye la respuesta esperada, si '
             'presenta como vigente un dato ya reemplazado y cuántos tokens ocupa. No hace falta ningún LLM para '
             'medirlo.</p>'
             '<div class="two">' + bars('Tokens de contexto por pregunta (menos es mejor)', t_rows, 'tokens')
             + bars('Preguntas cuyo contexto contiene la respuesta (más es mejor)', c_rows, '', max_value=100)
             + '</div>'
             + table(['Configuración', 'Contexto con la respuesta', 'Dato viejo como vigente', 'Tokens promedio'],
                     table_rows, strong))
    return html_, hero


def session_section(srows: list[dict], budget: str) -> tuple[str, dict]:
    red = metrics.session_reduction(srows)
    full = red.get('', {}).get('c1full_sesion')
    d = red.get(budget, {})
    label = 'c3oracle' if 'c3oracle_sesion_incr' in d else 'c3'
    nofull, inc = d.get(f'{label}_sesion_full'), d.get(f'{label}_sesion_incr')
    if not (full and nofull is not None and inc is not None):
        return '', {}
    rows = [('Historial completo', full, fmt(full), False),
            ('Memoria sin incremental', nofull, fmt(nofull), False),
            ('Memoria incremental', inc, fmt(inc), True)]
    html_ = ('<h2>Una sesión completa</h2>'
             '<p>Todas las preguntas de cada escenario seguidas en la misma conversación. El modo incremental no '
             'vuelve a enviar lo que el agente ya recibió en esa sesión.</p>'
             + bars('Tokens inyectados en total (menos es mejor)', rows, 'tokens'))
    return html_, {'session_ratio': f'{100 * (1 - inc / full):.0f} %', 'incr_ratio': f'{100 * (1 - inc / nofull):.0f} %'}


def ab_section(path: Path) -> str:
    data = json.loads(path.read_text(encoding='utf-8')) if path.exists() else []
    intro = ('<h2>Agentes reales: «¿por dónde quedamos?»</h2>'
             '<p>La misma pregunta («¿Por dónde quedamos? ¿Qué falta y qué umbral de alerta usamos?») en una sesión '
             'nueva de cada agente, sobre el mismo proyecto de prueba: una vez con la memoria y otra en una copia '
             'idéntica sin ella. Los tokens los reporta cada agente.</p>')
    if not data:
        return intro + ('<p class="note">Aún sin mediciones publicadas. Se registran en '
                        '<code>results/ab_agentes.json</code> y esta sección se genera sola.</p>')
    rows = []
    for m in data:
        ok = m.get('correcta')
        calls = m.get('llamadas')
        rows.append([m.get('agente', ''), m.get('variante', ''), '–' if calls is None else str(calls),
                     fmt(m['tokens_entrada']) if m.get('tokens_entrada') is not None else '–',
                     fmt(m['tokens_salida']) if m.get('tokens_salida') is not None else '–',
                     '✓ sí' if ok is True else ('✗ no' if ok is False else '–'), m.get('nota', '')])
    strong = {i for i, m in enumerate(data) if 'con' in str(m.get('variante', '')).lower()}
    caveat = ('<p class="note">Una sola medición por agente y variante, con modelos gratuitos o de cuota. Tokens de '
              'entrada = totales − salida (incluye la caché leída); en Claude Code es la fila «Messages» de '
              '<code>/context</code>; Antigravity solo muestra el porcentaje de cuota usado. Es una muestra '
              'ilustrativa, no un benchmark.</p>')
    return intro + '<div class="ab">' + table(['Agente', 'Variante', 'Llamadas a herramientas', 'Tokens de entrada',
                                               'Tokens de salida', '¿Correcta?', 'Nota'], rows, strong) + '</div>' + caveat


CSS = """
:root{color-scheme:light;--surface:#fcfcfb;--card:#ffffff;--ink:#0b0b0b;--ink2:#52514e;--muted:#8a8984;
--line:#e4e3df;--ours:#2a78d6;--other:#b9b8b2;--accent:#2a78d6;--code:#f3f2ef}
@media (prefers-color-scheme:dark){:root{color-scheme:dark;--surface:#1a1a19;--card:#232321;--ink:#f0efec;
--ink2:#c3c2b7;--muted:#8f8e86;--line:#3a3936;--ours:#3987e5;--other:#5d5c57;--accent:#6aa6ee;--code:#2b2b29}}
*{box-sizing:border-box}body{margin:0;background:var(--surface);color:var(--ink);
font:16px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:980px;margin:0 auto;padding:48px 24px 64px}
h1{font-size:2.1rem;line-height:1.15;margin:0 0 12px;letter-spacing:-.01em}
h2{font-size:1.35rem;margin:48px 0 8px}p{color:var(--ink2);margin:8px 0 16px}
.lede{font-size:1.12rem;color:var(--ink2);max-width:760px}
a{color:var(--accent)}code,pre{font-family:ui-monospace,"Cascadia Code",Consolas,monospace;font-size:.88rem}
code{background:var(--code);padding:1px 5px;border-radius:4px}
pre{background:var(--code);padding:12px 14px;border-radius:8px;overflow-x:auto;margin:6px 0 14px}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:14px;margin:28px 0 8px}
.tile{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px 18px}
.tile b{display:block;font-size:2rem;line-height:1.1;font-variant-numeric:tabular-nums}
.tile span{color:var(--ink2);font-size:.92rem}
.two{display:grid;grid-template-columns:1fr;gap:4px}
.chart{margin:12px 0;background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 12px 6px}
.chart figcaption{font-weight:600;font-size:.95rem;margin:0 6px 6px}.chart svg{width:100%;height:auto;display:block}
.lbl{font-size:13px;fill:var(--ink2)}.lbl.strong{fill:var(--ink);font-weight:600}
.val{font-size:13px;fill:var(--ink);font-variant-numeric:tabular-nums}
.bar{fill:var(--other)}.bar.ours{fill:var(--ours)}.hit{fill:transparent}.row:hover .bar{opacity:.85}
.tbl{overflow-x:auto;margin:14px 0}.ab td:last-child{min-width:16rem}table{border-collapse:collapse;width:100%;font-size:.93rem}
th,td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--line)}th{color:var(--ink2);font-weight:600}
td{font-variant-numeric:tabular-nums}tr.strong td{font-weight:600}
.note{background:var(--card);border:1px dashed var(--line);border-radius:10px;padding:12px 14px}
ul.lim li{color:var(--ink2);margin:6px 0}.grid3{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:14px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px}
.card h3{margin:0 0 6px;font-size:1rem}.card p{margin:0 0 6px;font-size:.94rem}
.card pre{white-space:pre-wrap;overflow-wrap:anywhere}
footer{margin-top:56px;color:var(--muted);font-size:.85rem}
#tip{position:fixed;pointer-events:none;background:var(--ink);color:var(--surface);font-size:.82rem;
padding:5px 8px;border-radius:6px;opacity:0;transition:opacity .1s;z-index:9}
"""

JS = """
const tip=document.getElementById('tip');
document.querySelectorAll('.row').forEach(r=>{
 r.addEventListener('mousemove',e=>{tip.textContent=r.dataset.tip;tip.style.left=(e.clientX+12)+'px';
 tip.style.top=(e.clientY+12)+'px';tip.style.opacity=1});
 r.addEventListener('mouseleave',()=>tip.style.opacity=0);});
"""


def build(results: Path, ab_path: Path, home_url: str | None = None) -> str:
    rows = read_csv(results / 'raw.csv')
    srows = read_csv(results / 'session_tokens.csv')
    meta_path = results / 'meta.json'
    meta = json.loads(meta_path.read_text(encoding='utf-8')) if meta_path.exists() else {}
    fake = bool(meta.get('fake'))
    budgets = [str(b) for b in meta.get('budgets', [400])]
    budget = '400' if '400' in budgets else (budgets[-1] if budgets else '400')
    cov_html, hero = coverage_section(rows, fake, budget) if rows else ('', {})
    ses_html, ses = session_section(srows, budget) if srows else ('', {})
    n_q = len({(r['scenario'], r['question_id']) for r in rows})
    n_s = len({r['scenario'] for r in rows})
    tiles = ''
    if hero:
        tiles = ('<div class="tiles">'
                 f'<div class="tile"><b>{hero["cov"]}</b><span>preguntas con la respuesta en el contexto</span></div>'
                 f'<div class="tile"><b>{hero["tokens"]}</b><span>tokens por pregunta, frente a {hero["full_tokens"]} '
                 'del historial completo</span></div>'
                 f'<div class="tile"><b>{hero["stale"]}</b><span>datos viejos presentados como vigentes (historial '
                 f'completo: {hero["full_stale"]})</span></div>'
                 + (f'<div class="tile"><b>−{ses["session_ratio"]}</b><span>tokens en una sesión completa frente al '
                    'historial</span></div>' if ses else '')
                 + '</div>')
    method = ('<p class="note">Benchmark sin LLM: '
              f'{n_s} escenarios sintéticos de desarrollo, {n_q} preguntas. «agent-memory» usa los hechos correctos '
              'escritos a mano para esos escenarios (lo que entregaría un buen extractor); la exactitud de las '
              'respuestas de un modelo requiere correr el benchmark con la API. Son pocas preguntas: muestran el '
              'mecanismo, no prueban superioridad.</p>') if fake else ''
    install = (
        '<h2>Instalación</h2><pre>python -m pip install --user ' + REPO + '/archive/refs/heads/main.zip\n'
        'agent-memory doctor</pre>'
        '<p>Para actualizar más adelante, con los agentes abiertos: <code>agent-memory update</code>.</p>'
        '<div class="grid3">'
        '<div class="card"><h3>Claude Code</h3><p>Recall automático por hooks.</p><pre>claude plugin marketplace add '
        'Juan-Barraza/better_memory_ai_plugin\nclaude plugin install agent-memory@agent-memory</pre></div>'
        '<div class="card"><h3>OpenCode</h3><p>En la carpeta del proyecto:</p><pre>agent-memory install --agent opencode'
        '</pre></div>'
        '<div class="card"><h3>Antigravity</h3><p>Plugin con MCP, reglas y hook:</p><pre>agent-memory install --agent '
        'antigravity</pre></div>'
        '<div class="card"><h3>Codex</h3><p>MCP + bloque en AGENTS.md:</p><pre>agent-memory install --agent codex'
        '</pre></div></div>')
    how = ('<h2>Cómo funciona</h2><div class="grid3">'
           '<div class="card"><h3>Hilo</h3><p>Objetivo, paso actual, decisiones con su historia (<code>antes:</code>), '
           'pendientes, reglas y recetas. Es lo que responde «¿por dónde quedamos?».</p></div>'
           '<div class="card"><h3>Hechos con validez</h3><p>Nada se borra: lo que cambia queda reemplazado con fecha. '
           'Lo trivial decae solo; lo crítico queda anclado.</p></div>'
           '<div class="card"><h3>Presupuesto e incremental</h3><p>Un empaquetador nunca supera los tokens configurados '
           'y no repite lo que la sesión ya recibió. Leer la memoria no llama a ningún LLM.</p></div></div>')
    limits = ('<h2>Limitaciones</h2><ul class="lim">'
              '<li>La memoria abarata <b>retomar</b> el trabajo (sesión nueva, otro agente, compactación); no abarata '
              'escribir el código de una tarea nueva.</li>'
              '<li>Relevancia léxica con raíces ligeras, sin embeddings.</li>'
              '<li>La calidad de lo guardado depende del modelo del agente; algunos modelos gratuitos necesitan que se '
              'les pida el checkpoint.</li>'
              '<li>Benchmark propio con escenarios sintéticos, no comparable con LoCoMo ni LongMemEval.</li></ul>')
    return ('<!doctype html><html lang="es"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>agent-memory · memoria para agentes de IA</title>'
            f'<style>{CSS}</style></head><body><main>'
            '<h1>agent-memory: los agentes retoman el hilo con pocos tokens</h1>'
            '<p class="lede">Una memoria local compartida por Claude Code, OpenCode, Antigravity y Codex. Empiezas una '
            'tarea en un agente y la sigues en otro: objetivo, decisiones, pendientes y reglas llegan en unos cientos '
            'de tokens, no en toda la conversación.</p>'
            + (f'<p><a href="{esc(home_url)}">← Volver a la documentación</a> · ' if home_url else '<p>')
            + f'<a href="{REPO}">Código en GitHub</a></p>'
            + tiles + method + cov_html + ses_html + ab_section(ab_path) + how + install + limits
            + f'<footer>Generado el {date.today():%Y-%m-%d} con <code>python -m eval.site</code> a partir de '
            '<code>results/</code>. Hackathon «Build a Better Memory for AI Agents», DevFest Cartagena 2026. '
            'Todos los datos de los escenarios son ficticios.</footer>'
            f'</main><div id="tip" role="tooltip"></div><script>{JS}</script></body></html>')


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog='python -m eval.site')
    ap.add_argument('--results', default='results')
    ap.add_argument('--ab', default='results/ab_agentes.json')
    ap.add_argument('--out', default='docs/index.html')
    ap.add_argument('--home-url', default=None, help='enlace de vuelta a la documentación (en la rama pages: ../)')
    a = ap.parse_args(argv)
    results = Path(a.results)
    if not (results / 'raw.csv').exists():
        print(f'No hay {results / "raw.csv"}: corre primero python -m eval.run')
        return 1
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build(results, Path(a.ab), a.home_url), encoding='utf-8')
    nojekyll = out.parent / '.nojekyll'
    if not nojekyll.exists():
        nojekyll.write_text('', encoding='utf-8')
    print(f'escrito {out}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
