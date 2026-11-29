"""Small client for the public FIPE API (parallelum.com.br)."""

from __future__ import annotations

import time

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

BASE_URL = "https://parallelum.com.br/fipe/api/v1"
VEHICLE_TYPES = ("carros", "motos", "caminhoes")


class FipeClient:
    def __init__(self, base_url: str = BASE_URL, delay: float = 1.0, timeout: float = 30.0):
        self.base_url = base_url.rstrip("/")
        self.delay = delay
        self.timeout = timeout
        self.session = requests.Session()
        retry = Retry(total=5, backoff_factor=2, status_forcelist=(429, 500, 502, 503, 504))
        self.session.mount("https://", HTTPAdapter(max_retries=retry))

    def _get(self, path: str):
        response = self.session.get(f"{self.base_url}/{path}", timeout=self.timeout)
        response.raise_for_status()
        if self.delay:
            time.sleep(self.delay)
        return response.json()

    def brands(self, vehicle_type: str) -> list[dict]:
        return self._get(f"{vehicle_type}/marcas")

    def models(self, vehicle_type: str, brand: str) -> list[dict]:
        return self._get(f"{vehicle_type}/marcas/{brand}/modelos")["modelos"]

    def years(self, vehicle_type: str, brand: str, model: str) -> list[dict]:
        return self._get(f"{vehicle_type}/marcas/{brand}/modelos/{model}/anos")

    def price(self, vehicle_type: str, brand: str, model: str, year: str) -> dict:
        return self._get(f"{vehicle_type}/marcas/{brand}/modelos/{model}/anos/{year}")
