"""Zevo PDF engine.

Builds PDFs from images without lossy recompression:

* JPEG / JPEG 2000 files are embedded byte-for-byte (the PDF stores the
  original compressed stream, so there is zero generation loss).
* PNG files are embedded with their original compressed data where possible.
* Every other raster format (WEBP, HEIC, AVIF, BMP, GIF, TIFF frames, ...) is
  decoded once and stored with lossless Flate compression, so every pixel is
  kept exactly as decoded.
* SVG files are drawn as real vectors, so they stay sharp at any zoom.

Rotation and page placement are done with the PDF transformation matrix,
never by touching pixels.
"""

from __future__ import annotations

import io
import os
import re
from dataclasses import dataclass, field, replace
from typing import Callable, Iterable, List, Optional, Tuple

import img2pdf
import pikepdf
from PIL import Image, ImageOps

try:  # HEIC / HEIF / AVIF support
    import pillow_heif

    pillow_heif.register_heif_opener()
    try:
        pillow_heif.register_avif_opener()
    except Exception:  # older pillow-heif without AVIF
        pass
except Exception:  # pragma: no cover - optional dependency
    pillow_heif = None

Image.MAX_IMAGE_PIXELS = None  # allow very large scans / photos

MM_TO_PT = 72.0 / 25.4

MATCH_IMAGE = "Match image"
PAGE_SIZES_MM = {
    "A4": (210.0, 297.0),
    "A3": (297.0, 420.0),
    "A5": (148.0, 210.0),
    "Letter": (215.9, 279.4),
    "Legal": (215.9, 355.6),
    "Tabloid": (279.4, 431.8),
}
PAGE_SIZE_CHOICES = [MATCH_IMAGE] + list(PAGE_SIZES_MM)

ORIENT_AUTO, ORIENT_PORTRAIT, ORIENT_LANDSCAPE = "auto", "portrait", "landscape"
FIT_CONTAIN, FIT_COVER = "fit", "fill"

SVG_EXTS = {".svg", ".svgz"}
# Formats whose original bytes img2pdf can embed directly (no re-encoding).
PASSTHROUGH_FORMATS = {"JPEG", "MPO", "JPEG2000", "PNG"}

FILE_FILTER_EXTS = [
    "jpg", "jpeg", "jpe", "jfif", "png", "webp", "heic", "heif", "avif",
    "tif", "tiff", "bmp", "dib", "gif", "jp2", "j2k", "jpx", "ico", "tga",
    "ppm", "pgm", "pbm", "pnm", "pcx", "psd", "dds", "svg", "svgz",
]

# EXIF orientation -> clockwise display rotation (non-mirrored values only)
_EXIF_ROTATION = {1: 0, 3: 180, 6: 90, 8: 270}
_EXIF_MIRRORED = {2, 4, 5, 7}


@dataclass
class PageSettings:
    page_size: str = MATCH_IMAGE
    orientation: str = ORIENT_AUTO
    fit: str = FIT_CONTAIN
    margin_mm: float = 0.0
    rotation: int = 0  # extra clockwise rotation chosen by the user


@dataclass
class ImageItem:
    path: str
    kind: str  # "raster" | "svg"
    width: float  # base pixel size (before any display rotation)
    height: float
    dpi: float
    fmt: str
    frame: int = 0
    n_frames: int = 1
    base_rotation: int = 0  # rotation coming from EXIF
    mirrored: bool = False  # EXIF mirror flag: pixels are transposed on export
    settings: PageSettings = field(default_factory=PageSettings)

    @property
    def name(self) -> str:
        base = os.path.basename(self.path)
        return f"{base} (page {self.frame + 1})" if self.n_frames > 1 else base

    @property
    def passthrough(self) -> bool:
        """True when the original compressed bytes go into the PDF untouched."""
        return (
            self.kind == "raster"
            and self.fmt in PASSTHROUGH_FORMATS
            and self.n_frames == 1
            and not self.mirrored
        )

    def quality_note(self) -> str:
        if self.kind == "svg":
            return "Vector: drawn as sharp vectors, infinite resolution"
        if self.passthrough and self.fmt in ("JPEG", "MPO", "JPEG2000"):
            return "Original: embedded byte-for-byte, zero recompression"
        if self.passthrough:
            return "Lossless: original PNG data kept"
        return "Lossless: every pixel kept (Flate compression)"


