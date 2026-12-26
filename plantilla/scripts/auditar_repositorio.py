"""Guion de auditoría automática para equipos de MA2001B."""

from __future__ import annotations

import sys
from pathlib import Path

from mxopt.audit import audit_repository


def main() -> int:
    raiz = Path(__file__).resolve().parent.parent
    errores = audit_repository(
        raiz,
        expected_files=["README.md", "codigo/plantilla_modelo.py"],
        check_transparency=False,
    )
    if errores:
        for e in errores:
            print(f"[ERROR] {e}")
        return 1
    print("AUDITORÍA APROBADA")
    return 0


if __name__ == "__main__":
    sys.exit(main())
