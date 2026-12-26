"""Extracción reproducible de remesas por alcaldía en la Ciudad de México desde Data México."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

from mxopt.datamexico import DataMexicoClient, audit_geo_completeness, load_or_fetch

DEFAULT_PARAMS: dict[str, str] = {
    "cube": "banxico_mun_income_remittances",
    "drilldowns": "Municipality,Quarter",
    "measures": "Remittance Amount",
    "State": "9",
    "locale": "es",
}
SNAPSHOT_NAME: str = "remesas_cdmx_2026-12.csv"


def obtener_directorio_datos() -> Path:
    """Devuelve la ruta relativa portable del directorio de datos."""
    return Path(__file__).resolve().parent


def cargar_o_descargar(preferir_en_vivo: bool = True) -> tuple[pd.DataFrame, str]:
    """Obtiene la serie histórica desde Data México con respaldo en instantánea CSV vía mxopt."""
    ruta_csv = obtener_directorio_datos() / SNAPSHOT_NAME
    client = DataMexicoClient()
    tabla, origen = load_or_fetch(
        client=client,
        cube=DEFAULT_PARAMS["cube"],
        drilldowns=["Municipality", "Quarter"],
        measures=["Remittance Amount"],
        snapshot_path=ruta_csv,
        cuts={"State": DEFAULT_PARAMS["State"]},
        locale=DEFAULT_PARAMS["locale"],
        prefer_live=preferir_en_vivo,
        hf_repo_id="julihocc/ma2001b-datamexico-datasets",
    )
    if "Municipality ID" in tabla.columns:
        tabla = tabla.rename(
            columns={
                "Municipality ID": "clave_alcaldia",
                "Municipality": "alcaldia",
                "Quarter ID": "trimestre_id",
                "Quarter": "trimestre",
                "Remittance Amount": "remesas_usd",
            }
        )
        tabla["clave_alcaldia"] = tabla["clave_alcaldia"].astype(int)
        tabla["trimestre_id"] = tabla["trimestre_id"].astype(int)
        tabla["remesas_usd"] = tabla["remesas_usd"].astype(float)
        tabla["remesas_musd"] = tabla["remesas_usd"] / 1_000_000.0
        tabla = tabla.sort_values(["clave_alcaldia", "trimestre_id"]).reset_index(drop=True)
        tabla.to_csv(ruta_csv, index=False, encoding="utf-8")
    return tabla, origen


def resumir_auditoria(tabla: pd.DataFrame) -> dict[str, Any]:
    """Calcula estadísticas de auditoría separando registros válidos y código 9999."""
    geo_stats = audit_geo_completeness(
        tabla,
        geo_col="clave_alcaldia",
        value_col="remesas_usd",
        unknown_codes=(9999,),
        valid_range=(9002, 9017),
    )
    validos = tabla[tabla["clave_alcaldia"].between(9002, 9017)].copy()
    ultimos_cuatro = sorted(validos["trimestre"].unique())[-4:]
    ventana = validos[validos["trimestre"].isin(ultimos_cuatro)]
    return {
        "total_registros_crudos": geo_stats["total_rows"],
        "registros_validos_16_alcaldias": geo_stats["valid_rows"],
        "registros_no_informado_9999": geo_stats["unknown_rows"],
        "participacion_no_informado_pct": geo_stats["unknown_share_pct"],
        "primer_trimestre": str(validos["trimestre"].min()),
        "ultimo_trimestre": str(validos["trimestre"].max()),
        "ventana_reciente_4q": ultimos_cuatro,
        "total_cdmx_4q_musd": round(float(ventana["remesas_musd"].sum()), 4),
    }


def main() -> None:
    """Ejecuta la extracción reproducible y reporta el resumen de auditoría."""
    tabla, origen = cargar_o_descargar(preferir_en_vivo=True)
    auditoria = resumir_auditoria(tabla)
    auditoria["origen"] = origen
    ruta_auditoria = obtener_directorio_datos() / "auditoria_extraccion.json"
    ruta_auditoria.write_text(json.dumps(auditoria, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(auditoria, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
