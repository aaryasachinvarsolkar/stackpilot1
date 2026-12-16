import asyncio
import hashlib
import tempfile
from pathlib import Path
import logging
import os
import shutil
import uuid
from urllib.parse import quote
from typing import List, Literal, Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status, UploadFile, File, Form
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_project_or_404
from app.api.graph_schemas import GraphResponse
from app.api.impact_schemas import ImpactResult, Kind
from app.services.impact import impact_for_project, KINDS
from app.services.graph import get_graph
from app.database import get_db
from app.models.project import Project, ProjectFile
from app.models.symbol_graph import ProjectIndexState
from app.services import initial_index
from app.services.index_state import known_status, get_project_lock, state_for_write
from app.config import settings
from app.services.workspace import (
    ArchiveError,
    ArchiveTooLargeError,
    GitUrlError,
    UnsafePathError,
    count_workspace_files,
    project_dir_for, workspaces_root, workspace_status, resolve_in_project,
    validate_project_name,
    detect_project_languages,
    extract_zip_archive,
    parse_github_url,
    workspace_path_exists,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/projects", tags=["projects"])


DEFAULT_STARTER_FILES = {
    "FastAPI + Python": {
        "app/__init__.py": "",
        "app/api/__init__.py": "",
        "app/main.py": """from fastapi import FastAPI

from app.api.routes import router

app = FastAPI(title="Microservice API", version="0.1.0")
app.include_router(router)


@app.get("/")
def read_root():
    return {"status": "online", "service": "FastAPI"}
""",
        "app/api/routes.py": """from fastapi import APIRouter

router = APIRouter()


@router.get("/items")
def get_items():
    return [{"id": 1, "name": "Item Alpha"}]
""",
        "requirements.txt": """fastapi>=0.115.0
uvicorn>=0.30.0
pydantic>=2.8.0
""",
        "README.md": """# FastAPI Starter Service
High-performance RESTful microservice built with FastAPI and Python 3.13.
""",
    },
    "Next.js + TypeScript": {
        "package.json": """{
  "name": "nextjs-starter",
  "version": "0.1.0",
  "private": true,
  "scripts": {
    "dev": "next dev",
    "build": "next build",
    "start": "next start"
  },
  "dependencies": {
    "next": "14.2.15",
    "react": "^18.3.1",
    "react-dom": "^18.3.1"
  },
  "devDependencies": {
    "@types/node": "^20.14.0",
    "@types/react": "^18.3.0",
    "typescript": "^5.5.0"
  }
}
""",
        "tsconfig.json": """{
  "compilerOptions": {
    "target": "es2017",
    "lib": ["dom", "dom.iterable", "esnext"],
    "allowJs": true,
    "skipLibCheck": true,
    "strict": true,
    "noEmit": true,
    "esModuleInterop": true,
    "module": "esnext",
    "moduleResolution": "bundler",
    "resolveJsonModule": true,
    "isolatedModules": true,
    "jsx": "preserve",
    "incremental": true,
    "plugins": [{ "name": "next" }]
  },
  "include": ["next-env.d.ts", "**/*.ts", "**/*.tsx", ".next/types/**/*.ts"],
  "exclude": ["node_modules"]
}
""",
        "app/layout.tsx": """import type { ReactNode } from "react";

export const metadata = { title: "StackPilot Next.js Application" };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
""",
        "app/page.tsx": """export default function HomePage() {
  return (
    <main style={{ display: "flex", minHeight: "100vh", alignItems: "center", justifyContent: "center", padding: 32, fontFamily: "sans-serif" }}>
      <h1>StackPilot Next.js Application</h1>
    </main>
  );
}
""",
        "README.md": """# Next.js Starter
Modern web application built with Next.js 14 and TypeScript.
Run it from StackPilot's "Run in Browser" tab, or with `npm install` then `npm run dev`.
""",
    },
    "Go Microservice": {
        "main.go": """package main

import (
    "fmt"
    "net/http"
    "os"
)

func main() {
    port := os.Getenv("PORT")
    if port == "" {
        port = "8080"
    }
    http.HandleFunc("/health", func(w http.ResponseWriter, r *http.Request) {
        fmt.Fprintf(w, "OK")
    })
    http.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
        w.Header().Set("Content-Type", "application/json")
        fmt.Fprint(w, `{"status":"online","service":"Go"}`)
    })
    http.ListenAndServe(":"+port, nil)
}
""",
        "go.mod": """module stackpilot/starter

go 1.22
""",
        "README.md": """# Go Microservice
Lightweight and concurrent microservice powered by Go.
""",
    },
}

TEMPLATE_LANGUAGES = {
    "FastAPI + Python": ["Python"],
    "Next.js + TypeScript": ["TypeScript", "React"],
    "Go Microservice": ["Go"],
}

DEFAULT_TEMPLATE = "FastAPI + Python"


class ProjectCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = ""
    source_type: str = Field("blank", pattern="^(blank|upload|git)$")
    template: Optional[str] = DEFAULT_TEMPLATE
    git_url: Optional[str] = None
    git_branch: Optional[str] = "main"

    @field_validator("name")
    @classmethod
    def _valid_name(cls, v: str) -> str:
        return validate_project_name(v)

    @field_validator("template")
    @classmethod
    def _known_template(cls, v: Optional[str]) -> str:
        if v is None:
            return DEFAULT_TEMPLATE
        if v not in DEFAULT_STARTER_FILES:
            raise ValueError(f"Unknown template '{v}'. Available: {', '.join(DEFAULT_STARTER_FILES)}.")
        return v


class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: Optional[str]
    root_path: str
    is_indexed: bool
    languages: List[str]
    file_count: int  # measured on disk at request time, not the stored value
    workspace_status: str
    index_status: str
    workspace_exists: bool
    origin: str  # unclassified | user | import | upload | git | seed
    last_indexed: Optional[str] = None
    created_at: str


def to_response(p: Project, state: ProjectIndexState | None = None) -> ProjectResponse:
    folder = workspace_status(p.root_path)
    on_disk = count_workspace_files(p.root_path) if folder == "available" else None
    return ProjectResponse(
        id=p.id,
        name=p.name,
        description=p.description,
        root_path=p.root_path,
        is_indexed=bool(on_disk is not None and p.is_indexed and known_status(state) == "fresh"),
        languages=p.languages or [],
        file_count=on_disk or 0,
        workspace_exists=workspace_path_exists(p.root_path),
        workspace_status=folder,
        index_status=known_status(state, p.is_indexed),
        origin=p.origin,
        last_indexed=p.last_indexed_at.strftime("%Y-%m-%d %H:%M") if p.last_indexed_at else "Pending",
        created_at=p.created_at.isoformat(),
    )


def scaffold_starter_project(root_path: str, template: str) -> List[str]:
    """Write a template's starter files into root_path. Existing files are never overwritten."""
    os.makedirs(root_path, exist_ok=True)
    created_files = []

    for rel_path, content in DEFAULT_STARTER_FILES[template].items():
        full_path = os.path.join(root_path, rel_path)
        os.makedirs(os.path.dirname(full_path), exist_ok=True)
        if not os.path.exists(full_path):
            with open(full_path, "w", encoding="utf-8", newline="") as f:
                f.write(content)
        created_files.append(rel_path)

    return created_files


@router.get("", response_model=List[ProjectResponse])
async def list_projects(db: AsyncSession = Depends(get_db)):
    """List registered projects. Read-only: this never creates or modifies anything."""
    result = await db.execute(
        select(Project, ProjectIndexState).outerjoin(ProjectIndexState).order_by(Project.created_at.desc())
    )
    return [to_response(p, state) for p, state in result]


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
async def create_project(payload: ProjectCreateRequest, db: AsyncSession = Depends(get_db)):
    """Create a new project workspace and scaffold the chosen template's starter files."""
    if payload.source_type != "blank":
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail=f"Creating a project from source '{payload.source_type}' is not implemented yet.",
        )

    template = payload.template or DEFAULT_TEMPLATE
    return await _publish(db, payload.name, "user", payload.description or
                          f"Project created with {template} starter.", template=template)


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(project: Project = Depends(get_project_or_404), db: AsyncSession = Depends(get_db)):
    """Retrieve details for a specific project by UUID or name."""
    return to_response(project, await db.get(ProjectIndexState, project.id))


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(project: Project = Depends(get_project_or_404), db: AsyncSession = Depends(get_db)):
    """Unregister a project. Only the database record is removed; files on disk are preserved."""
    await db.delete(project)
    await db.commit()
    return None


class GitImportRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    git_url: str = Field(..., min_length=3)
    branch: Optional[str] = Field(None, max_length=255)
    description: Optional[str] = ""

    @field_validator("name")
    @classmethod
    def check_name(cls, v: str) -> str:
        try:
            return validate_project_name(v)
        except ValueError as exc:
            raise ValueError(str(exc)) from exc

    @field_validator("branch")
    @classmethod
    def normalize_branch(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = value.strip()
        if not value:
            return None
        if any(ord(character) < 32 or ord(character) == 127 for character in value):
            raise ValueError("Branch names cannot contain control characters.")
        return value


_READ_CHUNK = 1024 * 1024
_IMPORT_FAILED = "The project could not be imported."


def _too_large(what: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_413_CONTENT_TOO_LARGE,
        detail=f"The {what} is larger than the {settings.MAX_UPLOAD_BYTES} byte limit.",
    )


async def _read_upload_limited(file: UploadFile) -> bytes:
    """Read an upload in chunks and stop as soon as it passes MAX_UPLOAD_BYTES (counted on the bytes really read)."""
    chunks: list[bytes] = []
    total = 0
    while chunk := await file.read(_READ_CHUNK):
        total += len(chunk)
        if total > settings.MAX_UPLOAD_BYTES:
            raise _too_large("upload")
        chunks.append(chunk)
    return b"".join(chunks)


async def _check_name(db, name):
    if await db.scalar(select(Project.id).where(func.lower(Project.name) == name.lower())):
        raise HTTPException(409, f"Project '{name}' already exists.")
    try:
        if project_dir_for(name).exists():
            raise HTTPException(409, "A workspace with this name already exists on disk.")
    except UnsafePathError as exc:
        raise HTTPException(422, str(exc)) from exc


def _prepare(stage, archive, template):
    if template:
        scaffold_starter_project(str(stage), template)
        return TEMPLATE_LANGUAGES[template]
    try:
        extract_zip_archive(archive, stage)
    except ArchiveTooLargeError as exc:
        raise HTTPException(413, str(exc)) from exc
    except ArchiveError as exc:
        raise HTTPException(400, str(exc)) from exc
    return detect_project_languages(stage)


def _verify_restore(stage, known):
    if not count_workspace_files(stage):
        raise HTTPException(422, "Restore requires a non-empty source archive.")
    for path, digest in known:
        candidate = resolve_in_project(stage, path)
        if not candidate.is_file() or hashlib.sha256(candidate.read_bytes()).hexdigest() != digest:
            raise HTTPException(409, "Archive does not match the previously indexed source files.")


async def _publish(db, name, origin, description, *, archive=None, template=None, restore=None):
    """Only a fully prepared directory can become visible to the project and index queue."""
    if restore is None:
        await _check_name(db, name)
    pid = restore.id if restore else str(uuid.uuid4())
    published = False
    try:
        root = workspaces_root()
        if settings.ENVIRONMENT != "test" and root.is_relative_to(Path(tempfile.gettempdir()).resolve()):
            raise HTTPException(503, "Set WORKSPACES_ROOT outside temporary storage before importing projects.")
        root.mkdir(parents=True, exist_ok=True)
        dest = project_dir_for(pid)
        with tempfile.TemporaryDirectory(dir=root, prefix=".staging-") as temp:
            stage = Path(temp) / "source"
            known = []
            if restore:
                known = (await db.execute(select(ProjectFile.file_path, ProjectFile.file_hash).where(
                    ProjectFile.project_id == pid, ProjectFile.file_hash.is_not(None)))).all()

            def prepare():
                languages = _prepare(stage, archive, template)
                if restore:
                    _verify_restore(stage, known)
                return languages, count_workspace_files(stage) or 0

            task = asyncio.create_task(asyncio.to_thread(prepare))
            try:
                languages, count = await asyncio.shield(task)
            except asyncio.CancelledError:
                await task  # Do not clean a staging area while extraction is still writing.
                raise
            if restore and workspace_status(restore.root_path) != "missing":
                raise HTTPException(409, "Source is already present or inaccessible.")
            if os.path.lexists(dest):
                raise HTTPException(409, "Destination already exists. No source was overwritten.")
            stage.rename(dest)
            published = True
            project = restore or Project(id=pid, name=name, description=description, origin=origin)
            project.root_path = str(dest)
            project.languages, project.file_count, project.is_indexed = languages, count, False
            db.add(project)
            await db.flush()
            state = await state_for_write(db, pid)
            if restore:
                state.mutation_epoch += 1
            state.status, state.diagnostics = "queued", {}
            result = to_response(project, state)
            if result.workspace_status != "available":
                raise HTTPException(503, "Published workspace is unavailable. Import was not completed.")
            await db.commit()
            published = False  # No cleanup after successful commit, even if delivery fails.
    except BaseException as exc:
        await db.rollback()
        if published:
            # A cancelled/ambiguous commit may already have registered this directory.
            owner = await db.scalar(select(Project.id).where(Project.root_path == str(dest)))
            if owner is None:
                shutil.rmtree(dest, ignore_errors=True)
        if isinstance(exc, IntegrityError):
            raise HTTPException(409, f"Project '{name}' already exists.") from exc
        if isinstance(exc, HTTPException) or not isinstance(exc, Exception):
            raise
        logger.exception("Workspace publication failed for %s", name)
        raise HTTPException(500, _IMPORT_FAILED) from exc
    initial_index.notify()
    return result


@router.post("/{project_id}/restore-source", response_model=ProjectResponse)
async def restore_source(file: UploadFile = File(...), confirm_name: str = Form(...),
                         project: Project = Depends(get_project_or_404), db: AsyncSession = Depends(get_db)):
    """A user-confirmed managed ZIP copy, never an arbitrary server-side folder link."""
    if confirm_name != project.name:
        raise HTTPException(422, "Type the exact project name to confirm the source.")
    archive = await _read_upload_limited(file)
    async with await get_project_lock(project.id):
        await db.refresh(project)
        if workspace_status(project.root_path) != "missing":
            raise HTTPException(409, "Only missing project sources can be restored.")
        return await _publish(db, project.name, project.origin, project.description, archive=archive, restore=project)


@router.post("/upload", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
async def upload_project_zip(
    file: UploadFile = File(...),
    name: str = Form(...),
    description: Optional[str] = Form(None),
    db: AsyncSession = Depends(get_db),
):
    """Upload a ZIP archive and create a project workspace from its contents."""
    try:
        clean_name = validate_project_name(name.strip())
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))

    await _check_name(db, clean_name)
    zip_bytes = await _read_upload_limited(file)
    if not zip_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")

    return await _publish(db, clean_name, "upload",
                          description or f"Imported from uploaded ZIP archive ({file.filename}).", archive=zip_bytes)


