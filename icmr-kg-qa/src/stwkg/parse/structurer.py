"""STW markdown -> GuidelineDoc (sections per care level, atomic statements).

Key design choice: the retrieval unit is the *atomic statement* (one bullet / one table row),
not an arbitrary 512-token chunk. STWs are already written as atomic clinical instructions,
so statements map 1:1 to recommendations and keep citations precise ("PHC, bullet 4").
Care level is sticky: everything under "PRIMARY HEALTH CENTRE" stays PHC until the next
care-level heading.
"""
from __future__ import annotations

import re

from ..schema import CareLevel, GuidelineDoc, Section, SectionType, Statement

CARE_LEVEL_PATTERNS: list[tuple[CareLevel, re.Pattern]] = [
    (CareLevel.TERTIARY, re.compile(r"tertiary|medical college|super.?speciali|higher cent|apex|aiims|tcc\b", re.I)),
    (CareLevel.DH, re.compile(r"district hospital|\bdh\b|secondary (care|level)|sdh|sub.?district", re.I)),
    (CareLevel.CHC, re.compile(r"community health cent|\bchc\b|first referral unit|\bfru\b", re.I)),
    (CareLevel.PHC, re.compile(r"primary health|\bphc\b|uphc|medical officer|primary care|primary level|\bmo\b", re.I)),
    (CareLevel.COMMUNITY, re.compile(r"\basha\b|\banm\b|health (and|&) wellness|\bhwc\b|sub.?cent|community level|"
                                     r"\bcho\b|\bmlp\b|at home|household", re.I)),
]

SECTION_PATTERNS: list[tuple[SectionType, re.Pattern]] = [
    (SectionType.RED_FLAGS, re.compile(r"red ?flag|danger sign|warning sign|alarm", re.I)),
    (SectionType.REFERRAL, re.compile(r"refer|when to refer|reasons? for referral|transfer", re.I)),
    (SectionType.DRUG_DOSAGE, re.compile(r"\bdos(e|age|ing)\b|drug|medication|regimen|antibiotic|\baed\b|pharmacolog", re.I)),
    (SectionType.EMERGENCY, re.compile(r"emergenc|status epilepticus|resuscitat|\bshock\b|triage|stabili[sz]", re.I)),
    (SectionType.INVESTIGATIONS, re.compile(r"investigat|laborator|diagnostic test|imaging|work.?up|\blab\b", re.I)),
    (SectionType.DIAGNOSIS, re.compile(r"diagnos|defin|classification|assessment|evaluation|screening|criteria|staging", re.I)),
    (SectionType.CLINICAL_FEATURES, re.compile(r"clinical feature|symptom|sign|presentation|history|examination|suspect", re.I)),
    (SectionType.TREATMENT, re.compile(r"treat|manage|therap|initiat|surgery|surgical|interven|procedure|care\b", re.I)),
    (SectionType.PREVENTION, re.compile(r"prevent|counsel|advice|educat|lifestyle|diet|prophyla|vaccin|awareness", re.I)),
    (SectionType.FOLLOW_UP, re.compile(r"follow.?up|monitor|review|maintenance|discharge|rehabilit", re.I)),
]

INLINE_LABEL = re.compile(r"^\*\*(.{3,60}?):?\*\*:?\s*(.*)$")
DOSE_HINT = re.compile(r"\d+(\.\d+)?\s*(mg|mcg|µg|g|ml|iu|units?)(\s*/\s*kg)?\b", re.I)
ICD_RE = re.compile(r"ICD[\s\-]*1[01][\s:\-–]*((?:[A-Z]\d{2}(?:\.\d{1,2})?)(?:\s*[,/\-–&]\s*[A-Z]?\d{2}(?:\.\d{1,2})?)*)", re.I)
HEADER_WORDS = re.compile(r"^(drugs?|dose|dosage|adverse|side effects?|name|regimen|remarks?|route|frequency|"
                          r"duration|investigations?|parameters?|category|severity|level|age|weight|drug name)", re.I)
BOILER = re.compile(r"^(stw\.icmr\.org\.in|standard treatment workflow.*|.*\bicmr\b.*\bdhr\b.*|\d+)$", re.I)


def classify_heading(text: str) -> tuple[CareLevel | None, SectionType | None]:
    cl = next((lvl for lvl, p in CARE_LEVEL_PATTERNS if p.search(text)), None)
    rest = text
    for _, p in CARE_LEVEL_PATTERNS:       # "FIRST REFERRAL UNIT" is a place, not a referral section
        rest = p.sub(" ", rest)
    st = next((t for t, p in SECTION_PATTERNS if p.search(rest)), None)
    return cl, st


def classify_statement(text: str, default: SectionType) -> SectionType:
    """Refine generic sections at statement level (STW boxes often mix content types)."""
    if default not in (SectionType.GENERAL, SectionType.TREATMENT):
        return default
    if re.search(r"\brefer(ral|red)?\b", text, re.I):
        return SectionType.REFERRAL
    if re.search(r"\b(investigat|laborator|cbc|x-?ray|usg|ultrasound|ct scan|mri|ecg)\b", text, re.I):
        return SectionType.INVESTIGATIONS
    if re.search(r"\b(counsel|advice|advise|educat|lifestyle|diet)\b", text, re.I):
        return SectionType.PREVENTION
    if re.search(r"\b(follow.?up|monitor|review)\b", text, re.I):
        return SectionType.FOLLOW_UP
    return default


