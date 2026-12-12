"""PDF -> normalised 'STW markdown'.

ICMR STWs are one-to-three page flowcharts: coloured boxes per care level, bullet lists,
and drug/dose tables. We convert every page to a small markdown dialect that the
structurer understands:

    <<PAGE 1>>
    # EPILEPSY                     (document title: largest font)
    ## PRIMARY HEALTH CENTRE       (heading: bold / larger / upper-case short line)
    - bullet text                  (bullets: •, ●, ▪, o, ➢, -, 1. ...)
    | cell | cell | cell |         (table rows from PyMuPDF table detection)
    plain wrapped text

Scanned pages (very little extractable text) are OCR'd when Tesseract is available.
"""
from __future__ import annotations

import re
import statistics
from dataclasses import dataclass
from pathlib import Path

import pymupdf

from ..config import settings

BULLET_RE = re.compile(r"^\s*([•●▪■◦○·➢➤►✓✔\-–]|o\s|\d{1,2}[.)]\s)\s*")
BOILERPLATE = re.compile(
    r"(this stw has been prepared|there may be variations|no indemnity|kindly visit our web|"
    r"^©|indian council of medical research and department|^stw\.icmr\.org\.in$|based on expert opinions|"
    r"ministry of health\s*&?\s*family welfare|broad guidelines are advisory)", re.I)


@dataclass
class ParsedPDF:
    markdown: str
    title: str
    pages: int
    ocr_pages: int


def _inside(b, r, min_overlap: float = 0.5) -> bool:
    """True if >= half of text block b lies within table rect r (text already captured as table)."""
    ix = max(0.0, min(b[2], r[2]) - max(b[0], r[0]))
    iy = max(0.0, min(b[3], r[3]) - max(b[1], r[1]))
    area = max(1e-6, (b[2] - b[0]) * (b[3] - b[1]))
    return ix * iy / area >= min_overlap


def _clean(s: str) -> str:
    s = s.replace(" ", " ").replace("ﬁ", "fi").replace("ﬂ", "fl")
    return re.sub(r"\s+", " ", s).strip()


def _page_textpage(page):
    """Return an OCR textpage for scanned pages when Tesseract is installed, else None."""
    if len(page.get_text("text").strip()) >= settings.ocr_min_chars:
        return None
    try:
        return page.get_textpage_ocr(full=True, dpi=200, language="eng")
    except Exception:
        return None


def parse_pdf(path: Path) -> ParsedPDF:
    doc = pymupdf.open(path)
    out: list[str] = []
    title, title_size, ocr_pages = "", 0.0, 0
    for pno, page in enumerate(doc, start=1):
        out.append(f"<<PAGE {pno}>>")
        tp = _page_textpage(page)
        ocr_pages += tp is not None

        # ---- tables first (so we can skip their text in the block pass)
        table_boxes, tables = [], []
        try:
            for t in page.find_tables().tables:
                rows = t.extract()
                if not rows or len(rows[0]) < 2:
                    continue
                table_boxes.append(tuple(t.bbox))
                tlines = ["| " + " | ".join(_clean(c or "") for c in row) + " |" for row in rows
                          if any(_clean(c or "") for c in row)]
                tables.append([t.bbox[1], t.bbox[0], tlines])
        except Exception:
            pass  # table detection is best effort
        tables.sort(key=lambda t: (t[0], t[1]))

        def flush_tables(before_y: float):
            # emit tables that start above this block so they keep their section context
            while tables and tables[0][0] <= before_y:
                out.extend(tables.pop(0)[2])

        d = page.get_text("dict", sort=True, textpage=tp)
        sizes = [sp["size"] for b in d["blocks"] if b.get("type") == 0
                 for ln in b["lines"] for sp in ln["spans"] if sp["text"].strip()]
        body = statistics.median(sizes) if sizes else 10.0

        for b in d["blocks"]:
            if b.get("type") != 0 or any(_inside(b["bbox"], r) for r in table_boxes):
                continue
            flush_tables(b["bbox"][1])
            for ln in b["lines"]:
                spans = [sp for sp in ln["spans"] if sp["text"].strip()]
                if not spans:
                    continue
                text = _clean("".join(sp["text"] for sp in ln["spans"]))
                if not text or BOILERPLATE.search(text):
                    continue
                size = max(sp["size"] for sp in spans)
                bold = all(sp["flags"] & 16 or "bold" in sp["font"].lower() for sp in spans)
                letters = [c for c in text if c.isalpha()]
                upper = sum(c.isupper() for c in letters) / max(1, len(letters))
                if pno == 1 and size > title_size and len(text) > 3 and "treatment workflow" not in text.lower():
                    title, title_size = text, size
                is_heading = (len(text) <= 90 and not BULLET_RE.match(text) and len(letters) >= 3 and
                              ((size >= body * 1.18) or (bold and upper > 0.6) or (upper > 0.85 and len(text) < 60)))
                if is_heading:
                    out.append(f"## {text}")
                elif BULLET_RE.match(text):
                    out.append("- " + BULLET_RE.sub("", text, count=1))
                else:
                    out.append(text)
        flush_tables(float("inf"))
    pages = len(doc)
    doc.close()
    if title:
        out.insert(1, f"# {title}")
    return ParsedPDF(markdown="\n".join(out), title=title, pages=pages, ocr_pages=ocr_pages)
