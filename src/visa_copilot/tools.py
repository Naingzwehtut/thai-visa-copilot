"""Tools the agent can call, with JSON schemas and a validating dispatcher.

Every tool input is validated with pydantic before it runs. Invalid input or a
failing tool comes back to the model as an error result instead of crashing the
conversation, so the model can correct itself.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError

from .catalog import Catalog, UnknownVisaError
from .eligibility import Profile, evaluate
from .planning import document_checklist, estimate_costs
from .retrieval import KnowledgeBase


class SearchInput(BaseModel):
    query: str = Field(min_length=2)
    visa_id: str | None = None
    top_k: int = Field(default=4, ge=1, le=8)


class ChecklistInput(BaseModel):
    visa_id: str
    applying_from: Literal["abroad", "in_thailand"] = "abroad"
    dependents: int = Field(default=0, ge=0, le=10)


class CostInput(BaseModel):
    visa_id: str
    years: float = Field(default=1, gt=0, le=20)
    dependents: int = Field(default=0, ge=0, le=10)


class HandoffInput(BaseModel):
    reason: str
    summary: str
    urgency: Literal["low", "normal", "high"] = "normal"


def _schema(model: type[BaseModel]) -> dict[str, Any]:
    schema = model.model_json_schema()
    schema.pop("title", None)
    for prop in schema.get("properties", {}).values():
        prop.pop("title", None)
    return schema


def tool_definitions(visa_ids: list[str]) -> list[dict[str, Any]]:
    ids = ", ".join(visa_ids)
    return [
        {
            "name": "search_knowledge_base",
            "description": (
                "Search the curated Thai visa knowledge base. Returns passages with their "
                "official source URL. Use it before stating any requirement, fee, or rule, "
                f"and cite the sources you use. Optional visa_id filter, one of: {ids}."
            ),
            "input_schema": _schema(SearchInput),
        },
        {
            "name": "check_eligibility",
            "description": (
                "Rank every visa for an applicant profile using deterministic rules. Returns "
                "'likely', 'possible' (facts missing) or 'unlikely' with reasons, plus the "
                "facts still missing. Call it once you know the applicant's purpose; pass "
                "only facts the user actually stated, and leave the rest out."
            ),
            "input_schema": _schema(Profile),
        },
        {
            "name": "get_document_checklist",
            "description": f"List the documents needed for one visa. visa_id is one of: {ids}.",
            "input_schema": _schema(ChecklistInput),
        },
        {
            "name": "estimate_costs",
            "description": (
                "Estimate government fees in THB for staying a number of years on a visa, "
                f"including dependents. visa_id is one of: {ids}."
            ),
            "input_schema": _schema(CostInput),
        },
        {
            "name": "handoff_to_human",
            "description": (
                "Escalate to a human visa specialist. Use it when the user has an overstay, "
                "a past visa refusal or ban, a criminal record, a legal dispute, a deadline "
                "within 7 days, or asks for a person. Summarize the case for the specialist."
            ),
            "input_schema": _schema(HandoffInput),
        },
    ]


@dataclass
class ToolOutcome:
    name: str
    input: dict[str, Any]
    output: Any
    is_error: bool = False

    def as_content(self) -> str:
        return json.dumps(self.output, ensure_ascii=False, default=str)


@dataclass
class ToolBox:
    kb: KnowledgeBase
    catalog: Catalog
    handoffs: list[dict[str, Any]] = field(default_factory=list)

    def definitions(self) -> list[dict[str, Any]]:
        return tool_definitions(self.catalog.ids)

    def run(self, name: str, raw_input: dict[str, Any]) -> ToolOutcome:
        handler = getattr(self, f"_tool_{name}", None)
        if handler is None:
            return ToolOutcome(name, raw_input, {"error": f"Unknown tool {name!r}"}, True)
        try:
            return ToolOutcome(name, raw_input, handler(raw_input))
        except ValidationError as e:
            errors = [f"{'.'.join(map(str, err['loc']))}: {err['msg']}" for err in e.errors()]
            return ToolOutcome(name, raw_input, {"error": "Invalid input", "details": errors}, True)
        except (UnknownVisaError, ValueError) as e:
            return ToolOutcome(name, raw_input, {"error": str(e)}, True)

    def _tool_search_knowledge_base(self, raw: dict[str, Any]) -> dict[str, Any]:
        args = SearchInput.model_validate(raw)
        hits = self.kb.search(args.query, top_k=args.top_k, visa_id=args.visa_id)
        return {"results": [h.to_dict() for h in hits]}

    def _tool_check_eligibility(self, raw: dict[str, Any]) -> dict[str, Any]:
        profile = Profile.model_validate(raw)
        matches = evaluate(profile, self.catalog)
        return {
            "matches": [m.model_dump(mode="json") for m in matches],
            "disclaimer": self.catalog.disclaimer,
        }

    def _tool_get_document_checklist(self, raw: dict[str, Any]) -> dict[str, Any]:
        args = ChecklistInput.model_validate(raw)
        return document_checklist(args.visa_id, args.applying_from, args.dependents, self.catalog)

    def _tool_estimate_costs(self, raw: dict[str, Any]) -> dict[str, Any]:
        args = CostInput.model_validate(raw)
        return estimate_costs(args.visa_id, args.years, args.dependents, self.catalog)

    def _tool_handoff_to_human(self, raw: dict[str, Any]) -> dict[str, Any]:
        args = HandoffInput.model_validate(raw)
        ticket = {"ticket_id": f"H-{len(self.handoffs) + 1:04d}", **args.model_dump()}
        self.handoffs.append(ticket)
        return {
            "status": "queued",
            "ticket_id": ticket["ticket_id"],
            "message": "A human specialist will review this case.",
        }
