"""Render PROJECT_OVERVIEW.md, TUTORIAL_OPEN_LOOP.md and COMMISSIONING.md to TUTORIAL_OPEN_LOOP.pdf.

Regenerate the markdown from the Word master first: python3 docx_to_md.py.

Markdown -> self-contained HTML -> headless Chrome -> A4 PDF, which is the same
pipeline the original PDF came from (its metadata reads Creator: Chromium).

No third-party Python packages: the markdown subset used by the tutorial
(headings, paragraphs, fenced code, tables, lists, block quotes, rules and the
inline bold/code/link forms) is handled here directly.
"""

import html
import pathlib
import os
import re
import subprocess
import sys
import tempfile

SOURCES = ["PROJECT_OVERVIEW.md", "TUTORIAL_OPEN_LOOP.md", "COMMISSIONING.md"]
OUT = "TUTORIAL_OPEN_LOOP.pdf"
TITLE = "KUKA cell open-loop tutorial"
FIG_DIR = "figures"

CHROME_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
]

CSS = """
@page { size: A4; margin: 18mm 16mm 20mm 16mm; }
* { box-sizing: border-box; }
body {
  font-family: "Segoe UI", Calibri, Arial, sans-serif;
  font-size: 10.5pt; line-height: 1.5; color: #1a1a1a; margin: 0;
  -webkit-print-color-adjust: exact; print-color-adjust: exact;
}
h1, h2, h3 { color: #1f3a5f; line-height: 1.25; break-after: avoid; }
h1 { font-size: 21pt; margin: 0 0 .5em; border-bottom: 2px solid #1f3a5f; padding-bottom: .25em; }
h2 { font-size: 15pt; margin: 1.5em 0 .5em; border-bottom: 1px solid #c9d4e2; padding-bottom: .18em; }
h3 { font-size: 12pt; margin: 1.2em 0 .4em; }
p { margin: .55em 0; orphans: 2; widows: 2; }
a { color: #14508c; text-decoration: none; word-break: break-word; }
code {
  font-family: Consolas, "Courier New", monospace; font-size: .88em;
  background: #f0f2f5; border: 1px solid #e0e4ea; border-radius: 3px;
  padding: .05em .3em; word-break: break-word;
}
pre {
  background: #f6f7f9; border: 1px solid #dde2e8; border-left: 3px solid #1f3a5f;
  border-radius: 3px; padding: .7em .9em; margin: .7em 0;
  font-family: Consolas, "Courier New", monospace; font-size: 9pt; line-height: 1.45;
  white-space: pre-wrap; word-break: break-word; break-inside: avoid;
}
pre code { background: none; border: 0; padding: 0; font-size: inherit; }
blockquote {
  margin: .8em 0; padding: .5em .9em; background: #fdf6e3;
  border-left: 4px solid #d8a800; break-inside: avoid;
}
blockquote p { margin: .25em 0; }
table {
  border-collapse: collapse; width: 100%; margin: .8em 0;
  font-size: 9.5pt; table-layout: auto;
}
th, td { border: 1px solid #c3ccd8; padding: .38em .55em; text-align: left; vertical-align: top; }
th { background: #1f3a5f; color: #fff; font-weight: 600; }
tr:nth-child(even) td { background: #f5f7fa; }
tr { break-inside: avoid; }
ul, ol { margin: .5em 0; padding-left: 1.6em; }
li { margin: .22em 0; }
hr { border: 0; border-top: 1px solid #d5dbe3; margin: 1.4em 0; }
.figure { text-align: center; margin: 1em 0; break-inside: avoid; }
.figure img { max-width: 100%; max-height: 23cm; height: auto; }
.caption { font-size: 9pt; color: #1F3A5F; font-style: italic; text-align: center; margin-top: -4px; }
.docbreak { break-before: page; }
mark { background: #ffe680; color: inherit; padding: 0 .15em; border-radius: 2px; }
code mark, mark code { background: #ffe680; }
"""


# --------------------------------------------------------------------------- inline

def slugify(text):
    """GitHub-style heading anchor, so the Contents links resolve in the PDF."""
    s = re.sub(r"`|\*\*|\*", "", text).strip().lower()
    s = re.sub(r"[^\w\s-]", "", s)
    return re.sub(r"[\s_]+", "-", s)