@router.post("/git", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
async def import_git_project(
    payload: GitImportRequest,
    db: AsyncSession = Depends(get_db),
):
    """Clone/import a project from a public GitHub repository link."""
    clean_name = payload.name.strip()
    await _check_name(db, clean_name)
    try:
        owner, repo = parse_github_url(payload.git_url)
    except GitUrlError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    metadata_url = f"https://api.github.com/repos/{owner}/{repo}"
    async with httpx.AsyncClient(follow_redirects=True, timeout=60.0) as client:
        try:
            metadata_response = await client.get(metadata_url, headers={"Accept": "application/vnd.github+json"})
        except httpx.TimeoutException as exc:
            raise HTTPException(status.HTTP_504_GATEWAY_TIMEOUT,
                                "Timed out while checking the GitHub repository. Try again.") from exc
        except httpx.RequestError as exc:
            logger.warning("GitHub repository lookup failed for %s/%s (%s)", owner, repo, type(exc).__name__)
            raise HTTPException(status.HTTP_502_BAD_GATEWAY,
                                "Could not reach GitHub to check the repository. Check network access and try again.") from exc

        if metadata_response.status_code == 404:
            raise HTTPException(status.HTTP_404_NOT_FOUND,
                                "GitHub repository was not found or is inaccessible. Private repositories require authentication.")
        if metadata_response.status_code in (403, 429):
            limited = metadata_response.status_code == 429 or metadata_response.headers.get("x-ratelimit-remaining") == "0"
            if limited:
                raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                                    "GitHub rate limit reached. Wait before importing another repository.")
            raise HTTPException(status.HTTP_403_FORBIDDEN,
                                "GitHub denied access to this repository. It may be private or temporarily restricted.")
        if metadata_response.status_code in (401,):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED,
                                "This repository requires GitHub authentication, which is not configured.")
        if metadata_response.status_code != 200:
            logger.warning("GitHub repository lookup returned HTTP %s for %s/%s",
                           metadata_response.status_code, owner, repo)
            raise HTTPException(status.HTTP_502_BAD_GATEWAY,
                                "GitHub could not provide repository details. Try again later.")
        try:
            metadata = metadata_response.json()
        except (ValueError, AttributeError) as exc:
            logger.warning("GitHub returned invalid repository metadata for %s/%s", owner, repo)
            raise HTTPException(status.HTTP_502_BAD_GATEWAY,
                                "GitHub returned invalid repository details. Try again later.") from exc
        default_branch = metadata.get("default_branch") if isinstance(metadata, dict) else None
        if not isinstance(default_branch, str) or not default_branch.strip():
            logger.warning("GitHub repository metadata omitted default_branch for %s/%s", owner, repo)
            raise HTTPException(status.HTTP_502_BAD_GATEWAY,
                                "GitHub did not provide the repository's default branch.")
        branch = payload.branch or default_branch.strip()
        encoded_branch = quote(branch, safe="/-._~")
        archive_url = f"https://github.com/{owner}/{repo}/archive/refs/heads/{encoded_branch}.zip"
        zip_bytes = None
        try:
            async with client.stream("GET", archive_url) as response:
                if response.status_code == 404:
                    raise HTTPException(status.HTTP_404_NOT_FOUND,
                                        f"Branch '{branch}' was not found in {owner}/{repo}.")
                if response.status_code in (403, 429):
                    limited = response.status_code == 429 or response.headers.get("x-ratelimit-remaining") == "0"
                    if limited:
                        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                                            "GitHub rate limit reached while downloading the repository. Wait and retry.")
                    raise HTTPException(status.HTTP_403_FORBIDDEN,
                                        "GitHub denied access to the repository archive. Check repository access and try again.")
                if response.status_code == 401:
                    raise HTTPException(status.HTTP_401_UNAUTHORIZED,
                                        "This repository archive requires GitHub authentication, which is not configured.")
                if response.status_code != 200:
                    logger.warning("GitHub archive returned HTTP %s for %s/%s branch %s",
                                   response.status_code, owner, repo, branch)
                    raise HTTPException(status.HTTP_502_BAD_GATEWAY,
                                        "GitHub could not provide this branch archive. Try again later.")
                declared = response.headers.get("content-length", "")
                if declared.isdigit() and int(declared) > settings.MAX_UPLOAD_BYTES:
                    raise _too_large("repository archive")
                chunks: list[bytes] = []
                total = 0
                async for chunk in response.aiter_bytes():
                    total += len(chunk)
                    if total > settings.MAX_UPLOAD_BYTES:
                        raise _too_large("repository archive")
                    chunks.append(chunk)
                if total <= 100:
                    raise HTTPException(status.HTTP_502_BAD_GATEWAY,
                                        "GitHub returned an empty or invalid repository archive.")
                zip_bytes = b"".join(chunks)
        except HTTPException:
            raise
        except httpx.TimeoutException as exc:
            raise HTTPException(status.HTTP_504_GATEWAY_TIMEOUT,
                                "Timed out while downloading the GitHub archive. Try again.") from exc
        except httpx.RequestError as exc:
            logger.warning("GitHub archive download failed for %s/%s branch %s (%s)",
                           owner, repo, branch, type(exc).__name__)
            raise HTTPException(status.HTTP_502_BAD_GATEWAY,
                                "Could not download the GitHub archive. Check network access and try again.") from exc

    return await _publish(db, clean_name, "git", payload.description or f"Imported from GitHub: {owner}/{repo}",
                          archive=zip_bytes)


