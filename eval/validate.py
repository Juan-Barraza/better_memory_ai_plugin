"""Validador de escenarios: python -m eval.validate data/scenarios (ver m12a)."""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

from memory.config import norm

TYPES = {'vigente', 'contradiccion', 'historica', 'ruido', 'critico', 'ausente', 'olvido', 'hilo'}
PERSONAL_HINTS = ('mudanza', 'alergia', 'mascota', 'fumar', 'dieta', 'ana', 'trivial', 'ruido')


def _iso(v) -> datetime | None:
    try:
        return datetime.fromisoformat(v)
    except (TypeError, ValueError):
        return None


def validate_file(path: Path) -> tuple[list[str], list[str], dict | None]:
    name = path.name
    errors, warns = [], []
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except Exception as e:  # noqa: BLE001
        return [f'{name}: JSON inválido ({e.__class__.__name__}: línea {getattr(e, "lineno", "?")})'], [], None
    if not isinstance(data, dict):
        return [f'{name}: el archivo debe ser un objeto JSON'], [], None
    if data.get('id') != path.stem:
        errors.append(f'{name}: id «{data.get("id")}» no coincide con el nombre del archivo «{path.stem}»')
    if data.get('split') not in ('dev', 'test'):
        errors.append(f'{name}: split debe ser dev o test')
    sessions = data.get('sessions') or []
    if not sessions:
        errors.append(f'{name}: falta sessions')
    prev = None
    first = None
    for i, s in enumerate(sessions, 1):
        t = _iso(s.get('time'))
        if t is None:
            errors.append(f'{name}, sesión {i}: time no es ISO')
            continue
        first = first or t
        if prev and t < prev:
            errors.append(f'{name}, sesión {i}: las sesiones no están en orden creciente')
        prev = t
        msgs = s.get('messages') or []
        if not msgs:
            errors.append(f'{name}, sesión {i}: sin mensajes')
        for j, m in enumerate(msgs, 1):
            if m.get('role') not in ('user', 'assistant'):
                errors.append(f'{name}, sesión {i}, mensaje {j}: role debe ser user o assistant')
            if not str(m.get('content') or '').strip():
                errors.append(f'{name}, sesión {i}, mensaje {j}: contenido vacío')
    questions = data.get('questions') or []
    if len(questions) < 3:
        errors.append(f'{name}: mínimo 3 preguntas (hay {len(questions)})')
    ids = set()
    for q in questions:
        qid = q.get('id', '?')
        if qid in ids:
            errors.append(f'{name}, pregunta {qid}: id repetido')
        ids.add(qid)
        t = _iso(q.get('at_time'))
        if t is None:
            errors.append(f'{name}, pregunta {qid}: at_time no es ISO')
        elif first and t < first:
            errors.append(f'{name}, pregunta {qid}: at_time anterior a la primera sesión')
        if q.get('type') not in TYPES:
            errors.append(f'{name}, pregunta {qid}: type «{q.get("type")}» no válido')
        exp = q.get('expected_any') or []
        if not exp:
            errors.append(f'{name}, pregunta {qid}: falta expected_any')
        if not str(q.get('question') or '').strip():
            errors.append(f'{name}, pregunta {qid}: falta question')
        for k in list(exp) + list(q.get('stale_any') or []):
            if k != norm(k):
                warns.append(f'{name}, pregunta {qid}: «{k}» debería ir en minúsculas y sin tildes ({norm(k)})')
        if q.get('type') == 'ausente' and 'no lo se' not in [norm(k) for k in exp]:
            errors.append(f'{name}, pregunta {qid}: las preguntas ausente deben incluir «no lo se» en expected_any')
    return errors, warns, data


def validate_paths(paths: list[Path]) -> int:
    files: list[Path] = []
    for p in paths:
        files += sorted(p.glob('*.json')) if p.is_dir() else [p]
    if not files:
        print('No hay escenarios para validar.')
        return 1
    total_err = 0
    hilo, non_personal = 0, 0
    for f in files:
        errors, warns, data = validate_file(f)
        for w in warns:
            print(f'AVISO {w}')
        for e in errors:
            print(f'ERROR {e}')
        if not errors:
            print(f'OK {f.name}')
        total_err += len(errors)
        if data:
            hilo += sum(1 for q in data.get('questions') or [] if q.get('type') == 'hilo')
            if not any(h in f.stem for h in PERSONAL_HINTS):
                non_personal += 1
    if hilo < 6:
        print(f'AVISO conjunto: hay {hilo} preguntas tipo hilo (se recomiendan al menos 6)')
    if non_personal < 3:
        print(f'AVISO conjunto: hay {non_personal} escenarios de temas no personales (se recomiendan al menos 3)')
    return 1 if total_err else 0


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding='utf-8')
        except Exception:  # noqa: BLE001
            pass
    args = argv if argv is not None else sys.argv[1:]
    return validate_paths([Path(a) for a in (args or ['data/scenarios'])])


if __name__ == '__main__':
    sys.exit(main())
