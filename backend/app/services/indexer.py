import asyncio
import fnmatch
import hashlib
import json
import os
import re
import stat
import time
import uuid
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.code_parser.languages.registry import detect_language
from app.code_parser.worker import (
    ParserWorkerBudget,
    ParserWorkerFileError,
    ParserWorkerInfrastructureError,
    parse_isolated,
)
from app.services.architecture_resolution import publish_relationships
from app.code_parser.identity import MODULE_NAME, stable_symbol_id
from app.models import (
    CodeChunk, FileEvidence, Project, ProjectFile, ProjectIndexFileCoverage,
    ProjectIndexState, SymbolEdge, SymbolNode,
)
from app.services import index_state, resolution
from app.services.index_state import get_project_lock
from app.services.workspace import IGNORED_DIRS, IGNORED_FILES, resolve_in_project


_ENV_TEMPLATES = frozenset({".env.example", ".env.sample", ".env.template", ".env.dist"})
_PROHIBITED_PATTERNS = (
    "secrets*", "*.secrets", "*.secret",
    "secret.json", "secret.yml", "secret.yaml", "secret.toml", "secret.ini", "secret.txt", "secret.cfg",
    "credentials*", "credential.json", "credential.yml", "credential.yaml",
    "id_rsa*", "id_dsa*", "id_ecdsa*", "id_ed25519*",
    "*.pem", "*.key", "*.p12", "*.pfx", "*.jks", "*.keystore", "*.ppk", "*.p8", "*.kdbx", "*.gpg", "*.asc",
    ".netrc", "_netrc", ".npmrc", ".pypirc", ".htpasswd", ".git-credentials", ".pgpass", ".dockercfg", ".dockerconfigjson",
    "*.tfvars", "*.tfstate", "*.tfstate.*", "kubeconfig", "*.kubeconfig",
    "service-account*.json", "serviceaccount*.json", "client_secret*.json",
)
_LINE_BREAK = re.compile(r"\r\n|\r|\n")


def split_lines(text: str) -> List[str]:
    return _LINE_BREAK.split(text)


def is_prohibited_file_name(name: str) -> bool:
    lowered = name.lower()
    if lowered == ".env" or lowered.endswith(".env"):
        return True
    if lowered.startswith(".env.") and lowered not in _ENV_TEMPLATES:
        return True
    return any(fnmatch.fnmatchcase(lowered, pattern) for pattern in _PROHIBITED_PATTERNS)


