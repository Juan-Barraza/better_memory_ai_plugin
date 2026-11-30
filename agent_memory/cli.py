"""Ejecutable `agent-memory`: lo usan todos los adaptadores (ver m18)."""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

from memory.models import Checkpoint

from .settings import load_settings, now


def _utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding='utf-8')
        except Exception:  # noqa: BLE001
            pass


def _svc(settings):
    from memory.service import MemoryService
    return MemoryService(settings.db_path)


def cmd_recall(a, s) -> int:
    res = _svc(s).recall(a.query, a.budget or s.recall_budget, now(), show_history=s.show_history,
                         session_id=a.session, episodes=s.episodes)
    print(res.context_text)
    return 0


def cmd_checkpoint(a, s) -> int:
    from .mcp_server import _summary
    cp = Checkpoint(objetivo=a.objetivo, paso_actual=a.paso, decisiones=a.decision or [],
                    pendientes=a.pendiente or [], resueltos=a.resuelto or [], reglas=a.regla or [],
                    recetas=a.receta or [])
    print(_summary(_svc(s).checkpoint(cp, now(), session_id='cli')))
    return 0


PROFILES = {
    # Reglas ancladas: se inyectan una vez por sesión (modo incremental) y recortan tokens de SALIDA,
    # que son los más caros. Cuestan unos 60 tokens de entrada por sesión.
    'ahorro': [
        'Responde con cambios puntuales (diffs o fragmentos); no reescribas archivos completos ni repitas código '
        'sin cambios.',
        'Explicaciones breves, de máximo tres líneas, salvo que el usuario pida detalle.',
        'Antes de explorar el repositorio, usa las recetas y decisiones de la memoria para ubicarte.',
    ],
}


def cmd_perfil(a, s) -> int:
    from .mcp_server import _summary
    rules = PROFILES[a.nombre]
    svc = _svc(s)
    if a.quitar:
        keys = [f'm{r.id}' for r in svc.store.all() if r.attribute == 'regla' and r.valid_until is None
                and r.value in rules]
        for k in keys:
            svc.forget(int(k[1:]), now())
        print(f'perfil {a.nombre} quitado ({len(keys)} reglas cerradas)')
        return 0
    print(f'perfil {a.nombre}: ' + _summary(svc.checkpoint(Checkpoint(reglas=rules), now(), session_id='cli')))
    for r in rules:
        print(f'  🔒 {r}')
    return 0


def cmd_update(a, s) -> int:
    from .update import update
    code, msgs = update(check_only=a.check, source=a.source)
    for m in msgs:
        print(m)
    return code


def cmd_forget(a, s) -> int:
    from .mcp_server import ServerState, tool_forget
    svc = _svc(s)
    code = 0
    for key in a.keys:
        msg = tool_forget(ServerState(svc, s, 'cli'), now(), key)
        print(msg)
        code = code or (1 if msg.startswith('error') else 0)
    return code


def cmd_ingest(a, s) -> int:
    ep = _svc(s).ingest(a.role, a.text, now(), session_id=a.session or 'cli', agent='cli')
    print(f'episodio {ep}' if ep else 'ignorado (vacío o demasiado corto)')
    return 0


def cmd_inspect(a, s) -> int:
    from .mcp_server import ServerState, tool_inspect
    print(tool_inspect(ServerState(_svc(s), s, 'cli'), now(), a.query or '', a.fecha or ''))
    return 0


