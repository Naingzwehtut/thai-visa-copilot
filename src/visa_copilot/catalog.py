"""Loads the structured visa catalog from data/visas.json."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from .config import DEFAULT_DATA_DIR


class UnknownVisaError(KeyError):
    """Raised when a visa id is not in the catalog."""


class Catalog:
    def __init__(self, raw: dict[str, Any]):
        self.last_reviewed: str = raw["last_reviewed"]
        self.disclaimer: str = raw["disclaimer"]
        self._visas: dict[str, dict[str, Any]] = {v["id"]: v for v in raw["visas"]}

    @classmethod
    def load(cls, data_dir: Path = DEFAULT_DATA_DIR) -> Catalog:
        with open(data_dir / "visas.json", encoding="utf-8") as f:
            return cls(json.load(f))

    @property
    def ids(self) -> list[str]:
        return list(self._visas)

    def all(self) -> list[dict[str, Any]]:
        return list(self._visas.values())

    def get(self, visa_id: str) -> dict[str, Any]:
        try:
            return self._visas[visa_id]
        except KeyError:
            raise UnknownVisaError(
                f"Unknown visa id {visa_id!r}. Known ids: {', '.join(self.ids)}"
            ) from None


@lru_cache(maxsize=4)
def get_catalog(data_dir: Path = DEFAULT_DATA_DIR) -> Catalog:
    return Catalog.load(data_dir)