@router.get("/{project_id}/impact", response_model=ImpactResult)
async def get_project_impact(
    project: Project = Depends(get_project_or_404),
    db: AsyncSession = Depends(get_db),
    symbol_id: str = Query(..., min_length=1, max_length=64),
    max_depth: int = Query(3, ge=1, le=8),
    max_nodes: int = Query(100, ge=1, le=500),
    kind: List[Kind] | None = Query(None),
    index_generation: int | None = Query(None, ge=1),
):
    """Potential static dependents. Repeat kind to filter both directions."""
    return await impact_for_project(db, project, symbol_id, kinds=kind or KINDS,
                                    max_depth=max_depth, max_nodes=max_nodes, generation=index_generation)


@router.get("/{project_id}/graph", response_model=GraphResponse)
async def get_project_graph(
    project: Project = Depends(get_project_or_404),
    db: AsyncSession = Depends(get_db),
    level: Literal["file", "symbol"] = "file",
    symbol_id: str | None = Query(None, min_length=1, max_length=64),
    depth: int = Query(1, ge=1, le=2),
    max_nodes: int = Query(60, ge=1, le=500),
    max_links: int = Query(80, ge=1, le=1000),
):
    """File inventory or verified relationships. Local symbol neighborhoods include both directions."""
    folder = workspace_status(project.root_path)
    if folder != "available":
        raise HTTPException(409, detail={"code": "workspace_" + folder,
            "message": "Project source folder is " + folder + ". Restore access before indexing."})
    return await get_graph(db, project, level, symbol_id, depth, max_nodes, max_links)