def cmd_hook(a, s) -> int:
    from .hooks import handle_hook
    try:
        raw = sys.stdin.buffer.read().decode('utf-8-sig', 'replace')   # PowerShell antepone un BOM
        payload = json.loads(raw) if raw.strip() else {}
        if not isinstance(payload, dict):
            payload = {}
    except Exception as e:  # noqa: BLE001
        print(f'agent-memory hook: JSON inválido: {e}', file=sys.stderr)
        payload = None
    if payload is None:
        if a.event == 'pre-invocation':
            sys.stdout.write('{}\n')
        return 0
    folder = payload.get('cwd') or next(iter(payload.get('workspacePaths') or []), None)
    if folder and not a.no_cwd:
        s = load_settings(cwd=folder)
    out = handle_hook(a.event, payload, s, now(), agent=a.agent or '')
    if a.event == 'pre-invocation':
        # Antigravity espera un objeto JSON en stdout
        body = {'injectSteps': [{'ephemeralMessage': out}]} if out else {}
        sys.stdout.write(json.dumps(body, ensure_ascii=False) + '\n')
    elif out:
        sys.stdout.write(out + '\n')
    return 0


def cmd_mcp(a, s) -> int:
    from .mcp_server import run
    run(a.agent or '')
    return 0


def cmd_doctor(a, s) -> int:
    print(f'proyecto: {s.project_root}')
    print(f'base:     {s.db_path} ({"existe" if s.db_path.exists() else "se creará al usarla"})')
    print(f'config:   scope={s.scope} budget={s.recall_budget} incremental={s.incremental} '
          f'historial={s.show_history} episodios={s.episodes} auto_recall={s.auto_recall} modo={s.extract_mode}')
    if s.db_path.exists():
        summ = _svc(s).summary()
        print(f'datos:    {summ["memories"]} registros, {summ["episodes"]} episodios, '
              f'{summ["turns_since_checkpoint"]} turnos sin checkpoint')
    for pkg in ('mcp', 'anthropic'):
        print(f'paquete {pkg}: {"instalado" if importlib.util.find_spec(pkg) else "FALTA"}')
    root = s.project_root
    checks = {
        'Codex (.codex/config.toml)': (root / '.codex' / 'config.toml', 'mcp_servers.agent-memory'),
        'OpenCode (opencode.json)': (root / 'opencode.json', '"agent-memory"'),
        'OpenCode con protocol legacy': (root / 'opencode.json', '"legacy"'),
        'Antigravity MCP (.agents/mcp_config.json)': (root / '.agents' / 'mcp_config.json', '"agent-memory"'),
        'Antigravity hook y reglas (.agents/plugins/agent-memory)': (root / '.agents' / 'plugins' / 'agent-memory' /
                                                                   'hooks.json', 'pre-invocation'),
        'Antigravity (global ~/.gemini/config/mcp_config.json)': (Path.home() / '.gemini' / 'config' /
                                                                'mcp_config.json', '"agent-memory"'),
        'Bloque en AGENTS.md': (root / 'AGENTS.md', 'agent-memory:start'),
    }
    for name, (path, needle) in checks.items():
        ok = path.exists() and needle in path.read_text(encoding='utf-8', errors='replace')
        print(f'{name}: {"sí" if ok else "no"}')
    from .install import git_visibility
    vis = git_visibility(root)
    if vis:
        print('archivos de agent-memory ante git:')
        for rel, state in vis:
            print(f'  {rel:<36} {state}')
        if any(state.startswith('VISIBLE') for _, state in vis):
            print('  -> para ignorarlos solo en tu equipo: agent-memory install --agent <agente> (modo personal)')
    elif (root / '.git').exists():
        print('archivos de agent-memory ante git: ninguno presente')
    else:
        print('git: esta carpeta no es un repositorio')
    return 0


def cmd_install(a, s) -> int:
    from .install import install
    for line in install(a.agent, s.project_root, dry_run=a.dry_run, global_config=a.global_config,
                        team=a.equipo):
        print(('(simulado) ' if a.dry_run else '') + line)
    return 0


