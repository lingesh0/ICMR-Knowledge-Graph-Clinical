"""Render STW-markdown fixtures into real PDFs (bold/large headings, bullets, ruled tables)
so the PDF parser path is exercised end-to-end in tests without network access."""
import sys
from pathlib import Path

import pymupdf

SRC = Path(sys.argv[1] if len(sys.argv) > 1 else "data/fixtures/md")
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "data/fixtures/pdf")
OUT.mkdir(parents=True, exist_ok=True)


def render(md: str, path: Path):
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    y = 50

    def nl(h):
        nonlocal page, y
        if y + h > 800:
            page = doc.new_page(width=595, height=842)
            y = 50

    for line in md.splitlines():
        if not line.strip() or line.startswith("<!--"):
            continue
        if line.startswith("# "):
            nl(30); page.insert_text((40, y), line[2:], fontname="hebo", fontsize=20); y += 30
        elif line.startswith("## "):
            nl(22); y += 6; page.insert_text((40, y), line[3:].upper(), fontname="hebo", fontsize=11); y += 16
        elif line.startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if all(set(c) <= set("-: ") for c in cells):
                continue
            w = 515 / len(cells)
            nl(46)
            for i, c in enumerate(cells):
                r = pymupdf.Rect(40 + i * w, y - 10, 40 + (i + 1) * w, y + 34)
                page.draw_rect(r, color=(0, 0, 0), width=0.6)
                page.insert_textbox(r + (2, 2, -2, -2), c.replace("**", ""), fontname="helv", fontsize=7)
            y += 44
        else:
            text = line[2:] if line.startswith("- ") else line
            text = ("• " if line.startswith("- ") else "") + text.replace("**", "")
            words, cur = text.split(), ""
            for wd in words:
                if pymupdf.get_text_length(cur + " " + wd, fontname="helv", fontsize=9) > 500:
                    nl(13); page.insert_text((44, y), cur, fontname="helv", fontsize=9); y += 12; cur = "  " + wd
                else:
                    cur = (cur + " " + wd).strip() if cur else wd
            if cur:
                nl(13); page.insert_text((44, y), cur, fontname="helv", fontsize=9); y += 13
    doc.save(path)


for p in sorted(SRC.glob("*.md")):
    render(p.read_text(encoding="utf-8"), OUT / (p.stem + ".pdf"))
    print("wrote", OUT / (p.stem + ".pdf"))
