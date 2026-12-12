"""Query understanding: intents, care level, population, entities (no LLM needed)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..extract.lexicon import DRUG_CLASSES, find_mentions, norm, populations
from ..schema import CareLevel, SectionType

INTENT_PATTERNS = {
    SectionType.DRUG_DOSAGE: r"\b(dos(e|es|age|ing)|how much|mg\b|regimen|titrat|maintenance|starting dose|loading|"
                             r"infusion rate|rate of infusion|\brate\b|how many units)",
    SectionType.TREATMENT: r"\b(treat|manag|drug|medicine|medication|therap|first.?line|second.?line|give|prescrib|"
                           r"antibiotic|surgery|what to do|what should (i|we) do|how to manage|approach|handle|steps?|"
                           r"inhalers?|controller|reliever|tablets?|injections?|which drugs?|options?)\b",
    SectionType.INVESTIGATIONS: r"\b(investigat|tests?|lab|laborator|diagnos|work.?up|imaging|scan|x-?ray|ultrasound)",
    SectionType.RED_FLAGS: r"\b(red flags?|danger signs?|warning signs?|alarm|serious signs?|when to worry)",
    SectionType.REFERRAL: r"\b(refer|referral|transfer|higher cent|when to send|escalat)",
    SectionType.CLINICAL_FEATURES: r"\b(symptoms?|signs?|present|features?|clinical|identify|recogni[sz]e|suspect)",
    SectionType.PREVENTION: r"\b(prevent|counsel|advice|advise|lifestyle|diet|educat|prophyla)",
    SectionType.FOLLOW_UP: r"\b(follow.?up|monitor|review|how often)",
    SectionType.EMERGENCY: r"\b(emergenc|status epilepticus|shock|resuscitat|acute attack|severe exacerbation|crisis)",
    SectionType.DIAGNOSIS: r"\b(diagnos|criteria|defin|classif|stag|what is|what are the criteria|meaning)",
}
# intents that pull related section types too
INTENT_EXPAND = {
    SectionType.TREATMENT: {SectionType.DRUG_DOSAGE, SectionType.EMERGENCY},
    SectionType.DRUG_DOSAGE: {SectionType.TREATMENT, SectionType.EMERGENCY},
    SectionType.EMERGENCY: {SectionType.DRUG_DOSAGE, SectionType.TREATMENT},
    SectionType.DIAGNOSIS: {SectionType.INVESTIGATIONS, SectionType.CLINICAL_FEATURES},
    SectionType.INVESTIGATIONS: {SectionType.DIAGNOSIS},
    SectionType.RED_FLAGS: {SectionType.REFERRAL},
    SectionType.REFERRAL: {SectionType.RED_FLAGS},
}
CARE_Q = [
    (CareLevel.TERTIARY, r"\b(tertiary|medical college|super.?speciali[sz]|higher cent(re|er))"),
    (CareLevel.DH, r"\b(district hospital|\bdh\b|secondary care)"),
    (CareLevel.CHC, r"\b(community health cent|chc|fru|first referral unit)\b"),
    (CareLevel.PHC, r"\b(primary health cent|phc|primary care|medical officer)\b"),
    (CareLevel.COMMUNITY, r"\b(asha|anm|hwc|health and wellness|sub.?cent(re|er)|community level|at home)\b"),
]


@dataclass
class QueryAnalysis:
    text: str
    intents: list[SectionType] = field(default_factory=list)
    care_level: CareLevel | None = None
    populations: list[str] = field(default_factory=list)
    entities: list[tuple[str, str]] = field(default_factory=list)   # (type, canonical)

    @property
    def target_sections(self) -> set[SectionType]:
        out = set(self.intents)
        for i in self.intents:
            out |= INTENT_EXPAND.get(i, set())
        return out

    def as_dict(self) -> dict:
        return {"intents": [i.value for i in self.intents],
                "care_level": self.care_level.value if self.care_level else None,
                "populations": self.populations, "entities": self.entities}


def analyze(question: str, care_level: str | None = None) -> QueryAnalysis:
    q = question.strip()
    intents = [t for t, p in INTENT_PATTERNS.items() if re.search(p, q, re.I)]
    # "dose" questions are also treatment questions, but keep dose first for ranking
    if not intents:
        intents = [SectionType.TREATMENT]
    cl = None
    if care_level:
        cl = next((c for c in CareLevel if care_level.lower() in (c.value.lower(), c.name.lower())), None)
    if cl is None:
        cl = next((c for c, p in CARE_Q if re.search(p, q, re.I)), None)
    ents = list(dict.fromkeys((t, norm(c)) for t, _, c, _ in find_mentions(q)))
    # drug-class words ("antihypertensive", "uterotonic") expand to member drugs for the KG signal
    for cls, members in DRUG_CLASSES.items():
        if re.search(rf"\b{cls[:-2] if cls.endswith('ic') else cls}\w*", q, re.I) or \
                (cls == "antiepileptic" and re.search(r"\b(anticonvulsant|aed)s?\b", q, re.I)):
            ents += [("Drug", m) for m in members if ("Drug", m) not in ents]
    return QueryAnalysis(text=q, intents=intents, care_level=cl, populations=populations(q), entities=ents)
