"""Interfaz visual de Instinct (Pygame)."""

import os
import sys

# Evita el mensaje de bienvenida de pygame al importar desde tests/CLI.
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

__all__ = ["main"]


def main(argv=None):
    """Punto de entrada de la aplicación visual (`run_ui.py` / `instinct-ui`)."""
    from ui.app import run

    if argv is None:
        argv = sys.argv[1:]
    return run(argv)
