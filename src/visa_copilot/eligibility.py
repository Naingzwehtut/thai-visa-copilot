"""Deterministic eligibility rules.

The language model never decides eligibility by itself: it collects facts from the
user, then calls this engine, which applies explicit thresholds from the catalog.
That keeps answers consistent, testable and explainable.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field

from .catalog import Catalog, get_catalog

Purpose = Literal[
    "tourism",
    "remote_work",
    "soft_power",
    "retirement",
    "study",
    "employment",
    "marriage",
    "investment",
    "long_stay",
]


class Status(StrEnum):
    LIKELY = "likely"
    POSSIBLE = "possible"
    UNLIKELY = "unlikely"


class Profile(BaseModel):
    """What we know about the applicant. Unknown fields stay None."""

    purpose: Purpose
    age: int | None = Field(default=None, ge=0, le=120)
    savings_thb: float | None = Field(default=None, ge=0)
    monthly_income_thb: float | None = Field(default=None, ge=0)
    annual_income_usd: float | None = Field(default=None, ge=0)
    works_for_foreign_employer: bool | None = None
    has_thai_job_offer: bool | None = None
    married_to_thai: bool | None = None
    enrolled_in_thai_school: bool | None = None
    planned_stay_days: int | None = Field(default=None, ge=1)


class Match(BaseModel):
    visa_id: str
    name: str
    status: Status
    reasons: list[str] = []
    missing_info: list[str] = []


_ORDER = {Status.LIKELY: 0, Status.POSSIBLE: 1, Status.UNLIKELY: 2}


class _Check:
    """Collects reasons while evaluating one visa."""

    def __init__(self) -> None:
        self.fail: list[str] = []
        self.ok: list[str] = []
        self.unknown: list[str] = []

    def require(self, value: object, passed: bool, ok_msg: str, fail_msg: str, ask: str) -> None:
        if value is None:
            self.unknown.append(ask)
        elif passed:
            self.ok.append(ok_msg)
        else:
            self.fail.append(fail_msg)

    def status(self) -> Status:
        if self.fail:
            return Status.UNLIKELY
        return Status.POSSIBLE if self.unknown else Status.LIKELY


def _money(value: float) -> str:
    return f"{value:,.0f}"


def _savings_or_income(c: _Check, p: Profile, savings_min: float, income_min: float) -> None:
    has_savings = p.savings_thb is not None and p.savings_thb >= savings_min
    has_income = p.monthly_income_thb is not None and p.monthly_income_thb >= income_min
    if has_savings or has_income:
        c.ok.append(
            f"Meets the financial requirement ({_money(savings_min)} THB savings "
            f"or {_money(income_min)} THB/month income)"
        )
    elif p.savings_thb is None and p.monthly_income_thb is None:
        c.unknown.append("savings in THB or monthly income in THB")
    else:
        c.fail.append(
            f"Needs {_money(savings_min)} THB savings or {_money(income_min)} THB/month income"
        )


def _evaluate_one(visa: dict, p: Profile) -> Match:
    c = _Check()
    vid = visa["id"]

    if p.purpose not in visa["purposes"]:
        c.fail.append(f"Not designed for the purpose '{p.purpose}'")

    if "min_age" in visa:
        c.require(
            p.age,
            p.age is not None and p.age >= visa["min_age"],
            f"Meets the minimum age of {visa['min_age']}",
            f"Must be at least {visa['min_age']} years old",
            "age",
        )

    if vid == "dtv":
        c.require(
            p.savings_thb,
            p.savings_thb is not None and p.savings_thb >= visa["min_savings_thb"],
            f"Has at least {_money(visa['min_savings_thb'])} THB in savings",
            f"Needs at least {_money(visa['min_savings_thb'])} THB in savings",
            "savings in THB",
        )
        if p.purpose == "remote_work":
            c.require(
                p.works_for_foreign_employer,
                bool(p.works_for_foreign_employer),
                "Works for an employer or clients outside Thailand",
                "DTV remote work must be for employers or clients outside Thailand",
                "whether you work for an employer or clients outside Thailand",
            )
    elif vid == "ltr":
        c.require(
            p.annual_income_usd,
            p.annual_income_usd is not None
            and p.annual_income_usd >= visa["min_annual_income_usd"],
            f"Income meets the usual USD {_money(visa['min_annual_income_usd'])}/year level",
            f"Most LTR categories need about USD {_money(visa['min_annual_income_usd'])}/year",
            "annual income in USD",
        )
    elif vid == "retirement":
        _savings_or_income(c, p, visa["min_savings_thb"], visa["min_monthly_income_thb"])
    elif vid == "marriage":
        c.require(
            p.married_to_thai,
            bool(p.married_to_thai),
            "Legally married to a Thai citizen",
            "Requires a legal marriage to a Thai citizen",
            "whether you are legally married to a Thai citizen",
        )
        _savings_or_income(c, p, visa["min_savings_thb"], visa["min_monthly_income_thb"])
    elif vid == "business":
        c.require(
            p.has_thai_job_offer,
            bool(p.has_thai_job_offer),
            "Has a job offer from a Thai employer",
            "Requires a job offer from a Thai employer (plus a work permit)",
            "whether you have a job offer from a Thai employer",
        )
    elif vid == "education":
        c.require(
            p.enrolled_in_thai_school,
            bool(p.enrolled_in_thai_school),
            "Accepted by an accredited Thai institution",
            "Requires acceptance at an accredited Thai school",
            "whether you are accepted at an accredited Thai school",
        )
    elif vid in {"visa_exemption", "tourist_visa"} and p.planned_stay_days:
        c.require(
            p.planned_stay_days,
            p.planned_stay_days <= 90,
            "Planned stay fits within 60 days plus a 30-day extension",
            "Stays longer than 90 days need a long-stay visa",
            "planned length of stay",
        )
    elif vid == "privilege":
        c.ok.append("No age, income or savings requirement; membership fee applies")

    return Match(
        visa_id=vid,
        name=visa["name"],
        status=c.status(),
        reasons=c.ok + c.fail,
        missing_info=c.unknown,
    )


def evaluate(profile: Profile, catalog: Catalog | None = None) -> list[Match]:
    """Return every visa ranked from most to least suitable for the profile."""
    catalog = catalog or get_catalog()
    matches = [_evaluate_one(v, profile) for v in catalog.all()]
    return sorted(matches, key=lambda m: (_ORDER[m.status], len(m.missing_info)))
