"""Two-stage retrieval: (1) route the question to the right STW(s), (2) pick evidence inside them.

Stage 1 - GuidelineRouter fuses four independent signals (each normalised to 0..1):
   alias   : condition name / title / lay synonym / ICD code appears in the question   (precise)
   lexical : BM25 over each guideline's full profile                                  (broad)
   graph   : question entities -> Condition -[PRESENTS_WITH|TREATED_WITH|DIAGNOSED_BY]-> entity,
             IDF-weighted, so "child + fever + low platelets + bleeding gums" votes for dengue
             even when 'dengue' is never typed                                          (reasoning)
   dense   : optional embedding similarity of the best statements                     (semantic)
 then applies population priors (child -> paediatric/neonatal STWs, pregnancy -> OBG).
 Output is explainable: every guideline comes with the reasons it was chosen.

Stage 2 - EvidenceRetriever scores statements *inside* the chosen guidelines by lexical match,
 intent/section fit, care-level fit, population fit and entity overlap, then expands through
 the graph (all red flags for safety questions, dosage regimens of matched drugs).
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

import numpy as np
from rapidfuzz import fuzz

from ..config import settings
from ..schema import CareLevel, SectionType
from .index import KnowledgeIndex, tokenize
from .query import QueryAnalysis

PAEDS = re.compile(r"paediatric|pediatric|neonat|child|newborn", re.I)
OBG = re.compile(r"obstetric|gynaec|pregnan|postpartum|ante.?natal|infertility", re.I)
W = {"alias": 0.45, "lexical": 0.30, "graph": 0.25, "dense": 0.15}


@dataclass
class RoutedGuideline:
    id: str
    title: str
    specialty: str
    score: float
    signals: dict = field(default_factory=dict)
    reasons: list[str] = field(default_factory=list)


def _norm(d: dict[str, float]) -> dict[str, float]:
    m = max(d.values(), default=0)
    return {k: v / m for k, v in d.items()} if m > 0 else {}


class GuidelineRouter:
    def __init__(self, index: KnowledgeIndex):
        self.ix = index

    def route(self, qa: QueryAnalysis, top_k: int | None = None) -> list[RoutedGuideline]:
        ix, q = self.ix, qa.text.lower()
        top_k = top_k or settings.router_top_k
        reasons: dict[str, list[str]] = {g: [] for g in ix.guidelines}

        # --- alias signal (exact phrase, then fuzzy for typos like 'epilepsey')
        alias: dict[str, float] = {}
        if ix.alias_rx:
            for m in ix.alias_rx.finditer(re.sub(r"[^a-z0-9.\- ]", " ", q)):
                phrase = m.group(1)
                weak = phrase in ix.weak_alias
                for gid in ix.alias_map[phrase]:
                    w = (0.35 if weak else 0.5) + min(len(phrase), 30) / 60
                    if w > alias.get(gid, 0):
                        alias[gid] = w
                        reasons[gid].append(f"ICD-10 term '{phrase}'" if weak else f"mentions '{phrase}'")
        if not alias:
            words = [w for w in re.findall(r"[a-z]{5,}", q)]
            for phrase, gids in ix.alias_map.items():
                if len(phrase) < 6 or " " in phrase:
                    continue
                best = max((fuzz.ratio(phrase, w) for w in words), default=0)
                if best >= 88:
                    for gid in gids:
                        alias[gid] = max(alias.get(gid, 0), 0.6)
                        reasons[gid].append(f"fuzzy match '{phrase}'")

        # --- lexical signal over guideline profiles
        qtok = tokenize(qa.text)
        lexical = {}
        if ix.g_bm25 and qtok:
            sc = ix.g_bm25.get_scores(qtok)
            top = float(max(sc))
            # calibrate: a doc matching every query term scores ~ sum(idf); weak absolute matches are damped
            ref = sum(max(ix.g_bm25.idf.get(t, 0.0), 0.0) for t in set(qtok)) or 1.0
            conf = min(1.0, top / ref)
            lexical = {ix.gids[i]: float(s) / top * conf for i, s in enumerate(sc) if s > 0} if top > 0 else {}

        # --- graph signal: entity -> condition evidence, IDF weighted
        graph: dict[str, float] = {}
        for typ, canon in qa.entities:
            for gid, w in ix.entity_gl.get(canon, {}).items():
                graph[gid] = graph.get(gid, 0) + w * ix.entity_idf.get(canon, 1.0)
                if len(reasons[gid]) < 6:
                    reasons[gid].append(f"KG: condition linked to {typ.lower()} '{canon}'")

        # --- dense signal: best statement similarity per guideline
        dense: dict[str, float] = {}
        if ix.encoder is not None:
            allidx = list(range(len(ix.statements)))
            sims = ix.dense_scores(qa.text, allidx)
            for i, s in zip(allidx, sims):
                gid = ix.statements[i]["guideline_id"]
                dense[gid] = max(dense.get(gid, 0), float(s))

        alias, graph, dense = _norm(alias), _norm(graph), _norm(dense)   # lexical already calibrated
        wsum = W["alias"] + W["lexical"] + W["graph"] + (W["dense"] if dense else 0)
        out = []
        for gid, card in ix.guidelines.items():
            sig = {"alias": alias.get(gid, 0), "lexical": lexical.get(gid, 0), "graph": graph.get(gid, 0)}
            if dense:
                sig["dense"] = dense.get(gid, 0)
            score = sum(W[k] * v for k, v in sig.items()) / wsum
            # population priors
            meta = f"{card.specialty} {card.title}"
            if {"Child", "Neonate", "Infant"} & set(qa.populations):
                score *= 1.25 if PAEDS.search(meta) else 0.9
            elif PAEDS.search(meta) and "Adult" in qa.populations:
                score *= 0.85
            if {"Pregnant woman", "Lactating woman"} & set(qa.populations) and OBG.search(meta):
                score *= 1.2
            if score > 0:
                out.append(RoutedGuideline(gid, card.title, card.specialty, round(score, 4),
                                           {k: round(v, 3) for k, v in sig.items()},
                                           list(dict.fromkeys(reasons[gid]))[:6]))
        out.sort(key=lambda r: r.score, reverse=True)
        if not out:
            return []
        # keep secondary guidelines only if they are close to the winner (multi-guideline questions)
        best = out[0].score
        return [r for r in out[:top_k] if r is out[0] or r.score >= 0.6 * best]


@dataclass
class Evidence:
    ref: str                 # short citation label used in the answer, e.g. E3
    statement_id: str
    guideline_id: str
    guideline_title: str
    section: str
    section_type: str
    care_level: str
    page: int
    text: str
    score: float
    why: list[str] = field(default_factory=list)


class EvidenceRetriever:
    def __init__(self, index: KnowledgeIndex):
        self.ix = index

    def retrieve(self, qa: QueryAnalysis, routed: list[RoutedGuideline], k: int | None = None) -> list[Evidence]:
        ix, k = self.ix, (k or settings.evidence_top_k)
        if not routed:
            return []
        gweight = {r.id: r.score / routed[0].score for r in routed}
        idx = [i for r in routed for i in ix.guidelines[r.id].statement_idx]
        if not idx:
            return []
        qtok = tokenize(qa.text)
        lex = np.array(ix.st_bm25.get_batch_scores(qtok, idx)) if qtok else np.zeros(len(idx))
        lex = lex / lex.max() if lex.max() > 0 else lex
        dense = ix.dense_scores(qa.text, idx)
        targets = {t.value for t in qa.target_sections}
        primary = {t.value for t in qa.intents}
        if SectionType.TREATMENT in qa.intents:          # dose lines *are* the treatment in STWs
            primary.add(SectionType.DRUG_DOSAGE.value)
        feature_q = bool(set(qa.intents) & {SectionType.CLINICAL_FEATURES, SectionType.RED_FLAGS, SectionType.DIAGNOSIS})
        qents = {c: t for t, c in qa.entities}

        scored = []
        for j, i in enumerate(idx):
            st = ix.statements[i]
            s, why = 0.55 * lex[j], []
            if dense is not None:
                s += 0.35 * float(dense[j])
            if st["section_type"] in primary:
                s += 0.35; why.append(f"answers '{st['section_type']}'")
            elif st["section_type"] in targets:
                s += 0.18
            if qa.care_level:
                if st["care_level"] == qa.care_level.value:
                    s += 0.3; why.append(f"care level {qa.care_level.value}")
                elif st["care_level"] == CareLevel.ALL.value:
                    s += 0.08
                else:
                    s -= 0.12
            if qa.populations and set(qa.populations) & set(st.get("populations") or []):
                s += 0.12; why.append("population match")
            stoks = set(ix.st_tokens[i])
            hits = [e for e in qents if f"ent:{e}" in stoks]
            if hits:
                # symptoms describe the patient; they only *answer* presentation questions
                bonus = sum(0.2 if (qents[e] != "ClinicalFeature" or feature_q) else 0.05 for e in hits)
                s += min(0.45, bonus); why.append("mentions " + ", ".join(hits[:3]))
            s *= 0.6 + 0.4 * gweight[st["guideline_id"]]
            scored.append((s, i, why))
        scored.sort(key=lambda x: x[0], reverse=True)
        chosen = {i: (s, why) for s, i, why in scored[:k]}

        # graph expansion: safety questions get the complete red-flag / referral lists
        if qa.target_sections & {SectionType.RED_FLAGS, SectionType.REFERRAL, SectionType.EMERGENCY}:
            for s, i, why in scored:
                st = ix.statements[i]
                if st["guideline_id"] == routed[0].id and st["section_type"] in targets and i not in chosen:
                    chosen[i] = (s, why + ["graph expansion: complete list"])
        ordered = sorted(chosen.items(), key=lambda kv: kv[1][0], reverse=True)[: k + 8]
        out = []
        for n, (i, (s, why)) in enumerate(ordered, start=1):
            st = ix.statements[i]
            out.append(Evidence(ref=f"E{n}", statement_id=st["id"], guideline_id=st["guideline_id"],
                                guideline_title=st.get("guideline_title", ""), section=st.get("section", ""),
                                section_type=st["section_type"], care_level=st["care_level"], page=st.get("page", 0),
                                text=st["text"], score=round(float(s), 4), why=why))
        return out
