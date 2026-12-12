"""GuidelineDoc(s) -> nodes + relationships.

Layers of the graph:
  1. Provenance   Specialty -> Guideline -> SourceDocument          (which PDF, which version)
  2. Workflow     Guideline -> Section -[AT_CARE_LEVEL]-> CareLevel; Section -> Statement -NEXT-> Statement
  3. Entities     Statement -MENTIONS-> Drug/Investigation/ClinicalFeature/Procedure/Condition
                  Statement -SPECIFIES-> DosageRegimen -OF_DRUG-> Drug ; Drug -HAS_ADVERSE_EFFECT-> AdverseEffect
  4. Knowledge    Condition -PRESENTS_WITH/TREATED_WITH/DIAGNOSED_BY-> entity (weighted, with evidence ids)
                  Condition -CODED_AS-> ICD10Code -ICD_PARENT-> ICD10Code ; Guideline -RELATED_GUIDELINE-> Guideline
Layer 4 is what makes it a *knowledge* graph rather than a chunk store: it supports
symptom->condition routing and drug->conditions questions without touching text.
"""
from __future__ import annotations

import hashlib
import re
from collections import defaultdict

from rapidfuzz import fuzz

from ..extract.lexicon import CONDITION_ALIASES, norm, singular
from ..schema import STATEMENT_KIND_LABEL, GuidelineDoc, L, R, SectionType

TYPE_PREFIX = {"Drug": "drug", "Investigation": "inv", "ClinicalFeature": "feat", "Procedure": "proc", "Condition": "cond"}
TYPE_LABEL = {"Drug": L.DRUG, "Investigation": L.INVESTIGATION, "ClinicalFeature": L.CLINICAL_FEATURE,
              "Procedure": L.PROCEDURE, "Condition": L.CONDITION}
FEATURE_SECTIONS = {SectionType.CLINICAL_FEATURES, SectionType.RED_FLAGS, SectionType.DIAGNOSIS}
TREAT_SECTIONS = {SectionType.TREATMENT, SectionType.DRUG_DOSAGE, SectionType.EMERGENCY, SectionType.GENERAL}
DX_SECTIONS = {SectionType.INVESTIGATIONS, SectionType.DIAGNOSIS, SectionType.GENERAL}


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:80]


def h8(s: str) -> str:
    return hashlib.sha1(s.encode()).hexdigest()[:8]


def aliases_for(cname: str) -> list[str]:
    if cname in CONDITION_ALIASES:
        return CONDITION_ALIASES[cname]
    from rapidfuzz import process
    hit = process.extractOne(cname, list(CONDITION_ALIASES), scorer=fuzz.token_set_ratio, score_cutoff=88)
    return CONDITION_ALIASES[hit[0]] if hit else []


def condition_name(title: str) -> str:
    t = re.sub(r"\b(management of|approach to|standard treatment workflow|stw|part [ab]|in adults)\b", "", title, flags=re.I)
    return re.sub(r"\s+", " ", t).strip(" -:").lower() or title.lower()


