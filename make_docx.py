"""Build the Word deliverable from the markdown sources.

Combines the project overview and the operator tutorial into one document, with
the figures under figures/ embedded as pictures (Mermaid blocks, if any, need
render_figures.py first).

Note: TUTORIAL_OPEN_LOOP_editable.docx is now edited by hand in Word and is the master;
the markdown sources are regenerated from it with docx_to_md.py. Running this script
overwrites the hand-edited Word file, so only use it to rebuild from scratch.
"""

import os
import re

from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
FIG_DIR = os.path.join(HERE, "figures")

# Source documents, in the order they appear in the Word file.
SOURCES = ["PROJECT_OVERVIEW.md", "TUTORIAL_OPEN_LOOP.md", "COMMISSIONING.md"]
OUT = "TUTORIAL_OPEN_LOOP_editable.docx"

# Tables use a fixed layout so Word allows dragging column borders.
TABLE_WIDTH_IN = 6.5   # usable width between the page margins
MIN_COL_IN = 0.6       # every column keeps at least this much
MAX_FIG_H_IN = 8.4     # keep a figure from spilling onto a second page

doc = Document()

# Base style
style = doc.styles["Normal"]
style.font.name = "Calibri"
style.font.size = Pt(11)

for lvl, size, bold in [(1, 20, True), (2, 16, True), (3, 13, True)]:
    hstyle = doc.styles[f"Heading {lvl}"]
    hstyle.font.size = Pt(size)
    hstyle.font.bold = bold
    hstyle.font.color.rgb = RGBColor(0x1F, 0x3A, 0x5F)

# Placeholder markers: highlighted yellow in Word so open items are obvious.
PLACEHOLDERS = ("[FILL IN]", "[TO BE PROVIDED]")


# **bold** must be tried before *italic*, or the bold markers split into italics.
TOKEN_RE = re.compile(r"(\*\*.+?\*\*|\*[^*\s][^*]*\*|`[^`]+`)")
# Markdown backslash escapes, e.g. FIXED\* meaning a literal asterisk.
ESCAPE_RE = re.compile(r"\\([\\`*_{}\[\]()#+\-.!|])")


def unescape_md(text):
    return ESCAPE_RE.sub(r"\1", text)


def add_runs_with_formatting(paragraph, text, bold=False, italic=False):
    """Handle **bold**, *italic*, `code`, and [FILL IN] highlighting.

    Recurses into bold and italic spans so nested markers (e.g. `code` inside
    **bold**) keep both, instead of emitting one of them literally.
    """
    for part in TOKEN_RE.split(text):
        if not part:
            continue
        is_fill = any(marker in part for marker in PLACEHOLDERS)
        if part.startswith("**") and part.endswith("**") and len(part) > 4:
            add_runs_with_formatting(paragraph, part[2:-2], True, italic)
        elif part.startswith("*") and part.endswith("*") and len(part) > 2:
            add_runs_with_formatting(paragraph, part[1:-1], bold, True)
        elif part.startswith("`") and part.endswith("`"):
            run = paragraph.add_run(part[1:-1])
            run.font.name = "Consolas"
            run.font.size = Pt(10)
            run.bold = bold
            run.italic = italic
            if is_fill:
                run.font.highlight_color = 7  # yellow
        else:
            run = paragraph.add_run(unescape_md(part))
            run.bold = bold
            run.italic = italic
            if is_fill:
                run.font.highlight_color = 7


def strip_md_links(text):
    # [label](#anchor) -> label  (drop markdown anchor links in TOC)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    # <https://example.com> -> https://example.com  (markdown autolink brackets)
    return re.sub(r"<(https?://[^>\s]+)>", r"\1", text)


