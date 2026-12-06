"""Runtime settings, read from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = PROJECT_ROOT / "data"


@dataclass(frozen=True)
class Settings:
    model: str = "claude-opus-5-5"
    effort: str = "medium"
    max_tokens: int = 16000
    max_agent_turns: int = 8
    data_dir: Path = DEFAULT_DATA_DIR

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            model=os.getenv("VISA_COPILOT_MODEL", cls.model),
            effort=os.getenv("VISA_COPILOT_EFFORT", cls.effort),
            max_tokens=int(os.getenv("VISA_COPILOT_MAX_TOKENS", cls.max_tokens)),
            max_agent_turns=int(os.getenv("VISA_COPILOT_MAX_TURNS", cls.max_agent_turns)),
            data_dir=Path(os.getenv("VISA_COPILOT_DATA_DIR", str(DEFAULT_DATA_DIR))),
        )
