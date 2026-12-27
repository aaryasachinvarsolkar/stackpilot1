"""Deterministic test vectors without semantic meaning."""
from collections.abc import Sequence
from hashlib import shake_256

from ..contracts import EmbeddingIdentity, Vector, validate_text
from ..vectors import normalize


class MockEmbeddingProvider:
    is_external = False

    def __init__(self, dimensions: int = 768):
        if type(dimensions) is not int or not 1 <= dimensions <= 4096:
            raise ValueError("Invalid mock dimensions")
        self.identity = EmbeddingIdentity("mock", "1", "shake256", dimensions, 0, "utf8", "none")

    async def embed_query(self, query: str) -> Vector:
        digest = shake_256(validate_text(query).encode()).digest(self.identity.dimensions)
        return normalize([x - 127.5 for x in digest])

    async def embed_documents(self, documents: Sequence[str]) -> list[Vector]:
        if isinstance(documents, (str, bytes)):
            raise ValueError("Expected a sequence of documents")
        return [await self.embed_query(text) for text in documents]
