"""Configuración resuelta: entorno > plugin de Claude Code > TOML de proyecto > TOML global > constantes."""
from __future__ import annotations

import os
import sys
import tomllib
from dataclasses import dataclass, fields
from datetime import datetime
from pathlib import Path
from typing import Mapping

from memory.config import DEFAULT_RECALL_BUDGET, EXTRACT_MODEL

TOML_NAME = 'agent-memory.toml'
DB_DIR = '.agent-memory'


@dataclass
class Settings:
    project_root: Path
    db_path: Path
    scope: str = 'project'
    recall_budget: int = DEFAULT_RECALL_BUDGET
    incremental: bool = True
    show_history: bool = True
    episodes: bool = True
    auto_recall: bool = True
    extract_mode: str = 'host'
    extract_model: str = EXTRACT_MODEL


_KEYS = ['scope', 'recall_budget', 'incremental', 'show_history', 'episodes', 'auto_recall',
         'extract_mode', 'extract_model']
_TOML_MAP = {'scope': ('memory', 'scope'), 'recall_budget': ('memory', 'recall_budget'),
             'incremental': ('memory', 'incremental'), 'show_history': ('memory', 'show_history'),
             'episodes': ('memory', 'episodes'), 'auto_recall': ('memory', 'auto_recall'),
             'extract_mode': ('extract', 'mode'), 'extract_model': ('extract', 'model')}


def now() -> datetime:
    return datetime.now().replace(microsecond=0)


def _warn(msg: str) -> None:
    print(f'agent-memory: {msg}', file=sys.stderr)


def find_project_root(start: Path) -> Path:
    start = Path(start).resolve()
    for p in [start, *start.parents]:
        if (p / '.git').exists() or (p / TOML_NAME).exists():
            return p
    return start


def _read_toml(path: Path) -> dict:
    try:
        with open(path, 'rb') as fh:
            return tomllib.load(fh)
    except FileNotFoundError:
        return {}
    except Exception as e:  # noqa: BLE001
        _warn(f'no se pudo leer {path}: {e}')
        return {}


def _from_toml(data: dict, key: str):
    sec, name = _TOML_MAP[key]
    return (data.get(sec) or {}).get(name)


def _coerce(key: str, value, default):
    if value is None or value == '':
        return default
    if isinstance(default, bool):
        if isinstance(value, bool):
            return value
        return str(value).strip().lower() in ('1', 'true', 'yes', 'si', 'sí', 'on')
    if isinstance(default, int):
        try:
            n = int(float(value))
        except (TypeError, ValueError):
            _warn(f'valor inválido para {key}: {value!r}; uso {default}')
            return default
        return max(50, min(2000, n)) if key == 'recall_budget' else n
    v = str(value).strip()
    if key == 'scope' and v not in ('project', 'global'):
        _warn(f'scope inválido {v!r}; uso project')
        return 'project'
    if key == 'extract_mode' and v not in ('host', 'api'):
        _warn(f'extract_mode inválido {v!r}; uso host')
        return 'host'
    return v


def load_settings(cwd: Path | str | None = None, env: Mapping[str, str] | None = None) -> Settings:
    env = os.environ if env is None else env
    # Una ruta fijada que no existe en esta máquina (p. ej. un plugin copiado de otro equipo) se ignora.
    fixed = [p for p in (env.get('AGENT_MEMORY_PROJECT'), env.get('CLAUDE_PROJECT_DIR')) if p and Path(p).is_dir()]
    start = fixed[0] if fixed else (cwd or os.getcwd())
    root = find_project_root(Path(start))
    home = Path(env.get('AGENT_MEMORY_HOME') or Path.home())
    project_toml = _read_toml(root / TOML_NAME)
    global_toml = _read_toml(home / DB_DIR / 'config.toml')
    defaults = {f.name: f.default for f in fields(Settings) if f.name in _KEYS}
    values = {}
    for key in _KEYS:
        up = key.upper()
        candidates = [env.get(f'AGENT_MEMORY_{up}'), env.get(f'CLAUDE_PLUGIN_OPTION_{up}'),
                      _from_toml(project_toml, key), _from_toml(global_toml, key)]
        raw = next((c for c in candidates if c not in (None, '')), None)
        values[key] = _coerce(key, raw, defaults[key])
    if env.get('AGENT_MEMORY_DB'):
        db = Path(env['AGENT_MEMORY_DB'])
    elif values['scope'] == 'global':
        db = home / DB_DIR / 'global.db'
    else:
        db = root / DB_DIR / 'memory.db'
    return Settings(project_root=root, db_path=db, **values)
