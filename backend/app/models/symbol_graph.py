"""Project-scoped graph persistence. All ownership and deletion rules live in the DB."""

import hashlib
import json
from datetime import datetime

from sqlalchemy import (
    JSON, CheckConstraint, ForeignKey, ForeignKeyConstraint, Index, Integer,
    String, Text, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, UTCDateTime


class ProjectIndexState(Base):
    __tablename__ = "project_index_state"

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True
    )
    generation: Mapped[int] = mapped_column(Integer, server_default="0")
    mutation_epoch: Mapped[int] = mapped_column(Integer, server_default="0")
    parser_version: Mapped[int] = mapped_column(Integer, server_default="0")
    resolver_version: Mapped[int] = mapped_column(Integer, server_default="0")
    status: Mapped[str] = mapped_column(String(24), server_default="unindexed")
    manifest_sha256: Mapped[str | None] = mapped_column(String(64))
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    diagnostics: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")


class ProjectIndexFileCoverage(Base):
    """Per-generation outcome for each safely discovered workspace file."""

    __tablename__ = "project_index_file_coverage"

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True
    )
    generation: Mapped[int] = mapped_column(Integer, primary_key=True)
    file_path: Mapped[str] = mapped_column(String(1024), primary_key=True)
    language: Mapped[str | None] = mapped_column(String(32))
    source_sha256: Mapped[str | None] = mapped_column(String(64))
    parser_version: Mapped[int | None] = mapped_column(Integer)
    outcome: Mapped[str] = mapped_column(String(16), nullable=False)
    diagnostic_category: Mapped[str | None] = mapped_column(String(64))
    diagnostic_message: Mapped[str | None] = mapped_column(Text)
    diagnostic_line: Mapped[int | None] = mapped_column(Integer)
    diagnostic_column: Mapped[int | None] = mapped_column(Integer)

    __table_args__ = (
        CheckConstraint(
            "outcome IN ('parsed', 'failed', 'unsupported', 'excluded')",
            name="ck_project_index_file_coverage_outcome",
        ),
        CheckConstraint(
            "(diagnostic_line IS NULL OR diagnostic_line >= 1) AND "
            "(diagnostic_column IS NULL OR diagnostic_column >= 1)",
            name="ck_project_index_file_coverage_location",
        ),
        Index("ix_project_index_file_coverage_outcome", "project_id", "generation", "outcome"),
    )


class FileEvidence(Base):
    __tablename__ = "file_evidence"

    project_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    file_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    source_sha256: Mapped[str] = mapped_column(String(64))
    parser_version: Mapped[int] = mapped_column(Integer)
    language: Mapped[str] = mapped_column(String(32))
    evidence: Mapped[dict] = mapped_column(JSON)

    __table_args__ = (
        ForeignKeyConstraint(
            ["file_id", "project_id"], ["project_files.id", "project_files.project_id"],
            name="fk_file_evidence_file", ondelete="CASCADE",
        ),
    )


class SymbolNode(Base):
    __tablename__ = "symbol_nodes"

    project_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    symbol_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    file_id: Mapped[str] = mapped_column(String(36))
    kind: Mapped[str] = mapped_column(String(32))
    qualified_name: Mapped[str] = mapped_column(Text)
    signature: Mapped[str | None] = mapped_column(Text)
    start_line: Mapped[int] = mapped_column(Integer)
    end_line: Mapped[int] = mapped_column(Integer)
    # A lookup hint only. Regenerating chunks must never cascade to graph nodes.
    chunk_index: Mapped[int | None] = mapped_column(Integer)

    __table_args__ = (
        ForeignKeyConstraint(
            ["file_id", "project_id"], ["project_files.id", "project_files.project_id"],
            name="fk_symbol_nodes_file", ondelete="CASCADE",
        ),
        CheckConstraint("start_line >= 1 AND end_line >= start_line", name="ck_symbol_nodes_range"),
        Index("ix_symbol_nodes_project_file", "project_id", "file_id"),
    )


def _site_key(context) -> str:
    values = context.get_current_parameters()
    site = [values[field] for field in ("source_id", "target_id", "kind", "line", "column", "binding_slot")]
    return hashlib.sha256(json.dumps(site, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


class SymbolEdge(Base):
    __tablename__ = "symbol_edges"

    project_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    source_id: Mapped[str] = mapped_column(String(64))
    target_id: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(12))
    line: Mapped[int] = mapped_column(Integer)
    column: Mapped[int] = mapped_column(Integer)
    # Same-site import specifiers can have distinct binding positions.
    binding_slot: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    evidence_key: Mapped[str] = mapped_column(String(64), primary_key=True, default=_site_key)
    provenance: Mapped[dict] = mapped_column(JSON)

    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "source_id"], ["symbol_nodes.project_id", "symbol_nodes.symbol_id"],
            name="fk_symbol_edges_source", ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["project_id", "target_id"], ["symbol_nodes.project_id", "symbol_nodes.symbol_id"],
            name="fk_symbol_edges_target", ondelete="CASCADE",
        ),
        CheckConstraint("kind IN ('calls', 'imports', 'inherits')", name="ck_symbol_edges_kind"),
        CheckConstraint('line >= 1 AND "column" >= 1 AND binding_slot >= 0', name="ck_symbol_edges_site"),
        UniqueConstraint(
            "project_id", "source_id", "target_id", "kind", "line", "column", "binding_slot",
            name="uq_symbol_edges_site",
        ),
        Index("ix_symbol_edges_outgoing", "project_id", "source_id", "kind"),
        Index("ix_symbol_edges_incoming", "project_id", "target_id", "kind"),
    )
