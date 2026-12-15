"""Prints in red what is new or changed since an earlier version of the essay (the version of the demonstration of
19 November 2026), so that a reader sees the changes at once:

- in a paragraph, heading or caption: exactly the sentences that the earlier version does not have;
- in a table: every cell when the table is new (its caption is new), otherwise the rows that are new or changed;
- in a code listing: the lines that the earlier version does not have.

Figure, table, section and chapter numbers, and the numbers in front of headings, are ignored in the comparison,
because a renumbering alone is no change. The table of contents is left to Word. Red is C00000 (Word's dark red),
which prints darker than pure red and stays readable.

usage: python mark_changes.py <new.docx> <old.docx> [--dry]   (the new file is changed in place unless --dry)
"""
import copy
import re
import sys

from docx import Document
from docx.oxml.ns import qn
from docx.shared import RGBColor
from docx.table import Table
from docx.text.paragraph import Paragraph
from docx.text.run import Run

RED = RGBColor.from_string("C00000")
# a sentence starts with a capital, a digit, a quote or a bracket, or with a file path such as tests/vpgen_vs_code.py
SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"(«]|[a-z_]+/)")
CODE_FONTS = {"Consolas", "Courier New"}
SHORT = 30  # a sentence shorter than this ("Its output:", "Table 5.11.") follows its neighbours


def norm(s):
    s = s.lower()
    s = re.sub(r"^\s*(chapter\s+)?\d+(\.\d+)*\.?\s+", "", s)  # number in front of a heading
    s = re.sub(r"\b(figures?|tables?|sections?|chapters?)\s+\d+(\.\d+)*(\s+(to|and)\s+\d+(\.\d+)*)?", r"\1 #", s)
    s = re.sub(r"[“”\"'’‘]", "", s)
    s = re.sub(r"\s+", " ", s)
    return s.strip(" .;:,")


def old_texts(doc):
    parts = [p.text for p in doc.paragraphs]
    rows = set()
    for t in doc.tables:
        for row in t.rows:
            cells = [c.text for c in row.cells]
            parts += cells
            rows.add(norm(" | ".join(cells)))
    return norm(" ".join(parts)), rows


def is_toc(p):
    return p.style is not None and "TOC" in p.style.name


def is_code(p):
    fonts = {r.font.name for r in p.runs if r.text.strip()}
    return bool(fonts) and fonts <= CODE_FONTS


def changed(sentence, old):
    n = norm(sentence)
    return bool(n) and len(n) > 3 and n not in old


def sentence_spans(text):
    spans, start = [], 0
    for m in SENT.finditer(text):
        spans.append((start, m.start()))
        start = m.end()
    spans.append((start, len(text)))
    return spans


def runs_with_offsets(p):
    """The w:r elements of a paragraph (also those inside hyperlinks) with their character offsets in p.text."""
    out, pos = [], 0
    for r in p._p.iter(qn("w:r")):
        text = "".join(t.text or "" for t in r.iter(qn("w:t")))
        out.append((r, pos, pos + len(text), text))
        pos += len(text)
    return out


def paint(r, p):
    Run(r, p).font.color.rgb = RED


def split_run(r, cuts):
    """Splits a run that holds only text at the given offsets inside it; returns the new runs in order."""
    t_elems = r.findall(qn("w:t"))
    others = [c for c in r if c.tag not in (qn("w:t"), qn("w:rPr"))]
    if len(t_elems) != 1 or others:
        return None
    text = t_elems[0].text or ""
    bounds = [0] + sorted(c for c in cuts if 0 < c < len(text)) + [len(text)]
    pieces = []
    for a, b in zip(bounds, bounds[1:]):
        if a == b:
            continue
        new = copy.deepcopy(r)
        t = new.find(qn("w:t"))
        t.text = text[a:b]
        t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
        pieces.append((new, a, b))
    parent = r.getparent()
    idx = parent.index(r)
    parent.remove(r)
    for k, (new, a, b) in enumerate(pieces):
        parent.insert(idx + k, new)
    return pieces


