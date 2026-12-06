import pytest

from visa_copilot.catalog import UnknownVisaError
from visa_copilot.planning import document_checklist, estimate_costs


def test_checklist_from_abroad_includes_residence_proof(catalog):
    result = document_checklist("dtv", "abroad", catalog=catalog)
    assert any("500,000" in d for d in result["documents"])
    assert any("residence" in d for d in result["documents"])
    assert result["source"].startswith("https://")


def test_checklist_in_thailand_includes_tm7(catalog):
    docs = document_checklist("retirement", "in_thailand", catalog=catalog)["documents"]
    assert any("TM.7" in d for d in docs)


def test_checklist_with_dependents(catalog):
    docs = document_checklist("dtv", dependents=2, catalog=catalog)["documents"]
    assert any("dependent" in d for d in docs)


def test_unknown_visa_raises(catalog):
    with pytest.raises(UnknownVisaError):
        document_checklist("moon_visa", catalog=catalog)


def test_dtv_cost_one_year(catalog):
    est = estimate_costs("dtv", years=1, catalog=catalog)
    assert est["total_thb"] == 10_000 + 1_900


def test_ltr_cost_scales_with_dependents(catalog):
    assert estimate_costs("ltr", years=5, dependents=1, catalog=catalog)["total_thb"] == 100_000


def test_retirement_cost_counts_yearly_extensions(catalog):
    est = estimate_costs("retirement", years=3, catalog=catalog)
    # one visa (valid 1 year) re-issued per year
    assert est["total_thb"] == 3 * 5_000


def test_short_visa_adds_extensions(catalog):
    est = estimate_costs("business", years=2, catalog=catalog)
    assert est["total_thb"] == 2_000 + 2 * 1_900


def test_years_must_be_positive(catalog):
    with pytest.raises(ValueError):
        estimate_costs("dtv", years=0, catalog=catalog)
