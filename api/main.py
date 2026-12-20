"""Snowline API. Local: uvicorn api.main:app --reload
Lambda: `handler` below (Mangum). Plans are immutable; a session is one plan chain."""
import os
import re
import threading
import uuid
from pathlib import Path
from typing import Annotated, Literal, Union

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from mangum import Mangum
from pydantic import BaseModel, Field

from sim.storm import heavy_sites
from solver.graph import edge_key, load_roads
from solver.ladder import resolve_with_ladder
from solver.plans import LocalPlanStore, PlanExists
from solver.resolve import initial_plan

SESSIONS_DIR = Path(os.environ.get(
    "SNOWLINE_SESSIONS_DIR", Path(__file__).resolve().parent.parent / "plans"))
SID_RE = re.compile(r"^[a-f0-9]{8}$")
LOCK = threading.Lock()  # one solve at a time: keeps version numbers race-free

app = FastAPI(title="Snowline", version="0.1")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


class Site(BaseModel):
    id: str
    node: int
    priority: int = Field(ge=1, le=3)
    skill: Literal["lineman", "substation"]
    service_minutes: int = Field(gt=0, le=600)
    status: Literal["pending", "in_progress"] = "pending"


class NewOutage(BaseModel):
    type: Literal["new_outage"]
    site: Site


class RoadBlocked(BaseModel):
    type: Literal["road_blocked"]
    edge: tuple[int, int]


Event = Annotated[Union[NewOutage, RoadBlocked], Field(discriminator="type")]


class NewSession(BaseModel):
    heavy: int = Field(30, ge=0, le=40)  # extra pre-existing sites (loaded district)

def make_store(sid):
    if os.environ.get("SNOWLINE_STORE") == "dynamo":
        from solver.dynamo_store import DynamoPlanStore
        return DynamoPlanStore(sid)
    return LocalPlanStore(SESSIONS_DIR / sid)

def get_store(sid):
    if not SID_RE.match(sid):
        raise HTTPException(404, "unknown session")
    store = make_store(sid)
    if not store.versions():
        raise HTTPException(404, "unknown session")
    return store


def summary(rec):
    log = rec["ladder_log"]
    return {
        "version": rec["version"],
        "event": rec["event"],
        "moved_count": rec["metrics"].get("moved_count"),
        "solve_ms": sum(r["solve_ms"] for r in log) if log else rec["metrics"]["solve_ms"],
        "rungs": len(log),
        "radius_min": log[-1]["radius_min"] if log else None,
        "uncovered": rec["uncovered"],
    }


def validate_event(ev, rec):
    roads = load_roads()
    nodes = {n["id"] for n in roads["nodes"]}
    if ev["type"] == "new_outage":
        s = ev["site"]
        if s["node"] not in nodes:
            raise HTTPException(422, f"unknown node {s['node']}")
        if any(x["id"] == s["id"] for x in rec["state"]["sites"]):
            raise HTTPException(409, f"site {s['id']} already exists")
    else:
        a, b = ev["edge"]
        if edge_key(a, b) not in {edge_key(e["a"], e["b"]) for e in roads["edges"]}:
            raise HTTPException(422, f"no road between {a} and {b}")
        if edge_key(a, b) in {edge_key(*e) for e in rec["state"]["blocked_edges"]}:
            raise HTTPException(409, "road already blocked")


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/roads")
def roads():
    return load_roads()


@app.post("/sessions")
def create_session(body: NewSession = NewSession()):
    sid = uuid.uuid4().hex[:8]
    if os.environ.get("SNOWLINE_STORE") == "dynamo":
        from solver.dynamo_store import ensure_table
        ensure_table()
    store = make_store(sid)
    with LOCK:
        rec = initial_plan(store, heavy_sites(body.heavy) if body.heavy else ())
    return {"session": sid, "plan": rec}


@app.post("/sessions/{sid}/events")
def post_event(sid: str, event: Event):
    store = get_store(sid)
    ev = event.model_dump()
    ev["edge"] = list(ev["edge"]) if "edge" in ev else None
    if ev["edge"] is None:
        del ev["edge"]
    with LOCK:
        prev = store.latest()
        validate_event(ev, prev)
        try:
            return resolve_with_ladder(store, ev)
        except PlanExists:
            raise HTTPException(409, "concurrent write; retry")
        except RuntimeError as e:
            raise HTTPException(500, str(e))


@app.get("/sessions/{sid}/plans")
def list_plans(sid: str):
    store = get_store(sid)
    return [summary(store.load(v)) for v in store.versions()]


@app.get("/sessions/{sid}/plans/latest")
def latest_plan(sid: str):
    return get_store(sid).latest()


@app.get("/sessions/{sid}/plans/{v}")
def get_plan(sid: str, v: int):
    store = get_store(sid)
    if v not in store.versions():
        raise HTTPException(404, "unknown version")
    return store.load(v)

WEB = Path(__file__).resolve().parent.parent / "web"
if WEB.is_dir():
    app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
handler = Mangum(app)  # AWS Lambda entrypoint (Step 9)