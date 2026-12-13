"""Phase 3 ranking boundary v1. No model, DB, provider or retrieval imports."""

from dataclasses import dataclass
from typing import Literal, Protocol, Sequence


@dataclass(frozen=True)
class Candidate:
    """One permitted, redacted source range. Lines are one-based and inclusive.

    file_sha256 covers original file bytes. chunk_id is an ephemeral join key.
    Merge within a project by logical symbol (or relative path for unnamed
    ranges), source hash and line range. A partial window has complete=False.
    """

    project_id: str
    symbol_id: str | None
    chunk_id: str | None
    path: str
    start_line: int
    end_line: int
    file_sha256: str
    generation: int | None
    kind: str
    origin: Literal["indexed", "disk"]
    complete: bool
    text: str
    qualified_name: str | None = None
    signature: str | None = None


@dataclass(frozen=True)
class RankedCandidate:
    candidate: Candidate
    score: float
    channel: str


class Ranker(Protocol):
    """Rank only supplied candidates, best first, preserving their content and scope."""

    def rank(self, question: str, candidates: Sequence[Candidate]) -> Sequence[RankedCandidate]: ...
