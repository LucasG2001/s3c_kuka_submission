"""Render every ```mermaid block in the source docs to a PNG under figures/.

Word cannot render Mermaid, so the diagrams have to be pictures. This renders them
with headless Chrome + the Mermaid library, crops to the drawing, and reports how
each one will print at 6.5 in wide so an unreadable figure is caught here rather
than in the final document.

Run this whenever a diagram changes, then re-run make_docx.py.
"""

import os
import re
import subprocess
import sys

from PIL import Image, ImageChops

HERE = os.path.dirname(os.path.abspath(__file__))
FIG_DIR = os.path.join(HERE, "figures")
SOURCES = ["PROJECT_OVERVIEW.md", "TUTORIAL_OPEN_LOOP.md"]

CHROME_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
]

SCALE = 2        # device pixel ratio, for crisp text when printed
PAGE_IN = 6.5    # usable page width in Word
MIN_PT = 7.5     # warn below this printed body-text size


def find_chrome():
    for path in CHROME_CANDIDATES:
        if os.path.isfile(path):
            return path
    sys.exit("No Chrome or Edge found to render the diagrams.")


def render(code, out_png, window="1800,2600"):
    html = (
        '<!doctype html><meta charset="utf-8"><body style="background:#fff;margin:0">'
        f'<pre class="mermaid">{code}</pre>'
        '<script src="https://cdn.jsdelivr.net/npm/mermaid@10/dist/mermaid.min.js"></script>'
        "<script>mermaid.initialize({startOnLoad:true,theme:'default',"
        "flowchart:{useMaxWidth:false,htmlLabels:true}});</script></body>"
    )
    tmp_html = os.path.join(os.environ.get("TEMP", HERE), "mermaid_render.html")
    with open(tmp_html, "w", encoding="utf-8") as f:
        f.write(html)

    raw = out_png + ".raw.png"
    subprocess.run([
        find_chrome(), "--headless=new", "--disable-gpu", "--no-sandbox",
        "--hide-scrollbars", f"--force-device-scale-factor={SCALE}",
        "--user-data-dir=" + os.path.join(os.environ.get("TEMP", HERE), "mermaid_profile"),
        f"--window-size={window}", "--virtual-time-budget=20000",
        f"--screenshot={raw}", "file:///" + tmp_html.replace("\\", "/"),
    ], capture_output=True, timeout=180)

    if not os.path.isfile(raw):
        sys.exit(f"Chrome produced no image for {out_png}")

    im = Image.open(raw).convert("RGB")
    bg = im.getpixel((2, 2))
    bbox = ImageChops.difference(im, Image.new("RGB", im.size, bg)).getbbox()
    if bbox is None:
        sys.exit(f"{out_png}: diagram rendered empty (check the Mermaid syntax)")

    clipped = bbox[2] >= im.width - 2 or bbox[3] >= im.height - 2
    pad = 8 * SCALE
    bbox = (max(0, bbox[0] - pad), max(0, bbox[1] - pad),
            min(im.width, bbox[2] + pad), min(im.height, bbox[3] + pad))
    im.crop(bbox).save(out_png)
    os.remove(raw)

    w, h = bbox[2] - bbox[0], bbox[3] - bbox[1]
    tall_in = PAGE_IN * h / w
    pt = 14 / (w / SCALE) * PAGE_IN * 72
    note = ""
    if clipped:
        note = "  *** CLIPPED: raise --window-size ***"
    elif pt < MIN_PT:
        note = f"  *** text would print at {pt:.1f}pt: simplify or split this diagram ***"
    print(f"  {os.path.basename(out_png):28} {w}x{h}px  "
          f"prints {PAGE_IN}x{tall_in:.1f}in  text ~{pt:.1f}pt{note}")
    return note == ""


def main():
    os.makedirs(FIG_DIR, exist_ok=True)
    ok = True
    for src in SOURCES:
        path = os.path.join(HERE, src)
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8") as f:
            blocks = re.findall(r"```mermaid\n(.*?)```", f.read(), re.S)
        if not blocks:
            continue
        stem = os.path.splitext(src)[0]
        print(f"{src}: {len(blocks)} diagram(s)")
        for i, code in enumerate(blocks, 1):
            out = os.path.join(FIG_DIR, f"{stem}_fig{i}.png")
            ok &= render(code, out)
    print("\nAll figures fit." if ok else "\nSome figures need attention (see above).")


if __name__ == "__main__":
    main()
