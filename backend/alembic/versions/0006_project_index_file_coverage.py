"""Persist per-file outcomes for each published project index generation.

Revision ID: 0006
Revises: 0005
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: Union[str, None] = "0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "project_index_file_coverage",
        sa.Column("project_id", sa.String(36), nullable=False),
        sa.Column("generation", sa.Integer(), nullable=False),
        sa.Column("file_path", sa.String(1024), nullable=False),
        sa.Column("language", sa.String(32), nullable=True),
        sa.Column("source_sha256", sa.String(64), nullable=True),
        sa.Column("parser_version", sa.Integer(), nullable=True),
        sa.Column("outcome", sa.String(16), nullable=False),
        sa.Column("diagnostic_category", sa.String(64), nullable=True),
        sa.Column("diagnostic_message", sa.Text(), nullable=True),
        sa.Column("diagnostic_line", sa.Integer(), nullable=True),
        sa.Column("diagnostic_column", sa.Integer(), nullable=True),
        sa.CheckConstraint(
            "outcome IN ('parsed', 'failed', 'unsupported', 'excluded')",
            name="ck_project_index_file_coverage_outcome",
        ),
        sa.CheckConstraint(
            "(diagnostic_line IS NULL OR diagnostic_line >= 1) AND "
            "(diagnostic_column IS NULL OR diagnostic_column >= 1)",
            name="ck_project_index_file_coverage_location",
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("project_id", "generation", "file_path"),
    )
    op.create_index(
        "ix_project_index_file_coverage_outcome",
        "project_index_file_coverage",
        ["project_id", "generation", "outcome"],
    )

    # Only complete historical generations have known successful coverage.
    # Incomplete generations are intentionally not inferred or backfilled.
    connection = op.get_bind()
    connection.execute(sa.text("""
        INSERT INTO project_index_file_coverage (
            project_id, generation, file_path, language, source_sha256,
            parser_version, outcome
        )
        SELECT state.project_id, state.generation, file.file_path, evidence.language,
               evidence.source_sha256, evidence.parser_version, 'parsed'
        FROM project_index_state AS state
        JOIN file_evidence AS evidence ON evidence.project_id = state.project_id
        JOIN project_files AS file
          ON file.id = evidence.file_id AND file.project_id = evidence.project_id
        WHERE state.status = 'fresh'
          AND state.generation > 0
          AND file.file_hash = evidence.source_sha256
    """))


def downgrade() -> None:
    op.drop_index("ix_project_index_file_coverage_outcome", table_name="project_index_file_coverage")
    op.drop_table("project_index_file_coverage")