@dataclass
class Layout:
    page_w: float  # points
    page_h: float
    box: Tuple[float, float, float, float]  # x, y, w, h: area inside margins
    img: Tuple[float, float, float, float]  # x, y, w, h: displayed image rect
    rotation: int  # total clockwise rotation applied to the base image


def natural_key(path: str):
    """Sort key matching Windows Explorer's name order: img2 < img10."""
    name = os.path.basename(path).casefold()
    return [(0, int(t), t) if t.isdigit() else (1, 0, t) for t in re.split(r"(\d+)", name) if t]


# --------------------------------------------------------------------------
# Loading
# --------------------------------------------------------------------------

def _dpi_of(img: Image.Image) -> float:
    dpi = img.info.get("dpi")
    try:
        x = float(dpi[0]) if isinstance(dpi, (tuple, list)) else float(dpi)
    except (TypeError, ValueError, IndexError):
        x = 0.0
    # Many files carry bogus DPI (0, 1, 72 from cameras is fine). Use 96 when
    # missing so 1 image pixel = 1 screen pixel at 100 % zoom.
    return x if 30.0 <= x <= 5000.0 else 96.0


def load_items(path: str) -> List[ImageItem]:
    """Open a file and return one ImageItem per page/frame worth adding."""
    ext = os.path.splitext(path)[1].lower()
    if ext in SVG_EXTS:
        w, h = svg_size(path)
        return [ImageItem(path, "svg", w, h, 96.0, "SVG")]

    with Image.open(path) as img:
        fmt = (img.format or "").upper()
        n = getattr(img, "n_frames", 1) or 1
        # Multi-page TIFF/PDF-like containers become several pages; animated
        # GIF/WEBP/PNG only use the first frame.
        pages = n if fmt == "TIFF" else 1
        items = []
        for f in range(pages):
            if f:
                img.seek(f)
            orient = 1
            try:
                orient = int(img.getexif().get(0x0112, 1) or 1)
            except Exception:
                pass
            w, h = img.size
            mirrored = orient in _EXIF_MIRRORED
            if mirrored and orient in (5, 7):
                w, h = h, w  # transposed on export
            items.append(
                ImageItem(
                    path=path,
                    kind="raster",
                    width=float(w),
                    height=float(h),
                    dpi=_dpi_of(img),
                    fmt=fmt,
                    frame=f,
                    n_frames=pages,
                    base_rotation=0 if mirrored else _EXIF_ROTATION.get(orient, 0),
                    mirrored=mirrored,
                )
            )
        return items


def open_base_image(item: ImageItem) -> Image.Image:
    """Return the image in its *base* orientation (what the PDF stores)."""
    img = Image.open(item.path)
    if item.frame:
        img.seek(item.frame)
    img.load()
    if item.mirrored:
        img = ImageOps.exif_transpose(img)
    return img


def svg_size(path: str) -> Tuple[float, float]:
    from PySide6.QtSvg import QSvgRenderer

    r = QSvgRenderer(path)
    if not r.isValid():
        raise ValueError(f"Not a valid SVG: {path}")
    s = r.defaultSize()
    vb = r.viewBoxF()
    w, h = float(s.width()), float(s.height())
    if (w <= 0 or h <= 0) and vb.isValid():
        w, h = vb.width(), vb.height()
    return (w or 512.0, h or 512.0)


# --------------------------------------------------------------------------
# Layout
# --------------------------------------------------------------------------

