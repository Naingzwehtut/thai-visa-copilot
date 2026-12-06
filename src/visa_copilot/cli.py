"""Terminal chat:  python -m visa_copilot.cli  (or `visa-copilot` once installed)."""

from __future__ import annotations

import sys

import anthropic

from .agent import Conversation, MissingCredentialsError, VisaCopilot


def main() -> int:
    try:
        agent = VisaCopilot()
    except anthropic.AnthropicError as e:
        print(f"Could not start: {e}", file=sys.stderr)
        return 1
    convo = Conversation()
    print("Thai Visa Copilot. Ask about Thai visas; type 'exit' to quit.\n")
    while True:
        try:
            question = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if question.lower() in {"exit", "quit"}:
            return 0
        if not question:
            continue
        try:
            result = agent.respond(convo, question)
        except (MissingCredentialsError, anthropic.AuthenticationError):
            print("No Claude credentials found. Run `ant auth login` or set ANTHROPIC_API_KEY.")
            return 1
        except anthropic.APIError as e:
            print(f"[API error: {e}]")
            continue
        for call in result.tool_calls:
            print(f"  · {call.name}{' (error)' if call.is_error else ''}")
        print(f"\ncopilot> {result.reply}\n")
        if result.handoff:
            print(f"  [handoff ticket {result.handoff['ticket_id']} created]\n")


if __name__ == "__main__":
    raise SystemExit(main())
