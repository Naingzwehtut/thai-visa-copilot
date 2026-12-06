import pytest

from visa_copilot.agent import REFUSAL_REPLY, TURN_LIMIT_REPLY, Conversation, VisaCopilot
from visa_copilot.config import Settings

from .fakes import FakeClient, response, text, tool_use


def make_agent(responses, kb, catalog, **settings):
    client = FakeClient(responses)
    agent = VisaCopilot(client=client, settings=Settings(**settings), kb=kb, catalog=catalog)
    return agent, client


def test_plain_answer(kb, catalog):
    agent, client = make_agent([response([text("Hello!")], "end_turn")], kb, catalog)
    result = agent.respond(Conversation(), "hi")
    assert result.reply == "Hello!"
    assert result.tool_calls == []
    assert len(client.calls) == 1


def test_request_uses_model_tools_thinking_and_fallbacks(kb, catalog):
    agent, client = make_agent([response([text("ok")], "end_turn")], kb, catalog)
    agent.respond(Conversation(), "hi")
    call = client.calls[0]
    assert call["model"] == "claude-opus-5-5"
    assert call["thinking"] == {"type": "adaptive"}
    assert call["fallbacks"] == "default"
    assert {t["name"] for t in call["tools"]} >= {"search_knowledge_base", "check_eligibility"}


def test_tool_loop_runs_tools_and_collects_sources(kb, catalog):
    responses = [
        response(
            [
                text("Let me check."),
                tool_use("t1", "search_knowledge_base", {"query": "DTV savings"}),
                tool_use("t2", "check_eligibility", {"purpose": "remote_work", "age": 30}),
            ],
            "tool_use",
        ),
        response([text("The DTV fits you [1].")], "end_turn"),
    ]
    agent, client = make_agent(responses, kb, catalog)
    convo = Conversation()
    result = agent.respond(convo, "I work remotely, which visa?")

    assert result.reply == "The DTV fits you [1]."
    assert [c.name for c in result.tool_calls] == ["search_knowledge_base", "check_eligibility"]
    assert any("thaievisa" in s["url"] for s in result.sources)

    # Both tool results go back together in one user message.
    tool_msg = client.calls[1]["messages"][-1]
    assert tool_msg["role"] == "user"
    assert [r["tool_use_id"] for r in tool_msg["content"]] == ["t1", "t2"]
    assert result.input_tokens == 200


def test_tool_error_is_reported_to_model(kb, catalog):
    responses = [
        response([tool_use("t1", "estimate_costs", {"visa_id": "moon"})], "tool_use"),
        response([text("Sorry, which visa?")], "end_turn"),
    ]
    agent, client = make_agent(responses, kb, catalog)
    result = agent.respond(Conversation(), "cost?")
    assert result.tool_calls[0].is_error
    assert client.calls[1]["messages"][-1]["content"][0]["is_error"] is True


def test_handoff_is_surfaced(kb, catalog):
    responses = [
        response(
            [tool_use("t1", "handoff_to_human", {"reason": "overstay", "summary": "60 days"})],
            "tool_use",
        ),
        response([text("I've passed this to a specialist.")], "end_turn"),
    ]
    agent, _ = make_agent(responses, kb, catalog)
    result = agent.respond(Conversation(), "I overstayed 60 days")
    assert result.handoff["ticket_id"] == "H-0001"


def test_refusal_returns_safe_reply_and_keeps_history_valid(kb, catalog):
    agent, _ = make_agent([response([], "refusal")], kb, catalog)
    convo = Conversation()
    result = agent.respond(convo, "something bad")
    assert result.reply == REFUSAL_REPLY
    assert [m["role"] for m in convo.messages] == ["user", "assistant"]


def test_max_tokens_flags_truncation(kb, catalog):
    agent, _ = make_agent([response([text("Part of it")], "max_tokens")], kb, catalog)
    assert "cut off" in agent.respond(Conversation(), "long").reply


def test_pause_turn_continues(kb, catalog):
    responses = [response([text("...")], "pause_turn"), response([text("Done")], "end_turn")]
    agent, client = make_agent(responses, kb, catalog)
    assert agent.respond(Conversation(), "q").reply == "Done"
    assert len(client.calls) == 2


def test_turn_limit(kb, catalog):
    loop = [
        response([tool_use(f"t{i}", "search_knowledge_base", {"query": "dtv"})], "tool_use")
        for i in range(2)
    ]
    agent, _ = make_agent(loop, kb, catalog, max_agent_turns=2)
    result = agent.respond(Conversation(), "q")
    assert result.reply == TURN_LIMIT_REPLY
    assert result.stop_reason == "turn_limit"


def test_history_is_kept_across_turns(kb, catalog):
    responses = [response([text("First")], "end_turn"), response([text("Second")], "end_turn")]
    agent, client = make_agent(responses, kb, catalog)
    convo = Conversation()
    agent.respond(convo, "one")
    agent.respond(convo, "two")
    assert [m["role"] for m in client.calls[1]["messages"]] == ["user", "assistant", "user"]


@pytest.mark.parametrize("bad", ["", "   "])
def test_empty_reply_text_is_allowed(kb, catalog, bad):
    agent, _ = make_agent([response([text(bad)], "end_turn")], kb, catalog)
    assert agent.respond(Conversation(), "q").reply == ""