def inline(text):
    """Apply the inline markdown forms, HTML-escaping everything else."""
    spans = []

    def stash(m):
        spans.append(m.group(1))
        return f"\x00{len(spans) - 1}\x00"

    text = re.sub(r"`([^`]+)`", stash, text)          # protect code spans
    text = html.escape(text, quote=False)

    # **bold** before *italic*, or the bold markers are split into italics.
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"\*([^*\s][^*]*)\*", r"<em>\1</em>", text)
    # [label](target) then bare <https://...> autolinks
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', text)
    text = re.sub(r"&lt;(https?://[^&\s]+)&gt;", r'<a href="\1">\1</a>', text)

    # Markdown backslash escapes, e.g. FIXED\* meaning a literal asterisk.
    # Done before the code spans come back, so code content stays literal.
    text = re.sub(r"\\([\\`*_{}\[\]()#+\-.!|])", r"\1", text)

    text = re.sub(
        r"\x00(\d+)\x00",
        lambda m: f"<code>{html.escape(spans[int(m.group(1))], quote=False)}</code>",
        text,
    )
    # Line breaks written by docx_to_md.py inside table cells.
    text = text.replace("&lt;br&gt;", "<br>")
    # Make open-item placeholders stand out, as they do in the Word file.
    for marker in ("[FILL IN]", "[TO BE PROVIDED]"):
        text = text.replace(marker, f'<mark>{marker}</mark>')
    return text


# --------------------------------------------------------------------------- blocks

def starts_block(line):
    """True if this line begins a new block, so a paragraph/list item ends here.

    The heading test requires a space after the hashes: a line such as
    "#25)." is a cross-reference continuing the previous block, not a heading.
    """
    s = line.strip()
    return (not s
            or s.startswith(("|", ">", "```"))
            or bool(re.match(r"^#{1,6}\s", s))
            or bool(re.match(r"^(-{3,}|\*{3,}|_{3,})$", s))
            or bool(re.match(r"^\s*(\d+\.|[-*+])\s+", line)))


def is_separator_row(cells):
    # One dash is enough: ":-:" is a valid centre-aligned separator cell.
    return cells and all(re.match(r"^:?-+:?$", c) for c in cells if c)


def split_row(line):
    """Split a table row on unescaped pipes, then unescape the literal ones.

    Cells such as `--on-failure raise\\|continue` escape their pipe so it is not
    read as a column separator.
    """
    cells = re.split(r"(?<!\\)\|", line.strip().strip("|"))
    return [c.strip().replace("\\|", "|") for c in cells]


def render_table(block):
    rows = [split_row(l) for l in block]
    aligns = []
    if len(rows) > 1 and is_separator_row(rows[1]):
        for c in rows[1]:
            left, right = c.startswith(":"), c.endswith(":")
            aligns.append("center" if left and right else "right" if right else "left")
        header, body = rows[0], rows[2:]
    else:
        header, body = rows[0], rows[1:]

    def style(j):
        a = aligns[j] if j < len(aligns) else "left"
        return "" if a == "left" else f' style="text-align:{a}"'

    out = ["<table>", "<thead><tr>"]
    out += [f"<th{style(j)}>{inline(c)}</th>" for j, c in enumerate(header)]
    out.append("</tr></thead><tbody>")
    for row in body:
        out.append("<tr>")
        out += [f"<td{style(j)}>{inline(c)}</td>" for j, c in enumerate(row)]
        out.append("</tr>")
    out.append("</tbody></table>")
    return "\n".join(out)


def render_list(items):
    """items: list of (depth, ordered, text). Emits properly nested lists."""
    out, stack = [], []
    for depth, ordered, text in items:
        while stack and stack[-1][0] > depth:
            out.append("</ol>" if stack.pop()[1] else "</ul>")
        if not stack or stack[-1][0] < depth:
            out.append("<ol>" if ordered else "<ul>")
            stack.append((depth, ordered))
        out.append(f"<li>{inline(text)}</li>")
    while stack:
        out.append("</ol>" if stack.pop()[1] else "</ul>")
    return "\n".join(out)


