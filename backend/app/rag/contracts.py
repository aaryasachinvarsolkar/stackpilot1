"""Embedding inputs must already be permitted, redacted text."""
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from typing import Protocol

Vector = tuple[float, ...]


@dataclass(frozen=True)
class EmbeddingIdentity:
    model: str
    revision: str
    artifact: str
    dimensions: int
    max_tokens: int
    preprocessing: str
    pooling: str
    normalization: str = "l2"

    @property
    def key(self) -> str:
        """Stable compatibility key within the existing 128-character model_name."""
        data = json.dumps(asdict(self), sort_keys=True, separators=(",", ":"))
        return "embedding-v1:" + sha256(data.encode()).hexdigest()


class EmbeddingProvider(Protocol):
    @property
    def identity(self) -> EmbeddingIdentity: ...

    @property
    def is_external(self) -> bool: ...

    async def embed_query(self, query: str) -> Vector: ...

    async def embed_documents(self, documents: Sequence[str]) -> list[Vector]: ...


def validate_text(text: str) -> str:
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Expected nonempty embedding text")
    return text
