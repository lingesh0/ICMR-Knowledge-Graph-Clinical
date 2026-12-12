"""End-to-end question answering over the STW knowledge graph."""
from __future__ import annotations

import time
from dataclasses import asdict

from ..config import settings
from ..retrieval.index import KnowledgeIndex
from ..retrieval.query import analyze
from ..retrieval.router import EvidenceRetriever, GuidelineRouter
from .answer import DISCLAIMER, generate
from .llm import LLMClient


def open_store():
    if settings.graph_backend == "neo4j":
        from ..graph.neo4j_store import Neo4jGraphStore
        return Neo4jGraphStore()
    from ..graph.store import LocalGraphStore
    return LocalGraphStore.load(settings.local_graph_file)


class QAPipeline:
    def __init__(self, store=None, llm: LLMClient | None = None):
        self.store = store or open_store()
        t = time.perf_counter()
        self.index = KnowledgeIndex(self.store)
        self.index_build_s = round(time.perf_counter() - t, 2)
        self.router = GuidelineRouter(self.index)
        self.retriever = EvidenceRetriever(self.index)
        self.llm = llm if llm is not None else LLMClient()

    def ask(self, question: str, care_level: str | None = None, top_k: int | None = None,
            use_llm: bool = True) -> dict:
        t0 = time.perf_counter()
        qa = analyze(question, care_level)
        routed = self.router.route(qa)
        confident = bool(routed) and routed[0].score >= settings.min_route_confidence
        evidence = self.retriever.retrieve(qa, routed, top_k) if confident else []
        t1 = time.perf_counter()
        gen = generate(qa, routed, evidence, self.llm if use_llm else None)
        if not confident:
            gen["answer"] = ("I could not match this question to an ICMR Standard Treatment Workflow with "
                             "enough confidence. Please rephrase with the condition name, or check stw.icmr.org.in.")
        t2 = time.perf_counter()
        sources = []
        for r in routed:
            g = self.index.guidelines[r.id]
            sources.append({**asdict(r), "published": g.published, "source_url": g.source_url,
                            "icd10": g.icd10})
        return {
            "question": question,
            "answer": gen["answer"],
            "mode": gen["mode"],
            "disclaimer": DISCLAIMER,
            "query_analysis": qa.as_dict(),
            "guidelines": sources,
            "evidence": [asdict(e) for e in evidence],
            "verification": gen.get("verification"),
            "fallback_reason": gen.get("fallback_reason"),
            "latency_ms": {"retrieval": round((t1 - t0) * 1000, 1), "generation": round((t2 - t1) * 1000, 1)},
        }
