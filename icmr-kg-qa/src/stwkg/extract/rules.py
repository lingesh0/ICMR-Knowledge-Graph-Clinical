"""Deterministic extractor: entities, dose regimens, adverse effects, populations.

Runs on every statement. Precision-first (lexicon + regex), always grounded in the source
text by construction. The optional LLM extractor (llm.py) is merged on top for recall.
"""
from __future__ import annotations

import re

from ..schema import Dosage, GuidelineDoc, Mention, SectionType
from .lexicon import find_mentions, populations

NUM = r"\d+(?:\.\d+)?"
UNIT = r"(?:mg|mcg|µg|μg|g|gm|grams?|ml|mL|IU|iu|units?|U|mmol|mEq|meq|%|drops?|puffs?|tabs?|tablets?|caps?|sachets?)"
PER = r"(?:\s*/\s*(?:kg|m2|m²|day|d|dose|hr|h|hour|min|minute|24\s?h(?:ours?)?|L|dl))*"
DOSE_RE = re.compile(rf"({NUM}(?:\s*(?:-|–|to)\s*{NUM})?\s*{UNIT}{PER})(?:\s*/\s*{NUM}\s*{UNIT})?", re.I)
FREQ_RE = re.compile(r"\b(OD|BD|BID|TDS|TID|QID|QDS|HS|SOS|PRN|stat|q\s?\d+\s?h(?:rs?|ourly)?|"
                     r"every\s+\d+(?:\s*-\s*\d+)?\s*(?:hours?|hrs?|h|days?|weeks?)|once(?:\s+a)?\s+(?:daily|day|weekly)|"
                     r"twice(?:\s+a)?\s+(?:daily|day|weekly)|thrice\s+daily|three times (?:a )?day|daily|weekly|"
                     r"at bed ?time|alternate days?|single dose)\b", re.I)
ROUTE_RE = re.compile(r"\b(IV|I\.V\.|IM|I\.M\.|SC|S\.C\.|subcutaneous(?:ly)?|intravenous(?:ly)?|intramuscular(?:ly)?|"
                      r"oral(?:ly)?|PO|per oral|buccal|intranasal|sublingual|nebuli[sz]ed|nebuli[sz]ation|inhaled|"
                      r"inhalation|MDI|topical(?:ly)?|local application|rectal|per rectum|intrathecal|CIV|infusion|"
                      r"bolus|via NGT|NGT|eye drops?|ear drops?|nasal spray)\b", re.I)
DUR_RE = re.compile(r"\b(?:for|x|×|over)\s*(\d+(?:\s*(?:-|–|to)\s*\d+)?\s*(?:days?|d|weeks?|wks?|months?|mo|hours?|hrs?|"
                    r"minutes?|mins?|years?))\b", re.I)
AE_FIELD = re.compile(r"(?:adverse (?:effects?|reactions?)|side.?effects?|toxicit(?:y|ies))\s*[:\-]\s*([^;|]+)", re.I)
AE_CTX = re.compile(r"adverse|side.?effect|toxicit|contraindicat", re.I)

ROUTE_NORM = {"iv": "intravenous", "i.v.": "intravenous", "im": "intramuscular", "i.m.": "intramuscular",
              "sc": "subcutaneous", "s.c.": "subcutaneous", "po": "oral", "per oral": "oral", "civ": "continuous IV infusion",
              "ngt": "nasogastric", "via ngt": "nasogastric", "mdi": "inhaled (MDI)"}
FREQ_NORM = {"od": "once daily", "bd": "twice daily", "bid": "twice daily", "tds": "three times daily",
             "tid": "three times daily", "qid": "four times daily", "qds": "four times daily", "hs": "at bedtime",
             "sos": "as needed", "prn": "as needed", "stat": "immediately (stat)"}


def _first(rx: re.Pattern, s: str) -> str:
    m = rx.search(s)
    return m.group(1) if m else ""


def extract_dosages(text: str, drug_mentions: list[Mention], section_hint: str) -> list[Dosage]:
    """Attach dose/route/frequency found between a drug mention and the next one."""
    out: list[Dosage] = []
    cells = [c.strip() for c in text.split(" | ")] if " | " in text else None
    for i, dm in enumerate(drug_mentions):
        end = drug_mentions[i + 1].start if i + 1 < len(drug_mentions) else len(text)
        window = text[dm.start:end] if dm.start >= 0 else text
        if len(window) > 260:
            window = window[:260]
        doses = list(dict.fromkeys(m.group(1).strip() for m in DOSE_RE.finditer(window)))[:3]
        if not doses:
            continue
        dose = "; ".join(doses)
        prev_end = drug_mentions[i - 1].start + len(drug_mentions[i - 1].text) if i else 0
        pre = text[max(prev_end, dm.start - 18):dm.start] if dm.start > 0 else ""
        pre_routes = ROUTE_RE.findall(pre)
        route = (pre_routes[-1] if pre_routes else "") or _first(ROUTE_RE, window)
        freq = _first(FREQ_RE, window)
        dur = _first(DUR_RE, window)
        ae: list[str] = []
        if i == 0 and (m := AE_FIELD.search(text)):
            ae = [a.strip(" .") for a in re.split(r",|;", m.group(1)) if 2 < len(a.strip()) < 60]
        elif cells and len(cells) >= 3 and i == 0:
            last = cells[-1]
            if not DOSE_RE.search(last) and ("," in last) and (AE_CTX.search(section_hint) or len(last.split(",")) >= 3):
                ae = [a.strip(" .") for a in re.split(r",|;", last) if 2 < len(a.strip()) < 60]
        out.append(Dosage(drug=dm.canonical, dose=dose, route=ROUTE_NORM.get(route.lower(), route.lower()),
                          frequency=FREQ_NORM.get(freq.lower(), freq.lower()), duration=dur,
                          raw=window.strip()[:240], adverse_effects=ae,
                          population=", ".join(populations(window))))
    return out


def enrich(doc: GuidelineDoc) -> GuidelineDoc:
    for sec in doc.sections:
        hint = sec.heading
        for st in sec.statements:
            ments = [Mention(text=s, canonical=c, type=t, start=p) for t, s, c, p in find_mentions(st.text)]
            st.mentions = ments
            st.populations = populations(st.text)
            drugs = [m for m in ments if m.type == "Drug"]
            if drugs:
                st.dosages = extract_dosages(st.text, drugs, hint)
            # a statement is a dosage instruction iff it carries a drug + dose (not just "500 ml blood loss")
            if st.dosages and sec.section_type not in (SectionType.RED_FLAGS, SectionType.EMERGENCY,
                                                       SectionType.PREVENTION):
                st.section_type = SectionType.DRUG_DOSAGE
            elif st.section_type == SectionType.DRUG_DOSAGE and not drugs:
                st.section_type = sec.section_type if sec.section_type != SectionType.DRUG_DOSAGE else SectionType.GENERAL
    return doc
