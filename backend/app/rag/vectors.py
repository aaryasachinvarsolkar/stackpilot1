"""Dependency-free checks for embedding vectors."""
from collections.abc import Sequence
import math

from .contracts import Vector


def validate_vector(values: Sequence[float], dimensions: int) -> Vector:
    if dimensions < 1 or len(values) != dimensions:
        raise ValueError("Unexpected vector dimensions")
    if any(type(x) not in (int, float) or not math.isfinite(x) for x in values):
        raise ValueError("Expected finite numeric components")
    if not any(values):
        raise ValueError("Zero vector")
    return tuple(float(x) for x in values)


def normalize(values: Sequence[float]) -> Vector:
    vector = validate_vector(values, len(values))
    scale = max(map(abs, vector))
    scaled = tuple(x / scale for x in vector)
    norm = math.hypot(*scaled)
    return tuple(x / norm for x in scaled)


def cosine_similarity(left: Sequence[float], right: Sequence[float]) -> float:
    if len(left) != len(right):
        raise ValueError("Vector dimensions differ")
    score = math.fsum(a * b for a, b in zip(normalize(left), normalize(right)))
    return max(-1.0, min(1.0, score))
