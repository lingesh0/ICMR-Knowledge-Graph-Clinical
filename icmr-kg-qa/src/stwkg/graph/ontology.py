"""ICD-10 (WHO 2019) ontology layer.

Adds the full classification as a backbone: Chapter -> Block -> Category -> Subcategory
(12.5k ICD10Code nodes, ICD_PARENT edges), and links every STW Condition to it:
  * codes printed on the STW itself            (CODED_AS {source:'stw'})
  * otherwise fuzzy match of the condition name to ICD descriptions (CODED_AS {source:'auto'})
Why it matters for QA: code-level synonyms ("petit mal", "G40.3", "status epilepticus") resolve to
the right STW through the hierarchy, and it gives a standard join key to EHR / claims data.
"""
from __future__ import annotations

import re

from rapidfuzz import fuzz, process

from ..schema import L, R


def _level(icd, code: str) -> str:
    return ("chapter" if icd.is_chapter(code) else "block" if icd.is_block(code)
            else "category" if icd.is_category(code) else "subcategory")


def add_icd10(builder, docs) -> dict:
    try:
        import simple_icd_10 as icd
    except ImportError:
        print("[ontology] simple-icd-10 not installed; skipping ICD-10 layer")
        return {"icd10_nodes": 0}
    codes = icd.get_all_codes(with_dots=True)
    for c in codes:
        builder.node(f"icd:{c}", L.ICD10, code=c, name=icd.get_description(c), level=_level(icd, c),
                     layer="ontology")
    for c in codes:
        p = icd.get_parent(c)
        if p:
            builder.edge(f"icd:{c}", R.ICD_PARENT, f"icd:{p}")

    # auto-code conditions that have no printed ICD code
    cats = [c for c in codes if icd.is_category(c) or icd.is_subcategory(c)]
    descs = [icd.get_description(c).lower() for c in cats]
    auto = 0
    for d in docs:
        cid = next((n for n in builder.nodes if n.startswith("cond:") and builder.edges.get((d.id, R.ABOUT.value, n))), None)
        if not cid:
            continue
        valid = [c for c in d.icd10 if icd.is_valid_item(c)]
        for c in valid:
            builder.edge(cid, R.CODED_AS, f"icd:{c}", source="stw")
        if valid:
            continue
        name = builder.nodes[cid]["name"]
        q = re.sub(r"\b(in children|in adults|in neonates?|of|the|and|approach to|management)\b", " ", name)
        hit = process.extractOne(q, descs, scorer=fuzz.token_set_ratio, score_cutoff=90)
        if hit and len(q.strip()) > 4:
            builder.edge(cid, R.CODED_AS, f"icd:{cats[hit[2]]}", source="auto", score=round(hit[1], 1))
            auto += 1
    return {"icd10_nodes": len(codes), "conditions_auto_coded": auto}


GENERIC = re.compile(r"\b(unspecified|other|not elsewhere classified|nec|nos)\b", re.I)


def icd_aliases(store, condition_id: str, max_aliases: int = 40) -> list[str]:
    """Descriptions of the condition's ICD codes and their descendants (weak router aliases)."""
    out, frontier, seen = [], [e for e, _ in store.neighbors(condition_id, R.CODED_AS.value)], set()
    while frontier and len(out) < max_aliases:
        code = frontier.pop()
        if code in seen:
            continue
        seen.add(code)
        n = store.node(code) or {}
        name = re.sub(r"\[.*?\]|\(.*?\)", "", n.get("name", "")).lower()
        for part in re.split(r",|;| and | or ", name):
            part = GENERIC.sub("", part).strip(" -")
            if 4 <= len(part) <= 50 and not re.match(r"^(with|without|not|due to|in |of )", part):
                out.append(part)
        out.append(n.get("code", "").lower())
        frontier += [c for c, _ in store.neighbors(code, R.ICD_PARENT.value, direction="in")]
    return [a for a in dict.fromkeys(out) if a]
