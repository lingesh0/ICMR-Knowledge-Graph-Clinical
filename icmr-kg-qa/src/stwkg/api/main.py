"""FastAPI service.

  POST /ask                 question -> routed guidelines, grounded answer, evidence, verification
  GET  /guidelines          catalog of ingested STWs (filter by specialty / q)
  GET  /guidelines/{id}     one STW: sections by care level, statements, related STWs
  GET  /graph/stats         node / relationship counts (acceptance check: > 14,000 nodes)
  GET  /graph/neighborhood  1-hop subgraph around any node (for visualisation)
  GET  /health
Run: uvicorn stwkg.api.main:app --host 0.0.0.0 --port 8000
"""
from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from ..qa.pipeline import QAPipeline
from ..schema import R

log = logging.getLogger("stwkg.api")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
STATE: dict = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    t = time.perf_counter()
    STATE["qa"] = QAPipeline()
    log.info("pipeline ready in %.2fs: %s", time.perf_counter() - t, STATE["qa"].index.stats())
    yield
    STATE.clear()


app = FastAPI(title="ICMR STW Knowledge-Graph Clinical Q&A", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def timing(request: Request, call_next):
    t = time.perf_counter()
    resp = await call_next(request)
    resp.headers["X-Response-Time-ms"] = f"{(time.perf_counter() - t) * 1000:.1f}"
    return resp


class AskRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=1000,
                          examples=["What is the dose of levetiracetam in status epilepticus?"])
    care_level: Optional[str] = Field(None, examples=["Primary Health Centre"])
    top_k: Optional[int] = Field(None, ge=3, le=40)
    use_llm: bool = True


def qa() -> QAPipeline:
    if "qa" not in STATE:
        raise HTTPException(503, "pipeline not ready")
    return STATE["qa"]


@app.get("/health")
def health():
    p = STATE.get("qa")
    return {"status": "ok" if p else "starting", "index": p.index.stats() if p else None,
            "llm": {"configured": bool(p and p.llm.available), "model": p.llm.model if p else None}}


@app.post("/ask")
def ask(req: AskRequest):
    res = qa().ask(req.question, care_level=req.care_level, top_k=req.top_k, use_llm=req.use_llm)
    log.info("ask q=%r routed=%s mode=%s grounded=%s latency=%s", req.question[:80],
             [g["id"] for g in res["guidelines"]][:3], res["mode"],
             (res.get("verification") or {}).get("grounded"), res["latency_ms"])
    return res


@app.get("/guidelines")
def guidelines(specialty: Optional[str] = None, q: Optional[str] = None):
    out = []
    for g in qa().index.guidelines.values():
        if specialty and specialty.lower() not in g.specialty.lower():
            continue
        if q and q.lower() not in f"{g.title} {g.condition} {' '.join(g.aliases)}".lower():
            continue
        out.append({"id": g.id, "title": g.title, "specialty": g.specialty, "icd10": g.icd10,
                    "published": g.published, "statements": len(g.statement_idx), "source_url": g.source_url})
    return sorted(out, key=lambda x: (x["specialty"], x["title"]))


@app.get("/guidelines/{gid}")
def guideline(gid: str):
    p = qa()
    if gid not in p.index.guidelines:
        raise HTTPException(404, "unknown guideline")
    store, g = p.store, p.index.guidelines[gid]
    sections = []
    for sid, _ in store.neighbors(gid, R.HAS_SECTION.value):
        s = store.node(sid)
        sts = [store.node(x) for x, _ in store.neighbors(sid, R.HAS_STATEMENT.value)]
        sections.append({"heading": s.get("heading"), "section_type": s.get("section_type"),
                         "care_level": s.get("care_level"), "order": s.get("order", 0),
                         "statements": [{"id": x["id"], "text": x["text"], "labels": x.get("labels")}
                                        for x in sorted(sts, key=lambda x: x.get("order", 0))]})
    related = [{"id": r, "title": p.index.guidelines[r].title} for r, _ in store.neighbors(gid, R.RELATED_GUIDELINE.value)
               if r in p.index.guidelines]
    return {"id": gid, "title": g.title, "specialty": g.specialty, "condition": g.condition, "icd10": g.icd10,
            "published": g.published, "source_url": g.source_url, "related": related,
            "sections": sorted(sections, key=lambda s: s["order"])}


@app.get("/graph/stats")
def graph_stats():
    return qa().store.stats()


@app.get("/graph/neighborhood")
def neighborhood(node_id: str = Query(...), limit: int = Query(60, le=300)):
    store = qa().store
    n = store.node(node_id)
    if not n:
        raise HTTPException(404, "unknown node")
    nodes, edges = {node_id: n}, []
    for direction in ("out", "in"):
        for other, props in store.neighbors(node_id, direction=direction)[:limit]:
            o = store.node(other) or {"id": other}
            nodes[other] = o
            src, dst = (node_id, other) if direction == "out" else (other, node_id)
            edges.append({"source": src, "target": dst, "type": props.get("rel") or props.get("type", ""),
                          "weight": props.get("weight", 1)})
    slim = [{"id": k, "labels": v.get("labels"), "name": v.get("name") or v.get("title") or v.get("heading")
             or (v.get("text") or "")[:80]} for k, v in nodes.items()]
    return {"nodes": slim, "edges": edges}