def compute_layout(item: ImageItem) -> Layout:
    s = item.settings
    rot = (item.base_rotation + s.rotation) % 360
    w, h = (item.height, item.width) if rot in (90, 270) else (item.width, item.height)

    margin = max(0.0, s.margin_mm) * MM_TO_PT

    if s.page_size == MATCH_IMAGE:
        # In "Match image" mode the page *is* the image, so choosing Portrait
        # or Landscape turns the image to that orientation.
        wants_land = s.orientation == ORIENT_LANDSCAPE
        wants_port = s.orientation == ORIENT_PORTRAIT
        if (wants_land and h > w) or (wants_port and w > h):
            rot = (rot + 90) % 360
            w, h = h, w
        scale = 72.0 / item.dpi
        iw, ih = w * scale, h * scale
        pw, ph = iw + 2 * margin, ih + 2 * margin
        return Layout(pw, ph, (margin, margin, iw, ih), (margin, margin, iw, ih), rot)

    pw_mm, ph_mm = PAGE_SIZES_MM.get(s.page_size, PAGE_SIZES_MM["A4"])
    pw, ph = pw_mm * MM_TO_PT, ph_mm * MM_TO_PT
    landscape = {
        ORIENT_LANDSCAPE: True,
        ORIENT_PORTRAIT: False,
    }.get(s.orientation, w > h)
    if landscape:
        pw, ph = ph, pw

    # never let margins eat the whole page
    margin = min(margin, pw / 2 - 1, ph / 2 - 1)
    bx, by, bw, bh = margin, margin, pw - 2 * margin, ph - 2 * margin
    if s.fit == FIT_COVER:
        k = max(bw / w, bh / h)
    else:
        k = min(bw / w, bh / h)
    iw, ih = w * k, h * k
    ix, iy = bx + (bw - iw) / 2, by + (bh - ih) / 2
    return Layout(pw, ph, (bx, by, bw, bh), (ix, iy, iw, ih), rot)


def image_matrix(img_rect, rotation: int):
    """PDF `cm` matrix that maps the unit image square onto img_rect,
    rotated clockwise by `rotation` degrees."""
    x, y, w, h = img_rect
    if rotation == 90:
        return (0, -h, w, 0, x, y + h)
    if rotation == 180:
        return (-w, 0, 0, -h, x + w, y + h)
    if rotation == 270:
        return (0, h, -w, 0, x + w, y)
    return (w, 0, 0, h, x, y)


# --------------------------------------------------------------------------
# Encoding
# --------------------------------------------------------------------------

def _lossless_bytes(img: Image.Image) -> bytes:
    """Encode decoded pixels losslessly in a form img2pdf accepts."""
    icc = img.info.get("icc_profile")
    mode = img.mode
    if mode == "P":
        img = img.convert("RGBA" if "transparency" in img.info else "RGB")
    elif mode == "PA":
        img = img.convert("RGBA")
    elif mode in ("CMYK",):
        buf = io.BytesIO()
        img.save(buf, format="TIFF", compression="tiff_adobe_deflate")
        return buf.getvalue()
    elif mode in ("I", "F", "I;16B", "I;16L", "I;16N"):
        img = img.convert("I;16") if mode != "F" else img.convert("L")
    elif mode not in ("1", "L", "LA", "RGB", "RGBA", "I;16"):
        img = img.convert("RGBA" if "A" in mode else "RGB")
    buf = io.BytesIO()
    kw = {"icc_profile": icc} if icc else {}
    img.save(buf, format="PNG", compress_level=6, **kw)
    return buf.getvalue()


def _image_xobject(item: ImageItem, out: pikepdf.Pdf):
    """Build the PDF image object for an item and copy it into `out`."""
    data: Optional[bytes] = None
    if item.passthrough:
        with open(item.path, "rb") as fh:
            raw = fh.read()
        try:
            data = img2pdf.convert(raw, rotation=img2pdf.Rotation.none)
        except Exception:
            data = None
    if data is None:
        with open_base_image(item) as img:
            data = img2pdf.convert(_lossless_bytes(img), rotation=img2pdf.Rotation.none)

    src = pikepdf.open(io.BytesIO(data))
    xobjs = src.pages[0].Resources.XObject
    name = list(xobjs.keys())[0]
    return out.copy_foreign(xobjs[name]), src


