"""`agent-memory update`: actualizar sin cerrar los agentes.

En Windows el ejecutable agent-memory.exe queda bloqueado mientras un agente tiene abierto su
servidor MCP, así que `pip install --upgrade` falla. Con una instalación editable desde un clon
del repositorio, actualizar es un `git pull`: cambia los .py (que no quedan bloqueados) y no toca
el .exe. Solo si cambian las dependencias o los puntos de entrada hace falta reinstalar.
"""
from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

REPO_URL = 'https://github.com/Juan-Barraza/better_memory_ai_plugin'


def source_root() -> Path | None:
    """Raíz del clon si el paquete está instalado en modo editable desde un repositorio git."""
    here = Path(__file__).resolve().parent.parent
    return here if (here / '.git').exists() and (here / 'pyproject.toml').exists() else None


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else ''


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(['git', '-C', str(root), *args], capture_output=True, text=True, encoding='utf-8',
                          errors='replace', timeout=120)


def update(check_only: bool = False) -> tuple[int, list[str]]:
    root = source_root()
    if root is None:
        return 1, [
            'Esta instalación no es editable: pip no puede reemplazar agent-memory.exe mientras un agente lo usa.',
            'Para actualizar sin cerrar agentes en el futuro, instala una vez desde un clon:',
            f'  git clone {REPO_URL} %USERPROFILE%\\agent-memory-src',
            '  (cierra los agentes) python -m pip install --user -e %USERPROFILE%\\agent-memory-src',
            'Después, `agent-memory update` solo hará git pull.',
        ]
    msgs = [f'fuente: {root}']
    fetch = _git(root, 'fetch', '--quiet')
    if fetch.returncode != 0:
        return 1, msgs + [f'git fetch falló: {fetch.stderr.strip()[:200]}']
    behind = _git(root, 'rev-list', '--count', 'HEAD..@{u}').stdout.strip() or '0'
    if behind == '0':
        return 0, msgs + ['ya estás en la última versión']
    if check_only:
        return 0, msgs + [f'hay {behind} commit(s) nuevos; ejecuta agent-memory update']
    dirty = _git(root, 'status', '--porcelain', '--untracked-files=no').stdout.strip()
    if dirty:
        return 1, msgs + ['hay cambios locales sin commit en la fuente; no actualizo para no perderlos']
    before = _digest(root / 'pyproject.toml')
    pull = _git(root, 'pull', '--ff-only', '--quiet')
    if pull.returncode != 0:
        return 1, msgs + [f'git pull falló: {pull.stderr.strip()[:200]}']
    msgs.append(f'actualizado: {behind} commit(s) nuevos')
    if _digest(root / 'pyproject.toml') != before:
        msgs += ['cambiaron las dependencias o los comandos: reinstala con',
                 f'  {sys.executable} -m pip install --user -e "{root}"',
                 '  (si pip dice que agent-memory.exe está en uso, cierra los agentes solo esta vez)']
    msgs.append('los hooks ya usan la versión nueva; reinicia cada agente para que su servidor MCP la cargue')
    return 0, msgs
