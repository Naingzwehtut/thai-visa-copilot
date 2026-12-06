"""The agent loop: Claude decides which tools to call, we run them, repeat.

The loop is written by hand (rather than with an SDK helper) so each step is
visible: tool calls are traced for the UI, sources are collected for citations,
and every stop reason is handled explicitly.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

import anthropic

from .catalog import Catalog, get_catalog
from .config import Settings
from .prompts import SYSTEM_PROMPT
from .retrieval import KnowledgeBase
from .tools import ToolBox

log = logging.getLogger(__name__)

REFUSAL_REPLY = (
    "Sorry, I can't help with that request. I can help you find a Thai visa, check "
    "requirements, or connect you with a human specialist."
)


class MissingCredentialsError(RuntimeError):
    """No Claude credentials were found (no API key, token or `ant auth login` profile)."""


TURN_LIMIT_REPLY = (
    "I couldn't finish working that out. Could you rephrase, or share a bit more "
    "about your situation?"
)


@dataclass
class ToolCall:
    name: str
    input: dict[str, Any]
    is_error: bool


@dataclass
class AgentResult:
    reply: str
    sources: list[dict[str, str]] = field(default_factory=list)
    tool_calls: list[ToolCall] = field(default_factory=list)
    handoff: dict[str, Any] | None = None
    stop_reason: str = "end_turn"
    input_tokens: int = 0
    output_tokens: int = 0


@dataclass
class Conversation:
    """Full message history, including thinking and tool blocks, sent back unchanged."""

    messages: list[Any] = field(default_factory=list)


def _text_of(content: list[Any]) -> str:
    return "\n".join(b.text for b in content if getattr(b, "type", None) == "text").strip()


class VisaCopilot:
    def __init__(
        self,
        client: Any | None = None,
        settings: Settings | None = None,
        kb: KnowledgeBase | None = None,
        catalog: Catalog | None = None,
    ):
        self.settings = settings or Settings.from_env()
        self.client = client or anthropic.Anthropic()
        self.catalog = catalog or get_catalog(self.settings.data_dir)
        self.kb = kb or KnowledgeBase.from_directory(self.settings.data_dir / "kb")
        self.toolbox = ToolBox(kb=self.kb, catalog=self.catalog)
        self._tools = self.toolbox.definitions()

    def _call_model(self, messages: list[Any]) -> Any:
        try:
            return self._create(messages)
        except TypeError as e:
            # The SDK raises TypeError when it cannot find any credentials.
            if "authentication" in str(e).lower():
                raise MissingCredentialsError(str(e)) from e
            raise

    def _create(self, messages: list[Any]) -> Any:
        return self.client.beta.messages.create(
            model=self.settings.model,
            max_tokens=self.settings.max_tokens,
            system=[
                {"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}
            ],
            tools=self._tools,
            messages=messages,
            thinking={"type": "adaptive"},
            output_config={"effort": self.settings.effort},
            # If a safety classifier declines, the server retries on a fallback model.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )

    def respond(self, conversation: Conversation, user_text: str) -> AgentResult:
        messages = conversation.messages
        messages.append({"role": "user", "content": user_text})
        result = AgentResult(reply="")
        seen_sources: dict[str, dict[str, str]] = {}

        for _ in range(self.settings.max_agent_turns):
            response = self._call_model(messages)
            result.input_tokens += response.usage.input_tokens
            result.output_tokens += response.usage.output_tokens
            result.stop_reason = response.stop_reason

            if response.stop_reason == "refusal":
                messages.append({"role": "assistant", "content": REFUSAL_REPLY})
                result.reply = REFUSAL_REPLY
                break

            messages.append({"role": "assistant", "content": response.content})

            if response.stop_reason == "pause_turn":
                continue

            if response.stop_reason != "tool_use":
                # end_turn, or max_tokens (return what we have, flagged).
                result.reply = _text_of(response.content)
                if response.stop_reason == "max_tokens":
                    result.reply += "\n\n(My answer was cut off. Ask me to continue.)"
                break

            tool_results = []
            for block in response.content:
                if getattr(block, "type", None) != "tool_use":
                    continue
                outcome = self.toolbox.run(block.name, dict(block.input or {}))
                log.info("tool %s error=%s", block.name, outcome.is_error)
                result.tool_calls.append(ToolCall(block.name, outcome.input, outcome.is_error))
                if block.name == "search_knowledge_base" and not outcome.is_error:
                    for hit in outcome.output["results"]:
                        seen_sources.setdefault(
                            hit["source"], {"title": hit["title"], "url": hit["source"]}
                        )
                if block.name == "handoff_to_human" and not outcome.is_error:
                    result.handoff = self.toolbox.handoffs[-1]
                tool_results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": outcome.as_content(),
                        "is_error": outcome.is_error,
                    }
                )
            # All results for one assistant turn go back in a single user message.
            messages.append({"role": "user", "content": tool_results})
        else:
            messages.append({"role": "assistant", "content": TURN_LIMIT_REPLY})
            result.reply = TURN_LIMIT_REPLY
            result.stop_reason = "turn_limit"

        result.sources = list(seen_sources.values())
        return result
