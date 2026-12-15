"""Public graph projection. Source bodies and arbitrary provenance JSON are deliberately absent."""

from typing import Literal

from pydantic import BaseModel, Field


class GraphNode(BaseModel):
    id: str
    path: str
    label: str
    type: str
    project_id: str
    analyzed: bool
    qualified_name: str | None = None
    kind: str | None = None
    signature: str | None = None
    start_line: int | None = None
    end_line: int | None = None
    chunk_id: str | None = None
    distance: int | None = None


class GraphSite(BaseModel):
    path: str
    line: int
    column: int
    binding_slot: int
    kind: str
    rule: str
    language: str
    resolver_version: int
    import_line: int | None = None


class GraphLink(BaseModel):
    source: str
    target: str
    type: Literal["import", "imports", "calls", "inherits"]
    kinds: list[str]
    site_count: int
    sites: list[GraphSite]
    sites_truncated: bool


class GraphMeta(BaseModel):
    level: Literal["file", "symbol"]
    freshness: str
    generation: int
    inventory_only: bool
    inventory_truncated: bool = False
    total_nodes: int
    total_links: int
    returned_nodes: int
    returned_links: int
    omitted_nodes: int
    omitted_links: int
    truncated: bool
    unresolved_count: int
    reason_counts: dict[str, int] = Field(default_factory=dict)
    status: str = "unindexed"
    coverage: dict[str, int | bool] | None = None
    file_diagnostics: list[dict] = Field(default_factory=list)
    symbol_id: str | None = None
    depth: int | None = None


class GraphResponse(BaseModel):
    nodes: list[GraphNode]
    links: list[GraphLink]
    summary: str
    meta: GraphMeta