def parse_table(block_lines):
    rows = []
    for ln in block_lines:
        ln = ln.strip().strip("|")
        # Split on unescaped pipes, then unescape the literal ones.
        cells = [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", ln)]
        rows.append(cells)
    return rows


def is_separator_row(cells):
    return all(re.match(r"^:?-+:?$", c) for c in cells if c != "")


def set_table_fixed_layout(table):
    """Force fixed column widths so Word allows manual column resizing."""
    tbl = table._tbl
    tblPr = tbl.tblPr
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    tblPr.append(layout)


def set_col_widths(table, widths):
    """python-docx requires width to be set on the column AND every cell."""
    for col, width in zip(table.columns, widths):
        col.width = width
    for row in table.rows:
        for cell, width in zip(row.cells, widths):
            cell.width = width


def content_weighted_widths(rows, ncols, total=TABLE_WIDTH_IN, min_col=MIN_COL_IN):
    """Split `total` inches across columns by average content length.

    Fixed layout means Word no longer sizes columns to their contents, so
    approximate that here instead of giving every column the same width.
    """
    weights = []
    for j in range(ncols):
        lengths = [len(row[j]) for row in rows if j < len(row)]
        weights.append(max(sum(lengths) / len(lengths), 1.0) if lengths else 1.0)

    # Compress the spread so one long column can't starve the others.
    weights = [w ** 0.5 for w in weights]

    free = total - min_col * ncols
    if free <= 0:
        return [Inches(total / ncols)] * ncols
    scale = free / sum(weights)
    return [Inches(min_col + w * scale) for w in weights]


def add_table(rows):
    rows = [r for r in rows if not is_separator_row(r)]
    if not rows:
        return
    ncols = len(rows[0])
    table = doc.add_table(rows=0, cols=ncols)
    table.style = "Light Grid Accent 1"
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    table.autofit = False
    for i, row in enumerate(rows):
        cells = table.add_row().cells
        for j in range(ncols):
            text = row[j] if j < len(row) else ""
            text = strip_md_links(text).replace("<br>", "\n")
            para = cells[j].paragraphs[0]
            add_runs_with_formatting(para, text)
            if i == 0:
                for run in para.runs:
                    run.bold = True
    set_table_fixed_layout(table)
    set_col_widths(table, content_weighted_widths(rows, ncols))
    doc.add_paragraph()


def add_figure(fig_path):
    """Insert a rendered diagram, scaled to fit the page."""
    with Image.open(fig_path) as im:
        w_px, h_px = im.size
    w_in = TABLE_WIDTH_IN
    h_in = w_in * h_px / w_px
    if h_in > MAX_FIG_H_IN:                   # tall diagram: fit the height instead
        h_in = MAX_FIG_H_IN
        w_in = h_in * w_px / h_px
    para = doc.add_paragraph()
    para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    para.add_run().add_picture(fig_path, width=Inches(w_in))


def add_code_block(code_lines):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Inches(0.3)
    shading = OxmlElement("w:shd")
    shading.set(qn("w:fill"), "F2F2F2")
    p._p.get_or_add_pPr().append(shading)
    text = "".join(code_lines)
    run = p.add_run(text.rstrip("\n"))
    run.font.name = "Consolas"
    run.font.size = Pt(9.5)


def convert(lines, fig_stem):
  """Append one markdown document to `doc`. fig_stem names its rendered figures."""
  fig_no = 0
  i = 0
  n = len(lines)
  while i < n:
    line = lines[i].rstrip("\n")

    if line.strip() == "---":
        i += 1
        continue

    # ![alt](figures/x.png), optionally followed by an italic "*Figure N: ...*" caption line
    # (the form docx_to_md.py writes).
    m_img = re.match(r"^!\[([^\]]*)\]\(([^)]+)\)\s*$", line)
    if m_img:
        add_figure(os.path.join(HERE, m_img.group(2)))
        i += 1
        j = i
        while j < n and not lines[j].strip():
            j += 1
        m_cap = re.match(r"^\*(Figure \d+:.*)\*\s*$", lines[j].strip()) if j < n else None
        if m_cap:
            add_runs_with_formatting(doc.add_paragraph(style="Caption"), m_cap.group(1))
            i = j + 1
        continue

    if line.startswith("```"):
        fence = line.strip()
        i += 1
        code_lines = []
        while i < n and not lines[i].startswith("```"):
            code_lines.append(lines[i])
            i += 1
        i += 1  # skip closing ```
        if fence.startswith("```mermaid"):
            # Word cannot render Mermaid: insert the PNG from render_figures.py.
            fig_no += 1
            fig = os.path.join(FIG_DIR, f"{fig_stem}_fig{fig_no}.png")
            if os.path.isfile(fig):
                add_figure(fig)
            else:
                raise SystemExit(
                    f"Missing {fig}. Run render_figures.py before make_docx.py."
                )
        else:
            add_code_block(code_lines)
        continue

    m = re.match(r"^(#{1,6})\s+(.*)", line)
    if m:
        level = min(len(m.group(1)), 3)
        # Headings carry the Heading style; code/bold runs inside one would fight
        # it, so drop the inline markers rather than render them literally.
        text = re.sub(r"[`*]", "", strip_md_links(m.group(2)))
        doc.add_heading(text, level=level)
        i += 1
        continue

    if line.strip().startswith("|"):
        table_lines = []
        while i < n and lines[i].strip().startswith("|"):
            table_lines.append(lines[i])
            i += 1
        rows = parse_table(table_lines)
        add_table(rows)
        continue

    if re.match(r"^\s*>\s?", line):
        quote_lines = []
        while i < n and re.match(r"^\s*>\s?", lines[i]):
            quote_lines.append(re.sub(r"^\s*>\s?", "", lines[i].rstrip("\n")))
            i += 1
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Inches(0.3)
        add_runs_with_formatting(p, " ".join(quote_lines))
        for run in p.runs:
            run.italic = True
        continue

    m_ol = re.match(r"^(\s*)(\d+)\.\s+(.*)", line)
    m_ul = re.match(r"^(\s*)[-*]\s+(.*)", line)
    if m_ol or m_ul:
        indent = m_ol.group(1) if m_ol else m_ul.group(1)
        text = m_ol.group(3) if m_ol else m_ul.group(2)
        depth = len(indent) // 2
        style_name = "List Number" if m_ol else "List Bullet"
        i += 1
        # A list item may wrap over several indented source lines; join them so a
        # **bold** or `code` span split across the wrap is not emitted literally.
        while i < n:
            nxt = lines[i].rstrip("\n")
            # The heading test needs a space after the hashes, so a line such as
            # "#25)." is treated as a continuation, not as a new heading.
            if (not nxt.strip()
                    or re.match(r"^\s*(\d+\.|[-*])\s+", nxt)
                    or nxt.strip().startswith(("|", ">", "```"))
                    or re.match(r"^#{1,6}\s", nxt.strip())
                    or len(nxt) - len(nxt.lstrip()) <= len(indent)):
                break
            text += " " + nxt.strip()
            i += 1
        p = doc.add_paragraph(style=style_name)
        if depth:
            p.paragraph_format.left_indent = Inches(0.25 * (depth + 1))
        add_runs_with_formatting(p, strip_md_links(text))
        continue

    if line.strip() == "":
        i += 1
        continue

    # Plain paragraph. Markdown hard-wraps a paragraph over several source lines;
    # join them so Word gets one reflowable paragraph instead of one per line.
    para_lines = []
    while i < n:
        nxt = lines[i].rstrip("\n")
        if (not nxt.strip()
                or nxt.strip() == "---"
                or nxt.startswith("```")
                or re.match(r"^#{1,6}\s", nxt.strip())
                or nxt.strip().startswith("|")
                or re.match(r"^\s*>\s?", nxt)
                or re.match(r"^\s*(\d+\.|[-*])\s+", nxt)):
            break
        para_lines.append(nxt.strip())
        i += 1
    p = doc.add_paragraph()
    add_runs_with_formatting(p, strip_md_links(" ".join(para_lines)))


for doc_no, src in enumerate(SOURCES):
    path = os.path.join(HERE, src)
    if not os.path.isfile(path):
        raise SystemExit(f"Missing source document: {path}")
    if doc_no:                                   # each document starts a new page
        doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    with open(path, encoding="utf-8") as f:
        convert(f.readlines(), os.path.splitext(src)[0])
    print(f"  added {src}")

doc.save(os.path.join(HERE, OUT))
print("Wrote", OUT)