class GraphBuilder:
    def __init__(self):
        self.nodes: dict[str, dict] = {}
        self.edges: dict[tuple, dict] = {}

    # ---------------------------------------------------------------- primitives
    def node(self, nid: str, label, **props) -> str:
        lb = label.value if hasattr(label, "value") else label
        n = self.nodes.setdefault(nid, {"id": nid, "labels": [lb]})
        if lb not in n["labels"]:
            n["labels"].append(lb)
        for k, v in props.items():
            if v not in (None, "", []):
                n[k] = v
        return nid

    def edge(self, s: str, rel: R, d: str, evidence: str | None = None, **props) -> None:
        key = (s, rel.value, d)
        e = self.edges.get(key)
        if e is None:
            e = self.edges[key] = {"weight": 0, "evidence": [], **props}
        e["weight"] += 1
        if evidence and evidence not in e["evidence"] and len(e["evidence"]) < 25:
            e["evidence"].append(evidence)

    def entity(self, typ: str, canonical: str) -> str:
        canonical = singular(norm(canonical)) if typ != "Drug" else norm(canonical)
        return self.node(f"{TYPE_PREFIX[typ]}:{slug(canonical)}", TYPE_LABEL[typ], name=canonical)

    # ---------------------------------------------------------------- per guideline
    def add_guideline(self, doc: GuidelineDoc) -> None:
        spec = self.node(f"spec:{slug(doc.specialty)}", L.SPECIALTY, name=doc.specialty)
        g = self.node(doc.id, L.GUIDELINE, title=doc.title, specialty=doc.specialty, published=doc.published,
                      source_url=doc.source_url, pages=doc.pages, icd10=doc.icd10, extraction=doc.extraction_method)
        self.edge(spec, R.HAS_GUIDELINE, g)
        src = self.node(f"src:{h8(doc.source_url or doc.id)}", L.SOURCE, url=doc.source_url,
                        sha256=doc.source_sha256, published=doc.published, publisher="ICMR / DHR")
        self.edge(g, R.DERIVED_FROM, src)
        cname = condition_name(doc.condition)
        cond = self.node(f"cond:{slug(cname)}", L.CONDITION, name=cname, aliases=aliases_for(cname))
        self.edge(g, R.ABOUT, cond)
        for code in doc.icd10:
            icd = self.node(f"icd:{code}", L.ICD10, code=code, name=code)
            self.edge(cond, R.CODED_AS, icd)
            if "." in code:
                parent = self.node(f"icd:{code.split('.')[0]}", L.ICD10, code=code.split(".")[0], name=code.split(".")[0])
                self.edge(icd, R.ICD_PARENT, parent)

        prev = None
        for sec in doc.sections:
            sid = self.node(sec.id, L.SECTION, heading=sec.heading, section_type=sec.section_type.value,
                            care_level=sec.care_level.value, guideline_id=doc.id, order=sec.order)
            self.edge(g, R.HAS_SECTION, sid)
            cl = self.node(f"care:{slug(sec.care_level.value)}", L.CARE_LEVEL, name=sec.care_level.value)
            self.edge(sid, R.AT_CARE_LEVEL, cl)
            for st in sec.statements:
                nid = self.node(st.id, L.STATEMENT, text=st.text, guideline_id=doc.id, guideline_title=doc.title,
                                section=sec.heading, section_type=st.section_type.value,
                                care_level=st.care_level.value, page=st.page, order=st.order,
                                is_table_row=st.is_table_row, populations=st.populations)
                kind = STATEMENT_KIND_LABEL.get(st.section_type.value)
                if kind:
                    self.node(nid, kind)
                self.edge(sid, R.HAS_STATEMENT, nid)
                if prev:
                    self.edge(prev, R.NEXT, nid)
                prev = nid
                for p in st.populations:
                    self.edge(nid, R.APPLIES_TO, self.node(f"pop:{slug(p)}", L.POPULATION, name=p))
                for m in st.mentions:
                    if m.type not in TYPE_PREFIX:
                        continue
                    eid = self.entity(m.type, m.canonical)
                    self.edge(nid, R.MENTIONS, eid)
                    # ---- condition-level knowledge edges (layer 4)
                    if m.type == "ClinicalFeature" and st.section_type in FEATURE_SECTIONS:
                        self.edge(cond, R.PRESENTS_WITH, eid, evidence=nid)
                    elif m.type in ("Drug", "Procedure") and st.section_type in TREAT_SECTIONS:
                        self.edge(cond, R.TREATED_WITH, eid, evidence=nid, care_level=st.care_level.value)
                    elif m.type == "Investigation" and st.section_type in DX_SECTIONS:
                        self.edge(cond, R.DIAGNOSED_BY, eid, evidence=nid)
                for dz in st.dosages:
                    did = self.entity("Drug", dz.drug)
                    reg = self.node(f"dose:{doc.id}:{slug(dz.drug)}:{h8(dz.dose + dz.route + dz.frequency + dz.raw)}",
                                    L.DOSAGE, drug=dz.drug, dose=dz.dose, route=dz.route, frequency=dz.frequency,
                                    duration=dz.duration, population=dz.population, text=dz.raw,
                                    guideline_id=doc.id, care_level=st.care_level.value)
                    self.edge(nid, R.SPECIFIES, reg)
                    self.edge(reg, R.OF_DRUG, did)
                    self.edge(cond, R.TREATED_WITH, did, evidence=nid, care_level=st.care_level.value)
                    for ae in dz.adverse_effects:
                        aid = self.node(f"ae:{slug(singular(norm(ae)))}", L.ADVERSE_EFFECT, name=singular(norm(ae)))
                        self.edge(did, R.HAS_ADVERSE_EFFECT, aid, evidence=nid)

    # ---------------------------------------------------------------- corpus-level passes
    def link_related_guidelines(self, docs: list[GuidelineDoc]) -> None:
        """Statement mentions another STW's condition -> MENTIONS Condition + RELATED_GUIDELINE."""
        names = {}
        for d in docs:
            c = condition_name(d.condition)
            for a in [c] + aliases_for(c):
                if len(a) >= 4:
                    names[a] = (d.id, f"cond:{slug(c)}")
        if not names:
            return
        rx = re.compile(r"\b(" + "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True)) + r")\b", re.I)
        for d in docs:
            for st in d.statements():
                for m in set(x.lower() for x in rx.findall(st.text)):
                    gid, cid = names[m]
                    self.edge(st.id, R.MENTIONS, cid)
                    if gid != d.id:
                        self.edge(d.id, R.RELATED_GUIDELINE, gid, evidence=st.id)

    def resolve_entities(self, threshold: int = 94) -> int:
        """Merge near-duplicate entity names (e.g. 'thrombocytopaenia'/'thrombocytopenia')."""
        merged = 0
        for prefix in ("feat:", "inv:", "proc:", "ae:"):
            ids = sorted(i for i in self.nodes if i.startswith(prefix))
            names = {i: self.nodes[i]["name"] for i in ids}
            remap = {}
            for i, a in enumerate(ids):
                if a in remap:
                    continue
                for b in ids[i + 1:]:
                    if b in remap or abs(len(names[a]) - len(names[b])) > 3 or len(names[a]) < 6:
                        continue
                    if fuzz.ratio(names[a], names[b]) >= threshold:
                        remap[b] = a
            if remap:
                for (s, r, d) in [k for k in self.edges if k[0] in remap or k[2] in remap]:
                    e = self.edges.pop((s, r, d))
                    nk = (remap.get(s, s), r, remap.get(d, d))
                    tgt = self.edges.setdefault(nk, {"weight": 0, "evidence": []})
                    tgt["weight"] += e["weight"]
                    tgt["evidence"] = (tgt["evidence"] + e.get("evidence", []))[:25]
                for old in remap:
                    self.nodes.pop(old, None)
                merged += len(remap)
        return merged

    def build(self, docs: list[GuidelineDoc], with_icd10: bool = True):
        for d in docs:
            self.add_guideline(d)
        self.link_related_guidelines(docs)
        merged = self.resolve_entities()
        stw_nodes = len(self.nodes)
        onto = {}
        if with_icd10:
            from .ontology import add_icd10
            onto = add_icd10(self, docs)
        edges = [(s, r, d, p) for (s, r, d), p in self.edges.items() if s in self.nodes and d in self.nodes]
        layer = {"stw_derived_nodes": stw_nodes, "ontology_nodes": len(self.nodes) - stw_nodes}
        return list(self.nodes.values()), edges, {"entities_merged": merged, **layer, **onto}
