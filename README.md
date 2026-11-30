# Zevo

Zevo is a Windows desktop app that turns images in almost any format into very high quality PDFs.

<img src="assets/icon.png" width="96" alt="Zevo icon">

## What it does

- **Any format in:** JPG, PNG, WEBP, HEIC/HEIF, AVIF, TIFF (every page), BMP, GIF, JPEG 2000, ICO, TGA, PSD, PPM, SVG and more.
- **No quality loss:**
  - JPEG and JPEG 2000 files go into the PDF **byte-for-byte**, with no re-encoding at all.
  - PNG keeps its original compressed data.
  - Every other format is decoded once and stored **losslessly** (Flate), so every pixel is kept.
  - SVG is drawn as **real vectors**, so it stays sharp at any zoom.
  - Rotating and placing images uses the PDF's transformation matrix and never touches pixels.
- **Per-page control:**
  - **Page size:** *Match image* (the page is exactly the image, the best fit) or A4, A3, A5, Letter, Legal and Tabloid.
  - **Orientation:** *Auto* follows the image, or force **Portrait** / **Landscape**. In *Match image* mode, forcing an orientation turns the image to match.
  - **Rotate** left or right in 90° steps. Phone photos are auto-rotated from their EXIF data.
  - **Fit whole image** or **Fill page**, plus a margin in mm.
  - **Apply these settings to all pages** in one click.
- Drag and drop files or folders, drag pages to reorder, select several pages to edit them together, and see a live page preview.

Shortcuts: `Ctrl+O` add, `Ctrl+S` export, `Del` remove, `Ctrl+R` / `Ctrl+Shift+R` rotate, `Ctrl+A` select all.

## Download

Open the **Releases** page of this repo and download either:

- `Zevo-Setup-x.y.z.exe`, the installer. It adds Start menu and desktop shortcuts and needs no admin rights.
- `Zevo-Portable.exe`, a single file that runs without installing.

Windows SmartScreen may warn the first time because the app isn't code-signed. Click **More info → Run anyway**.

## Run from source

```bat
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

## Build the .exe yourself

Double-click `build.bat` (needs Python 3.10+). It creates:

- `dist\Zevo\Zevo.exe`, the app folder
- `dist\Zevo-Portable.exe`, the single-file version
- `dist\Zevo-Setup-x.y.z.exe`, the installer, if [Inno Setup 6](https://jrsoftware.org/isdl.php) is installed

GitHub Actions (`.github/workflows/build.yml`) builds and self-tests the same files on every push to `main`, and publishes them as the Release for the version in `zevo/__init__.py`. Bump that version to make a new Release.

## How it works

| File | Role |
|---|---|
| `zevo/engine.py` | Loading, page layout maths and PDF writing (img2pdf + pikepdf) |
| `zevo/app.py` | PySide6 (Qt 6) user interface |
| `zevo/theme.py` | Colour palette and stylesheet |
| `zevo/selftest.py` | `Zevo.exe --selftest` checks every codec in the packaged app |

Palette: Source Midnight `#0f1b29`, Neural Steel `#5f5f5f`, Zero Mist `#e5e7eb`, Signal Green `#57bc7d`.
