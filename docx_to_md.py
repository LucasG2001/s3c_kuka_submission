"""Regenerate the markdown sources from the Word deliverable.

TUTORIAL_OPEN_LOOP_editable.docx is the master: it is edited by hand in Word. This script
writes it back out as the three markdown sources, one per top-level (Heading 1) part:

    PROJECT_OVERVIEW.md, TUTORIAL_OPEN_LOOP.md, COMMISSIONING.md

Figures are written as ![...](figures/<file>.png) followed by an italic "Figure N: ..."
caption line; make_docx.py turns that pair back into a picture and a Word caption.

usage: python3 docx_to_md.py [in.docx]
"""

import hashlib
import os
import re
import sys

import docx
from docx.oxml.ns import qn

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "TUTORIAL_OPEN_LOOP_editable.docx")
FIG_DIR = os.path.join(HERE, "figures")

# Heading 1 text prefix -> output file, in document order.
PARTS = [
    ("Project overview", "PROJECT_OVERVIEW.md"),
    ("KUKA Dual-Arm Cell", "TUTORIAL_OPEN_LOOP.md"),
    ("CBC commissioning checklist", "COMMISSIONING.md"),
]
CODE_FONTS = {"Consolas", "Courier New", "Noto Mono", "DejaVu Sans Mono"}


# ------------------------------------------------------------------------------- figures
def figure_lookup():
    """md5 of every PNG under figures/ (and the startup photo) -> repo-relative path."""
    table = {}
    for name in sorted(os.listdir(FIG_DIR)):
        if name.lower().endswith(".png"):
            path = os.path.join(FIG_DIR, name)
            table[hashlib.md5(open(path, "rb").read()).hexdigest()] = f"figures/{name}"
    return table


def image_path(document, drawing_el, lookup):
    blip = drawing_el.find(".//" + qn("a:blip"))
    part = document.part.related_parts[blip.get(qn("r:embed"))]
    digest = hashlib.md5(part.blob).hexdigest()
    if digest not in lookup:                      # a picture pasted into Word: export it
        name = f"docx_{digest[:8]}{os.path.splitext(part.partname)[1]}"
        with open(os.path.join(FIG_DIR, name), "wb") as f:
            f.write(part.blob)
        lookup[digest] = f"figures/{name}"
    return lookup[digest]


# ------------------------------------------------------------------------------- inline text
def run_props(r_el):
    rpr = r_el.find(qn("w:rPr"))
    bold = italic = code = False
    if rpr is not None:
        b = rpr.find(qn("w:b"))
        bold = b is not None and b.get(qn("w:val")) not in ("0", "false")
        i = rpr.find(qn("w:i"))
        italic = i is not None and i.get(qn("w:val")) not in ("0", "false")
        f = rpr.find(qn("w:rFonts"))
        code = f is not None and f.get(qn("w:ascii")) in CODE_FONTS
    return bold, italic, code


def segments(p_el):
    """(text, bold, italic, code) for every run, incl. runs inside fields and hyperlinks."""
    out = []
    for r in p_el.iter(qn("w:r")):
        props = run_props(r)
        text = ""
        for child in r:
            if child.tag == qn("w:t"):
                text += child.text or ""
            elif child.tag == qn("w:tab"):
                text += " "
            elif child.tag in (qn("w:br"), qn("w:cr")):
                if child.get(qn("w:type")) != "page":
                    text += "\n"
        if text:
            if out and out[-1][1:] == props:
                out[-1] = (out[-1][0] + text,) + props
            else:
                out.append((text,) + props)
    return out


def escape_plain(text, in_table):
    text = text.replace("\\", "\\\\").replace("*", "\\*").replace("`", "\\`")
    if in_table:
        text = text.replace("|", "\\|")
    return text


def inline(p_el, in_table=False, br="  \n"):
    """Markdown for a paragraph. Emphasis markers open and close only where the formatting
    changes, and never wrap leading or trailing spaces."""
    out = ""
    cur_b = cur_i = False

    def close():
        nonlocal out, cur_b, cur_i
        closers = ("*" if cur_i else "") + ("**" if cur_b else "")
        if closers:
            body = out.rstrip(" ")
            out = body + closers + out[len(body):]
        cur_b = cur_i = False

    for text, bold, italic, code in segments(p_el):
        for k, line in enumerate(text.split("\n")):
            if k:
                close()
                out += br
            if not line.strip():
                out += line
                continue
            lead = line[:len(line) - len(line.lstrip())]
            trail = line[len(line.rstrip()):]
            core = line.strip()
            if code:
                tick = "``" if "`" in core else "`"
                core = tick + (core.replace("|", "\\|") if in_table else core) + tick
            else:
                core = escape_plain(core, in_table)
            if (bold, italic) != (cur_b, cur_i):
                close()
                out += lead + ("**" if bold else "") + ("*" if italic else "")
                cur_b, cur_i = bold, italic
            else:
                out += lead
            out += core + trail
    close()
    return out