def cmd_reset(a, s) -> int:
    if not a.yes:
        print(f'Esto vacía la memoria de {s.db_path}. Repite con --yes para confirmar.')
        return 0
    _svc(s).reset()
    print('memoria vaciada')
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog='agent-memory', description='Memoria local para agentes de IA.')
    from . import __version__
    p.add_argument('--version', action='version', version=f'agent-memory {__version__}')
    sub = p.add_subparsers(dest='cmd', required=True)
    x = sub.add_parser('mcp', help='servidor MCP por stdio')
    x.add_argument('--agent', default='')
    x.set_defaults(fn=cmd_mcp)
    x = sub.add_parser('recall', help='imprime el contexto para una consulta')
    x.add_argument('query', nargs='?', default='')
    x.add_argument('--budget', type=int, default=0)
    x.add_argument('--session', default=None)
    x.set_defaults(fn=cmd_recall)
    x = sub.add_parser('checkpoint', help='guarda el estado del hilo')
    x.add_argument('--objetivo')
    x.add_argument('--paso')
    x.add_argument('--decision', action='append')
    x.add_argument('--pendiente', action='append')
    x.add_argument('--resuelto', action='append')
    x.add_argument('--regla', action='append', help='restricción crítica (queda anclada)')
    x.add_argument('--receta', action='append', help="'tema: cómo se hace' (p. ej. 'pruebas: python -m pytest')")
    x.set_defaults(fn=cmd_checkpoint)
    x = sub.add_parser('forget', help='cierra registros por clave (m12); conserva la historia')
    x.add_argument('keys', nargs='+')
    x.set_defaults(fn=cmd_forget)
    x = sub.add_parser('ingest', help='guarda un episodio')
    x.add_argument('--role', choices=['user', 'assistant'], required=True)
    x.add_argument('--text', required=True)
    x.add_argument('--session', default=None)
    x.set_defaults(fn=cmd_ingest)
    x = sub.add_parser('inspect', help='tabla del estado de la memoria')
    x.add_argument('--query', default='')
    x.add_argument('--fecha', default='')
    x.set_defaults(fn=cmd_inspect)
    x = sub.add_parser('hook', help='evento de hook (JSON por stdin)')
    x.add_argument('event', choices=['session-start', 'user-prompt', 'stop', 'pre-invocation', 'pre-compact'])
    x.add_argument('--agent', default='')
    x.add_argument('--no-cwd', action='store_true', help='ignorar el cwd del JSON')
    x.set_defaults(fn=cmd_hook)
    x = sub.add_parser('doctor', help='diagnóstico de configuración')
    x.set_defaults(fn=cmd_doctor)
    x = sub.add_parser('install', help='configura un agente en este proyecto')
    x.add_argument('--agent', required=True, choices=['claude-code', 'codex', 'opencode', 'antigravity'])
    x.add_argument('--dry-run', action='store_true')
    x.add_argument('--global', dest='global_config', action='store_true',
                   help='antigravity: además escribe ~/.gemini/config/mcp_config.json')
    x.add_argument('--equipo', action='store_true',
                   help='configuración para versionar y compartir; por defecto es personal (.git/info/exclude)')
    x.set_defaults(fn=cmd_install)
    x = sub.add_parser('perfil', help='aplica reglas predefinidas (ahorro: respuestas compactas)')
    x.add_argument('nombre', choices=sorted(PROFILES))
    x.add_argument('--quitar', action='store_true')
    x.set_defaults(fn=cmd_perfil)
    x = sub.add_parser('update', help='actualiza desde GitHub sin cerrar los agentes ni detener procesos')
    x.add_argument('--check', action='store_true', help='solo dice si hay versión nueva')
    x.add_argument('--from', dest='source', default=None,
                   help='fuente para pip (URL .zip, git+URL o carpeta); por defecto la rama main del repositorio')
    x.set_defaults(fn=cmd_update)
    x = sub.add_parser('reset', help='vacía la memoria del proyecto')
    x.add_argument('--yes', action='store_true')
    x.set_defaults(fn=cmd_reset)
    return p


def main(argv: list[str] | None = None) -> int:
    _utf8()
    args = build_parser().parse_args(argv)
    try:
        settings = load_settings()
        return args.fn(args, settings)
    except Exception as e:  # noqa: BLE001
        print(f'agent-memory: {type(e).__name__}: {e}', file=sys.stderr)
        return 0 if args.cmd == 'hook' else 1


if __name__ == '__main__':
    sys.exit(main())
