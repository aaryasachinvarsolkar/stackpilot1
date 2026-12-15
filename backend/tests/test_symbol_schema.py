"""Exercise real Alembic DDL on disposable SQLite files, including direct DB writes."""

import sqlite3
from contextlib import closing
from hashlib import sha256

import pytest
from alembic import command
from sqlalchemy import create_engine, delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.code_parser.identity import stable_symbol_id
from app.models import (
    CodeChunk, FileEvidence, Project, ProjectFile, ProjectIndexState, SymbolEdge, SymbolNode,
)
from tests.test_migrations import alembic_run, integrity_ok, make_legacy_db, names, revision_of, table_shape

GRAPH_TABLES = {"project_index_state", "file_evidence", "symbol_nodes", "symbol_edges"}
COVERAGE_TABLES = {"project_index_file_coverage"}
ORIGINAL = ("projects", "project_files", "code_chunks", "embeddings", "conversations", "messages")


def original_rows(path):
    with closing(sqlite3.connect(path)) as conn:
        return {name: conn.execute(f"SELECT * FROM {name} ORDER BY id").fetchall() for name in ORIGINAL}


async def test_seeded_0004_upgrade_downgrade_reupgrade(tmp_path):
    path = tmp_path / "seeded.db"
    make_legacy_db(path)
    await alembic_run(command.stamp, path, "0001")
    await alembic_run(command.upgrade, path, "0004")
    with closing(sqlite3.connect(path)) as conn:
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute(
            """INSERT INTO code_chunks
            (id, project_id, file_id, chunk_index, chunk_type, symbol_name, start_line, end_line,
             content, metadata_json, created_at, updated_at)
            VALUES ('chunk', 'pid-0', 'f1', 0, 'function', 'main', 1, 1,
                    'def main(): pass', '{"language":"python"}', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"""
        )
        conn.execute(
            """INSERT INTO embeddings (id, chunk_id, model_name, dimensions, vector, created_at)
               VALUES ('embedding', 'chunk', 'fixture', 2, '[0.2,0.8]', CURRENT_TIMESTAMP)"""
        )
        conn.execute("""UPDATE messages SET status='grounded', grounding='{"fixture":true}'""")
        conn.commit()
    before = original_rows(path)
    assert all(before.values())
    shape = table_shape(path)
    for operation, revision in ((command.upgrade, "0005"), (command.downgrade, "0004"), (command.upgrade, "head")):
        await alembic_run(operation, path, revision)
        assert original_rows(path) == before
        integrity_ok(path)
        if revision == "0004":
            assert revision_of(path) == "0004"
            assert table_shape(path) == shape
        elif revision == "0005":
            assert revision_of(path) == "0005"
            assert set(table_shape(path)) == set(shape) | GRAPH_TABLES
            with closing(sqlite3.connect(path)) as conn:
                for table in GRAPH_TABLES:
                    assert conn.execute(f"SELECT count(*) FROM {table}").fetchone() == (0,)
                conn.execute("INSERT INTO project_index_state (project_id) VALUES ('pid-0')")
                conn.commit()
        else:
            assert revision_of(path) == "0006"
            assert set(table_shape(path)) == set(shape) | GRAPH_TABLES | COVERAGE_TABLES


def node(project, file, **overrides):
    values = dict(
        project_id=project, file_id=file, kind="function", qualified_name="run",
        symbol_id=stable_symbol_id(project, "python", file + ".py", "function", "run"),
        start_line=1, end_line=2, chunk_index=0,
    )
    return SymbolNode(**(values | overrides))


def evidence(project, file):
    return FileEvidence(
        project_id=project, file_id=file, source_sha256=sha256(b"fixture").hexdigest(),
        parser_version=1, language="python", evidence={"schema_version": 1, "imports": []},
    )


def edge(source, target, **overrides):
    values = dict(
        project_id=source.project_id, source_id=source.symbol_id, target_id=target.symbol_id,
        kind="calls", line=2, column=5, provenance={"rule": "fixture"},
    )
    return SymbolEdge(**(values | overrides))