def is_code_paragraph(p_el):
    ppr = p_el.find(qn("w:pPr"))
    if ppr is None or ppr.find(qn("w:shd")) is None:
        return False
    segs = segments(p_el)
    return bool(segs) and all(s[3] for s in segs if s[0].strip())


def is_quote(p, p_el):
    if p.style.name not in ("Normal", "Quote"):
        return False
    ind = p_el.find(qn("w:pPr") + "/" + qn("w:ind")) if p_el.find(qn("w:pPr")) is not None else None
    segs = [s for s in segments(p_el) if s[0].strip()]
    return ind is not None and segs and all(s[2] for s in segs)


def has_num(p_el):
    ppr = p_el.find(qn("w:pPr"))
    return ppr is not None and ppr.find(qn("w:numPr")) is not None


# ------------------------------------------------------------------------------- blocks
def table_md(table):
    rows = []
    for row in table.rows:
        cells = []
        for cell in row.cells:
            paras = [inline(p._p, in_table=True, br="<br>") for p in cell.paragraphs]
            cells.append("<br>".join(x for x in paras if x.strip()).strip())
        rows.append(cells)
    if not rows:
        return []
    out = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * len(rows[0])]
    out += ["| " + " | ".join(r) + " |" for r in rows[1:]]
    return out


def convert(document):
    lookup = figure_lookup()
    files, lines = {}, None
    list_kind, list_no = None, 0
    pending_caption_for_image = False

    def blank():
        if lines is not None and lines and lines[-1] != "":
            lines.append("")

    for el in document.element.body.iterchildren():
        if el.tag == qn("w:tbl"):
            if lines is None:
                continue
            blank()
            lines.extend(table_md(docx.table.Table(el, document)))
            lines.append("")
            list_kind = None
            continue
        if el.tag != qn("w:p"):
            continue
        p = docx.text.paragraph.Paragraph(el, document)
        style = p.style.name if p.style is not None else "Normal"
        drawings = el.findall(".//" + qn("w:drawing"))

        if style == "Heading 1":
            title = p.text.strip()
            name = next((f for prefix, f in PARTS if title.startswith(prefix)), None)
            if name is None:
                raise SystemExit(f"unknown top-level part: {title!r}")
            lines = files.setdefault(name, [])
            lines.append(f"# {title}")
            lines.append("")
            list_kind = None
            continue
        if lines is None:
            continue

        if drawings:
            blank()
            for d in drawings:
                lines.append(f"![]({image_path(document, d, lookup)})")
            lines.append("")
            pending_caption_for_image = True
            list_kind = None
            continue

        text_md = inline(el)
        if not text_md.strip():
            continue

        m = re.match(r"Heading (\d)", style)
        if m:
            blank()
            lines.append("#" * int(m.group(1)) + " " + p.text.strip())
            lines.append("")
            list_kind = None
            continue

        if style == "Caption":
            caption = "".join(s[0] for s in segments(el)).strip()
            if pending_caption_for_image and lines and lines[-2].startswith("![]("):
                lines[-2] = lines[-2].replace("![](", f"![{caption}](", 1)
            lines.append(f"*{escape_plain(caption, False)}*")
            lines.append("")
            pending_caption_for_image = False
            continue
        pending_caption_for_image = False

        if is_code_paragraph(el):
            blank()
            code = "".join(s[0] for s in segments(el)).rstrip("\n")
            lines.extend(["```", *code.split("\n"), "```", ""])
            list_kind = None
            continue

        numbered = style == "List Number" or (style == "List Paragraph" and has_num(el))
        bullet = style == "List Bullet" or (style == "List Paragraph" and not has_num(el))
        if numbered or bullet:
            kind = "ol" if numbered else "ul"
            if list_kind != kind:
                blank()
                list_no = 0
            list_kind = kind
            list_no += 1
            marker = f"{list_no}." if numbered else "-"
            pad = " " * (len(marker) + 1)
            body = inline(el, br="  \n" + pad)
            lines.append(f"{marker} {body}")
            continue

        if list_kind:
            lines.append("")
            list_kind = None

        if is_quote(p, el):
            lines.append("> " + inline(el).replace("  \n", "  \n> "))
        else:
            lines.append(text_md)
        lines.append("")

    return files


def main():
    document = docx.Document(SRC)
    files = convert(document)
    for name, lines in files.items():
        text = "\n".join(lines)
        text = re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"
        with open(os.path.join(HERE, name), "w", encoding="utf-8") as f:
            f.write(text)
        print(f"wrote {name} ({len(text.splitlines())} lines)")


if __name__ == "__main__":
    main()
