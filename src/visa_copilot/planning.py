"""Document checklists and cost estimates built from the visa catalog."""

from __future__ import annotations

import math
from typing import Literal

from .catalog import Catalog, get_catalog

ApplyingFrom = Literal["abroad", "in_thailand"]

_IN_THAILAND_EXTRAS = [
    "TM.7 extension form (for extensions at a Thai immigration office)",
    "TM.30 address notification receipt from your landlord or hotel",
    "Copy of passport photo page, latest entry stamp and departure card",
]
_ABROAD_EXTRAS = [
    "Proof of residence in the country where you apply (many embassies require this)",
]
_DEPENDENT_EXTRAS = [
    "For each dependent: passport, plus marriage or birth certificate (translated if needed)",
]


def document_checklist(
    visa_id: str,
    applying_from: ApplyingFrom = "abroad",
    dependents: int = 0,
    catalog: Catalog | None = None,
) -> dict:
    catalog = catalog or get_catalog()
    visa = catalog.get(visa_id)
    items = list(visa["documents"])
    items += _IN_THAILAND_EXTRAS if applying_from == "in_thailand" else _ABROAD_EXTRAS
    if dependents:
        items += _DEPENDENT_EXTRAS
    return {
        "visa_id": visa_id,
        "visa_name": visa["name"],
        "applying_from": applying_from,
        "documents": items,
        "source": visa["source"],
        "note": catalog.disclaimer,
    }


def estimate_costs(
    visa_id: str,
    years: float = 1,
    dependents: int = 0,
    catalog: Catalog | None = None,
) -> dict:
    """Rough government-fee estimate for staying `years` on a visa."""
    catalog = catalog or get_catalog()
    visa = catalog.get(visa_id)
    if years <= 0:
        raise ValueError("years must be positive")

    lines: list[dict] = []
    people = 1 + dependents
    validity = visa.get("validity_years") or 0

    # Visas valid for a year or more are re-issued when they expire.
    applications = math.ceil(years / validity) if validity >= 1 else 1
    lines.append(
        {
            "item": f"{visa['name']} fee x{applications} application(s) x{people} person(s)",
            "thb": visa["fee_thb"] * applications * people,
        }
    )

    # Short visas are kept alive by yearly extensions at immigration.
    if validity < 1 and visa.get("extension_fee_thb") and years > 0.25:
        extensions = math.ceil(years) if visa_id not in {"visa_exemption", "tourist_visa"} else 1
        lines.append(
            {
                "item": f"Extension of stay x{extensions} x{people} person(s)",
                "thb": visa["extension_fee_thb"] * extensions * people,
            }
        )
    elif visa_id == "dtv" and years > 0.5:
        # Each DTV entry can be extended once for 180 days.
        extensions = math.ceil(years)
        lines.append(
            {
                "item": f"180-day DTV extension x{extensions} x{people} person(s)",
                "thb": visa["extension_fee_thb"] * extensions * people,
            }
        )

    return {
        "visa_id": visa_id,
        "visa_name": visa["name"],
        "years": years,
        "dependents": dependents,
        "lines": lines,
        "total_thb": sum(line["thb"] for line in lines),
        "excludes": "Agency fees, insurance, translations, travel and money you must hold in savings",
        "note": catalog.disclaimer,
    }
