import sys
from datetime import datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from memory.models import Fact  # noqa: E402


def D(s: str) -> datetime:
    """Fecha corta: '2026-01-10' o '2026-01-10T09:00'."""
    return datetime.fromisoformat(s)


def fact(attribute, value, content=None, subject='usuario', cardinality='single', type='semantic',
         importance=6, action='set', keywords=None, evidence=''):
    return Fact(subject=subject, attribute=attribute, value=value, content=content or f'{subject} {attribute} {value}',
                keywords=keywords or [], cardinality=cardinality, type=type, importance=importance,
                action=action, evidence=evidence)


@pytest.fixture
def laura_facts():
    s1 = [fact('ciudad_residencia', 'Bogotá', 'Laura vive en Bogotá',
               keywords=['vive', 'vivía', 'reside', 'ciudad', 'domicilio', 'mudanza']),
          fact('alergia', 'penicilina', 'Laura es alérgica a la penicilina', cardinality='multi', importance=10,
               keywords=['alergia', 'alérgica', 'medicamento'])]
    s2 = [fact('ciudad_residencia', 'Cartagena', 'Laura vive en Cartagena',
               keywords=['vive', 'vivía', 'reside', 'ciudad', 'domicilio', 'mudanza'])]
    return [s1, s2]
