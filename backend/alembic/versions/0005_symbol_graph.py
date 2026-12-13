"""Add project-scoped symbol evidence and graph tables without touching existing data."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: Union[str, None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "project_index_state",
        sa.Column("project_id", sa.String(36), primary_key=True),
        sa.Column("generation", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("mutation_epoch", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("parser_version", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("resolver_version", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(24), nullable=False, server_default="unindexed"),
        sa.Column("manifest_sha256", sa.String(64), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("diagnostics", sa.JSON(), nullable=False, server_default="{}"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
    )
    op.create_table(
        "file_evidence",
        sa.Column("project_id", sa.String(36), primary_key=True),
        sa.Column("file_id", sa.String(36), primary_key=True),
        sa.Column("source_sha256", sa.String(64), nullable=False),
        sa.Column("parser_version", sa.Integer(), nullable=False),
        sa.Column("language", sa.String(32), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(
            ["file_id", "project_id"], ["project_files.id", "project_files.project_id"],
            name="fk_file_evidence_file", ondelete="CASCADE",
        ),
    )
    op.create_table(
        "symbol_nodes",
        sa.Column("project_id", sa.String(36), primary_key=True),
        sa.Column("symbol_id", sa.String(64), primary_key=True),
        sa.Column("file_id", sa.String(36), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("qualified_name", sa.Text(), nullable=False),
        sa.Column("signature", sa.Text(), nullable=True),
        sa.Column("start_line", sa.Integer(), nullable=False),
        sa.Column("end_line", sa.Integer(), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["file_id", "project_id"], ["project_files.id", "project_files.project_id"],
            name="fk_symbol_nodes_file", ondelete="CASCADE",
        ),
        sa.CheckConstraint("start_line >= 1 AND end_line >= start_line", name="ck_symbol_nodes_range"),
    )
    op.create_index("ix_symbol_nodes_project_file", "symbol_nodes", ["project_id", "file_id"])
    op.create_table(
        "symbol_edges",
        sa.Column("project_id", sa.String(36), primary_key=True),
        sa.Column("source_id", sa.String(64), nullable=False),
        sa.Column("target_id", sa.String(64), nullable=False),
        sa.Column("kind", sa.String(12), nullable=False),
        sa.Column("line", sa.Integer(), nullable=False),
        sa.Column("column", sa.Integer(), nullable=False),
        sa.Column("binding_slot", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("evidence_key", sa.String(64), primary_key=True),
        sa.Column("provenance", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(
            ["project_id", "source_id"], ["symbol_nodes.project_id", "symbol_nodes.symbol_id"],
            name="fk_symbol_edges_source", ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "target_id"], ["symbol_nodes.project_id", "symbol_nodes.symbol_id"],
            name="fk_symbol_edges_target", ondelete="CASCADE",
        ),
        sa.CheckConstraint("kind IN ('calls', 'imports', 'inherits')", name="ck_symbol_edges_kind"),
        sa.CheckConstraint('line >= 1 AND "column" >= 1 AND binding_slot >= 0', name="ck_symbol_edges_site"),
        sa.UniqueConstraint(
            "project_id", "source_id", "target_id", "kind", "line", "column", "binding_slot",
            name="uq_symbol_edges_site",
        ),
    )
    op.create_index("ix_symbol_edges_outgoing", "symbol_edges", ["project_id", "source_id", "kind"])
    op.create_index("ix_symbol_edges_incoming", "symbol_edges", ["project_id", "target_id", "kind"])


def downgrade() -> None:
    # Dropping each derived table also drops its indexes. Leave all 0004 tables intact.
    op.drop_table("symbol_edges")
    op.drop_table("symbol_nodes")
    op.drop_table("file_evidence")
    op.drop_table("project_index_state")
