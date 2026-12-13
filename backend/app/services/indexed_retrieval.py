"""Project-scoped retrieval. Only whole-file-redacted disk text crosses the ranking boundary."""

import asyncio
import hashlib
import logging
import math
import os
import sys
from collections import Counter, defaultdict
from dataclasses import replace

from sqlalchemy import and_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.code_parser.identity import stable_symbol_id
from app.models import CodeChunk, Project, ProjectFile, ProjectIndexState, SymbolNode
from app.services import index_state
from app.services.retrieval_contracts import Candidate, RankedCandidate, Ranker


async def _symbols(db, pid):
    n, f, c = SymbolNode, ProjectFile, CodeChunk
    query = (select(n, f.file_path, f.file_hash, c)
             .join_from(n, f, and_(n.file_id == f.id, f.project_id == pid))
             .join_from(n, c, and_(n.file_id == c.file_id, c.project_id == pid,
                                   n.chunk_index == c.chunk_index, n.start_line == c.start_line,
                                   n.end_line == c.end_line, n.kind == c.chunk_type))
             .where(n.project_id == pid, n.kind != "module")
             .order_by(f.file_path, n.start_line, n.end_line, n.symbol_id)
             .execution_options(populate_existing=True))
    return (await db.execute(query)).all()


def _candidates(r, pid, generation, owners, rows):
    covered = defaultdict(list)
    for node, path, digest, chunk in rows:
        item = owners.get(path)
        meta = chunk.metadata_json
        start, end = node.start_line - 1, node.end_line
        if (not item or item.sha256 != digest or not 0 <= start < end <= len(item.lines)
                or not isinstance(meta, dict) or meta.get("ambiguous")
                or meta.get("symbol_id") != node.symbol_id
                or meta.get("qualified_name") != node.qualified_name
                or not isinstance(meta.get("language"), str)
                or stable_symbol_id(pid, meta["language"], path, node.kind, node.qualified_name) != node.symbol_id):
            continue
        hashes = tuple(hashlib.sha256(line.encode()).digest() for line in chunk.content.split("\n"))
        if hashes != item.line_hashes[start:end]:
            continue
        body = "\n".join(item.lines[start:end])
        if not body.strip() or node.qualified_name.split(".")[-1] not in body:
            continue
        signature = r.safe_signature(node.signature) if not item.redactions and meta.get("signature") == node.signature else None
        yield Candidate(pid, node.symbol_id, chunk.id, path, start+1, end, digest, generation,
                        node.kind, "indexed", True, body, node.qualified_name, signature)
        covered[path].append((start, end))

    # Keep module statements and non-code files in the same ranking corpus.
    for path, item in owners.items():
        cursor = 0
        for start, end in covered[path] + [(len(item.lines), len(item.lines))]:
            if start > cursor:
                gap = item.lines[cursor:start]
                for a, b in r._chunk_ranges(gap, item.is_doc):
                    body = "\n".join(gap[a:b])
                    if body.strip():
                        yield Candidate(pid, None, None, path, cursor+a+1, cursor+b, item.sha256,
                                        None, "window", "disk", False, body)
            cursor = max(cursor, end)


def _lexical(r, question, candidates, owners):
    weights = r._question_terms(question)
    lookup = {}
    chunks = []
    for c in candidates:
        name = c.qualified_name or ""
        tokens = r._tokens(name + " " + c.text)
        chunk = r._Chunk(c.path, c.start_line-1, c.end_line, len(tokens),
                         Counter(t for t in tokens if t in weights), name.split(".")[-1].lower())
        lookup[id(chunk)] = c
        chunks.append(chunk)
    for score, chunk in r._score(chunks, owners, question, weights):
        yield RankedCandidate(lookup[id(chunk)], score, "lexical")


