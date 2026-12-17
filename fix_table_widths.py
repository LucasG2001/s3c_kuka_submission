"""Make the DOCX tables manually resizable in Word, in place.

Word only lets you drag column borders when the table uses a *fixed* layout.
python-docx wrote the tables with autofit, so Word recomputes the widths from the
cell contents and ignores any manual resizing.

This script edits the existing .docx in place (it does NOT regenerate it from the
markdown, so manual edits made in Word are preserved). For every table it:
  * keeps the column widths that are already stored in w:tblGrid, so the tables
    look the same as before;
  * sets w:tblLayout to "fixed";
  * pins w:tblW to the grid total;
  * writes a matching w:tcW on every cell (Word needs both).
"""

import shutil
import sys

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

DOC = "TUTORIAL_OPEN_LOOP_editable.docx"


def set_fixed_layout(tbl):
    tblPr = tbl.tblPr
    layout = tblPr.find(qn("w:tblLayout"))
    if layout is None:
        layout = OxmlElement("w:tblLayout")
        tblPr.append(layout)
    layout.set(qn("w:type"), "fixed")


def set_table_width(tbl, total_twips):
    tblPr = tbl.tblPr
    tblW = tblPr.find(qn("w:tblW"))
    if tblW is None:
        tblW = OxmlElement("w:tblW")
        tblPr.append(tblW)
    tblW.set(qn("w:w"), str(total_twips))
    tblW.set(qn("w:type"), "dxa")


def grid_widths(tbl):
    grid = tbl.find(qn("w:tblGrid"))
    return [int(gc.get(qn("w:w"))) for gc in grid.findall(qn("w:gridCol"))]


def set_cell_widths(tbl, widths):
    """Write w:tcW on each cell, honouring horizontal merges (w:gridSpan)."""
    for tr in tbl.findall(qn("w:tr")):
        col = 0
        for tc in tr.findall(qn("w:tc")):
            tcPr = tc.find(qn("w:tcPr"))
            if tcPr is None:
                tcPr = OxmlElement("w:tcPr")
                tc.insert(0, tcPr)
            span_el = tcPr.find(qn("w:gridSpan"))
            span = int(span_el.get(qn("w:val"))) if span_el is not None else 1
            width = sum(widths[col:col + span])
            col += span
            tcW = tcPr.find(qn("w:tcW"))
            if tcW is None:
                tcW = OxmlElement("w:tcW")
                tcPr.append(tcW)
            tcW.set(qn("w:w"), str(width))
            tcW.set(qn("w:type"), "dxa")


def main():
    doc = Document(DOC)
    for i, table in enumerate(doc.tables):
        tbl = table._tbl
        widths = grid_widths(tbl)
        set_fixed_layout(tbl)
        set_table_width(tbl, sum(widths))
        set_cell_widths(tbl, widths)
        print(f"table {i}: {len(widths)} cols, widths {widths} (total {sum(widths)} twips)")
    doc.save(DOC)
    print(f"\nPatched {len(doc.tables)} tables in {DOC}")


if __name__ == "__main__":
    try:
        main()
    except PermissionError:
        sys.exit(f"ERROR: {DOC} is open in Word. Close it and re-run.")
