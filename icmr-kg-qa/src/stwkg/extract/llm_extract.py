"""Optional LLM extraction pass (adds recall on top of the lexicon rules).

* One call per section (not per statement) -> ~600 calls for the full corpus; fits Groq free tier.
* Cached by sha1(section text + prompt version) so re-runs are free and deterministic.
* Grounding guard: an entity is kept only if it (fuzzily) occurs in the source statement,
  so the LLM can label text but cannot invent facts into the graph.
"""
from __future__ import annotations

import hashlib
import json

from rapidfuzz import fuzz

from ..config import settings
from ..qa.llm import LLMClient
from ..schema import Dosage, GuidelineDoc, Mention

PROMPT_VERSION = "v2"
TYPES = {"Drug", "Investigation", "ClinicalFeature", "Procedure", "Condition"}
PROMPT = """Extract clinical entities from numbered statements of an ICMR Standard Treatment Workflow.
Return JSON: {"items":[{"n":<statement number>,"entities":[{"text":"<exact span>","type":"Drug|Investigation|ClinicalFeature|Procedure|Condition"}],
"dosages":[{"drug":"","dose":"","route":"","frequency":"","duration":"","population":""}]}]}
Use exact spans from the text. Do not add anything that is not written in the statement.
Statements:
"""


def _grounded(span: str, text: str) -> bool:
    return span.lower() in text.lower() or fuzz.partial_ratio(span.lower(), text.lower()) >= 92


def llm_enrich(doc: GuidelineDoc, client: LLMClient | None = None) -> GuidelineDoc:
    client = client or LLMClient()
    if not client.available:
        return doc
    cache = settings.cache_dir / "llm"
    cache.mkdir(parents=True, exist_ok=True)
    for sec in doc.sections:
        sts = sec.statements
        if not sts:
            continue
        body = "\n".join(f"{i}. {s.text}" for i, s in enumerate(sts))
        key = hashlib.sha1(f"{PROMPT_VERSION}|{client.model}|{body}".encode()).hexdigest()
        cp = cache / f"{key}.json"
        if cp.exists():
            data = json.loads(cp.read_text(encoding="utf-8"))
        else:
            try:
                data = client.chat_json([{"role": "user", "content": PROMPT + body}])
            except Exception as exc:
                print(f"[llm-extract] {doc.id}/{sec.id}: {exc}")
                continue
            cp.write_text(json.dumps(data), encoding="utf-8")
        for item in data.get("items", []):
            n = item.get("n")
            if not isinstance(n, int) or not 0 <= n < len(sts):
                continue
            st = sts[n]
            have = {(m.type, m.canonical) for m in st.mentions}
            for e in item.get("entities", []):
                span, typ = (e.get("text") or "").strip(), e.get("type")
                if typ in TYPES and span and _grounded(span, st.text) and (typ, span.lower()) not in have:
                    st.mentions.append(Mention(text=span, canonical=span.lower(), type=typ,
                                               start=st.text.lower().find(span.lower())))
            known = {d.drug for d in st.dosages}
            for d in item.get("dosages", []):
                if d.get("drug") and d.get("dose") and d["drug"].lower() not in known \
                        and _grounded(d["drug"], st.text) and _grounded(d["dose"], st.text):
                    st.dosages.append(Dosage(**{k: str(d.get(k, "")) for k in
                                                ("drug", "dose", "route", "frequency", "duration", "population")},
                                             raw=st.text[:240]))
    doc.extraction_method = "rules+llm"
    return doc
