# Architecture

```
 Browser / CLI
      │  POST /api/chat {message, session_id}
      ▼
 FastAPI (api.py) ── SessionStore (in-memory conversations)
      │
      ▼
 VisaCopilot.respond()  (agent.py)
      │   ┌──────────────────────────────────────────────┐
      ├──▶│ Claude (Messages API, adaptive thinking,     │
      │   │ server-side refusal fallback)                │
      │   └──────────────────────────────────────────────┘
      │        │ tool_use blocks
      ▼        ▼
 ToolBox (tools.py) ── validates input with pydantic, returns errors to the model
      ├─ search_knowledge_base ─▶ KnowledgeBase (BM25 over data/kb/*.md)
      ├─ check_eligibility ─────▶ rule engine (eligibility.py) + data/visas.json
      ├─ get_document_checklist ▶ planning.py
      ├─ estimate_costs ────────▶ planning.py
      └─ handoff_to_human ──────▶ ticket queue (a CRM or helpdesk in production)
```

## Design decisions

**The model talks, the rules decide.** Eligibility depends on thresholds (age 50,
500,000 THB savings, USD 80,000 income). Leaving them to the model risks
inconsistent or made-up answers, so the model collects facts and calls a
deterministic engine. The engine is unit-tested and returns the facts that are
still missing, so the model knows what to ask next.

**Every fact is cited.** The knowledge base is split at each heading, and every
chunk carries its official source URL. The agent collects the sources returned by
its searches and shows them in the UI, and the system prompt asks Claude to cite them inline.

**Escalation is a tool, not an afterthought.** Overstays, bans and legal problems
are high-stakes. The agent hands them off through `handoff_to_human`, which creates a ticket with
a summary, so a specialist starts with context.

**A loop you can read.** `agent.py` implements the tool-use loop directly and handles every
stop reason: `tool_use`, `end_turn`, `pause_turn`, `max_tokens`, `refusal`, plus a turn limit. All tool
results for one turn go back in a single message. Thinking blocks are sent back unchanged.

**Retrieval without a vector DB.** About 40 chunks don't need embeddings. BM25
is fast, has no extra dependencies, and the offline eval holds it to recall@3 = 1.0.
If the knowledge base grows, the `KnowledgeBase.search` interface can sit in front of a
hybrid or embedding retriever.

## Quality

| Layer | How it's checked |
|---|---|
| Rules, tools, planning | Unit tests (`tests/`) |
| Agent loop | Scripted fake client: tool calls, errors, refusal, truncation, turn limit |
| Retrieval | `evals/eval_retrieval.py`, recall@k and MRR, enforced in CI |
| End-to-end behavior | `evals/eval_agent.py`, real API, graded on tools used, content and handoff |
