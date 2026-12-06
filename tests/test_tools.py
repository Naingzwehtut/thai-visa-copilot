import json

import pytest

from visa_copilot.tools import ToolBox


@pytest.fixture
def toolbox(kb, catalog):
    return ToolBox(kb=kb, catalog=catalog)


def test_definitions_have_names_and_object_schemas(toolbox):
    defs = toolbox.definitions()
    names = {d["name"] for d in defs}
    assert names == {
        "search_knowledge_base",
        "check_eligibility",
        "get_document_checklist",
        "estimate_costs",
        "handoff_to_human",
    }
    for d in defs:
        assert d["input_schema"]["type"] == "object"
        assert d["description"]


def test_eligibility_schema_lists_purposes(toolbox):
    schema = next(d for d in toolbox.definitions() if d["name"] == "check_eligibility")
    assert "retirement" in json.dumps(schema["input_schema"])
    assert schema["input_schema"]["required"] == ["purpose"]


def test_search_tool_returns_sources(toolbox):
    out = toolbox.run("search_knowledge_base", {"query": "DTV savings requirement"})
    assert not out.is_error
    assert out.output["results"][0]["source"].startswith("https://")


def test_eligibility_tool(toolbox):
    out = toolbox.run("check_eligibility", {"purpose": "retirement", "age": 65, "savings_thb": 1e6})
    assert out.output["matches"][0]["visa_id"] == "retirement"
    assert out.output["matches"][0]["status"] == "likely"


def test_invalid_input_becomes_error_result(toolbox):
    out = toolbox.run("check_eligibility", {"purpose": "space_travel"})
    assert out.is_error
    assert out.output["error"] == "Invalid input"


def test_unknown_visa_becomes_error_result(toolbox):
    out = toolbox.run("estimate_costs", {"visa_id": "moon"})
    assert out.is_error and "Unknown visa id" in out.output["error"]


def test_unknown_tool(toolbox):
    assert toolbox.run("delete_everything", {}).is_error


def test_handoff_creates_ticket(toolbox):
    out = toolbox.run("handoff_to_human", {"reason": "overstay", "summary": "Overstayed 40 days"})
    assert out.output["ticket_id"] == "H-0001"
    assert toolbox.handoffs[0]["reason"] == "overstay"


def test_outcome_serializes_to_json(toolbox):
    out = toolbox.run("estimate_costs", {"visa_id": "dtv", "years": 1})
    assert json.loads(out.as_content())["total_thb"] == 11_900