def _validated(rank, question, candidates):
    # Keep canonical objects private even if a ranker bypasses frozen dataclass checks.
    copies = tuple(replace(c) for c in candidates)
    originals = {id(copy): original for copy, original in zip(copies, candidates)}
    for result in rank.rank(question, copies):
        if type(result) is not RankedCandidate:
            continue
        original = originals.get(id(result.candidate))
        score = result.score
        if (original is not None and original == result.candidate and type(score) in (int, float)
                and abs(score) <= sys.float_info.max and math.isfinite(score)):
            originals.pop(id(result.candidate))
            yield RankedCandidate(original, float(score), "custom")


def _search(r, root, pid, generation, rows, question, limit, budget, ranker):
    loaded, skipped, truncated = r._scan(root, verify_lines=True)
    owners = {item.path: item for item in loaded}
    candidates = list(_candidates(r, pid, generation, owners, rows))
    ranked = (_lexical(r, question, candidates, owners) if ranker is None
              else _validated(ranker, question, candidates))
    terms = frozenset(r._question_terms(question))
    taken = defaultdict(list)
    chosen = []
    used = 0
    for ranked_item in ranked:
        c = ranked_item.candidate
        ranges = taken[c.path]
        if len(ranges) >= r.MAX_PER_FILE or any(c.start_line <= b and c.end_line >= a for a, b in ranges):
            continue
        remaining = budget - used
        fit = r._fit(owners[c.path].lines, c.start_line-1, c.end_line,
                     min(remaining, r.MAX_EXCERPT_CHARS), remaining, terms)
        if not fit:
            continue
        text, start, end = fit
        if any(e.text == text for e in chosen):
            continue
        ranges.append((c.start_line, c.end_line))
        chosen.append(r.ProjectExcerpt(
            f"E{len(chosen)+1}", c.path, start+1, end, text, c.file_sha256, ranked_item.score,
            text.count("[REDACTED"), origin=c.origin, complete=c.complete and text == c.text,
            symbol_id=c.symbol_id, chunk_id=c.chunk_id, qualified_name=c.qualified_name,
            kind=c.kind, signature=c.signature, generation=c.generation,
        ))
        used += len(text)
        if len(chosen) >= limit or used >= budget:
            break
    return r._result(tuple(chosen), used, sum(e.redactions for e in chosen), len(loaded), skipped, truncated)


def _unchanged(r, root, excerpts):
    for path, digest in {(e.path, e.file_sha256) for e in excerpts}:
        item, _ = r._load(root, path, os.path.join(root, *path.split("/")))
        if not item or item.sha256 != digest:
            return False
    return True


async def search(r, db, project, question, *, max_excerpts=8, max_chars=24000,
                 ranker: Ranker | None = None):
    """Return None when grounding should use the synchronous disk engine."""
    pid = project.id
    path = await db.scalar(select(Project.root_path).where(Project.id == pid))
    if not path or path != project.root_path:
        return r._empty("Invalid project.")
    # An unavailable index must not poison the caller's chat transaction.
    try:
        async with AsyncSession(bind=db.bind) as reader:
            return await _read(r, reader, project, question, max_excerpts, max_chars, ranker)
    except (OSError, SQLAlchemyError):
        logging.getLogger(__name__).warning("Project index read failed, using disk retrieval")
        return None


async def _read(r, db, project, question, max_excerpts, max_chars, ranker):
    pid, path = project.id, project.root_path
    limit = r._clamp(max_excerpts, r.HARD_MAX_EXCERPTS)
    budget = r._clamp(max_chars, r.HARD_MAX_CHARS)
    if (limit and budget and isinstance(question, str) and r._question_terms(question[:r.MAX_QUESTION_CHARS])
            and await index_state.check_freshness(project, db, persist=False) == "fresh"):
        generation = (await db.get(ProjectIndexState, pid)).generation
        root = r._real_path(path)
        rows = await _symbols(db, pid)
        result = await asyncio.to_thread(_search, r, root, pid, generation, rows,
                                         question[:r.MAX_QUESTION_CHARS], limit, budget, ranker)
        if (await asyncio.to_thread(_unchanged, r, root, result.excerpts)
                and await index_state.check_freshness(project, db, persist=False) == "fresh"
                and (await db.get(ProjectIndexState, pid)).generation == generation):
            return result
    return None
