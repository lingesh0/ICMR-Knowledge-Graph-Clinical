"""In-memory retrieval index built from the graph (the graph store stays the source of truth).

Holds: BM25 over statements, BM25 over guideline 'profiles', alias -> guideline map, and
entity -> guideline evidence weights (from Condition-level KG edges). Optional dense
embeddings (sentence-transformers) when STWKG_EMBEDDING_MODEL is set.
~15-25k statements fit in < 100 MB, so this cache is rebuilt on API start in seconds.
"""
from __future__ import annotations

import math
import re
from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np
from rank_bm25 import BM25Okapi

from ..config import settings
from ..extract.lexicon import CONDITION_ALIASES, find_mentions, norm
from ..schema import L, R

STOP = set("""a an the of in on at to for and or with without is are be was were by from as that this these those it its
into than then if any all per via what which who whom when where why how should can could would will do does did
patient patients case cases give given use used using about management manage treat treatment please tell me i my
our we you your there their have has had not no yes also more less most least other such each""".split())


def stem(w: str) -> str:
    for suf in ("ations", "ation", "ings", "ing", "ies", "es", "s", "ed", "er", "ly"):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            return w[: -len(suf)] + ("y" if suf == "ies" else "")
    return w


def tokenize(text: str, with_entities: bool = True) -> list[str]:
    toks = [stem(t) for t in re.findall(r"[a-z0-9]+(?:\.[0-9]+)?", text.lower()) if t not in STOP and len(t) > 1]
    if with_entities:  # canonical entity names make 'CBC' match 'haemogram', 'fits' match 'seizures'
        for typ, _, canon, _ in find_mentions(text):
            toks += [f"ent:{norm(canon)}"]
    return toks


@dataclass
class GuidelineCard:
    id: str
    title: str
    specialty: str
    condition: str
    condition_id: str
    icd10: list[str]
    aliases: list[str]
    published: str | None
    source_url: str
    statement_idx: list[int] = field(default_factory=list)


class KnowledgeIndex:
    def __init__(self, store):
        self.store = store
        self.guidelines: dict[str, GuidelineCard] = {}
        self.statements: list[dict] = []
        self._build()

    # ------------------------------------------------------------------ build
    def _build(self) -> None:
        conds = {}
        for g in self.store.nodes_by_label(L.GUIDELINE.value):
            about = self.store.neighbors(g["id"], R.ABOUT.value)
            cid = about[0][0] if about else ""
            c = self.store.node(cid) or {}
            conds[cid] = g["id"]
            cname = c.get("name", g.get("title", ""))
            self.guidelines[g["id"]] = GuidelineCard(
                id=g["id"], title=g.get("title", ""), specialty=g.get("specialty", ""), condition=cname,
                condition_id=cid, icd10=list(g.get("icd10", []) or []),
                aliases=list(c.get("aliases", []) or CONDITION_ALIASES.get(cname, [])),
                published=g.get("published"), source_url=g.get("source_url", ""))

        for st in self.store.nodes_by_label(L.STATEMENT.value):
            if st.get("guideline_id") in self.guidelines:
                self.statements.append(st)
        self.statements.sort(key=lambda s: (s["guideline_id"], s.get("order", 0)))
        for i, st in enumerate(self.statements):
            self.guidelines[st["guideline_id"]].statement_idx.append(i)

        # statement BM25 (text + section heading for context)
        self.st_tokens = [tokenize(f"{s.get('section', '')} {s['text']}") for s in self.statements]
        self.st_bm25 = BM25Okapi(self.st_tokens) if self.statements else None

        from ..graph.ontology import icd_aliases
        # guideline profile BM25: title/condition/aliases weighted x3 + all statement text
        self.gids = list(self.guidelines)
        profiles = []
        for gid in self.gids:
            g = self.guidelines[gid]
            head = " ".join([g.title, g.condition, " ".join(g.aliases), " ".join(g.icd10)])
            toks = tokenize(head) * 3 + tokenize(" ".join(icd_aliases(self.store, g.condition_id)), with_entities=False)
            for i in g.statement_idx:
                toks += self.st_tokens[i]
            profiles.append(toks)
        self.g_bm25 = BM25Okapi(profiles) if profiles else None

        # alias phrases -> guideline ids (strong: names/synonyms/printed codes; weak: ICD-10 subtree)
        from ..graph.ontology import icd_aliases
        self.alias_map: dict[str, set[str]] = defaultdict(set)
        self.weak_alias: set[str] = set()
        for gid, g in self.guidelines.items():
            for a in [g.title, g.condition, *g.aliases, *g.icd10]:
                a = norm(a)
                if len(a) >= 3:
                    self.alias_map[a].add(gid)
            for a in icd_aliases(self.store, g.condition_id):
                a = norm(a)
                if len(a) >= 3 and a not in self.alias_map:
                    self.weak_alias.add(a)
                if len(a) >= 3:
                    self.alias_map[a].add(gid)
        self.alias_rx = re.compile(r"(?<![a-z0-9])(" + "|".join(re.escape(a) for a in sorted(
            self.alias_map, key=len, reverse=True)) + r")(?![a-z0-9])") if self.alias_map else None

        # entity -> {guideline: weight} from condition-level KG edges (graph signal)
        self.entity_gl: dict[str, dict[str, float]] = defaultdict(dict)
        names = {n["id"]: n.get("name", "") for lb in (L.DRUG, L.CLINICAL_FEATURE, L.INVESTIGATION, L.PROCEDURE)
                 for n in self.store.nodes_by_label(lb.value)}          # one query per label, not per edge
        for cid, gid in conds.items():
            for rel in (R.PRESENTS_WITH, R.TREATED_WITH, R.DIAGNOSED_BY):
                for eid, p in self.store.neighbors(cid, rel.value):
                    key = norm(names.get(eid, ""))
                    if key:
                        self.entity_gl[key][gid] = self.entity_gl[key].get(gid, 0) + math.log1p(p.get("weight", 1))
        N = max(1, len(self.guidelines))
        self.entity_idf = {e: math.log(1 + N / len(gs)) for e, gs in self.entity_gl.items()}

        # optional dense vectors
        self.encoder = None
        self.st_vecs = None
        if settings.embedding_model:
            try:
                from sentence_transformers import SentenceTransformer
                self.encoder = SentenceTransformer(settings.embedding_model)
                self.st_vecs = self.encoder.encode([s["text"] for s in self.statements], batch_size=64,
                                                   normalize_embeddings=True, show_progress_bar=False)
            except Exception as exc:
                print(f"[index] dense embeddings disabled: {exc}")

    # ------------------------------------------------------------------ helpers
    def dense_scores(self, query: str, idx: list[int]) -> np.ndarray | None:
        if self.encoder is None or self.st_vecs is None or not idx:
            return None
        q = self.encoder.encode([query], normalize_embeddings=True)[0]
        return self.st_vecs[idx] @ q

    def stats(self) -> dict:
        return {"guidelines": len(self.guidelines), "statements": len(self.statements),
                "aliases": len(self.alias_map), "kg_entities_for_routing": len(self.entity_gl),
                "dense": self.encoder is not None}
