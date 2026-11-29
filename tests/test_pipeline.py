import sqlite3

import pytest

from fipe_pipeline.extract import COLUMNS, extract_prices, parse_brl
from fipe_pipeline.load import load_prices


class FakeClient:
    """Mimics the FIPE API shape with one brand, two models and a broken model."""

    def brands(self, vehicle_type):
        return [{"codigo": "1", "nome": "Honda"}, {"codigo": "2", "nome": "Yamaha"}]

    def models(self, vehicle_type, brand):
        return [
            {"codigo": 10, "nome": "CG 160"},
            {"codigo": 11, "nome": "Broken"},
        ]

    def years(self, vehicle_type, brand, model):
        if model == 11:
            raise RuntimeError("API error")
        return [{"codigo": "2022-1"}, {"codigo": "2023-1"}]

    def price(self, vehicle_type, brand, model, year):
        ano = int(year.split("-")[0])
        return {
            "Valor": "R$ 15.990,00" if ano == 2022 else "R$ 17.450,50",
            "Marca": "Honda" if brand == "1" else "Yamaha",
            "Modelo": "CG 160",
            "AnoModelo": ano,
            "Combustivel": "Gasolina",
            "CodigoFipe": f"81100{brand}-0",
            "MesReferencia": "novembro de 2026 ",
            "TipoVeiculo": 2,
            "SiglaCombustivel": "G",
        }


def test_parse_brl():
    assert parse_brl("R$ 10.288,00") == 10288.0
    assert parse_brl("R$ 1.234.567,89") == pytest.approx(1234567.89)


def test_extract_filters_brands_and_skips_broken_models():
    df = extract_prices(FakeClient(), "motos", brand_codes=["1"])
    assert list(df.columns) == COLUMNS
    assert len(df) == 2
    assert set(df["marca"]) == {"Honda"}
    assert df["valor"].tolist() == [15990.0, 17450.5]
    assert (df["mes_referencia"] == "novembro de 2026").all()
    assert (df["tipo_veiculo"] == "motos").all()


def test_load_is_idempotent_per_month():
    con = sqlite3.connect(":memory:")
    df = extract_prices(FakeClient(), "motos")

    assert load_prices(df, con) == 4
    assert load_prices(df, con) == 4  # same month again replaces, not duplicates

    (count,) = con.execute("SELECT COUNT(*) FROM tabela_fipe").fetchone()
    assert count == 4


def test_load_empty_frame_writes_nothing():
    con = sqlite3.connect(":memory:")
    df = extract_prices(FakeClient(), "motos", brand_codes=["999"])
    assert df.empty
    assert load_prices(df, con) == 0