@router.get("/{project_id}/architecture")
async def get_project_architecture(
    project: Project = Depends(get_project_or_404),
    db: AsyncSession = Depends(get_db),
    entity_id: str | None = Query(None, min_length=1, max_length=64),
    depth: int = Query(2, ge=1, le=4),
    max_nodes: int = Query(500, ge=1, le=500),
    max_links: int = Query(1000, ge=1, le=1000),
    q: str = Query("", max_length=256),
):
    """Return one validated architecture generation or a bounded neighborhood."""
    from app.services.architecture_graph import architecture_graph

    folder = workspace_status(project.root_path)
    if folder != "available":
        raise HTTPException(409, detail={"code": "workspace_" + folder})
    return await architecture_graph(db, project, entity_id, depth, max_nodes, max_links, q)


@router.get("/{project_id}/architecture/impact")
async def get_architecture_impact(
    project: Project = Depends(get_project_or_404),
    db: AsyncSession = Depends(get_db),
    entity_id: str = Query(..., min_length=1, max_length=64),
    index_generation: int = Query(..., ge=1),
    mode: Literal["impact", "flow"] = "impact",
    max_depth: int = Query(3, ge=1, le=8),
    max_nodes: int = Query(100, ge=1, le=500),
):
    """Potential static impact or forward dependency paths at a pinned generation."""
    from app.services.architecture_impact import architecture_analysis

    return await architecture_analysis(db, project, entity_id, index_generation, mode, max_depth, max_nodes)
