from pathlib import Path

from sqlalchemy import select

from app.code_parser.parser import parse_source
from app.database import AsyncSessionLocal
from app.models import FileEvidence
from app.services import initial_index
from tests.test_persistent_import import wait_for
from tests.test_zip_import import make_zip, upload, new_name

UI = """
import {createContext, useState} from 'react'
import client from 'axios'
const Gauge = createContext(null)
export function useGauge() {
  const [reading] = useState(0)
  fetch('/coast/readings', {method: 'POST', body: 'private'})
  client.get('/coast/latest')
  return reading
}
export const Display = () => <Gauge.Provider value={1}><span/></Gauge.Provider>
"""
API = """
from fastapi import APIRouter
from sqlalchemy.orm import declarative_base, mapped_column
from pydantic import BaseModel
router = APIRouter(prefix='/coast')
Base = declarative_base()
class Reading(BaseModel):
    level: int
class Tide(Base):
    __tablename__ = 'tides'
    id = mapped_column(primary_key=True)
class TideService:
    def record(self, value):
        return value
@router.post('/readings', response_model=Reading)
def save(value: Reading):
    return TideService().record(value)
raise RuntimeError('never execute')
"""


def facts(source, path):
    parsed = parse_source(source, path)
    assert parsed.syntax_valid, parsed.error
    return parsed.architecture


def test_flask():
    rows = facts("""
from flask import Blueprint
bp = Blueprint('log', __name__, url_prefix='/audit')
@bp.route('/events', methods=['GET','POST'])
def events(): pass
@bp.route(dynamic)
def unknown(): pass
""", "audit.py")
    assert [r["metadata"] for r in rows] == [
        dict(method=m, path="/events", prefix="/audit", router="bp", handler="events")
        for m in ("GET", "POST")]


def test_express():
    rows = facts("""
const express = require('express')
const app = express()
const router = express.Router()
function store(req,res) {}
app.use('/v2', router)
router.put('/notes/:id', store)
router.get(dynamic, store)
other.delete('/fake', store)
""", "server.js")
    assert [r["metadata"] for r in rows] == [
        dict(method="PUT", path="/notes/:id", prefix="/v2", router="router", handler="store")]


def test_dynamic():
    assert not facts("""
fetch('/x', {...config})
fetch('/x', {method: action})
fetch('/x?token=private')
axios.get('/unknown')
function useGuess() {return 1}
""", "unknown.ts")
    assert not facts("""
from fastapi import APIRouter
r = APIRouter(prefix=config)
@r.get('/items')
def list_items(): pass
""", "unknown.py")


async def imported(client, files):
    p = (await upload(client, new_name(), make_zip(files))).json()
    assert p["index_status"] == "queued"
    async with initial_index.worker():
        await wait_for(client, p["id"], attempts=900)
    return p


async def published(pid, generation):
    async with AsyncSessionLocal() as db:
        files = await db.scalars(select(FileEvidence).where(FileEvidence.project_id == pid))
        rows = [item for f in files for item in f.evidence["architecture_entities"]]
    assert rows and all(r["generation"] == generation and r["symbol_id"] for r in rows)
    assert len({r["entity_id"] for r in rows}) == len(rows)
    return rows


async def test_auto_import(async_client):
    p = await imported(async_client, [("Display.tsx", UI), ("services/tides.py", API)])
    pid = p["id"]
    rows = await published(pid, 1)
    assert {r["category"] for r in rows} == {
        "frontend_module", "hook", "component", "context_provider", "http_request",
        "model", "table", "field", "schema", "request_schema", "response_schema",
        "route", "service", "class", "method", "function"}
    assert "private" not in str(rows)
    assert {r["framework"] for r in rows if r["category"] == "http_request"} == {"fetch", "axios"}
    assert any(r["metadata"] == {"table": "tides", "field": "id"} for r in rows)
    path = Path(p["root_path"]) / "Display.tsx"
    path.write_text("\n" + UI)
    url = f"/api/projects/{pid}/index"
    assert (await async_client.post(url)).json()["freshness"] == "fresh"
    assert {r["entity_id"] for r in await published(pid, 2)} == {r["entity_id"] for r in rows}
    path.write_text("const broken = (")
    assert (await async_client.post(url)).json()["freshness"] == "partial"
    assert {r["source_path"] for r in await published(pid, 3)} == {"services/tides.py"}


async def test_real_source_copy(async_client):
    root = Path(__file__).resolve().parents[1]
    files = [(str(p.relative_to(root).as_posix()), p.read_text(encoding="utf8"))
             for p in sorted((root / "app").rglob("*.py"))]
    p = await imported(async_client, files)
    rows = await published(p["id"], 1)
    assert {"route", "model", "schema"} <= {r["category"] for r in rows}


def test_module_aliases_and_registration():
    rows = facts("""
import fastapi as fa
import sqlalchemy as sa
app = fa.FastAPI()
r = fa.APIRouter(prefix='/local')
app.include_router(r, prefix='/v1')
@r.get('/notes')
def notes(): pass
t = sa.Table('notes', meta, sa.Column('title', sa.String))
""", "notes.py")
    assert {r["category"] for r in rows} == {"route", "table", "field"}
    assert next(r for r in rows if r["category"] == "route")["metadata"]["prefix"] == "/v1/local"


def test_shadowing_and_ambiguous_mounts():
    assert not facts("""
function f(fetch) { fetch('/x') }
const express = require('express')
const app = express()
const r = express.Router()
app.use('/a', r)
app.use('/b', r)
r.get('/x', () => {})
""", "app.js")
