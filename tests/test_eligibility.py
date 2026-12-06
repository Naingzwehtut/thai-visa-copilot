import pytest
from pydantic import ValidationError

from visa_copilot.eligibility import Profile, Status, evaluate


def by_id(matches):
    return {m.visa_id: m for m in matches}


def test_remote_worker_with_savings_is_likely_dtv(catalog):
    p = Profile(purpose="remote_work", age=29, savings_thb=600_000, works_for_foreign_employer=True)
    matches = evaluate(p, catalog)
    assert matches[0].visa_id == "dtv"
    assert matches[0].status is Status.LIKELY


def test_remote_worker_without_enough_savings_is_unlikely_dtv(catalog):
    p = Profile(purpose="remote_work", age=29, savings_thb=100_000, works_for_foreign_employer=True)
    dtv = by_id(evaluate(p, catalog))["dtv"]
    assert dtv.status is Status.UNLIKELY
    assert any("500,000" in r for r in dtv.reasons)


def test_dtv_remote_work_for_thai_clients_is_rejected(catalog):
    p = Profile(
        purpose="remote_work", age=29, savings_thb=600_000, works_for_foreign_employer=False
    )
    assert by_id(evaluate(p, catalog))["dtv"].status is Status.UNLIKELY


def test_missing_facts_make_match_possible_and_list_questions(catalog):
    dtv = by_id(evaluate(Profile(purpose="remote_work"), catalog))["dtv"]
    assert dtv.status is Status.POSSIBLE
    assert "age" in dtv.missing_info
    assert "savings in THB" in dtv.missing_info


def test_high_earning_remote_worker_also_qualifies_for_ltr(catalog):
    p = Profile(
        purpose="remote_work",
        age=40,
        savings_thb=2_000_000,
        annual_income_usd=120_000,
        works_for_foreign_employer=True,
    )
    likely = {m.visa_id for m in evaluate(p, catalog) if m.status is Status.LIKELY}
    assert {"dtv", "ltr"} <= likely


@pytest.mark.parametrize(
    ("savings", "income", "expected"),
    [
        (800_000, None, Status.LIKELY),
        (None, 70_000, Status.LIKELY),
        (300_000, 20_000, Status.UNLIKELY),
        (None, None, Status.POSSIBLE),
    ],
)
def test_retirement_financial_rule(catalog, savings, income, expected):
    p = Profile(purpose="retirement", age=62, savings_thb=savings, monthly_income_thb=income)
    assert by_id(evaluate(p, catalog))["retirement"].status is expected


def test_retirement_requires_age_50(catalog):
    p = Profile(purpose="retirement", age=45, savings_thb=900_000)
    assert by_id(evaluate(p, catalog))["retirement"].status is Status.UNLIKELY


def test_marriage_requires_thai_spouse(catalog):
    p = Profile(purpose="marriage", married_to_thai=False, savings_thb=500_000)
    assert by_id(evaluate(p, catalog))["marriage"].status is Status.UNLIKELY


def test_employment_points_to_business_visa(catalog):
    p = Profile(purpose="employment", has_thai_job_offer=True)
    assert evaluate(p, catalog)[0].visa_id == "business"


def test_long_tourist_stay_rules_out_visa_exemption(catalog):
    p = Profile(purpose="tourism", planned_stay_days=150)
    assert by_id(evaluate(p, catalog))["visa_exemption"].status is Status.UNLIKELY


def test_wrong_purpose_is_unlikely(catalog):
    p = Profile(purpose="study", enrolled_in_thai_school=True)
    assert by_id(evaluate(p, catalog))["retirement"].status is Status.UNLIKELY


def test_profile_validates_input():
    with pytest.raises(ValidationError):
        Profile(purpose="smuggling")
    with pytest.raises(ValidationError):
        Profile(purpose="tourism", age=-1)
