"""Pruebas de humo de punta a punta (ver docs/agent/modules/m14_smoke.md).

    python scripts/smoke.py          # modo host, SIN API key
    python scripts/smoke.py --api    # además, el extractor con la API real
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def exe() -> str:
    # primero el del entorno que corre este script (el código del repo), luego el del PATH
    local = Path(sys.executable).parent / ('agent-memory.exe' if os.name == 'nt' else 'agent-memory')
    if local.exists():
        return str(local)
    found = shutil.which('agent-memory')
    if found:
        return found
    raise SystemExit('FALLO [instalación]: no se encuentra el ejecutable agent-memory (pip install -e .)')


class Smoke:
    def __init__(self, env: dict):
        self.env = env
        self.exe = exe()
        self.fails = 0

    def run(self, *args, stdin: str | None = None) -> subprocess.CompletedProcess:
        return subprocess.run([self.exe, *args], input=(stdin or '').encode('utf-8'), capture_output=True,
                              env=self.env, timeout=60)

    def check(self, name: str, ok: bool, why: str = '', layer: str = 'núcleo') -> None:
        print(f'{"OK   " if ok else "FALLO"} {name}' + ('' if ok else f'  [{layer}] {why}'))
        if not ok:
            self.fails += 1


def out(p: subprocess.CompletedProcess) -> str:
    return p.stdout.decode('utf-8', 'replace')


async def mcp_check(sm: Smoke) -> tuple[list[str], str]:
    from mcp.client.session import ClientSession
    from mcp.client.stdio import StdioServerParameters, stdio_client
    params = StdioServerParameters(command=sm.exe, args=['mcp', '--agent', 'smoke'], env=sm.env)
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = sorted(t.name for t in (await session.list_tools()).tools)
            res = await session.call_tool('memory_recall', {'query': ''})
            text = ''.join(getattr(c, 'text', '') for c in res.content)
            # mientras el servidor sigue vivo, un hook escribe en la misma base
            hook = sm.run('hook', 'user-prompt', stdin=json.dumps({'session_id': 'c', 'prompt': 'concurrencia'}))
            sm.check('6. MCP y hook a la vez sobre la misma base', hook.returncode == 0 and b'locked' not in hook.stderr,
                     hook.stderr.decode('utf-8', 'replace')[:200], 'concurrencia')
            return tools, text


def host_mode(sm: Smoke) -> None:
    p = sm.run('doctor')
    sm.check('1. doctor', p.returncode == 0 and 'base:' in out(p), out(p) + p.stderr.decode(), 'ejecutable')
    a = sm.run('checkpoint', '--objetivo', 'migrar pagos a v2', '--pendiente', 'probar reembolsos',
               '--decision', 'timeouts: 10 s')
    b = sm.run('checkpoint', '--decision', 'timeouts: 30 s')
    sm.check('2. checkpoint', a.returncode == b.returncode == 0 and 'REPLACE' in out(b), out(a) + out(b))
    r = out(sm.run('recall', ''))
    sm.check('3. recall del hilo', 'objetivo: migrar pagos a v2' in r and 'antes: 10 s' in r, r)
    payload = json.dumps({'session_id': 's1', 'prompt': '¿qué timeout usamos?'})
    h1, h2 = out(sm.run('hook', 'user-prompt', stdin=payload)), out(sm.run('hook', 'user-prompt', stdin=payload))
    h3 = out(sm.run('hook', 'session-start', stdin=json.dumps({'session_id': 's1', 'source': 'compact'})))
    sm.check('4. hook incremental y reinyección tras compactar', 'timeouts' in h1 and h2.strip() == '' and 'objetivo' in h3,
             f'h1={h1!r} h2={h2!r} h3={h3!r}', 'hooks')
    try:
        tools, text = asyncio.run(mcp_check(sm))
        expected = ['memory_checkpoint', 'memory_forget', 'memory_inspect', 'memory_recall', 'memory_remember']
        sm.check('5. servidor MCP: 5 herramientas y memory_recall', tools == expected and 'objetivo' in text,
                 f'tools={tools} texto={text[:120]!r}', 'protocolo MCP')
    except Exception as e:  # noqa: BLE001
        sm.check('5. servidor MCP', False, f'{type(e).__name__}: {e}', 'protocolo MCP')
    c = sm.run('checkpoint', '--regla', 'nunca borrar datos sin confirmación', '--decision', 'cambiar los timeouts a 60 s')
    ins = out(sm.run('inspect'))
    sm.check('7. regla anclada y decisión sin tema atada a su tema',
             '🔒' in ins and 'REPLACE' in out(c) and 'antes: 30 s' in out(sm.run('recall', 'timeouts')), out(c) + ins)
    key = next((ln.split()[0] for ln in ins.splitlines() if 'probar reembolsos' in ln), 'm0')
    f = sm.run('forget', key)
    sm.check('8. forget por clave', f.returncode == 0 and 'cerrado' in out(f) and 'probar reembolsos' not in
             out(sm.run('recall', '')), out(f))
    pre = sm.run('hook', 'pre-invocation', '--agent', 'antigravity',
                 stdin=json.dumps({'conversationId': 'ag1', 'invocationNum': 1}))
    try:
        body = json.loads(out(pre))
        ok = 'objetivo' in body['injectSteps'][0]['ephemeralMessage']
        body2 = json.loads(out(sm.run('hook', 'pre-invocation', stdin=json.dumps({'conversationId': 'ag1'}))))
        ok = ok and body2 == {}
    except Exception as e:  # noqa: BLE001
        ok, body = False, f'{type(e).__name__}: {out(pre)!r}'
    sm.check('9. hook pre-invocation de Antigravity (JSON, incremental)', ok, str(body)[:200], 'hooks')


def api_mode(sm: Smoke) -> None:
    from memory.config import ANSWER_MODEL
    from memory.llm import LLM, LLMError
    from memory.service import MemoryService
    llm = LLM(cache_dir=Path(sm.env['AGENT_MEMORY_DB']).parent / 'cache')
    try:
        t1 = llm.complete('Responde con una palabra.', 'Di hola', ANSWER_MODEL, 20)
        hits = llm.stats['cache_hits']
        llm.complete('Responde con una palabra.', 'Di hola', ANSWER_MODEL, 20)
        sm.check('7. API: complete y caché', bool(t1) and llm.stats['cache_hits'] == hits + 1, t1, 'API')
    except LLMError as e:
        sm.check('7. API', False, str(e), 'API')
        return
    svc = MemoryService(llm=llm)
    e1 = svc.remember([{'role': 'user', 'content': 'Soy Laura, vivo en Bogotá y soy alérgica a la penicilina'}],
                      datetime(2026, 1, 10))
    e2 = svc.remember([{'role': 'user', 'content': 'Me mudé a Cartagena'}], datetime(2026, 2, 20))
    estados = [r['estado'] for r in svc.inspect(datetime(2026, 3, 1))]
    ctx = svc.recall('¿Dónde vive Laura?', 150, datetime(2026, 3, 1)).context_text
    sm.check('8. API: extractor, reemplazo y recall', 'reemplazada' in estados and 'Cartagena' in ctx,
             f'eventos={[e.kind for e in e1 + e2]} ctx={ctx!r}', 'extractor')
    svc.remember([{'role': 'user', 'content': 'Decidimos usar pnpm y queda pendiente actualizar el README'}],
                 datetime(2026, 3, 2))
    hilo = [r for r in svc.inspect(datetime(2026, 3, 3)) if r['capa'] == 'hilo']
    sm.check('9. API: el extractor captura el hilo', bool(hilo), str(svc.inspect(datetime(2026, 3, 3))), 'extractor')


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--api', action='store_true')
    args = ap.parse_args()
    tmp = Path(tempfile.mkdtemp(prefix='agent-memory-smoke-'))
    env = {**os.environ, 'AGENT_MEMORY_DB': str(tmp / 'memory.db'), 'PYTHONIOENCODING': 'utf-8'}
    os.environ['AGENT_MEMORY_DB'] = env['AGENT_MEMORY_DB']
    sm = Smoke(env)
    try:
        host_mode(sm)
        if args.api:
            api_mode(sm)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print('\nRESULTADO:', 'todo OK' if sm.fails == 0 else f'{sm.fails} fallo(s)')
    return 1 if sm.fails else 0


if __name__ == '__main__':
    sys.exit(main())
