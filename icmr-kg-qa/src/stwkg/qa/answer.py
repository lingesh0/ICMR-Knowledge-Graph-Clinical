"""Grounded answer generation + verification.

Safety design for clinical text:
 * The LLM only sees retrieved STW statements and must cite them ([E1], [E2] ...).
 * Verifier rejects the answer if it cites unknown evidence or states a dose / number with a
   unit that does not occur in the cited statements (the classic dangerous hallucination).
 * On rejection, or with no LLM configured, a deterministic extractive answer is returned,
   built only from verbatim statements. The system never answers without a source.
"""
from __future__ import annotations

import re
from collections import OrderedDict

from ..retrieval.router import Evidence, RoutedGuideline
from ..retrieval.query import QueryAnalysis
from .llm import LLMClient

DISCLAIMER = ("Decision support only, based on ICMR Standard Treatment Workflows; "
              "clinical judgement of the treating physician prevails.")

SYSTEM = """You are a clinical decision-support assistant for Indian healthcare workers.
Answer ONLY from the ICMR Standard Treatment Workflow (STW) evidence provided.
Rules:
- Every sentence or bullet must end with citations like [E2] or [E1][E4] pointing to the evidence used.
- Copy drug names, doses, units, routes and frequencies EXACTLY as written in the evidence. Never compute or convert doses.
- If the evidence differs by level of care (PHC / District Hospital / Tertiary), say which level each step applies to.
- If the evidence does not answer the question, reply exactly: "The retrieved ICMR STW does not cover this." and stop.
- Be concise: short bullet points, no preamble, no generic advice that is not in the evidence."""

SECTION_ORDER = ["clinical_features", "diagnosis", "investigations", "red_flags", "emergency", "treatment",
                 "drug_dosage", "referral", "prevention", "follow_up", "general"]
SECTION_TITLE = {"clinical_features": "Clinical features", "diagnosis": "Diagnosis", "investigations": "Investigations",
                 "red_flags": "Red flags", "emergency": "Emergency management", "treatment": "Treatment",
                 "drug_dosage": "Drugs & doses", "referral": "Referral", "prevention": "Counselling / prevention",
                 "follow_up": "Follow-up", "general": "Other recommendations"}
NUM_UNIT = re.compile(r"(\d+(?:\.\d+)?(?:\s*[-–]\s*\d+(?:\.\d+)?)?)\s*(mg|mcg|µg|g|ml|iu|units?|mmol|meq|%|mmhg|mg/dl)\b",
                      re.I)


def format_context(evidence: list[Evidence]) -> str:
    lines = []
    for e in evidence:
        lines.append(f"[{e.ref}] (STW: {e.guideline_title} | {e.care_level} | {e.section}) {e.text}")
    return "\n".join(lines)


def extractive_answer(qa: QueryAnalysis, routed: list[RoutedGuideline], evidence: list[Evidence],
                      max_items: int = 10) -> str:
    if not evidence:
        return "No matching ICMR Standard Treatment Workflow was found for this question."
    top = max(e.score for e in evidence)
    keep = [e for e in evidence if e.score >= 0.4 * top or "graph expansion: complete list" in e.why][:max_items]
    # group by guideline -> (section, care level); groups ordered by their best evidence score
    gbest, best = {}, {}
    for e in keep:
        gbest[e.guideline_title] = max(gbest.get(e.guideline_title, 0), e.score)
        k = (e.guideline_title, e.section_type, e.care_level)
        best[k] = max(best.get(k, 0), e.score)
    groups: "OrderedDict[tuple, list[Evidence]]" = OrderedDict()
    for e in sorted(keep, key=lambda e: (-gbest[e.guideline_title], -best[(e.guideline_title, e.section_type,
                                                                            e.care_level)], -e.score)):
        groups.setdefault((e.guideline_title, e.section_type, e.care_level), []).append(e)
    out = []
    current = None
    for (title, stype, care), items in groups.items():
        if title != current:
            out.append(f"**ICMR STW – {title}**")
            current = title
        out.append(f"_{SECTION_TITLE.get(stype, stype)} — {care}_")
        out += [f"- {e.text} [{e.ref}]" for e in items]
    return "\n".join(out)


def verify(answer: str, evidence: list[Evidence]) -> dict:
    by_ref = {e.ref: e for e in evidence}
    cited = re.findall(r"\[(E\d+)\]", answer)
    unknown = sorted({c for c in cited if c not in by_ref})
    corpus = " ".join(by_ref[c].text for c in set(cited) if c in by_ref).lower().replace(" ", "")
    unsupported = []
    for m in NUM_UNIT.finditer(answer):
        token = (m.group(1) + m.group(2)).lower().replace(" ", "").replace("–", "-")
        if token not in corpus and m.group(1).replace(" ", "") not in corpus:
            unsupported.append(m.group(0))
    no_answer = "does not cover this" in answer.lower()
    ok = (bool(cited) or no_answer) and not unknown and not unsupported
    return {"grounded": ok, "citations": sorted(set(cited), key=lambda x: int(x[1:])),
            "unknown_citations": unknown, "unsupported_numbers": unsupported}


def generate(qa: QueryAnalysis, routed: list[RoutedGuideline], evidence: list[Evidence],
             llm: LLMClient | None) -> dict:
    extractive = extractive_answer(qa, routed, evidence)
    if not evidence:
        return {"answer": extractive, "mode": "none", "verification": {"grounded": False}}
    if llm is None or not llm.available:
        return {"answer": extractive, "mode": "extractive", "verification": verify(extractive, evidence)}
    msgs = [{"role": "system", "content": SYSTEM},
            {"role": "user", "content": f"Question: {qa.text}\n"
                                        f"{'Level of care asked: ' + qa.care_level.value if qa.care_level else ''}\n\n"
                                        f"Evidence:\n{format_context(evidence)}"}]
    try:
        ans = llm.chat(msgs).strip()
    except Exception as exc:
        return {"answer": extractive, "mode": "extractive", "fallback_reason": f"llm error: {exc}",
                "verification": verify(extractive, evidence)}
    v = verify(ans, evidence)
    if not v["grounded"]:
        return {"answer": extractive, "mode": "extractive", "fallback_reason": "llm answer failed verification",
                "rejected_llm_answer": ans, "verification": verify(extractive, evidence), "llm_verification": v}
    return {"answer": ans, "mode": "llm", "verification": v}
