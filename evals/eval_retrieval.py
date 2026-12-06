"""Offline retrieval eval: recall@k and MRR over labelled queries. No API calls.

python evals/eval_retrieval.py --k 3 --min-recall 0.9
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from visa_copilot.retrieval import KnowledgeBase

CASES = Path(__file__).with_name("retrieval_cases.json")


def run(k: int) -> dict:
    kb = KnowledgeBase.from_directory()
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    hits, rr, misses = 0, 0.0, []
    for case in cases:
        ranked = []
        for h in kb.search(case["query"], top_k=10):
            if h.chunk.doc_id not in ranked:
                ranked.append(h.chunk.doc_id)
        if case["expected"] in ranked[:k]:
            hits += 1
        else:
            misses.append({**case, "got": ranked[:k]})
        if case["expected"] in ranked:
            rr += 1 / (ranked.index(case["expected"]) + 1)
    return {
        "cases": len(cases),
        f"recall@{k}": hits / len(cases),
        "mrr": rr / len(cases),
        "misses": misses,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--k", type=int, default=3)
    parser.add_argument("--min-recall", type=float, default=0.0)
    args = parser.parse_args()
    report = run(args.k)
    print(json.dumps(report, indent=2))
    return 0 if report[f"recall@{args.k}"] >= args.min_recall else 1


if __name__ == "__main__":
    sys.exit(main())
