import subprocess
from pathlib import Path

import agent_memory.update as up


def pkg_tree(root: Path, version: str, extra: dict | None = None, requires=('mcp>=2.0,<3',)) -> Path:
    files = {
        'agent_memory/__init__.py': f"__version__ = '{version}'\n",
        'agent_memory/cli.py': f'# cli {version}\n',
        'memory/__init__.py': '',
        'memory/service.py': f'# service {version}\n',
        'eval/__init__.py': '',
        f'agent_memory-{version}.dist-info/METADATA': 'Name: agent-memory\n' + ''.join(
            f'Requires-Dist: {r}\n' for r in requires),
        **(extra or {}),
    }
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding='utf-8')
    return root


def test_sync_copies_and_removes_stale(tmp_path):
    old = pkg_tree(tmp_path / 'site', '0.1.0', {'memory/viejo.py': 'x', 'agent_memory/__pycache__/a.pyc': 'c'})
    exe = old / 'agent-memory.exe'
    exe.write_bytes(b'EXE')
    new = pkg_tree(tmp_path / 'nuevo', '0.2.0')
    changed = up.sync_packages(new, old)
    assert up.code_version(old) == '0.2.0'
    assert not (old / 'memory' / 'viejo.py').exists() and 'memory/viejo.py (borrado)' in changed
    assert (old / 'agent_memory' / '__pycache__' / 'a.pyc').exists()      # caché intacta
    assert exe.read_bytes() == b'EXE'                                      # el ejecutable no se toca
    assert up.sync_packages(new, old) == []                                # idempotente


def test_hot_update_flow(tmp_path, monkeypatch):
    site = pkg_tree(tmp_path / 'site', '0.3.1')

    def fake_download(source, dest):
        pkg_tree(dest, '0.3.2')
        return subprocess.CompletedProcess([], 0, '', '')
    monkeypatch.setattr(up, '_download', fake_download)
    code, msgs = up.hot_update('fuente', check_only=True, root=site)
    assert code == 0 and any('0.3.2' in m for m in msgs) and up.code_version(site) == '0.3.1'
    code, msgs = up.hot_update('fuente', root=site)
    assert code == 0 and any('0.3.1 -> 0.3.2' in m for m in msgs) and up.code_version(site) == '0.3.2'
    assert not any('dependencias' in m for m in msgs)
    code, msgs = up.hot_update('fuente', root=site)
    assert msgs[-1] == 'ya estás en la última versión'


def test_hot_update_warns_on_new_dependencies(tmp_path, monkeypatch):
    site = pkg_tree(tmp_path / 'site', '0.3.1')
    monkeypatch.setattr(up, '_download', lambda s, d: (pkg_tree(d, '0.4.0', requires=('mcp>=3',)),
                                                     subprocess.CompletedProcess([], 0, '', ''))[1])
    code, msgs = up.hot_update('fuente', root=site)
    assert code == 0 and any('cambiaron las dependencias' in m for m in msgs)


def test_hot_update_download_error(tmp_path, monkeypatch):
    site = pkg_tree(tmp_path / 'site', '0.3.1')
    monkeypatch.setattr(up, '_download', lambda s, d: subprocess.CompletedProcess([], 1, '', 'sin red'))
    code, msgs = up.hot_update('fuente', root=site)
    assert code == 1 and 'sin red' in msgs[-1] and up.code_version(site) == '0.3.1'


def test_installed_root_found():
    assert up.installed_root() is not None          # el .venv del repo tiene agent-memory instalado
