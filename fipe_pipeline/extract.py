"""Walk brands -> models -> years and collect one price record per combination."""

from __future__ import annotations

import logging
from collections.abc import Iterable

import pandas as pd

log = logging.getLogger(__name__)

ZERO_KM_MODEL_YEAR = 32000  # how FIPE lists the price of a new (0 km) vehicle

COLUMNS = [
    "tipo_veiculo",
    "codigo_fipe",
    "marca",
    "modelo",
    "ano_modelo",
    "is_zero_km",
    "combustivel",
    "sigla_combustivel",
    "mes_referencia",
    "valor",
]


def parse_brl(value: str) -> float:
    """'R$ 10.288,00' -> 10288.0"""
    cleaned = value.replace("R$", "").strip().replace(".", "").replace(",", ".")
    return float(cleaned)


def extract_prices(
    client,
    vehicle_type: str,
    brand_codes: Iterable[str] | None = None,
    max_models_per_brand: int | None = None,
    model_keywords: Iterable[str] | None = None,
) -> pd.DataFrame:
    """Return one row per brand/model/year. A failing model is logged and skipped.

    `model_keywords` keeps only models whose name contains one of them (case-insensitive),
    so a demo crawl can skip the thousands of models no Vehicle Class draws from.
    """
    keywords = [k.lower() for k in model_keywords] if model_keywords else None
    brands = client.brands(vehicle_type)
    if brand_codes is not None:
        wanted = {str(code) for code in brand_codes}
        brands = [b for b in brands if str(b["codigo"]) in wanted]

    records = []
    for brand in brands:
        models = client.models(vehicle_type, brand["codigo"])
        if keywords is not None:
            models = [m for m in models if any(k in m["nome"].lower() for k in keywords)]
        if max_models_per_brand is not None:
            models = models[:max_models_per_brand]
        for model in models:
            try:
                for year in client.years(vehicle_type, brand["codigo"], model["codigo"]):
                    records.append(
                        client.price(vehicle_type, brand["codigo"], model["codigo"], year["codigo"])
                    )
            except Exception:
                log.exception("Skipping %s / %s", brand["nome"], model["nome"])

    return normalize(records, vehicle_type)


def normalize(records: list[dict], vehicle_type: str) -> pd.DataFrame:
    if not records:
        return pd.DataFrame(columns=COLUMNS)

    df = pd.DataFrame.from_records(records).rename(
        columns={
            "CodigoFipe": "codigo_fipe",
            "Marca": "marca",
            "Modelo": "modelo",
            "AnoModelo": "ano_modelo",
            "Combustivel": "combustivel",
            "SiglaCombustivel": "sigla_combustivel",
            "MesReferencia": "mes_referencia",
            "Valor": "valor",
        }
    )
    df["tipo_veiculo"] = vehicle_type
    df["valor"] = df["valor"].map(parse_brl)
    ano = df["ano_modelo"].astype(int)
    df["is_zero_km"] = ano == ZERO_KM_MODEL_YEAR
    df["ano_modelo"] = ano.where(~df["is_zero_km"]).astype("Int64")
    df["mes_referencia"] = df["mes_referencia"].str.strip()
    return df[COLUMNS].drop_duplicates(
        subset=["codigo_fipe", "ano_modelo", "combustivel", "mes_referencia"]
    )
