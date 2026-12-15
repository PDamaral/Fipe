from typing import ClassVar

import pytest

from fipe_pipeline.extract import COLUMNS, extract_prices, parse_brl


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
        return self.year_codes

    year_codes: ClassVar = [{"codigo": "2022-1"}, {"codigo": "2023-1"}]
    prices: ClassVar = {2022: "R$ 15.990,00", 2023: "R$ 17.450,50", 32000: "R$ 19.200,00"}

    def price(self, vehicle_type, brand, model, year):
        ano = int(year.split("-")[0])
        return {
            "Valor": self.prices[ano],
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


class FakeClientWithZeroKm(FakeClient):
    """FIPE lists the 0 km price as model year 32000."""

    year_codes: ClassVar = [{"codigo": "2023-1"}, {"codigo": "32000-1"}]


def test_extract_marks_zero_km_prices():
    df = extract_prices(FakeClientWithZeroKm(), "carros", brand_codes=["1"])

    zero_km = df[df["is_zero_km"]]
    used = df[~df["is_zero_km"]]
    assert zero_km["valor"].tolist() == [19200.0]
    assert zero_km["ano_modelo"].isna().all()
    assert used["ano_modelo"].tolist() == [2023]


def test_extract_can_keep_only_models_matching_keywords():
    df = extract_prices(FakeClient(), "motos", brand_codes=["1"], model_keywords=["cg"])

    assert set(df["modelo"]) == {"CG 160"}
    assert len(df) == 2  # CG 160's two model years; the broken model is never requested
