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
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.code_parser import parse_source
from app.code_parser.identity import MODULE_NAME, stable_symbol_id
from app.models import CodeChunk, FileEvidence, Project, ProjectFile, ProjectIndexState, SymbolEdge, SymbolNode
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
    excluded: int = 0
    failed: int = 0

    @property
    def manifest(self):
        return hashlib.sha256(json.dumps(self.hashes, sort_keys=True).encode()).hexdigest()


def read_snapshot(root):
    snapshot = Snapshot()
    paths, complete, reason = scan_workspace_files(root)
    if not complete:
        snapshot.errors.append(reason or "scan_failed")
    for relative, path, size in paths:
        if size > MAX_INDEX_FILE_SIZE_BYTES:
            snapshot.excluded += 1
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
                continue
            text = data.decode("utf-8")
        except (OSError, ValueError, RuntimeError):
            snapshot.errors.append(f"read_failed: {relative}")
            snapshot.failed += 1
            continue
        snapshot.hashes[relative] = hashlib.sha256(data).hexdigest()
        if path.name == "go.mod":
            match = re.search(r"(?m)^[ \t]*module[ \t]+([^\s]+)", text)
            snapshot.modules[relative] = match.group(1).strip('"') if match else ""
        else:
            snapshot.sources[relative] = data
    return snapshot


def extract_file(pid, path, raw, digest):
    parsed = parse_source(raw, path)
    if not parsed.syntax_valid:
        return None
    data = asdict(parsed)
    data.pop("error")
    data.update(schema_version=index_state.SCHEMA_VERSION, source_sha256=digest,
                parser_version=index_state.PARSER_VERSION, path=path,
                module_id=stable_symbol_id(pid, parsed.language, path, "module", MODULE_NAME),
                line_count=len(split_lines(raw.decode())), unresolved=[],
                module_chunk=not parsed.symbols and bool(raw.decode().strip()))
    counts = Counter(s.qualified_name for s in parsed.symbols)
    for i, symbol in enumerate(data["symbols"]):
        symbol.pop("docstring")
        symbol["kind"] = symbol["kind"].value
        symbol["chunk_index"] = i
        name = symbol["qualified_name"]
        segments = name.split(".")
        symbol["ambiguous"] = any(counts[".".join(segments[:n])] > 1 for n in range(1, len(segments) + 1))
        symbol["symbol_id"] = stable_symbol_id(pid, parsed.language, path, symbol["kind"], name)
    return data, [s.docstring for s in parsed.symbols]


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
            or not all(isinstance(data.get(k), list) for k in ("calls", "symbols", "imports", "bases", "bindings"))):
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


async def persist_files(db, pid, snapshot, job):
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
            continue
        extracted = await asyncio.to_thread(extract_file, pid, path, raw, digest)
        if extracted is None:
            job.errors.append(f"syntax_error: {path}")
            job.files_failed += 1
            continue
        data, docs = extracted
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
    await db.commit()
    return set(files) - snapshot.sources.keys()


async def publish_graph(db, pid, root, epoch, snapshot, removed, job):
    # Re-read the complete committed inventory, including unchanged callers.
    rows = (await db.scalars(select(FileEvidence).where(FileEvidence.project_id == pid)
                             .execution_options(populate_existing=True))).all()
    rows = [r for r in rows if r.evidence["path"] in snapshot.sources]
    if len(rows) != len(snapshot.sources) or {r.evidence["path"]: r.source_sha256 for r in rows} != {
        p: snapshot.hashes[p] for p in snapshot.sources
    }:
        raise ValueError("Incomplete inventory")
    nodes, edges, counts = resolution.resolve_project(pid, rows, snapshot.modules)
    # Guard the entire replacement, including cascade cleanup, with a conditional write.
    state = ProjectIndexState
    guard = await db.execute(update(state).where(
        state.project_id == pid, state.mutation_epoch == epoch, state.status == "building",
    ).values(generation=state.generation + 1))
    if guard.rowcount != 1:
        raise RuntimeError("Index invalidated during extraction")
    await db.execute(delete(SymbolEdge).where(SymbolEdge.project_id == pid))
    await db.execute(delete(SymbolNode).where(SymbolNode.project_id == pid))
    if removed:
        await db.execute(delete(ProjectFile).where(ProjectFile.project_id == pid, ProjectFile.file_path.in_(removed)))
    db.add_all(nodes)
    await db.flush()
    db.add_all(edges)
    await db.flush()
    # External editors do not participate in our lock. Verify after the potentially
    # lengthy graph writes, while the replacement can still be rolled back.
    verified = await asyncio.to_thread(read_snapshot, root)
    if verified.errors or verified.manifest != snapshot.manifest:
        job.errors.extend(verified.errors or ["manifest_changed"])
        job.files_failed += verified.failed
        job.scan_complete = False
        return
    now = datetime.now(timezone.utc)
    published = await db.execute(update(state).where(
        state.project_id == pid, state.mutation_epoch == epoch, state.status == "building",
    ).values(
        status="fresh", completed_at=now, manifest_sha256=snapshot.manifest,
        parser_version=index_state.PARSER_VERSION, resolver_version=index_state.RESOLVER_VERSION,
        diagnostics={**(await db.get(ProjectIndexState, pid)).diagnostics,
                     "scan_complete": True, "excluded_count": snapshot.excluded,
                     "files_scanned": job.files_scanned, "files_indexed": job.files_indexed,
                     "files_unchanged": job.files_unchanged, "files_removed": len(removed),
                     "chunks_created": job.chunks_created,
                     "reason_counts": counts, "unresolved_count": sum(counts.values()),
                     "node_count": len(nodes), "edge_count": len(edges)},
    ))
    if published.rowcount != 1:
        raise RuntimeError("Index invalidated during publication")
    await db.execute(update(Project).where(Project.id == pid).values(is_indexed=True, last_indexed_at=now))
    await db.commit()
    job.files_removed = len(removed)


async def mark_failed(db, pid, job, status):
    await db.rollback()
    state = await index_state.state_for_write(db, pid)
    if state.status == "building":
        state.status = status
        state.diagnostics = {"errors": job.errors[:25], "files_scanned": job.files_scanned,
                             "reason_counts": dict(Counter(e.split(":")[0] for e in job.errors)),
                             "files_failed": job.files_failed, "excluded_count": job.excluded_count}
        await db.commit()


async def index_project_workspace(project: Project, db: AsyncSession) -> IndexingJobStatus:
    pid, root = project.id, project.root_path
    lock = await get_project_lock(pid)
    if lock.locked():
        raise RuntimeError("An indexing job is already in progress for this project.")
    async with lock:
        start = time.monotonic()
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
            job.scan_complete = not snapshot.errors
            job.errors.extend(snapshot.errors)
            removed = await persist_files(db, pid, snapshot, job)
            if not job.errors:
                await publish_graph(db, pid, root, epoch, snapshot, removed, job)
            if job.errors:
                job.status = "completed_with_errors"
                await mark_failed(db, pid, job, "incomplete")
            else:
                job.status = "completed"
        except asyncio.CancelledError:
            job.status = "failed"
            job.errors.append("cancelled")
            await mark_failed(db, pid, job, "failed")
            raise
        except Exception as exc:
            job.status = "failed"
            job.errors.append(f"index_failed: {type(exc).__name__}")
            await mark_failed(db, pid, job, "failed")
        finally:
            job.duration_seconds = round(time.monotonic() - start, 4)
            job.completed_at = datetime.now(timezone.utc).isoformat()
        return job
