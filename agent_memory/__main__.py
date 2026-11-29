"""Permite `python -m agent_memory …` (mismo comportamiento que el ejecutable agent-memory)."""
import sys

from .cli import main

sys.exit(main())
