"""Plantilla base de optimización determinista para equipos de MA2001B."""

from __future__ import annotations

from pathlib import Path

from mxopt.datamexico import DataMexicoClient
from mxopt.solvers import verify_solver_agreement


def obtener_rutas() -> dict[str, Path]:
    """Devuelve las rutas relativas portables del proyecto."""
    raiz = Path(__file__).resolve().parent.parent
    return {"raiz": raiz, "datos": raiz / "datos", "figuras": raiz / "figuras", "tablas": raiz / "tablas"}


def main() -> None:
    """Punto de entrada de ejemplo para consulta de Data México y verificación cruzada."""
    client = DataMexicoClient()
    cubos = client.search_cubes("remesas")
    print(f"Cubos disponibles de ejemplo: {len(cubos)}")
    verify_solver_agreement({"modelo_a": 1.0, "modelo_b": 1.0}, tol=1e-4)


if __name__ == "__main__":
    main()
