# Thai Visa Copilot

An AI agent that helps people find the right Thai visa. It asks the right questions,
checks eligibility with explicit rules, cites official sources, builds document
checklists and fee estimates, and hands high-risk cases to a human specialist.

Built with Claude (tool use plus adaptive thinking), FastAPI, and a small BM25
retrieval layer. It has 71 tests and two eval suites.

![CI](https://github.com/Naingzwehtut/thai-visa-copilot/actions/workflows/ci.yml/badge.svg)

## Why

Visa questions are high-stakes, full of thresholds, and change often. A plain chatbot
will confidently make up numbers. This project shows a more careful pattern:

- **The model talks, the rules decide.** Claude gathers facts and calls a deterministic
  eligibility engine instead of guessing.
- **Grounded answers.** Every fact comes from a knowledge-base passage with an official source URL.
- **Know when to stop.** Overstays, bans and legal issues go to a human via a handoff tool.
- **Measured, not just demoed.** Offline retrieval evals run in CI; end-to-end agent evals run against the real API.

## Example session

```
you> I'm a 31 year old developer working remotely for a US company, 700k THB saved.
  · check_eligibility
  · search_knowledge_base
  · estimate_costs

copilot> The Destination Thailand Visa (DTV) looks like the best fit [1]. You meet
the age (20+) and savings (500,000 THB) requirements, and remote work for a
foreign employer is exactly what it's for. It's valid for 5 years with stays of
up to 180 days per entry, extendable once by 180 days. Government fees are about
11,900 THB for the first year...
```

(Illustrative output; real replies vary.) The web UI shows the agent's steps, the retrieved sources and any handoff ticket under each answer.

## Features

| Tool | What it does |
|---|---|
| `search_knowledge_base` | BM25 search over 9 curated articles, split at each heading, with source URLs |
| `check_eligibility` | Ranks 9 visa types as likely, possible or unlikely, with reasons and missing facts |
| `get_document_checklist` | Lists the documents for a visa, adjusted for where you apply and for dependents |
| `estimate_costs` | Estimates government fees over N years, including extensions and dependents |
| `handoff_to_human` | Creates a specialist ticket with a case summary |

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

ant auth login            # or: export ANTHROPIC_API_KEY=...

uvicorn visa_copilot.api:app --reload   # web UI at http://localhost:8000
visa-copilot                            # or chat in the terminal
```

With Docker:

```bash
docker build -t thai-visa-copilot .
docker run -p 8000:8000 -e ANTHROPIC_API_KEY thai-visa-copilot
```

`/api/visas` and `/api/eligibility` work without any API key.

## Testing and evals

```bash
pytest -q                                   # 71 tests, no network
python evals/eval_retrieval.py --k 3        # recall@3 = 1.00, MRR = 0.94
python evals/eval_agent.py                  # 8 end-to-end cases against the real API (costs money)
```

The agent tests use a scripted fake Claude client. They cover multi-tool turns, tool
errors, refusals, truncated output, `pause_turn` and the turn limit.

## Project layout

```
src/visa_copilot/
  agent.py        tool-use loop, source tracking, stop-reason handling
  tools.py        tool schemas + validating dispatcher
  eligibility.py  deterministic rule engine
  planning.py     document checklists and fee estimates
  retrieval.py    BM25 knowledge-base search
  api.py          FastAPI app + session store
  static/         chat UI (vanilla JS)
data/
  visas.json      structured visa catalog
  kb/             knowledge-base articles
evals/            retrieval and end-to-end agent evals
docs/             architecture notes
```

See [docs/architecture.md](docs/architecture.md) for design decisions.

## Disclaimer

This is a portfolio project, not legal advice. Thai visa rules, fees and thresholds
change often. The data was last reviewed in December 2026 and every answer points to
the official source to confirm.

## License

MIT