@pytest.fixture
async def graph(tmp_path):
    path = tmp_path / "fresh.db"
    await alembic_run(command.upgrade, path, "head")
    assert revision_of(path) == "0006"
    assert GRAPH_TABLES | COVERAGE_TABLES <= names(path, "table")
    assert {"ix_symbol_nodes_project_file", "ix_symbol_edges_incoming", "ix_symbol_edges_outgoing"} <= names(path, "index")
    engine = create_engine(f"sqlite:///{path.as_posix()}")
    try:
        with engine.connect() as conn:
            conn.exec_driver_sql("PRAGMA foreign_keys=ON")
            conn.commit()
            with Session(conn) as db:
                for project in ("p", "q"):
                    db.add(Project(id=project, name=project, root_path=str(tmp_path / project)))
                db.flush()
                files = [("p", "a"), ("p", "b"), ("q", "c")]
                for project, file in files:
                    db.add(ProjectFile(id=file, project_id=project, file_path=file + ".py", file_name=file + ".py"))
                db.flush()
                nodes = [node(*pair) for pair in files]
                db.add_all(nodes + [evidence(*pair) for pair in files])
                db.add_all([ProjectIndexState(project_id=key) for key in ("p", "q")])
                db.commit()
                yield db, *nodes
    finally:
        engine.dispose()


def reject(db, obj, reason):
    with pytest.raises(IntegrityError, match=reason):
        with db.begin_nested():
            db.add(obj)
            db.flush()


def test_project_ownership_and_node_integrity(graph):
    db, a, b, c = graph
    state = db.get(ProjectIndexState, "p")
    assert (state.status, state.generation, state.mutation_epoch, state.diagnostics) == ("unindexed", 0, 0, {})
    reject(db, ProjectIndexState(project_id="missing"), "FOREIGN KEY")
    reject(db, evidence("p", "c"), "FOREIGN KEY")
    reject(db, node("p", "c"), "FOREIGN KEY")
    reject(db, edge(a, c), "FOREIGN KEY")
    reject(db, edge(c, b, project_id="p"), "FOREIGN KEY")
    reject(db, node("p", "a", symbol_id="invalid", start_line=3), "CHECK")
    reject(db, edge(a, b, kind="guess"), "CHECK")
    reject(db, edge(a, b, column=0), "CHECK")


def test_distinct_sites_and_duplicate_protection(graph):
    db, a, b, _ = graph
    first = edge(a, b)
    db.add(first)
    db.flush()
    key = first.evidence_key
    assert len(key) == 64
    db.expunge(first)
    reject(db, edge(a, b), "UNIQUE")
    reject(db, edge(a, b, evidence_key="f" * 64), "UNIQUE")
    reject(db, edge(a, b, evidence_key=key, line=9), "UNIQUE")
    db.add_all([edge(a, b, column=7), edge(a, b, kind="imports"),
                edge(a, b, kind="imports", binding_slot=1), edge(a, b, kind="inherits"), edge(a, a)])
    db.commit()
    assert len(set(db.scalars(select(SymbolEdge.evidence_key)))) == 6


def test_file_and_project_cascades_are_scoped(graph):
    db, a, b, c = graph
    db.add_all([edge(a, b), edge(b, a), edge(a, a), edge(b, b), edge(c, c)])
    db.commit()
    db.execute(delete(ProjectFile).where(ProjectFile.id == "a"))
    db.commit()
    assert set(db.scalars(select(FileEvidence.file_id))) == {"b", "c"}
    assert set(db.scalars(select(SymbolNode.file_id))) == {"b", "c"}
    assert set(db.execute(select(SymbolEdge.source_id, SymbolEdge.target_id))) == {
        (b.symbol_id, b.symbol_id), (c.symbol_id, c.symbol_id),
    }
    db.execute(delete(Project).where(Project.id == "p"))
    db.commit()
    for model in (ProjectIndexState, FileEvidence, SymbolNode, SymbolEdge):
        assert db.scalars(select(model.project_id)).all() == ["q"]


def test_replacing_chunk_uuid_preserves_node_and_edge(graph):
    db, a, b, _ = graph
    def chunk():
        return CodeChunk(
            project_id="p", file_id="a", chunk_index=0, chunk_type="function", symbol_name="run",
            start_line=1, end_line=2, content="def run():\n    return 1", metadata_json={"symbol_id": a.symbol_id},
        )

    old = chunk()
    link = edge(a, b)
    db.add_all([old, link])
    db.commit()
    old_id, symbol_id, key = old.id, a.symbol_id, link.evidence_key
    db.delete(old)
    db.flush()
    new = chunk()
    db.add(new)
    db.commit()
    assert old_id != new.id
    assert new.metadata_json["symbol_id"] == symbol_id == stable_symbol_id("p", "python", "a.py", "function", "run")
    assert db.get(SymbolNode, ("p", symbol_id)).file_id == "a"
    assert db.get(SymbolEdge, ("p", key)).source_id == symbol_id