def _clean(s: str) -> str:
    s = re.sub(r"\*\*|__|`", "", s)
    s = s.replace("&amp;", "&")
    return re.sub(r"\s+", " ", s).strip(" •·-–\t")


def structure(md: str, *, gid: str, title: str, specialty: str, source_url: str = "",
              published: str | None = None, pages: int = 0) -> GuidelineDoc:
    lines = md.splitlines()
    doc_title = title
    for ln in lines:
        if ln.startswith("# ") and len(ln) > 4:
            doc_title = _clean(ln[2:]).title() if not title else title
            break
    icd = []
    for m in ICD_RE.finditer(md):
        icd += [c.strip().upper() for c in re.split(r"[,/&]|\s[-–]\s", m.group(1)) if re.match(r"[A-Z]?\d", c.strip())]
    icd = list(dict.fromkeys(c for c in icd if re.match(r"^[A-Z]\d{2}", c)))

    doc = GuidelineDoc(id=gid, title=doc_title, specialty=specialty, condition=title or doc_title,
                       icd10=icd, source_url=source_url, published=published, pages=pages)
    care = CareLevel.ALL
    sec: Section | None = None
    page, order, table_ctx = 1, 0, ""
    header: list[str] = []

    def new_section(heading: str, st: SectionType) -> Section:
        nonlocal sec
        sec = Section(id=f"{gid}::sec{len(doc.sections)}", heading=heading, section_type=st,
                      care_level=care, order=len(doc.sections))
        doc.sections.append(sec)
        return sec

    def add(text: str, st: SectionType | None = None, table: bool = False) -> None:
        nonlocal order
        text = _clean(text)
        if len(text) < 3 or BOILER.match(text):
            return
        s = sec or new_section("Overview", SectionType.GENERAL)
        # merge wrapped continuation lines ("...from an eyewitness" / "and metabolic causes)")
        if (not table and s.statements and not s.statements[-1].is_table_row and text[:1].islower()
                and not s.statements[-1].text.endswith((".", ":", ";"))):
            s.statements[-1].text += " " + text
            return
        stype = classify_statement(text, st or s.section_type)
        s.statements.append(Statement(id=f"{gid}::s{order}", text=text, order=order, page=page,
                                      section_type=stype, care_level=s.care_level, is_table_row=table))
        order += 1

    for raw in lines:
        ln = raw.rstrip()
        if not ln.strip():
            continue
        if m := re.match(r"<<PAGE (\d+)>>", ln):
            page = int(m.group(1))
            continue
        if ln.startswith("# ") or ln.lstrip().startswith("<!--") or ln.lstrip().upper().startswith("ICD"):
            continue
        if ln.lstrip().startswith("#"):                       # heading of any depth
            heading = _clean(ln.lstrip("# "))
            if not heading or BOILER.match(heading) or heading.upper().startswith("ICD") \
                    or heading.lower() == doc_title.lower():
                continue
            cl, st = classify_heading(heading)
            if cl:
                care = cl
            table_ctx, header = heading, []
            new_section(heading, st or (sec.section_type if (sec and not cl) else SectionType.GENERAL))
            continue
        if ln.lstrip().startswith("|"):                       # table row
            cells = [_clean(c) for c in ln.strip().strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", c) or not c for c in cells):
                continue
            if not any(cells):
                continue
            if (len(cells) >= 2 and not any(re.search(r"\d", c) for c in cells)
                    and all(len(c) < 40 for c in cells if c)
                    and any(HEADER_WORDS.search(c) for c in cells)):
                header = cells                      # column names -> label the following rows
                table_ctx = f"{table_ctx} {' '.join(cells)}"
                continue
            if header and len(header) == len(cells):
                row_text = "; ".join(f"{h}: {c}" for h, c in zip(header, cells) if c)
            else:
                row_text = " | ".join(dict.fromkeys(c for c in cells if c))
            cells = [c for c in cells if c]
            row_cl, row_st = classify_heading(cells[0]) if len(cells[0]) < 40 else (None, None)
            if row_cl:
                care = row_cl
            ctx_st = classify_heading(table_ctx)[1]
            has_dose = bool(DOSE_HINT.search(" ".join(cells)))
            st = (row_st or ctx_st or SectionType.DRUG_DOSAGE) if has_dose else (row_st or ctx_st)
            add(row_text, st, table=True)
            continue
        text = ln.strip()
        if m := INLINE_LABEL.match(text):                     # "**Laboratory investigations:** CBC, LFT"
            label, rest = m.group(1), m.group(2)
            cl, st = classify_heading(label)
            add(f"{_clean(label)}: {rest}" if rest else _clean(label), st)
            continue
        add(re.sub(r"^[-*•o]\s+", "", text))
    doc.sections = [s for s in doc.sections if s.statements]
    return doc