def paint_spans(p, spans):
    """Colours the characters of p inside the spans (offsets in p.text)."""
    if not spans:
        return 0
    painted = 0
    for r, a, b, text in runs_with_offsets(p):
        if a == b:
            continue
        inside = [(max(a, s), min(b, e)) for s, e in spans if s < b and e > a]
        if not inside:
            continue
        if any(s <= a and e >= b for s, e in spans):  # the whole run lies inside one changed span
            paint(r, p)
            painted += b - a
            continue
        cuts = sorted({x - a for lo, hi in inside for x in (lo, hi)})
        pieces = split_run(r, cuts)
        if pieces is None:  # a run with a field or a picture: colour it whole if most of it is changed
            if sum(hi - lo for lo, hi in inside) * 2 >= b - a:
                paint(r, p)
                painted += b - a
            continue
        for new, pa, pb in pieces:
            if any(lo <= a + pa and hi >= a + pb for lo, hi in inside):
                paint(new, p)
                painted += pb - pa
    return painted


def mark_paragraph(p, old):
    text = p.text
    if not text.strip() or is_toc(p):
        return 0, 0
    if is_code(p):
        spans = [(0, len(text))] if changed(text, old) else []
    else:
        sents = sentence_spans(text)
        # True: new or changed; False: in the earlier version; None: too short to tell, it follows its neighbours,
        # so that a red paragraph has no black islands such as "Its output:" or the label of a caption
        flags = []
        for s, e in sents:
            n = norm(text[s:e])
            flags.append(None if len(n) < SHORT and not changed(text[s:e], old) else changed(text[s:e], old))
        for i, f in enumerate(flags):
            if f is None:
                flags[i] = any(flags[j] is True for j in (i - 1, i + 1) if 0 <= j < len(flags))
        spans = [span for span, f in zip(sents, flags) if f]
    return paint_spans(p, spans), len(text)


def mark_whole(p):
    text = p.text
    return (paint_spans(p, [(0, len(text))]) if text.strip() else 0), len(text)


def main():
    new_path, old_path = sys.argv[1], sys.argv[2]
    dry = "--dry" in sys.argv
    old, old_rows = old_texts(Document(old_path))
    doc = Document(new_path)
    red = total = 0
    red_paragraphs, new_tables, red_rows = 0, 0, 0
    blocks = list(doc.element.body.iterchildren())
    cover = True  # the cover page (version, date) identifies the essay; it is not content and stays black
    for el in blocks:
        if el.tag == qn("w:p"):
            para = Paragraph(el, doc)
            if cover:
                cover = para.text.strip() != "ABSTRACT"
                if cover:
                    continue
            c, t = mark_paragraph(para, old)
            red, total, red_paragraphs = red + c, total + t, red_paragraphs + (1 if c else 0)
        elif el.tag == qn("w:tbl"):
            table = Table(el, doc)
            prev = el.getprevious()
            caption = Paragraph(prev, doc).text if prev is not None and prev.tag == qn("w:p") else ""
            table_is_new = bool(caption.strip()) and changed(caption, old)
            new_tables += table_is_new
            for row in table.rows:
                cells = [c.text for c in row.cells]
                row_new = table_is_new or (norm(" | ".join(cells)) not in old_rows and any(changed(x, old) for x in cells))
                red_rows += row_new and not table_is_new
                seen = set()
                for cell in row.cells:
                    if id(cell._tc) in seen:
                        continue
                    seen.add(id(cell._tc))
                    for cp in cell.paragraphs:
                        if row_new:
                            c, t = mark_whole(cp)
                        else:
                            t, c = len(cp.text), 0
                        red, total = red + c, total + t
    print(f"red text: {red} of {total} characters ({100 * red / max(total, 1):.1f} %); {red_paragraphs} paragraphs "
          f"with red sentences, {new_tables} new tables, {red_rows} new or changed rows in other tables")
    if not dry:
        doc.save(new_path)
        print("saved:", new_path)


if __name__ == "__main__":
    main()
