"""HTTP API and static web UI.

Run with:  uvicorn visa_copilot.api:app --reload
"""

from __future__ import annotations

import logging
import threading
import uuid
from collections import OrderedDict
from dataclasses import asdict
from pathlib import Path
from typing import Any

import anthropic
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import __version__
from .agent import Conversation, MissingCredentialsError, VisaCopilot
from .catalog import get_catalog
from .config import Settings
from .eligibility import Profile, evaluate

log = logging.getLogger(__name__)
STATIC_DIR = Path(__file__).parent / "static"
MAX_SESSIONS = 500


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    session_id: str | None = None


class ChatResponse(BaseModel):
    session_id: str
    reply: str
    sources: list[dict[str, str]]
    tool_calls: list[dict[str, Any]]
    handoff: dict[str, Any] | None
    usage: dict[str, int]


class SessionStore:
    """In-memory conversations, oldest evicted first. Swap for Redis in production."""

    def __init__(self, max_sessions: int = MAX_SESSIONS):
        self._data: OrderedDict[str, Conversation] = OrderedDict()
        self._max = max_sessions
        self._lock = threading.Lock()

    def get_or_create(self, session_id: str | None) -> tuple[str, Conversation]:
        with self._lock:
            if session_id and session_id in self._data:
                self._data.move_to_end(session_id)
                return session_id, self._data[session_id]
            new_id = uuid.uuid4().hex
            self._data[new_id] = Conversation()
            while len(self._data) > self._max:
                self._data.popitem(last=False)
            return new_id, self._data[new_id]

    def __len__(self) -> int:
        return len(self._data)


def create_app(agent: VisaCopilot | None = None, settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    app = FastAPI(title="Thai Visa Copilot", version=__version__)
    sessions = SessionStore()
    state: dict[str, VisaCopilot | None] = {"agent": agent}

    def get_agent() -> VisaCopilot:
        # Built lazily so the non-AI endpoints work without credentials.
        if state["agent"] is None:
            state["agent"] = VisaCopilot(settings=settings)
        return state["agent"]

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    @app.get("/api/visas")
    def list_visas() -> dict[str, Any]:
        catalog = get_catalog(settings.data_dir)
        return {
            "last_reviewed": catalog.last_reviewed,
            "disclaimer": catalog.disclaimer,
            "visas": catalog.all(),
        }

    @app.post("/api/eligibility")
    def eligibility(profile: Profile) -> dict[str, Any]:
        matches = evaluate(profile, get_catalog(settings.data_dir))
        return {"matches": [m.model_dump(mode="json") for m in matches]}

    @app.post("/api/chat", response_model=ChatResponse)
    def chat(req: ChatRequest) -> ChatResponse:
        session_id, convo = sessions.get_or_create(req.session_id)
        try:
            result = get_agent().respond(convo, req.message)
        except (MissingCredentialsError, anthropic.AuthenticationError) as e:
            raise HTTPException(503, "The AI service is not configured on this server.") from e
        except anthropic.RateLimitError as e:
            raise HTTPException(429, "Too many requests right now. Please try again.") from e
        except anthropic.APIConnectionError as e:
            raise HTTPException(502, "Could not reach the AI service.") from e
        except anthropic.APIStatusError as e:
            log.exception("Claude API error")
            raise HTTPException(502, "The AI service returned an error.") from e
        return ChatResponse(
            session_id=session_id,
            reply=result.reply,
            sources=result.sources,
            tool_calls=[asdict(c) for c in result.tool_calls],
            handoff=result.handoff,
            usage={"input_tokens": result.input_tokens, "output_tokens": result.output_tokens},
        )

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return app


app = create_app()
