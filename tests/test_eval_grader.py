import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evals"))

from eval_agent import grade  # noqa: E402
from eval_retrieval import run  # noqa: E402

CASE = {
    "expect_tools": ["check_eligibility"],
    "must_mention_any": ["DTV"],
    "must_not_mention": ["Non-B"],
    "expect_handoff": False,
}


def test_grade_passes_good_reply():
    assert grade(CASE, "Get the DTV.", ["check_eligibility"], False) == []


def test_grade_reports_each_failure():
    failures = grade(CASE, "Get a Non-B.", [], True)
    assert len(failures) == 4


def test_retrieval_eval_meets_bar():
    assert run(k=3)["recall@3"] >= 0.9