def convert(md, fig_stem=None):
    lines = md.split("\n")
    out, i, n = [], 0, len(lines)
    fig_no = 0

    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
        elif re.match(r"^!\[[^\]]*\]\([^)]+\)$", stripped):
            # ![alt](figures/x.png), optionally followed by an italic "*Figure N: ...*" line
            src = re.match(r"^!\[[^\]]*\]\(([^)]+)\)$", stripped).group(1)
            url = pathlib.Path(os.path.abspath(src)).as_uri()
            i += 1
            j = i
            while j < n and not lines[j].strip():
                j += 1
            cap = re.match(r"^\*(Figure \d+:.*)\*$", lines[j].strip()) if j < n else None
            out.append(f'<p class="figure"><img src="{url}" alt="figure"></p>')
            if cap:
                out.append(f'<p class="caption">{inline(cap.group(1))}</p>')
                i = j + 1
        elif stripped.startswith("```"):
            is_mermaid = stripped.startswith("```mermaid")
            i += 1
            code = []
            while i < n and not lines[i].strip().startswith("```"):
                code.append(lines[i])
                i += 1
            i += 1
            if is_mermaid and fig_stem:
                # Chrome cannot render Mermaid offline: use render_figures.py output.
                fig_no += 1
                fig = os.path.abspath(
                    os.path.join(FIG_DIR, f"{fig_stem}_fig{fig_no}.png"))
                if not os.path.isfile(fig):
                    sys.exit(f"Missing {fig}. Run render_figures.py first.")
                url = "file:///" + fig.replace("\\", "/")
                out.append(f'<p class="figure"><img src="{url}" alt="diagram"></p>')
            else:
                body = html.escape("\n".join(code), quote=False)
                out.append(f"<pre><code>{body}</code></pre>")
        elif re.match(r"^(-{3,}|\*{3,}|_{3,})$", stripped):
            out.append("<hr>")
            i += 1
        elif re.match(r"^#{1,6}\s", stripped):
            m = re.match(r"^(#{1,6})\s+(.*)$", stripped)
            lvl = min(len(m.group(1)), 3)
            text = m.group(2).strip()
            out.append(f'<h{lvl} id="{slugify(text)}">{inline(text)}</h{lvl}>')
            i += 1
        elif stripped.startswith("|"):
            block = []
            while i < n and lines[i].strip().startswith("|"):
                block.append(lines[i])
                i += 1
            out.append(render_table(block))
        elif stripped.startswith(">"):
            quote = []
            while i < n and lines[i].strip().startswith(">"):
                quote.append(re.sub(r"^\s*>\s?", "", lines[i]))
                i += 1
            out.append(f"<blockquote>{convert(chr(10).join(quote))}</blockquote>")
        elif re.match(r"^\s*(\d+\.|[-*+])\s+", line):
            items = []
            while i < n and re.match(r"^\s*(\d+\.|[-*+])\s+", lines[i]):
                m = re.match(r"^(\s*)(\d+\.|[-*+])\s+(.*)$", lines[i])
                indent, marker, text = m.group(1), m.group(2), m.group(3)
                prev_raw = lines[i]
                i += 1
                # continuation lines of the same bullet; a markdown hard break (line
                # ending in two spaces) is kept as a line break
                while (i < n and not starts_block(lines[i])
                       and len(lines[i]) - len(lines[i].lstrip()) > len(indent)):
                    text = text.rstrip() + ("<br>" if prev_raw.endswith("  ") else " ") + lines[i].strip()
                    prev_raw = lines[i]
                    i += 1
                items.append((len(indent) // 2, marker[0].isdigit(), text))
            out.append(render_list(items))
        else:
            start = i
            para = []
            while i < n and not starts_block(lines[i]):
                para.append(lines[i].strip())
                i += 1
            if i == start:          # never leave the index unmoved: that hangs
                para.append(lines[i].strip())
                i += 1
            if para:
                out.append(f"<p>{inline(' '.join(para))}</p>")

    return "\n".join(out)


# --------------------------------------------------------------------------- driver

def find_chrome():
    for path in CHROME_CANDIDATES:
        if os.path.isfile(path):
            return path
    sys.exit("No Chrome or Edge found for PDF rendering.")


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    os.chdir(here)

    bodies = []
    for doc_no, src in enumerate(SOURCES):
        path = os.path.join(here, src)
        if not os.path.isfile(path):
            sys.exit(f"Missing source document: {path}")
        with open(path, encoding="utf-8") as f:
            body = convert(f.read(), os.path.splitext(src)[0])
        if doc_no:                                # each document starts a new page
            body = '<div class="docbreak"></div>\n' + body
        bodies.append(body)

    page = (
        '<meta charset="utf-8">\n'
        f"<title>{html.escape(TITLE)}</title>\n"
        f"<style>{CSS}</style>\n"
        + "\n".join(bodies) + "\n"
    )

    html_path = os.path.join(tempfile.gettempdir(), "tutorial_open_loop_render.html")
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(page)

    out_path = os.path.join(here, OUT)
    chrome = find_chrome()
    profile = tempfile.mkdtemp(prefix="chrome_pdf_")

    cmd = [
        chrome,
        "--headless=new",
        "--disable-gpu",
        "--no-sandbox",
        "--no-first-run",
        "--no-pdf-header-footer",
        "--run-all-compositor-stages-before-draw",
        "--virtual-time-budget=10000",
        f"--user-data-dir={profile}",
        f"--print-to-pdf={out_path}",
        pathlib.Path(html_path).as_uri(),
    ]
    # Discard Chrome's output rather than capture it: its renderer children
    # inherit the pipe and keep it open after the parent exits, which makes a
    # capturing subprocess.run block until the timeout even on success.
    try:
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=300)
    except subprocess.TimeoutExpired:
        if not os.path.isfile(out_path):
            sys.exit("Chrome timed out without producing a PDF.")
    if not os.path.isfile(out_path):
        sys.exit("Chrome did not produce a PDF.")

    print(f"HTML : {html_path}")
    print(f"PDF  : {out_path}  ({os.path.getsize(out_path):,} bytes)")


if __name__ == "__main__":
    main()