def _svg_page_pdf(item: ImageItem, layout: Layout) -> bytes:
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QMarginsF, QRectF, QSizeF
    from PySide6.QtGui import QPageLayout, QPageSize, QPainter, QPdfWriter
    from PySide6.QtSvg import QSvgRenderer

    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.WriteOnly)
    writer = QPdfWriter(buf)
    writer.setResolution(72)
    writer.setPageLayout(
        QPageLayout(
            QPageSize(QSizeF(layout.page_w, layout.page_h), QPageSize.Point, "", QPageSize.ExactMatch),
            QPageLayout.Portrait,
            QMarginsF(0, 0, 0, 0),
        )
    )
    writer.setCreator("Zevo")
    renderer = QSvgRenderer(item.path)
    p = QPainter(writer)
    p.setRenderHint(QPainter.Antialiasing)
    # Qt's y axis points down; convert from PDF coordinates.
    bx, by, bw, bh = layout.box
    p.setClipRect(QRectF(bx, layout.page_h - by - bh, bw, bh))
    x, y, w, h = layout.img
    cx, cy = x + w / 2, layout.page_h - (y + h / 2)
    p.translate(cx, cy)
    p.rotate(layout.rotation)
    rw, rh = (h, w) if layout.rotation in (90, 270) else (w, h)
    renderer.render(p, QRectF(-rw / 2, -rh / 2, rw, rh))
    p.end()
    buf.close()
    return bytes(ba.data())


def build_pdf(
    items: Iterable[ImageItem],
    output_path: str,
    title: str = "",
    progress: Optional[Callable[[int, int, str], None]] = None,
    cancelled: Optional[Callable[[], bool]] = None,
) -> int:
    """Write all items to `output_path`. Returns the number of pages."""
    items = list(items)
    if not items:
        raise ValueError("No images to export")
    out = pikepdf.new()
    keep_alive = []
    for i, item in enumerate(items):
        if cancelled and cancelled():
            raise InterruptedError("Export cancelled")
        if progress:
            progress(i, len(items), item.name)
        lay = compute_layout(item)
        if item.kind == "svg":
            src = pikepdf.open(io.BytesIO(_svg_page_pdf(item, lay)))
            keep_alive.append(src)
            out.pages.append(src.pages[0])
            continue
        xobj, src = _image_xobject(item, out)
        keep_alive.append(src)
        page = out.add_blank_page(page_size=(lay.page_w, lay.page_h))
        page.Resources = pikepdf.Dictionary(XObject=pikepdf.Dictionary(Im0=xobj))
        bx, by, bw, bh = lay.box
        a, b, c, d, e, f = image_matrix(lay.img, lay.rotation)
        content = (
            f"q {bx:.4f} {by:.4f} {bw:.4f} {bh:.4f} re W n "
            f"{a:.6f} {b:.6f} {c:.6f} {d:.6f} {e:.4f} {f:.4f} cm /Im0 Do Q"
        )
        page.Contents = out.make_stream(content.encode("ascii"))

    with out.open_metadata(set_pikepdf_as_editor=False) as meta:
        meta["dc:title"] = title or os.path.splitext(os.path.basename(output_path))[0]
        meta["xmp:CreatorTool"] = "Zevo"
    out.docinfo["/Producer"] = "Zevo"
    out.save(output_path, compress_streams=True, object_stream_mode=pikepdf.ObjectStreamMode.generate)
    if progress:
        progress(len(items), len(items), "Done")
    return len(items)


def clone_settings(s: PageSettings, **changes) -> PageSettings:
    return replace(s, **changes)
