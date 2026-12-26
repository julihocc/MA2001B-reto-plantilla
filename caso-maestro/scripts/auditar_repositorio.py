"""Guion de verificación automática del repositorio del caso maestro (MA2001B)."""

from __future__ import annotations

import sys
from pathlib import Path

from mxopt.audit import audit_repository
from mxopt.datamexico import sync_dataset_manifest

ARCHIVOS_ESPERADOS: tuple[str, ...] = (
    "README.md",
    "requirements.txt",
    "datos/remesas_cdmx_2026-12.csv",
    "datos/parametros_alcaldias_cdmx.csv",
    "datos/diccionario_datos.md",
    "datos/resultados_resumen.json",
    "codigo/resolver_caso_maestro.py",
    "codigo/cuaderno_caso_maestro.ipynb",
    "figuras/fig1_remesas_alcaldias.pdf",
    "figuras/fig2_lp_vs_mip_brecha.pdf",
    "figuras/fig3_red_centros_cdmx.pdf",
    "figuras/fig4_escenarios_sensibilidad.pdf",
    "tablas/tab1_descriptivos_remesas.tex",
    "tablas/tab2_comparacion_modelos.tex",
    "tablas/tab3_precios_sombra.tex",
    "tablas/tab4_escenarios_politica.tex",
    "articulo/referencias.bib",
    "articulo/articulo_caso_maestro.tex",
    "articulo/articulo_caso_maestro.pdf",
    "entregables/ficha-ejecutiva-sedeco.tex",
    "entregables/ficha-ejecutiva-sedeco.pdf",
    "entregables/guion-video-5min.md",
    "poster/poster_caso_maestro.tex",
    "poster/poster_caso_maestro.pdf",
)


def main() -> int:
    """Ejecuta la lista de verificación completa vía mxopt.audit y devuelve 0 si todo aprueba."""
    raiz = Path(__file__).resolve().parent.parent
    manifiesto = raiz / "datos" / "datasets.json"
    if manifiesto.exists():
        sync_dataset_manifest(manifiesto, target_dir=raiz / "datos")
    errores = audit_repository(
        raiz,
        expected_files=ARCHIVOS_ESPERADOS,
        tex_files=[raiz / "articulo" / "articulo_caso_maestro.tex"],
        bib_path=raiz / "articulo" / "referencias.bib",
        notebooks=[raiz / "codigo" / "cuaderno_caso_maestro.ipynb"],
        check_transparency=True,
    )

    if errores:
        print("AUDITORÍA FALLIDA:")
        for err in errores:
            print(f"  [ERROR] {err}")
        return 1

    print("AUDITORÍA APROBADA: 100 % de las verificaciones superadas.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
