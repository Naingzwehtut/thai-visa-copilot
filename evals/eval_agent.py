"""End-to-end agent eval against the real Claude API.

Each case runs a fresh conversation and is graded with deterministic checks:
which tools were called, keywords in the reply, and whether a handoff happened.
This calls the API and costs money (8 cases, typically a few cents each).

    python evals/eval_agent.py              # all cases
    python evals/eval_agent.py --case dtv-cost
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from visa_copilot.agent import Conversation, VisaCopilot

CASES = Path(__file__).with_name("agent_cases.json")
RESULTS_DIR = Path(__file__).with_name("results")


def grade(case: dict, reply: str, tools: list[str], handoff: bool) -> list[str]:
    failures = []
    for tool in case["expect_tools"]:
        if tool not in tools:
            failures.append(f"expected tool {tool}")
    lowered = reply.lower()
    if case["must_mention_any"] and not any(k.lower() in lowered for k in case["must_mention_any"]):
        failures.append(f"reply mentions none of {case['must_mention_any']}")
    for k in case["must_not_mention"]:
        if k.lower() in lowered:
            failures.append(f"reply mentions forbidden {k!r}")
    if handoff != case["expect_handoff"]:
        failures.append(f"handoff={handoff}, expected {case['expect_handoff']}")
    return failures


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", help="run a single case id")
    args = parser.parse_args()

    cases = json.loads(CASES.read_text(encoding="utf-8"))
    if args.case:
        cases = [c for c in cases if c["id"] == args.case]
    agent = VisaCopilot()
    rows, passed = [], 0
    for case in cases:
        agent.toolbox.handoffs.clear()
        convo, tools, handoff, start = Conversation(), [], False, time.time()
        usage = [0, 0]
        for turn in case["turns"]:
            result = agent.respond(convo, turn)
            tools += [c.name for c in result.tool_calls]
            handoff = handoff or result.handoff is not None
            usage[0] += result.input_tokens
            usage[1] += result.output_tokens
        failures = grade(case, result.reply, tools, handoff)
        passed += not failures
        rows.append(
            {
                "id": case["id"],
                "pass": not failures,
                "failures": failures,
                "tools": tools,
                "seconds": round(time.time() - start, 1),
                "input_tokens": usage[0],
                "output_tokens": usage[1],
                "reply": result.reply,
            }
        )
        print(f"{'PASS' if not failures else 'FAIL'}  {case['id']:<22} {', '.join(failures)}")

    print(f"\n{passed}/{len(cases)} passed")
    RESULTS_DIR.mkdir(exist_ok=True)
    out = RESULTS_DIR / f"agent-{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Details: {out}")
    return 0 if passed == len(cases) else 1


if __name__ == "__main__":
    sys.exit(main())
