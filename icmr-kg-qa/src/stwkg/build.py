"""Batch pipeline: catalog -> download -> parse -> extract -> build graph -> load store.

Each stage writes artifacts to data/ so stages can be re-run independently
(e.g. re-extract with a new lexicon without re-downloading).
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path

from .config import settings
from .extract.rules import enrich
from .graph.builder import GraphBuilder
from .ingest.catalog import load_catalog
from .parse.pdf_parser import parse_pdf
from .parse.structurer import structure
from .schema import GuidelineDoc


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def parse_corpus(raw_dir: Path | None = None, use_llm: bool | None = None) -> list[GuidelineDoc]:
    raw_dir = raw_dir or settings.raw_dir
    use_llm = settings.use_llm_extraction if use_llm is None else use_llm
    out_dir = settings.processed_dir / "docs"
    out_dir.mkdir(parents=True, exist_ok=True)
    docs, report = [], []
    for e in load_catalog():
        pdf = raw_dir / e.filename
        if not pdf.exists():
            continue
        t = time.perf_counter()
        try:
            parsed = parse_pdf(pdf)
            title = (parsed.title.title() if (e.generic_title and parsed.title) else e.title_hint) or e.id
            doc = structure(parsed.markdown, gid=e.id, title=title, specialty=e.specialty,
                            source_url=e.url, published=e.published, pages=parsed.pages)
            doc.source_sha256 = _sha(pdf)
            doc = enrich(doc)
            if use_llm:
                from .extract.llm_extract import llm_enrich
                doc = llm_enrich(doc)
            (out_dir / f"{doc.id}.md").write_text(parsed.markdown, encoding="utf-8")
            (out_dir / f"{doc.id}.json").write_text(doc.model_dump_json(indent=1), encoding="utf-8")
            n = sum(1 for _ in doc.statements())
            report.append({"id": doc.id, "pages": parsed.pages, "ocr_pages": parsed.ocr_pages,
                           "sections": len(doc.sections), "statements": n, "icd10": doc.icd10,
                           "seconds": round(time.perf_counter() - t, 2), "warning": "few statements" if n < 10 else ""})
            docs.append(doc)
        except Exception as exc:
            report.append({"id": e.id, "error": repr(exc)})
            print(f"[parse] FAIL {e.filename}: {exc}")
    (settings.processed_dir / "parse_report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    return docs


def parse_markdown_dir(md_dir: Path, specialty_from_name: bool = True) -> list[GuidelineDoc]:
    """Build docs from STW-markdown files (fixtures / Firecrawl exports) instead of PDFs."""
    docs = []
    for p in sorted(md_dir.glob("*.md")):
        spec, _, rest = p.stem.partition("_")
        title = rest.replace("_", " ").title() if specialty_from_name else p.stem
        doc = structure(p.read_text(encoding="utf-8"), gid=re.sub(r"[^a-z0-9]+", "-", p.stem.lower()), title=title,
                        specialty=spec.title(), source_url=f"file://{p.name}")
        docs.append(enrich(doc))
    return docs


def load_docs() -> list[GuidelineDoc]:
    return [GuidelineDoc.model_validate_json(p.read_text(encoding="utf-8"))
            for p in sorted((settings.processed_dir / "docs").glob("*.json"))]


def build_graph(docs: list[GuidelineDoc], backend: str | None = None, wipe: bool = False,
                with_icd10: bool = True):
    nodes, edges, info = GraphBuilder().build(docs, with_icd10=with_icd10)
    backend = backend or settings.graph_backend
    if backend == "neo4j":
        from .graph.neo4j_store import Neo4jGraphStore
        store = Neo4jGraphStore()
        if wipe:
            store.wipe()
    else:
        from .graph.store import LocalGraphStore
        store = LocalGraphStore(settings.local_graph_file)
    store.upsert_nodes(nodes)
    store.upsert_edges(edges)
    store.save()
    stats = store.stats() | info
    (settings.processed_dir / "graph_stats.json").write_text(json.dumps(stats, indent=1), encoding="utf-8")
    return store, stats
