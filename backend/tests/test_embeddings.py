"""Local-only tests. The optional Jina check uses synthetic snippets as data."""
from dataclasses import replace
import math
import os
from pathlib import Path

import pytest

from app.rag.providers.local import LocalEmbeddingProvider
from app.rag.providers.mock import MockEmbeddingProvider
from app.rag.vectors import cosine_similarity, normalize, validate_vector


@pytest.mark.parametrize("bad", [0, math.nan, math.inf, -math.inf, True, "1"])
def test_invalid_components_or_zero(bad):
    with pytest.raises(ValueError):
        normalize([0, bad])


def test_dimensions_and_cosine():
    with pytest.raises(ValueError):
        validate_vector([1], 2)
    with pytest.raises(ValueError):
        cosine_similarity([1], [1, 2])
    assert normalize([3, 4]) == pytest.approx((0.6, 0.8))
    assert cosine_similarity([3, 4], [6, 8]) == pytest.approx(1)
    assert cosine_similarity([3, 4], [-4, 3]) == pytest.approx(0)
    assert cosine_similarity([1], [-2]) == -1


async def test_mock_deterministic_and_ordered():
    provider = MockEmbeddingProvider()
    a, b, again = await provider.embed_documents(["alpha", "beta", "alpha"])
    assert a == again == await MockEmbeddingProvider().embed_query("alpha")
    assert b != a and b == await provider.embed_query("beta")
    assert len(a) == 768 and math.hypot(*a) == pytest.approx(1)
    assert all(math.isfinite(x) for x in a)
    with pytest.raises(ValueError):
        await provider.embed_query("  ")


@pytest.mark.parametrize("options", [
    {"threads": 1}, {"threads": 5}, {"threads": True}, {"batch_size": 0},
    {"batch_size": 5}, {"max_tokens": 513}, {"max_tokens": 2},
])
def test_invalid_configuration(tmp_path, options):
    with pytest.raises(ValueError):
        LocalEmbeddingProvider(tmp_path, **options)


def test_compatibility_key(tmp_path):
    identity = LocalEmbeddingProvider(tmp_path).identity
    assert identity.key == LocalEmbeddingProvider(tmp_path, threads=2, batch_size=1).identity.key
    assert len(identity.key) <= 128
    assert identity.key != MockEmbeddingProvider().identity.key
    for field, value in [("artifact", "other"), ("dimensions", 384), ("revision", "new"),
                         ("max_tokens", 256), ("pooling", "cls"), ("preprocessing", "v2")]:
        assert replace(identity, **{field: value}).key != identity.key


async def test_missing_and_corrupt_artifacts(tmp_path):
    provider = LocalEmbeddingProvider(tmp_path)
    assert await provider.embed_documents([]) == []
    with pytest.raises(FileNotFoundError):
        await provider.embed_query("example")
    (tmp_path / "tokenizer.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="checksum"):
        await provider.embed_query("example")


@pytest.mark.skipif(not os.getenv("STACKPILOT_TEST_JINA_DIR"), reason="requires local Jina artifacts")
async def test_jina_synthetic_retrieval():
    provider = LocalEmbeddingProvider(Path(os.environ["STACKPILOT_TEST_JINA_DIR"]))
    docs = [
        'def read_json_config(path):\n    with open(path) as f:\n        return json.load(f)',
        'function sumCartPrices(items) { return items.reduce((total, item) => total + item.price, 0); }',
        'function isValidEmail(address: string): boolean { return address.includes("@") && address.includes("."); }',
        'func ReverseString(s string) string { r := []rune(s); for i,j := 0,len(r)-1; '
        'i<j; i,j = i+1,j-1 {r[i],r[j]=r[j],r[i]}; return string(r) }',
    ]
    queries = [
        'Load JSON configuration from a file',
        'Calculate the total price of all items in a shopping cart',
        'Check whether an email address is valid',
        'Reverse the characters of a string',
    ]
    # Cross a batch boundary and verify ordering by the top-ranked document.
    vectors = await provider.embed_documents(docs + [docs[0]])
    assert len(vectors) == 5
    assert cosine_similarity(vectors[0], vectors[4]) > 0.95
    for i, query in enumerate(queries):
        vector = await provider.embed_query(query)
        scores = [cosine_similarity(vector, doc) for doc in vectors[:4]]
        assert scores[i] > max(scores[:i] + scores[i + 1:])
        for v in (vector, vectors[i]):
            assert len(v) == 768 and all(math.isfinite(x) for x in v)
            assert math.hypot(*v) == pytest.approx(1)
