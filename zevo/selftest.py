"""Built-in self test: `Zevo.exe --selftest [logfile]`.

Creates sample images in every supported family, exports them and checks the
result. Used by CI to prove the packaged .exe has all its codecs bundled.
"""

from __future__ import annotations

import os
import sys
import tempfile
import traceback


def run(log_path: str | None = None) -> int:
    lines = []

    def log(msg):
        lines.append(msg)
        print(msg)

    ok = False
    try:
        from PySide6.QtGui import QGuiApplication

        app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])  # noqa: F841 (needed for SVG)
        import pikepdf
        from PIL import Image, ImageDraw

        from . import engine as E

        d = tempfile.mkdtemp(prefix="zevo-selftest-")
        base = Image.new("RGB", (640, 400), "#57bc7d")
        ImageDraw.Draw(base).rectangle((0, 0, 60, 60), fill="#0f1b29")
        files = {
            "a.jpg": lambda p: base.save(p, quality=95),
            "b.png": lambda p: Image.new("RGBA", (300, 300), (87, 188, 125, 120)).save(p),
            "c.webp": lambda p: base.save(p, lossless=True),
            "d.tiff": lambda p: base.save(p, save_all=True, append_images=[base.rotate(90, expand=True)]),
            "e.bmp": lambda p: base.save(p),
            "f.gif": lambda p: base.save(p),
            "g.heic": lambda p: base.save(p),
        }
        items = []
        for name, make in files.items():
            path = os.path.join(d, name)
            make(path)
            items += E.load_items(path)
            log(f"loaded {name}")
        svg = os.path.join(d, "h.svg")
        with open(svg, "w") as fh:
            fh.write('<svg xmlns="http://www.w3.org/2000/svg" width="200" height="100">'
                     '<rect width="200" height="100" fill="#0f1b29"/></svg>')
        items += E.load_items(svg)
        items[1].settings = E.PageSettings(page_size="A4", orientation="landscape", margin_mm=10)
        items[2].settings = E.PageSettings(page_size="Letter", fit="fill", rotation=90)

        out = os.path.join(d, "out.pdf")
        n = E.build_pdf(items, out)
        pdf = pikepdf.open(out)
        assert len(pdf.pages) == n == len(items), "page count mismatch"
        raw = open(os.path.join(d, "a.jpg"), "rb").read()
        x = pdf.pages[0].Resources.XObject.Im0
        assert x.read_raw_bytes() == raw, "JPEG was re-encoded"
        log(f"exported {n} pages, JPEG passthrough verified")
        ok = True
    except Exception:
        log(traceback.format_exc())
    log("SELFTEST " + ("PASSED" if ok else "FAILED"))
    if log_path:
        with open(log_path, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines))
    return 0 if ok else 1
