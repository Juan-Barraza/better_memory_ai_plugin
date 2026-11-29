"""`agent-memory update`: actualizar sin cerrar los agentes ni detener procesos.

En Windows, agent-memory.exe queda bloqueado mientras un agente tiene abierto su servidor MCP, así
que `pip install --upgrade` falla (no se puede reemplazar ni renombrar el .exe en uso). Pero los
archivos .py no quedan bloqueados. Por eso:

- Instalación normal (pip): se descarga la versión nueva con pip a una carpeta temporal
  (`--target`, que no toca el .exe) y se copian solo los paquetes de código sobre los instalados.
- Instalación editable desde un clon git: `git pull`.

El .exe no cambia entre versiones (siempre llama a agent_memory.cli:main). Si cambian las
dependencias, se avisa: solo entonces hace falta pip con los agentes cerrados.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from importlib import metadata
from pathlib import Path

REPO_URL = 'https://github.com/Juan-Barraza/better_memory_ai_plugin'
DEFAULT_SOURCE = f'{REPO_URL}/archive/refs/heads/main.zip'      # no requiere git
DIST = 'agent-memory'
PACKAGES = ('agent_memory', 'memory', 'eval')
RESTART = 'los hooks ya usan la versión nueva; reconecta o reinicia cada agente para que su servidor MCP la cargue'


# --- dónde está instalado ------------------------------------------------------------------
def installed_root() -> Path | None:
    """Carpeta (site-packages) donde pip instaló agent-memory.

    Si este código corre desde otra copia (el arranque desde una carpeta temporal), esa copia se
    descarta: lo que se actualiza es la instalación, no la carpeta desde la que corre el actualizador.
    """
    running = Path(__file__).resolve().parent.parent
    roots = []
    for dist in metadata.distributions():
        if (dist.metadata.get('Name') or '').lower() == DIST:
            roots.append(Path(dist.locate_file('')).resolve())
    others = [r for r in roots if r != running]
    return (others or roots or [None])[0]


def is_editable() -> bool:
    try:
        raw = metadata.distribution(DIST).read_text('direct_url.json')
        return bool(raw and json.loads(raw).get('dir_info', {}).get('editable'))
    except (metadata.PackageNotFoundError, ValueError):
        return False


def source_root() -> Path | None:
    """Raíz del clon si el paquete está instalado en modo editable desde un repositorio git."""
    here = Path(__file__).resolve().parent.parent
    return here if (here / '.git').exists() and (here / 'pyproject.toml').exists() else None


def code_version(root: Path) -> str | None:
    try:
        text = (root / 'agent_memory' / '__init__.py').read_text(encoding='utf-8')
        return text.split("__version__ = '", 1)[1].split("'", 1)[0]
    except (OSError, IndexError):
        return None


def _requires(dist_info: Path | None) -> set[str]:
    if dist_info is None or not (dist_info / 'METADATA').exists():
        return set()
    lines = (dist_info / 'METADATA').read_text(encoding='utf-8').splitlines()
    return {ln.split(':', 1)[1].strip().replace(' ', '') for ln in lines if ln.startswith('Requires-Dist:')
            and 'extra ==' not in ln}


def _dist_info(root: Path) -> Path | None:
    found = sorted(root.glob('agent_memory-*.dist-info'))
    return found[-1] if found else None


# --- copia de paquetes ----------------------------------------------------------------------
def sync_packages(src_root: Path, dst_root: Path) -> list[str]:
    """Copia los paquetes de código de src a dst y borra módulos que ya no existen. No toca nada más."""
    changed = []
    for pkg in PACKAGES:
        src, dst = src_root / pkg, dst_root / pkg
        if not src.is_dir():
            continue
        new_files = {p.relative_to(src) for p in src.rglob('*') if p.is_file() and '__pycache__' not in p.parts}
        for rel in sorted(new_files):
            target = dst / rel
            data = (src / rel).read_bytes()
            if not target.exists() or target.read_bytes() != data:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
                changed.append(f'{pkg}/{rel.as_posix()}')
        if dst.is_dir():
            for old in [p for p in dst.rglob('*') if p.is_file() and '__pycache__' not in p.parts]:
                if old.relative_to(dst) not in new_files and old.suffix in ('.py', '.md', '.json'):
                    old.unlink()
                    changed.append(f'{pkg}/{old.relative_to(dst).as_posix()} (borrado)')
    return changed


# --- flujos -------------------------------------------------------------------------------
def _download(source: str, dest: Path) -> subprocess.CompletedProcess:
    cmd = [sys.executable, '-m', 'pip', 'install', '--no-deps', '--upgrade', '--quiet', '--disable-pip-version-check',
           '--target', str(dest), source]
    return subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=600)


def hot_update(source: str = DEFAULT_SOURCE, check_only: bool = False, root: Path | None = None) -> tuple[int, list[str]]:
    root = root or installed_root()
    if root is None:
        return 1, ['agent-memory no está instalado con pip en este Python']
    before = code_version(root)
    msgs = [f'instalado en: {root} (versión {before})', f'fuente: {source}']
    tmp = Path(tempfile.mkdtemp(prefix='agent-memory-update-'))
    try:
        r = _download(source, tmp)
        if r.returncode != 0:
            return 1, msgs + ['no se pudo descargar la versión nueva:', (r.stderr or r.stdout).strip()[-400:]]
        after = code_version(tmp)
        if after is None:
            return 1, msgs + ['la descarga no contiene agent_memory']
        if after == before and not sync_needed(tmp, root):
            return 0, msgs + ['ya estás en la última versión']
        if check_only:
            return 0, msgs + [f'hay una versión nueva: {after}; ejecuta agent-memory update']
        changed = sync_packages(tmp, root)
        msgs.append(f'actualizado: {before} -> {after} ({len(changed)} archivos)')
        new_req, old_req = _requires(_dist_info(tmp)), _requires(_dist_info(root))
        if new_req != old_req:
            msgs += ['ATENCIÓN: cambiaron las dependencias; cuando puedas, con los agentes cerrados:',
                     f'  {sys.executable} -m pip install --user --upgrade "{source}"']
        msgs += ['nota: `pip show` seguirá mostrando la versión anterior (no se tocan los metadatos de pip); '
                 '`agent-memory --version` muestra la del código', RESTART]
        return 0, msgs
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def sync_needed(src_root: Path, dst_root: Path) -> bool:
    for pkg in PACKAGES:
        for p in (src_root / pkg).rglob('*.py'):
            q = dst_root / pkg / p.relative_to(src_root / pkg)
            if not q.exists() or q.read_bytes() != p.read_bytes():
                return True
    return False


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else ''


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(['git', '-C', str(root), *args], capture_output=True, text=True, encoding='utf-8',
                          errors='replace', timeout=120)


def git_update(root: Path, check_only: bool = False) -> tuple[int, list[str]]:
    msgs = [f'fuente: {root} (instalación editable)']
    fetch = _git(root, 'fetch', '--quiet')
    if fetch.returncode != 0:
        return 1, msgs + [f'git fetch falló: {fetch.stderr.strip()[:200]}']
    behind = _git(root, 'rev-list', '--count', 'HEAD..@{u}').stdout.strip() or '0'
    if behind == '0':
        return 0, msgs + ['ya estás en la última versión']
    if check_only:
        return 0, msgs + [f'hay {behind} commit(s) nuevos; ejecuta agent-memory update']
    if _git(root, 'status', '--porcelain', '--untracked-files=no').stdout.strip():
        return 1, msgs + ['hay cambios locales sin commit en la fuente; no actualizo para no perderlos']
    before = _digest(root / 'pyproject.toml')
    pull = _git(root, 'pull', '--ff-only', '--quiet')
    if pull.returncode != 0:
        return 1, msgs + [f'git pull falló: {pull.stderr.strip()[:200]}']
    msgs.append(f'actualizado: {behind} commit(s) nuevos (versión {code_version(root)})')
    if _digest(root / 'pyproject.toml') != before:
        msgs += ['cambiaron las dependencias o los comandos: reinstala cuando puedas con',
                 f'  {sys.executable} -m pip install --user -e "{root}"']
    msgs.append(RESTART)
    return 0, msgs


def update(check_only: bool = False, source: str | None = None) -> tuple[int, list[str]]:
    if source is None and is_editable():
        root = source_root()
        if root is not None:
            return git_update(root, check_only)
    return hot_update(source or DEFAULT_SOURCE, check_only)