# --- Limits --------------------------------------------------------------------------------------
MAX_INDEX_FILE_SIZE_BYTES = 512 * 1024  # 512 KB per file
MAX_INDEX_FILES = 2_000  # max supported files in one project scan
MAX_INDEX_TOTAL_BYTES = 20 * 1024 * 1024  # 20 MB total scanned content
SUPPORTED_EXTENSIONS = frozenset({".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".go"})

_EXTRA_IGNORED_DIRS = frozenset({
    ".mypy_cache", ".ruff_cache", ".tox", ".gradle", ".terraform", ".cache",
    ".nuxt", ".svelte-kit", ".parcel-cache", "coverage", "htmlcov", "site-packages",
})
_ALL_IGNORED_DIRS = frozenset(d.lower() for d in IGNORED_DIRS) | _EXTRA_IGNORED_DIRS
_ALL_IGNORED_FILES = frozenset(f.lower() for f in IGNORED_FILES)


@dataclass
class IndexingJobStatus:
    project_id: str
    status: str = "idle"  # idle | running | completed | completed_with_errors | failed
    files_scanned: int = 0
    files_indexed: int = 0
    files_unchanged: int = 0
    files_removed: int = 0
    chunks_created: int = 0
    errors: List[str] = field(default_factory=list)
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    duration_seconds: Optional[float] = None
    scan_complete: bool = False
    files_failed: int = 0
    excluded_count: int = 0
    unsupported_count: int = 0
    coverage: dict = field(default_factory=dict)
    file_diagnostics: list[dict] = field(default_factory=list)


_PROJECT_JOBS: Dict[str, IndexingJobStatus] = {}


def get_current_job_status(project_id: str) -> IndexingJobStatus:
    if project_id in _PROJECT_JOBS:
        return _PROJECT_JOBS[project_id]
    return IndexingJobStatus(project_id=project_id, status="idle")


def is_link_or_reparse_point(path: str | Path) -> bool:
    try:
        p_str = str(path)
        if os.path.islink(p_str):
            return True
        if hasattr(os.path, "isjunction") and os.path.isjunction(p_str):
            return True
        st = os.lstat(p_str)
        if getattr(st, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            return True
    except ValueError:
        return True
    return False


def is_indexable_file(file_name: str) -> bool:
    lowered = file_name.lower()
    if lowered in _ALL_IGNORED_FILES:
        return False
    if is_prohibited_file_name(file_name):
        return False
    ext = Path(file_name).suffix.lower()
    return ext in SUPPORTED_EXTENSIONS


def scan_workspace_files(project_root: str | Path) -> Tuple[List[Tuple[str, Path, int]], bool, Optional[str]]:
    """Include go.mod in the bounded manifest, but never parse it as Go source."""
    root = Path(project_root).resolve()
    if not root.is_dir():
        return [], False, "missing_root"

    discovered = []
    total_bytes = 0
    errors = []

    def onerror(_):
        errors.append("walk_failed")

    for directory, dirs, names in os.walk(root, followlinks=False, onerror=onerror):
        kept = []
        for name in sorted(dirs):
            try:
                if name.lower() not in _ALL_IGNORED_DIRS and not is_link_or_reparse_point(Path(directory) / name):
                    kept.append(name)
            except OSError:
                onerror(None)
        dirs[:] = kept
        for name in sorted(names):
            if name != "go.mod" and not is_indexable_file(name):
                continue
            path = Path(directory) / name
            try:
                if is_link_or_reparse_point(path):
                    continue
                relative = path.relative_to(root).as_posix()
                resolved = resolve_in_project(root, relative)
                info = resolved.stat()
                if resolved != path or not stat.S_ISREG(info.st_mode):
                    continue
            except (OSError, ValueError, RuntimeError):
                onerror(None)
                continue
            cost = info.st_size if info.st_size <= MAX_INDEX_FILE_SIZE_BYTES else 0
            if len(discovered) >= MAX_INDEX_FILES or total_bytes + cost > MAX_INDEX_TOTAL_BYTES:
                return discovered, False, "scan_limit"
            discovered.append((relative, resolved, info.st_size))
            total_bytes += cost
    return discovered, not errors, errors[0] if errors else None


@dataclass
class Snapshot:
    sources: dict[str, bytes] = field(default_factory=dict)
    hashes: dict[str, str] = field(default_factory=dict)
    modules: dict[str, str] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    coverage: dict[str, dict] = field(default_factory=dict)
    total_discovered: int = 0
    eligible: int = 0
    unsupported: int = 0
    excluded: int = 0
    failed: int = 0

    @property
    def manifest(self):
        inventory = {
            path: (entry.get("scan_class"), entry.get("source_size"))
            for path, entry in sorted(self.coverage.items())
        }
        payload = {"hashes": self.hashes, "inventory": inventory}
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()

    @property
    def legacy_manifest(self):
        return hashlib.sha256(json.dumps(self.hashes, sort_keys=True).encode()).hexdigest()


class WorkspaceChangedDuringPublication(RuntimeError):
    """The source tree changed while the candidate graph was being published."""


def read_snapshot(root):
    snapshot = Snapshot()
    paths, complete, reason = scan_workspace_files(root)
    if not complete:
        snapshot.errors.append(reason or "scan_failed")
    eligible_paths = {relative for relative, _path, _size in paths}

    # Keep the coverage denominator explicit. Workspace ignore rules are applied
    # before counting; ordinary non-source files are unsupported, while unsafe,
    # prohibited, metadata, and resource-limited files are excluded.
    root_path = Path(root).resolve()
    walk_errors = []
    for directory, dirs, names in os.walk(root_path, followlinks=False, onerror=lambda _e: walk_errors.append("walk_failed")):
        retained = []
        for name in sorted(dirs):
            path = Path(directory) / name
            try:
                if name.lower() not in _ALL_IGNORED_DIRS and not is_link_or_reparse_point(path):
                    retained.append(name)
            except OSError:
                walk_errors.append("walk_failed")
        dirs[:] = retained
        for name in sorted(names):
            path = Path(directory) / name
            relative = path.relative_to(root_path).as_posix()
            language = detect_language(name)
            snapshot.total_discovered += 1
            try:
                unsafe = is_link_or_reparse_point(path)
                source_size = path.lstat().st_size
            except OSError:
                unsafe = True
                source_size = None
            if unsafe or name.lower() in _ALL_IGNORED_FILES or is_prohibited_file_name(name) or name == "go.mod":
                snapshot.coverage[relative] = dict(
                    language=language, source_sha256=None, parser_version=None, outcome="excluded",
                    scan_class="excluded", source_size=source_size,
                    diagnostic_category="excluded_file", diagnostic_message="File excluded by workspace safety or scan policy.",
                )
                snapshot.excluded += 1
            elif relative in eligible_paths:
                snapshot.coverage[relative] = dict(
                    language=language, source_sha256=None, parser_version=index_state.PARSER_VERSION,
                    outcome="pending", scan_class="eligible", source_size=source_size,
                    diagnostic_category=None, diagnostic_message=None,
                )
                snapshot.eligible += 1
            elif is_indexable_file(name):
                # A supported path omitted by the bounded scanner is a scan failure,
                # not a normal per-file extraction failure.
                walk_errors.append("scan_inventory_mismatch")
            else:
                snapshot.coverage[relative] = dict(
                    language=language, source_sha256=None, parser_version=None, outcome="unsupported",
                    scan_class="unsupported", source_size=source_size,
                    diagnostic_category="unsupported_extension",
                    diagnostic_message="File extension is not supported by the current indexer.",
                )
                snapshot.unsupported += 1
    if walk_errors:
        snapshot.errors.extend(sorted(set(walk_errors)))

    for relative, path, size in paths:
        if size > MAX_INDEX_FILE_SIZE_BYTES:
            snapshot.excluded += 1
            snapshot.coverage[relative].update(
                outcome="excluded", scan_class="excluded", source_size=size,
                diagnostic_category="file_too_large",
                diagnostic_message="File exceeds the configured indexing size limit.",
            )
            if path.name == "go.mod":
                snapshot.errors.append("module_limit")
            continue
        try:
            if is_link_or_reparse_point(path) or resolve_in_project(root, relative) != path:
                raise OSError
            data = path.read_bytes()
            if len(data) != size:
                raise OSError
            if b"\x00" in data and path.name != "go.mod":
                snapshot.excluded += 1
                snapshot.coverage[relative].update(
                    outcome="excluded", scan_class="excluded", diagnostic_category="binary_file",
                    diagnostic_message="Binary content is excluded from source indexing.",
                )
                continue
            text = data.decode("utf-8")
        except (OSError, ValueError, RuntimeError):
            snapshot.coverage[relative].update(
                outcome="failed", diagnostic_category="read_error",
                diagnostic_message="The file could not be read consistently during indexing.",
            )
            snapshot.failed += 1
            continue
        snapshot.hashes[relative] = hashlib.sha256(data).hexdigest()
        snapshot.coverage[relative]["source_sha256"] = snapshot.hashes[relative]
        if path.name == "go.mod":
            match = re.search(r"(?m)^[ \t]*module[ \t]+([^\s]+)", text)
            snapshot.modules[relative] = match.group(1).strip('"') if match else ""
            snapshot.coverage[relative].update(
                outcome="excluded", scan_class="excluded", diagnostic_category="module_metadata",
                diagnostic_message="Go module metadata is used for resolution and is not parsed as source.",
            )
        else:
            snapshot.sources[relative] = data
    return snapshot


def extract_file(pid, path, raw, digest, parser_budget=None):
    language = detect_language(path)
    if language is None:
        return None, [], dict(category="unsupported_language", message="Source language is unsupported.",
                              line=None, column=None, language="unsupported")
    parser_budget = parser_budget or ParserWorkerBudget()
    try:
        response = parse_isolated(
            path, language, raw, digest, index_state.PARSER_VERSION, parser_budget,
        )
    except ParserWorkerFileError as exc:
        return None, [], dict(category=exc.category, message=exc.message,
                              line=None, column=None, language=language)
    if response["outcome"] == "failed":
        diagnostic = response["diagnostic"]
        return None, [], dict(category=diagnostic["category"], message=diagnostic["message"],
                              line=diagnostic.get("line"), column=diagnostic.get("column"),
                              language=language)
    data = response["parsed_file"]
    docs = [symbol.get("docstring") for symbol in data["symbols"]]
    data.pop("error")
    data.pop("error_line", None)
    data.pop("error_column", None)
    data.update(schema_version=index_state.SCHEMA_VERSION, source_sha256=digest,
                parser_version=index_state.PARSER_VERSION, path=path,
                module_id=stable_symbol_id(pid, data["language"], path, "module", MODULE_NAME),
                line_count=len(split_lines(raw.decode())), unresolved=[],
                module_chunk=not data["symbols"] and bool(raw.decode().strip()))
    counts = Counter(s["qualified_name"] for s in data["symbols"])
    for i, symbol in enumerate(data["symbols"]):
        symbol.pop("docstring")
        symbol["kind"] = getattr(symbol["kind"], "value", symbol["kind"])
        symbol["chunk_index"] = i
        name = symbol["qualified_name"]
        segments = name.split(".")
        symbol["ambiguous"] = any(counts[".".join(segments[:n])] > 1 for n in range(1, len(segments) + 1))
        symbol["symbol_id"] = stable_symbol_id(pid, data["language"], path, symbol["kind"], name)
    return data, docs, None


def chunk_specs(data, raw):
    text = raw.decode()
    lines = split_lines(text)
    for s in data["symbols"]:
        start, end = s["start_line"], s["end_line"]
        meta = {key: s[key] for key in ("symbol_id", "qualified_name", "signature", "parent_symbol", "ambiguous")}
        meta["language"] = data["language"]
        yield dict(chunk_type=s["kind"], symbol_name=s["name"], start_line=start, end_line=end,
                   content="\n".join(lines[start-1:end]), metadata_json=meta)
    if not data["symbols"] and text.strip():
        yield dict(chunk_type="module", symbol_name=None, start_line=1, end_line=len(lines), content=text,
                   metadata_json={"language": data["language"], "symbol_id": data["module_id"],
                                  "qualified_name": MODULE_NAME, "import_count": len(data["imports"]),
                                  "imports": [imp["module"] for imp in data["imports"][:20]]})


def reusable(pf, row, chunks, raw, digest):
    if not pf or not row or pf.file_hash != digest or row.source_sha256 != digest:
        return False
    data = row.evidence
    if (row.parser_version != index_state.PARSER_VERSION or not isinstance(data, dict)
            or data.get("parser_version") != row.parser_version or data.get("source_sha256") != digest
            or data.get("schema_version") != index_state.SCHEMA_VERSION or data.get("path") != pf.file_path
            or data.get("language") != row.language or row.language != pf.language
            or data.get("module_id") != stable_symbol_id(pf.project_id, row.language, pf.file_path, "module", MODULE_NAME)
            or not data.get("syntax_valid") or "module_chunk" not in data or "line_count" not in data
            or not all(isinstance(data.get(k), list) for k in (
                "calls", "symbols", "imports", "bases", "bindings", "architecture", "constructor_calls"))):
        return False
    try:
        expected = list(chunk_specs(data, raw))
        if len(expected) != len(chunks):
            return False
        for index, spec in enumerate(expected):
            chunk = chunks[index]
            meta = spec.pop("metadata_json")
            if any(getattr(chunk, key) != value for key, value in spec.items()):
                return False
            if any(chunk.metadata_json.get(key) != value for key, value in meta.items()):
                return False
        return True
    except (KeyError, TypeError, AttributeError):
        return False


async def persist_files(db, pid, snapshot, job, parser_budget):
    files = {f.file_path: f for f in await db.scalars(select(ProjectFile).where(ProjectFile.project_id == pid))}
    evidence = {e.file_id: e for e in await db.scalars(select(FileEvidence).where(FileEvidence.project_id == pid))}
    chunks = defaultdict(dict)
    for chunk in await db.scalars(select(CodeChunk).where(CodeChunk.project_id == pid)):
        chunks[chunk.file_id][chunk.chunk_index] = chunk

    for path, raw in snapshot.sources.items():
        pf = files.get(path)
        digest = snapshot.hashes[path]
        row = evidence.get(pf.id) if pf else None
        if pf and reusable(pf, row, chunks[pf.id], raw, digest):
            job.files_unchanged += 1
            snapshot.coverage[path].update(outcome="parsed", language=row.language,
                                           parser_version=row.parser_version)
            continue
        extracted, docs, diagnostic = await asyncio.to_thread(
            extract_file, pid, path, raw, digest, parser_budget,
        )
        if diagnostic:
            if pf is None:
                pf = ProjectFile(id=str(uuid.uuid4()), project_id=pid,
                                 file_path=path, file_name=Path(path).name)
                db.add(pf)
                files[path] = pf
            pf.file_hash, pf.file_size_bytes = digest, len(raw)
            pf.language = diagnostic["language"]
            pf.last_scanned_at = datetime.now(timezone.utc)
            await db.flush()
            # A stale extraction for a now-invalid source must not survive as
            # evidence or chunks in the candidate generation.
            await db.execute(delete(CodeChunk).where(CodeChunk.project_id == pid, CodeChunk.file_id == pf.id))
            if row is not None:
                await db.delete(row)
            snapshot.coverage[path].update(
                outcome="failed", language=diagnostic["language"],
                parser_version=index_state.PARSER_VERSION,
                diagnostic_category=diagnostic["category"],
                diagnostic_message=diagnostic["message"],
                diagnostic_line=diagnostic["line"], diagnostic_column=diagnostic["column"],
            )
            job.errors.append(f"{diagnostic['category']}: {path}")
            job.files_failed += 1
            continue
        data = extracted
        if pf is None:
            pf = ProjectFile(id=str(uuid.uuid4()), project_id=pid, file_path=path, file_name=Path(path).name)
            db.add(pf)
        else:
            await db.execute(delete(CodeChunk).where(CodeChunk.project_id == pid, CodeChunk.file_id == pf.id))
        pf.file_hash, pf.file_size_bytes = digest, len(raw)
        pf.language = data["language"]
        pf.last_scanned_at = datetime.now(timezone.utc)
        await db.flush()
        if row is None:
            row = FileEvidence(project_id=pid, file_id=pf.id)
            db.add(row)
        row.source_sha256, row.language = digest, pf.language
        row.parser_version, row.evidence = index_state.PARSER_VERSION, data
        for i, spec in enumerate(chunk_specs(data, raw)):
            if docs:
                spec["metadata_json"]["docstring"] = docs[i]
            db.add(CodeChunk(project_id=pid, file_id=pf.id, chunk_index=i, **spec))
            job.chunks_created += 1
        job.files_indexed += 1
        snapshot.coverage[path].update(outcome="parsed", language=pf.language,
                                       parser_version=index_state.PARSER_VERSION,
                                       diagnostic_category=None, diagnostic_message=None,
                                       diagnostic_line=None, diagnostic_column=None)
    await db.flush()
    return set(files) - snapshot.sources.keys()


async def publish_graph(db, pid, root, epoch, snapshot, removed, job):
    # Re-read the complete committed inventory, including unchanged callers.
    rows = (await db.scalars(select(FileEvidence).where(FileEvidence.project_id == pid)
                             .execution_options(populate_existing=True))).all()
    parsed_paths = {p for p, entry in snapshot.coverage.items() if entry["outcome"] == "parsed"}
    rows = [r for r in rows if r.evidence["path"] in parsed_paths]
    if len(rows) != len(parsed_paths) or {r.evidence["path"]: r.source_sha256 for r in rows} != {
        p: snapshot.hashes[p] for p in parsed_paths
    }:
        raise ValueError("Incomplete inventory")
    nodes, edges, counts = resolution.resolve_project(pid, rows, snapshot.modules)
    if not parsed_paths:
        raise ValueError("No source files were successfully extracted")
    # Guard the entire replacement, including cascade cleanup, with a conditional write.
    state = ProjectIndexState
    current_state = await db.get(ProjectIndexState, pid, populate_existing=True)
    next_generation = (current_state.generation if current_state else 0) + 1
    guard = await db.execute(update(state).where(
        state.project_id == pid, state.mutation_epoch == epoch, state.status == "building",
    ).values(generation=next_generation))
    if guard.rowcount != 1:
        raise RuntimeError("Index invalidated during extraction")
    await db.execute(delete(SymbolEdge).where(SymbolEdge.project_id == pid))
    await db.execute(delete(SymbolNode).where(SymbolNode.project_id == pid))
    if removed:
        await db.execute(delete(ProjectFile).where(ProjectFile.project_id == pid, ProjectFile.file_path.in_(removed)))
    publish_relationships(rows, edges, next_generation, partial=any(
        entry["outcome"] == "failed" for entry in snapshot.coverage.values()
    ))
    db.add_all(nodes)
    await db.flush()
    db.add_all(edges)
    await db.flush()
    coverage_rows = [
        ProjectIndexFileCoverage(
            project_id=pid, generation=next_generation, file_path=path,
            language=entry.get("language"), source_sha256=entry.get("source_sha256"),
            parser_version=entry.get("parser_version"), outcome=entry["outcome"],
            diagnostic_category=entry.get("diagnostic_category"),
            diagnostic_message=entry.get("diagnostic_message"),
            diagnostic_line=entry.get("diagnostic_line"), diagnostic_column=entry.get("diagnostic_column"),
        ) for path, entry in sorted(snapshot.coverage.items())
    ]
    db.add_all(coverage_rows)
    await db.flush()
    # External editors do not participate in our lock. Verify after the potentially
    # lengthy graph writes, while the replacement can still be rolled back.
    verified = await asyncio.to_thread(read_snapshot, root)
    if verified.errors or verified.manifest != snapshot.manifest:
        job.errors.extend(verified.errors or ["manifest_changed"])
        job.scan_complete = False
        raise WorkspaceChangedDuringPublication("Workspace changed during index publication")
    outcome_counts = Counter(entry["outcome"] for entry in snapshot.coverage.values())
    coverage = {
        "total_discovered_files": snapshot.total_discovered,
        "eligible_files": snapshot.eligible,
        "successfully_indexed_files": outcome_counts["parsed"],
        "failed_files": outcome_counts["failed"],
        "unsupported_files": outcome_counts["unsupported"],
        "excluded_files": outcome_counts["excluded"],
        "coverage_complete": outcome_counts["failed"] == 0 and job.scan_complete,
    }
    partial = outcome_counts["failed"] > 0
    now = datetime.now(timezone.utc)
    published = await db.execute(update(state).where(
        state.project_id == pid, state.mutation_epoch == epoch, state.status == "building",
    ).values(
        status="partial" if partial else "fresh", completed_at=now,
        manifest_sha256=snapshot.manifest,
        parser_version=index_state.PARSER_VERSION, resolver_version=index_state.RESOLVER_VERSION,
        diagnostics={**(await db.get(ProjectIndexState, pid)).diagnostics,
                     "scan_complete": True, "coverage_manifest_version": 2,
                     "coverage": coverage, "excluded_count": snapshot.excluded,
                     "unsupported_count": snapshot.unsupported,
                     "errors": job.errors[:25], "file_diagnostics": job.file_diagnostics[:200],
                     "files_scanned": job.files_scanned, "files_indexed": job.files_indexed,
                     "files_unchanged": job.files_unchanged, "files_removed": len(removed),
                     "chunks_created": job.chunks_created,
                     "reason_counts": counts, "unresolved_count": sum(counts.values()),
                     "node_count": len(nodes), "edge_count": len(edges)},
    ))
    if published.rowcount != 1:
        raise RuntimeError("Index invalidated during publication")
    await db.execute(update(Project).where(Project.id == pid).values(is_indexed=not partial, last_indexed_at=now))
    await db.commit()
    job.files_removed = len(removed)
    job.coverage = coverage
    job.unsupported_count = snapshot.unsupported
    return "partial" if partial else "fresh"


async def mark_failed(db, pid, job, status):
    await db.rollback()
    job.scan_complete = False
    if job.coverage:
        job.coverage.update(coverage_complete=False, successfully_indexed_files=0, failed_files=job.files_failed)
    state = await index_state.state_for_write(db, pid)
    if state.status == "building":
        state.status = status
        state.diagnostics = {"errors": job.errors[:25], "files_scanned": job.files_scanned,
                             "reason_counts": dict(Counter(e.split(":")[0] for e in job.errors)),
                             "files_failed": job.files_failed, "excluded_count": job.excluded_count,
                             "unsupported_count": job.unsupported_count,
                             "coverage": job.coverage,
                             "file_diagnostics": job.file_diagnostics[:200]}
        await db.commit()


async def index_project_workspace(project: Project, db: AsyncSession) -> IndexingJobStatus:
    pid, root = project.id, project.root_path
    lock = await get_project_lock(pid)
    if lock.locked():
        raise RuntimeError("An indexing job is already in progress for this project.")
    async with lock:
        start = time.monotonic()
        parser_budget = ParserWorkerBudget()
        job = IndexingJobStatus(pid, status="running", started_at=datetime.now(timezone.utc).isoformat())
        _PROJECT_JOBS[pid] = job
        try:
            state = await index_state.state_for_write(db, pid)
            epoch = state.mutation_epoch
            recovery = {k: v for k, v in (state.diagnostics or {}).items()
                        if k in {"startup_recovery_attempts", "recovery"}}
            state.status, state.diagnostics = "building", recovery
            await db.execute(update(Project).where(Project.id == pid).values(is_indexed=False))
            await db.commit()
            snapshot = await asyncio.to_thread(read_snapshot, root)
            job.files_scanned = len(snapshot.sources) + snapshot.failed
            job.files_failed = snapshot.failed
            job.excluded_count = snapshot.excluded
            job.unsupported_count = snapshot.unsupported
            job.scan_complete = not snapshot.errors
            job.errors.extend(snapshot.errors)
            job.coverage = {
                "total_discovered_files": snapshot.total_discovered,
                "eligible_files": snapshot.eligible,
                "successfully_indexed_files": 0,
                "failed_files": snapshot.failed,
                "unsupported_files": snapshot.unsupported,
                "excluded_files": snapshot.excluded,
                "coverage_complete": False,  # Only a successful publication can establish coverage.
            }
            job.file_diagnostics = [
                {"path": path, "category": entry.get("diagnostic_category"),
                 "message": entry.get("diagnostic_message"), "line": entry.get("diagnostic_line"),
                 "column": entry.get("diagnostic_column")}
                for path, entry in snapshot.coverage.items() if entry.get("outcome") == "failed"
            ]
            job.errors.extend(
                f"{entry.get('diagnostic_category')}: {path}"
                for path, entry in snapshot.coverage.items()
                if entry.get("outcome") == "failed" and entry.get("diagnostic_category")
            )
            if snapshot.errors:
                job.status = "failed"
                await mark_failed(db, pid, job, "incomplete")
                return job
            removed = await persist_files(db, pid, snapshot, job, parser_budget)
            parsed_count = sum(entry["outcome"] == "parsed" for entry in snapshot.coverage.values())
            job.coverage.update(
                successfully_indexed_files=parsed_count,
                failed_files=sum(entry["outcome"] == "failed" for entry in snapshot.coverage.values()),
                excluded_files=sum(entry["outcome"] == "excluded" for entry in snapshot.coverage.values()),
                unsupported_files=sum(entry["outcome"] == "unsupported" for entry in snapshot.coverage.values()),
            )
            job.files_failed = job.coverage["failed_files"]
            job.file_diagnostics = [
                {"path": path, "category": entry.get("diagnostic_category"),
                 "message": entry.get("diagnostic_message"), "line": entry.get("diagnostic_line"),
                 "column": entry.get("diagnostic_column")}
                for path, entry in snapshot.coverage.items() if entry.get("outcome") == "failed"
            ]
            if parsed_count == 0:
                job.status = "completed_with_errors"
                await mark_failed(db, pid, job, "incomplete")
            else:
                published = await publish_graph(db, pid, root, epoch, snapshot, removed, job)
                job.status = "completed_with_errors" if published == "partial" else "completed"
        except asyncio.CancelledError:
            job.status = "failed"
            job.errors.append("cancelled")
            await mark_failed(db, pid, job, "failed")
            raise
        except WorkspaceChangedDuringPublication as exc:
            job.status = "completed_with_errors"
            job.errors.append(str(exc))
            await mark_failed(db, pid, job, "incomplete")
        except Exception as exc:
            job.status = "failed"
            detail = f": {str(exc)[:200]}" if isinstance(exc, ParserWorkerInfrastructureError) else ""
            job.errors.append(f"index_failed: {type(exc).__name__}{detail}")
            await mark_failed(db, pid, job, "failed")
        finally:
            job.duration_seconds = round(time.monotonic() - start, 4)
            job.completed_at = datetime.now(timezone.utc).isoformat()
        return job
