"""Public static dependency contract. Only allowlisted site metadata is serialized."""
from typing import Literal

from pydantic import BaseModel

from app.api.graph_schemas import GraphSite

Kind = Literal["calls", "imports", "inherits"]


class Symbol(BaseModel):
    symbol_id: str
    qualified_name: str
    kind: str
    path: str
    signature: str | None
    start_line: int
    end_line: int


class Site(GraphSite):
    source: str
    target: str


class Dependency(Symbol):
    classification: Literal["direct", "indirect", "outgoing"]
    distance: int
    path_ids: list[str]
    kinds: list[Kind]
    evidence: list[Site]


class ImpactResult(BaseModel):
    target: Symbol
    direct: list[Dependency]
    indirect: list[Dependency]
    outgoing: list[Dependency]
    affected_files: dict[str, list[str]]
    generation: int
    freshness: Literal["fresh"]
    kinds: list[Kind]
    max_depth: int
    max_nodes: int
    max_sites: int
    max_outgoing: int
    examined_sites: int
    truncated: bool
    limit_reasons: list[str]
    unresolved_count: int
    reason_counts: dict[str, int]
    limitations: list[str]
