"""Zevo desktop UI (PySide6)."""

from __future__ import annotations

import itertools
import os
import sys
from typing import Dict, List, Optional

from PySide6.QtCore import (
    QSettings, QTimer,
    QObject, QPointF, QRectF, QRunnable, QSize, Qt, QThread, QThreadPool, QUrl, Signal,
)
from PySide6.QtGui import (
    QAction, QColor, QDesktopServices, QFont, QIcon, QImage, QKeySequence, QPainter,
    QPainterPath, QPen, QPixmap,
)
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QButtonGroup, QComboBox, QDoubleSpinBox, QFileDialog,
    QFrame, QGridLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMainWindow,
    QMenu, QMessageBox, QProgressBar, QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from . import __version__
from . import engine as E
from . import updater as U
from . import theme as T

PREVIEW_MAX = 1600  # px, long side of the in-memory preview image
THUMB = 64


def resource_path(*parts: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base, *parts)


# --------------------------------------------------------------------------
# Background preview loading
# --------------------------------------------------------------------------

class _LoaderSignals(QObject):
    done = Signal(int, QImage)
    failed = Signal(int, str)


class PreviewLoader(QRunnable):
    def __init__(self, key: int, item: E.ImageItem, signals: _LoaderSignals):
        super().__init__()
        self.key, self.item, self.signals = key, item, signals

    def run(self):
        try:
            if self.item.kind == "svg":
                from PySide6.QtSvg import QSvgRenderer

                r = QSvgRenderer(self.item.path)
                w, h = self.item.width, self.item.height
                k = PREVIEW_MAX / max(w, h)
                img = QImage(max(1, int(w * k)), max(1, int(h * k)), QImage.Format_ARGB32_Premultiplied)
                img.fill(Qt.transparent)
                p = QPainter(img)
                p.setRenderHint(QPainter.Antialiasing)
                r.render(p)
                p.end()
            else:
                pil = E.open_base_image(self.item)
                if hasattr(pil, "draft") and pil.format == "JPEG":
                    pil.draft("RGB", (PREVIEW_MAX, PREVIEW_MAX))
                pil.thumbnail((PREVIEW_MAX, PREVIEW_MAX))
                pil = pil.convert("RGBA")
                data = pil.tobytes("raw", "RGBA")
                img = QImage(data, pil.width, pil.height, pil.width * 4, QImage.Format_RGBA8888).copy()
            self.signals.done.emit(self.key, img)
        except Exception as exc:  # pragma: no cover - surfaced in UI
            self.signals.failed.emit(self.key, str(exc))


# --------------------------------------------------------------------------
# Export worker
# --------------------------------------------------------------------------

class ExportWorker(QThread):
    progress = Signal(int, int, str)
    finished_ok = Signal(str, int)
    failed = Signal(str)

    def __init__(self, items: List[E.ImageItem], path: str):
        super().__init__()
        self.items, self.path = items, path
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def run(self):
        try:
            n = E.build_pdf(
                self.items, self.path,
                progress=lambda i, t, name: self.progress.emit(i, t, name),
                cancelled=lambda: self._cancel,
            )
            self.finished_ok.emit(self.path, n)
        except Exception as exc:
            self.failed.emit(str(exc))


class UpdateCheck(QThread):
    found = Signal(object)

    def run(self):
        try:
            rel = U.check_for_update()
        except Exception:
            rel = None  # offline or GitHub unreachable: stay quiet
        if rel:
            self.found.emit(rel)


class UpdateDownload(QThread):
    progress = Signal(int, int)
    done = Signal(str)
    failed = Signal(str)

    def __init__(self, url):
        super().__init__()
        self.url = url
        self._cancel = False

    def run(self):
        try:
            path = U.download(self.url, lambda d, t: self.progress.emit(d, t), lambda: self._cancel)
            self.done.emit(path)
        except Exception as exc:
            self.failed.emit(str(exc))


# --------------------------------------------------------------------------
# Widgets
# --------------------------------------------------------------------------

class ImageList(QListWidget):
    filesDropped = Signal(list)
    orderChanged = Signal()

    def __init__(self):
        super().__init__()
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setIconSize(QSize(THUMB, THUMB))
        self.setAcceptDrops(True)
        self.setSpacing(1)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
        else:
            super().dragEnterEvent(e)

    def dragMoveEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
        else:
            super().dragMoveEvent(e)

    def dropEvent(self, e):
        if e.mimeData().hasUrls():
            self.filesDropped.emit([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])
            e.acceptProposedAction()
        else:
            super().dropEvent(e)
            self.orderChanged.emit()


class PreviewWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.item: Optional[E.ImageItem] = None
        self.image: Optional[QImage] = None
        self.caption = ""
        self.setMinimumSize(360, 360)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_page(self, item, image, caption=""):
        self.item, self.image, self.caption = item, image, caption
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor(T.MIDNIGHT))

        if self.item is None:
            self._empty_state(p)
            return

        lay = E.compute_layout(self.item)
        pad, cap_h = 28, 34
        avail_w, avail_h = self.width() - 2 * pad, self.height() - 2 * pad - cap_h
        k = min(avail_w / lay.page_w, avail_h / lay.page_h)
        pw, ph = lay.page_w * k, lay.page_h * k
        ox, oy = (self.width() - pw) / 2, pad + (avail_h - ph) / 2

        # shadow + paper
        for i, a in ((10, 18), (6, 28), (3, 40)):
            p.fillRect(QRectF(ox - i / 2 + 3, oy - i / 2 + 6, pw + i, ph + i), QColor(0, 0, 0, a))
        p.fillRect(QRectF(ox, oy, pw, ph), QColor("white"))

        bx, by, bw, bh = lay.box
        clip = QRectF(ox + bx * k, oy + (lay.page_h - by - bh) * k, bw * k, bh * k)
        x, y, w, h = lay.img
        target = QRectF(ox + x * k, oy + (lay.page_h - y - h) * k, w * k, h * k)

        p.save()
        p.setClipRect(clip)
        if self.image is not None and not self.image.isNull():
            p.translate(target.center())
            p.rotate(lay.rotation)
            rw, rh = (target.height(), target.width()) if lay.rotation in (90, 270) else (target.width(), target.height())
            p.drawImage(QRectF(-rw / 2, -rh / 2, rw, rh), self.image)
        else:
            p.fillRect(target, QColor(T.MIST))
            p.setPen(QColor(T.STEEL))
            p.drawText(target, Qt.AlignCenter, "Loading preview…")
        p.restore()

        # margin guide
        if any(v > 0.01 for v in (bx, by)):
            p.setPen(QPen(QColor(87, 188, 125, 120), 1, Qt.DashLine))
            p.drawRect(clip)

        p.setPen(QColor("#9aa3ad"))
        f = p.font()
        f.setPointSizeF(9.5)
        p.setFont(f)
        p.drawText(QRectF(0, self.height() - pad - cap_h + 6, self.width(), cap_h), Qt.AlignCenter, self.caption)

    def _empty_state(self, p: QPainter):
        r = QRectF(self.rect()).adjusted(40, 40, -40, -40)
        path = QPainterPath()
        path.addRoundedRect(r, 18, 18)
        p.setPen(QPen(QColor(T.STEEL), 2, Qt.DashLine))
        p.drawPath(path)
        p.setPen(QColor(T.GREEN))
        f = QFont(p.font())
        f.setPointSize(22)
        f.setBold(True)
        p.setFont(f)
        p.drawText(r.adjusted(0, -40, 0, -40), Qt.AlignCenter, "Drop images here")
        f.setPointSize(10)
        f.setBold(False)
        p.setFont(f)
        p.setPen(QColor("#9aa3ad"))
        p.drawText(
            r.adjusted(0, 30, 0, 30), Qt.AlignCenter,
            "JPG · PNG · WEBP · HEIC · AVIF · TIFF · BMP · GIF · SVG and more\n"
            "or click “Add images” above",
        )


def _section(text: str) -> QLabel:
    lbl = QLabel(text.upper())
    lbl.setObjectName("sectionTitle")
    return lbl


class SegmentedChoice(QWidget):
    changed = Signal(str)

    def __init__(self, options):  # [(value, label, tooltip)]
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons = {}
        for i, (val, label, tip) in enumerate(options):
            b = QPushButton(label)
            b.setCheckable(True)
            b.setToolTip(tip)
            b.setObjectName("segL" if i == 0 else "segR" if i == len(options) - 1 else "seg")
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, v=val: self.changed.emit(v))
            self.group.addButton(b)
            lay.addWidget(b)
            self.buttons[val] = b

    def set_value(self, val):
        b = self.buttons.get(val)
        if b:
            b.setChecked(True)


# --------------------------------------------------------------------------
# Main window
# --------------------------------------------------------------------------

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Zevo — Images to PDF")
        icon_path = resource_path("assets", "icon.png")
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))
        self.resize(1280, 820)
        self.setAcceptDrops(True)

        self.items: Dict[int, E.ImageItem] = {}
        self.previews: Dict[int, QImage] = {}
        self._ids = itertools.count(1)
        self.defaults = E.PageSettings()
        self.pool = QThreadPool.globalInstance()
        self.loader_signals = _LoaderSignals()
        self.loader_signals.done.connect(self._on_preview_loaded)
        self.loader_signals.failed.connect(self._on_preview_failed)
        self.worker: Optional[ExportWorker] = None
        self.last_dir = os.path.expanduser("~")
        self._updating = False

        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._build_header())
        outer.addWidget(self._build_update_banner())

        body = QHBoxLayout()
        body.setContentsMargins(16, 16, 16, 12)
        body.setSpacing(16)
        body.addWidget(self._build_list_panel(), 0)
        body.addWidget(self._build_preview_panel(), 1)
        body.addWidget(self._build_settings_panel(), 0)
        outer.addLayout(body, 1)

        self.progress = QProgressBar()
        self.progress.setMaximumWidth(220)
        self.progress.hide()
        self.statusBar().addPermanentWidget(self.progress)
        self._build_actions()
        self._refresh()
        self._update_release = None
        self._update_check = None
        self._update_dl = None
        QTimer.singleShot(1500, self.check_for_updates)

    # ---- layout builders -------------------------------------------------
    def _build_update_banner(self):
        self.banner = QFrame()
        self.banner.setObjectName("updateBanner")
        h = QHBoxLayout(self.banner)
        h.setContentsMargins(20, 8, 20, 8)
        self.banner_text = QLabel("")
        self.banner_text.setObjectName("bannerText")
        h.addWidget(self.banner_text, 1)
        self.banner_progress = QProgressBar()
        self.banner_progress.setMaximumWidth(200)
        self.banner_progress.hide()
        h.addWidget(self.banner_progress)
        self.btn_update = QPushButton("Update now")
        self.btn_update.setObjectName("bannerPrimary")
        self.btn_update.clicked.connect(self.start_update)
        self.btn_notes = QPushButton("What's new")
        self.btn_notes.setObjectName("bannerButton")
        self.btn_notes.clicked.connect(
            lambda: self._update_release and QDesktopServices.openUrl(QUrl(self._update_release.page_url))
        )
        self.btn_skip = QPushButton("Skip this version")
        self.btn_skip.setObjectName("bannerButton")
        self.btn_skip.clicked.connect(self.skip_update)
        self.btn_later = QPushButton("Later")
        self.btn_later.setObjectName("bannerButton")
        self.btn_later.clicked.connect(self.banner_hide)
        for b in (self.btn_update, self.btn_notes, self.btn_skip, self.btn_later):
            b.setCursor(Qt.PointingHandCursor)
            h.addWidget(b)
        self.banner.hide()
        return self.banner

    # ---- updates ---------------------------------------------------------
    def check_for_updates(self):
        self._update_check = UpdateCheck(self)
        self._update_check.found.connect(self._on_update_found)
        self._update_check.start()

    def _on_update_found(self, rel):
        if QSettings("Zevo", "Zevo").value("skipVersion", "") == rel.version:
            return
        self._update_release = rel
        self.banner_text.setText(
            f"Zevo {rel.version} is available. You have {__version__}."
        )
        self.btn_update.setText("Update now" if U.is_installed_build() and rel.setup_url else "Download")
        self.banner.show()

    def banner_hide(self):
        if self._update_dl is not None:
            self._update_dl._cancel = True
        self.banner.hide()

    def skip_update(self):
        if self._update_release:
            QSettings("Zevo", "Zevo").setValue("skipVersion", self._update_release.version)
        self.banner.hide()

    def start_update(self):
        rel = self._update_release
        if rel is None:
            return
        if not (U.is_installed_build() and rel.setup_url):
            # portable copy or running from source: open the download page
            QDesktopServices.openUrl(QUrl(rel.page_url))
            return
        if self.worker is not None:
            QMessageBox.information(self, "Update", "Please wait for the export to finish first.")
            return
        self.btn_update.setEnabled(False)
        self.btn_skip.hide()
        self.btn_notes.hide()
        self.btn_later.setText("Cancel")
        self.banner_text.setText(f"Downloading Zevo {rel.version}…")
        self.banner_progress.setRange(0, 0)
        self.banner_progress.show()
        self._update_dl = UpdateDownload(rel.setup_url)
        self._update_dl.progress.connect(self._on_update_progress)
        self._update_dl.done.connect(self._on_update_downloaded)
        self._update_dl.failed.connect(self._on_update_failed)
        self._update_dl.start()

    def _on_update_progress(self, done, total):
        if total:
            self.banner_progress.setRange(0, total)
            self.banner_progress.setValue(done)
            self.banner_text.setText(
                f"Downloading Zevo {self._update_release.version}… {done / 1048576:.0f} of {total / 1048576:.0f} MB"
            )

    def _reset_banner(self):
        self._update_dl = None
        self.banner_progress.hide()
        self.btn_update.setEnabled(True)
        self.btn_skip.show()
        self.btn_notes.show()
        self.btn_later.setText("Later")

    def _on_update_failed(self, msg):
        self._reset_banner()
        if "cancelled" in msg.lower():
            return
        self.banner.show()
        self.banner_text.setText(f"Update download failed: {msg}")

    def _on_update_downloaded(self, path):
        self.banner_text.setText("Installing the update. Zevo will reopen in a moment…")
        if self.items and QMessageBox.question(
            self, "Install update",
            "Zevo needs to close to install the update. Your current pages will be cleared. Continue?",
        ) != QMessageBox.Yes:
            self._reset_banner()
            self.banner_text.setText(f"Zevo {self._update_release.version} is downloaded. Click Update now when you're ready.")
            return
        try:
            U.launch_installer(path)
        except Exception as exc:
            self._on_update_failed(str(exc))
            return
        QApplication.instance().quit()

    def _build_header(self):
        w = QWidget()
        w.setObjectName("header")
        lay = QHBoxLayout(w)
        lay.setContentsMargins(20, 12, 20, 12)
        logo_box = QHBoxLayout()
        logo_box.setSpacing(10)
        icon = QLabel()
        pm = QPixmap(resource_path("assets", "icon.png"))
        if not pm.isNull():
            icon.setPixmap(pm.scaled(34, 34, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        logo_box.addWidget(icon)
        title = QLabel("Zevo")
        title.setObjectName("logo")
        logo_box.addWidget(title)
        tag = QLabel("Images to PDF, with every pixel kept")
        tag.setObjectName("tagline")
        logo_box.addSpacing(8)
        logo_box.addWidget(tag)
        lay.addLayout(logo_box)
        lay.addStretch(1)

        self.btn_add = QPushButton("＋  Add images")
        self.btn_add.clicked.connect(self.add_dialog)
        self.btn_sort = QPushButton("Sort ▾")
        self.btn_sort.setToolTip("Reorder all pages")
        sort_menu = QMenu(self.btn_sort)
        for label, mode in (
            ("Name (A → Z)", "name"), ("Name (Z → A)", "name_desc"),
            ("Date modified (oldest first)", "mtime"), ("Date modified (newest first)", "mtime_desc"),
            ("Reverse current order", "reverse"),
        ):
            sort_menu.addAction(label, lambda m=mode: self.sort_pages(m))
        self.btn_sort.setMenu(sort_menu)
        self.btn_clear = QPushButton("Clear all")
        self.btn_clear.clicked.connect(self.clear_all)
        self.btn_export = QPushButton("Export PDF")
        self.btn_export.setObjectName("primary")
        self.btn_export.clicked.connect(self.export_pdf)
        for b in (self.btn_add, self.btn_sort, self.btn_clear, self.btn_export):
            b.setCursor(Qt.PointingHandCursor)
            lay.addWidget(b)
        return w

    def _build_list_panel(self):
        box = QWidget()
        box.setFixedWidth(300)
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        head = QHBoxLayout()
        head.addWidget(_section("Pages"))
        head.addStretch(1)
        self.count_label = QLabel("")
        self.count_label.setObjectName("muted")
        head.addWidget(self.count_label)
        v.addLayout(head)

        self.list = ImageList()
        self.list.currentItemChanged.connect(lambda *_: self._refresh())
        self.list.itemSelectionChanged.connect(self._refresh)
        self.list.filesDropped.connect(self.add_files)
        self.list.orderChanged.connect(self._refresh)
        v.addWidget(self.list, 1)

        row = QHBoxLayout()
        self.btn_up = QPushButton("↑ Up")
        self.btn_down = QPushButton("↓ Down")
        self.btn_remove = QPushButton("Remove")
        self.btn_up.clicked.connect(lambda: self.move_selected(-1))
        self.btn_down.clicked.connect(lambda: self.move_selected(1))
        self.btn_remove.clicked.connect(self.remove_selected)
        for b in (self.btn_up, self.btn_down, self.btn_remove):
            b.setCursor(Qt.PointingHandCursor)
            row.addWidget(b)
        v.addLayout(row)
        hint = QLabel("Drag pages to reorder.")
        hint.setObjectName("muted")
        v.addWidget(hint)
        return box

    def _build_preview_panel(self):
        frame = QFrame()
        frame.setObjectName("panel")
        v = QVBoxLayout(frame)
        v.setContentsMargins(4, 4, 4, 4)
        self.preview = PreviewWidget()
        v.addWidget(self.preview)
        return frame

    def _build_settings_panel(self):
        frame = QFrame()
        frame.setObjectName("panel")
        frame.setFixedWidth(310)
        v = QVBoxLayout(frame)
        v.setContentsMargins(16, 12, 16, 16)
        v.setSpacing(8)

        self.sel_label = QLabel("No page selected")
        self.sel_label.setWordWrap(True)
        self.sel_label.setStyleSheet("font-weight:700; font-size:11pt;")
        v.addWidget(self.sel_label)
        self.info_label = QLabel("")
        self.info_label.setObjectName("muted")
        self.info_label.setWordWrap(True)
        v.addWidget(self.info_label)

        v.addWidget(_section("Page size"))
        self.size_combo = QComboBox()
        for s in E.PAGE_SIZE_CHOICES:
            label = "Match image (best quality fit)" if s == E.MATCH_IMAGE else s
            self.size_combo.addItem(label, s)
        self.size_combo.currentIndexChanged.connect(
            lambda _: self._apply(page_size=self.size_combo.currentData())
        )
        v.addWidget(self.size_combo)

        v.addWidget(_section("Orientation"))
        self.orient = SegmentedChoice([
            (E.ORIENT_AUTO, "Auto", "Follow the image: landscape images get landscape pages"),
            (E.ORIENT_PORTRAIT, "Portrait", "Make this page portrait (tall)"),
            (E.ORIENT_LANDSCAPE, "Landscape", "Make this page landscape (wide)"),
        ])
        self.orient.changed.connect(lambda val: self._apply(orientation=val))
        v.addWidget(self.orient)

        v.addWidget(_section("Rotate image"))
        rot = QHBoxLayout()
        self.btn_rl = QPushButton("⟲  Left")
        self.btn_rr = QPushButton("⟳  Right")
        self.btn_rl.clicked.connect(lambda: self.rotate_selected(-90))
        self.btn_rr.clicked.connect(lambda: self.rotate_selected(90))
        for b in (self.btn_rl, self.btn_rr):
            b.setCursor(Qt.PointingHandCursor)
            rot.addWidget(b)
        v.addLayout(rot)

        v.addWidget(_section("Image on page"))
        self.fit = SegmentedChoice([
            (E.FIT_CONTAIN, "Fit whole image", "Show the entire image, no cropping"),
            (E.FIT_COVER, "Fill page", "Fill the page edge to edge, cropping overflow"),
        ])
        self.fit.changed.connect(lambda val: self._apply(fit=val))
        v.addWidget(self.fit)

        v.addWidget(_section("Margin"))
        self.margin = QDoubleSpinBox()
        self.margin.setRange(0, 60)
        self.margin.setDecimals(1)
        self.margin.setSingleStep(1)
        self.margin.setSuffix(" mm")
        self.margin.valueChanged.connect(lambda val: self._apply(margin_mm=float(val)))
        v.addWidget(self.margin)

        v.addSpacing(6)
        self.btn_all = QPushButton("Apply these settings to all pages")
        self.btn_all.setCursor(Qt.PointingHandCursor)
        self.btn_all.clicked.connect(self.apply_to_all)
        v.addWidget(self.btn_all)

        v.addStretch(1)
        self.quality_label = QLabel("")
        self.quality_label.setObjectName("quality")
        self.quality_label.setWordWrap(True)
        v.addWidget(self.quality_label)
        self.settings_widgets = [
            self.size_combo, self.orient, self.btn_rl, self.btn_rr, self.fit, self.margin, self.btn_all,
        ]
        return frame

    def _build_actions(self):
        def act(text, seq, fn):
            a = QAction(text, self)
            a.setShortcut(QKeySequence(seq))
            a.triggered.connect(fn)
            self.addAction(a)

        act("Add", QKeySequence.Open, self.add_dialog)
        act("Export", QKeySequence.Save, self.export_pdf)
        act("Remove", QKeySequence.Delete, self.remove_selected)
        act("Rotate right", "Ctrl+R", lambda: self.rotate_selected(90))
        act("Rotate left", "Ctrl+Shift+R", lambda: self.rotate_selected(-90))
        act("Select all", QKeySequence.SelectAll, self.list.selectAll)

    # ---- data helpers ----------------------------------------------------
    def ordered_keys(self) -> List[int]:
        return [self.list.item(i).data(Qt.UserRole) for i in range(self.list.count())]

    def selected_keys(self) -> List[int]:
        keys = [it.data(Qt.UserRole) for it in self.list.selectedItems()]
        if not keys and self.list.currentItem():
            keys = [self.list.currentItem().data(Qt.UserRole)]
        return keys

    def current_key(self) -> Optional[int]:
        it = self.list.currentItem()
        if it and it.isSelected():
            return it.data(Qt.UserRole)
        sel = self.selected_keys()
        return sel[0] if sel else None

    # ---- actions ---------------------------------------------------------
    def add_dialog(self):
        exts = " ".join(f"*.{e} *.{e.upper()}" for e in E.FILE_FILTER_EXTS)
        files, _ = QFileDialog.getOpenFileNames(
            self, "Add images", self.last_dir, f"Images ({exts});;All files (*)"
        )
        if files:
            self.add_files(files)

    def add_files(self, paths: List[str]):
        expanded = []
        for p in paths:
            if os.path.isdir(p):
                for name in os.listdir(p):
                    if os.path.splitext(name)[1].lower().lstrip(".") in E.FILE_FILTER_EXTS:
                        expanded.append(os.path.join(p, name))
            else:
                expanded.append(p)
        # Windows' file dialog and Explorer drags hand files over in click
        # order, not in the order shown. Use Explorer's name order instead
        # (img2 before img10) so pages come in the order the folder shows.
        expanded.sort(key=E.natural_key)
        errors, first_new = [], None
        for path in expanded:
            try:
                new_items = E.load_items(path)
            except Exception as exc:
                errors.append(f"{os.path.basename(path)}: {exc}")
                continue
            self.last_dir = os.path.dirname(path)
            for item in new_items:
                item.settings = E.clone_settings(self.defaults)
                key = next(self._ids)
                self.items[key] = item
                li = QListWidgetItem(self._placeholder_icon(), item.name)
                li.setData(Qt.UserRole, key)
                li.setToolTip(item.path)
                li.setSizeHint(QSize(0, THUMB + 14))
                self.list.addItem(li)
                if first_new is None:
                    first_new = li
                self.pool.start(PreviewLoader(key, item, self.loader_signals))
        if first_new is not None and self.list.currentItem() is None:
            self.list.setCurrentItem(first_new)
        if errors:
            QMessageBox.warning(self, "Some files could not be opened", "\n".join(errors[:15]))
        self._refresh()

    def sort_pages(self, mode: str):
        current = self.list.currentItem()
        selected = set(id(li) for li in self.list.selectedItems())
        rows = [self.list.takeItem(0) for _ in range(self.list.count())]

        def item_of(li):
            return self.items[li.data(Qt.UserRole)]

        def mtime(li):
            try:
                return os.path.getmtime(item_of(li).path)
            except OSError:
                return 0.0

        if mode.startswith("name"):
            rows.sort(key=lambda li: (E.natural_key(item_of(li).path), item_of(li).frame),
                      reverse=mode.endswith("desc"))
        elif mode.startswith("mtime"):
            rows.sort(key=lambda li: (mtime(li), item_of(li).frame), reverse=mode.endswith("desc"))
        elif mode == "reverse":
            rows.reverse()
        for li in rows:
            self.list.addItem(li)
        if current is not None:
            self.list.setCurrentItem(current)
        for li in rows:
            li.setSelected(id(li) in selected or li is current)
        self._refresh()

    def remove_selected(self):
        for it in self.list.selectedItems():
            key = it.data(Qt.UserRole)
            self.items.pop(key, None)
            self.previews.pop(key, None)
            self.list.takeItem(self.list.row(it))
        self._refresh()

    def clear_all(self):
        if not self.items:
            return
        if QMessageBox.question(self, "Clear all", "Remove all pages?") == QMessageBox.Yes:
            self.list.clear()
            self.items.clear()
            self.previews.clear()
            self._refresh()

    def move_selected(self, delta: int):
        rows = sorted((self.list.row(i) for i in self.list.selectedItems()), reverse=delta > 0)
        if not rows:
            return
        if (delta < 0 and rows[0] == 0) or (delta > 0 and rows[0] == self.list.count() - 1):
            return
        keys = []
        for r in rows:
            it = self.list.takeItem(r)
            self.list.insertItem(r + delta, it)
            keys.append(it)
        self.list.clearSelection()
        for it in keys:
            it.setSelected(True)
        self.list.setCurrentItem(keys[0])
        self._refresh()

    def rotate_selected(self, delta: int):
        for k in self.selected_keys():
            s = self.items[k].settings
            s.rotation = (s.rotation + delta) % 360
        self._refresh()

    def _apply(self, **changes):
        if self._updating:
            return
        for k in self.selected_keys():
            for name, val in changes.items():
                setattr(self.items[k].settings, name, val)
        self._refresh()

    def apply_to_all(self):
        key = self.current_key()
        if key is None:
            return
        src = self.items[key].settings
        for item in self.items.values():
            item.settings = E.clone_settings(src, rotation=item.settings.rotation)
        self.defaults = E.clone_settings(src, rotation=0)
        self.statusBar().showMessage("Settings applied to all pages (rotation kept per page).", 4000)
        self._refresh()

    def export_pdf(self):
        if not self.items or self.worker is not None:
            return
        first = self.items[self.ordered_keys()[0]]
        suggested = os.path.join(self.last_dir, os.path.splitext(os.path.basename(first.path))[0] + ".pdf")
        path, _ = QFileDialog.getSaveFileName(self, "Save PDF", suggested, "PDF (*.pdf)")
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        items = [self.items[k] for k in self.ordered_keys()]
        self.worker = ExportWorker(items, path)
        self.worker.progress.connect(self._on_export_progress)
        self.worker.finished_ok.connect(self._on_export_done)
        self.worker.failed.connect(self._on_export_failed)
        self.progress.setRange(0, len(items))
        self.progress.setValue(0)
        self.progress.show()
        self.btn_export.setEnabled(False)
        self.btn_export.setText("Exporting…")
        self.worker.start()

    # ---- callbacks -------------------------------------------------------
    def _on_export_progress(self, i, total, name):
        self.progress.setValue(i)
        self.statusBar().showMessage(f"Writing page {min(i + 1, total)} of {total}: {name}")

    def _finish_export(self):
        self.progress.hide()
        self.btn_export.setText("Export PDF")
        self.worker = None
        self._refresh()

    def _on_export_done(self, path, n):
        self._finish_export()
        size = os.path.getsize(path) / (1024 * 1024)
        self.statusBar().showMessage(f"Saved {n} page(s) to {path} ({size:.1f} MB)", 10000)
        box = QMessageBox(self)
        box.setWindowTitle("PDF ready")
        box.setText(f"Your PDF is ready: {n} page(s), {size:.1f} MB.\n\n{path}")
        open_btn = box.addButton("Open PDF", QMessageBox.AcceptRole)
        folder_btn = box.addButton("Show folder", QMessageBox.ActionRole)
        box.addButton("Close", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is open_btn:
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))
        elif box.clickedButton() is folder_btn:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path)))

    def _on_export_failed(self, msg):
        self._finish_export()
        QMessageBox.critical(self, "Export failed", msg)

    def _on_preview_loaded(self, key, img: QImage):
        if key not in self.items:
            return
        self.previews[key] = img
        for i in range(self.list.count()):
            li = self.list.item(i)
            if li.data(Qt.UserRole) == key:
                li.setIcon(QIcon(self._thumb(img, self.items[key])))
                break
        if key == self.current_key():
            self._refresh()

    def _on_preview_failed(self, key, msg):
        item = self.items.get(key)
        if item:
            self.statusBar().showMessage(f"Preview failed for {item.name}: {msg}", 8000)

    # ---- drawing helpers -------------------------------------------------
    def _placeholder_icon(self):
        pm = QPixmap(THUMB, THUMB)
        pm.fill(QColor(T.MIDNIGHT_3))
        return QIcon(pm)

    def _thumb(self, img: QImage, item: E.ImageItem) -> QPixmap:
        rot = (item.base_rotation) % 360
        pm = QPixmap.fromImage(img.scaled(THUMB * 2, THUMB * 2, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        if rot:
            from PySide6.QtGui import QTransform
            pm = pm.transformed(QTransform().rotate(rot), Qt.SmoothTransformation)
        pm = pm.scaled(THUMB, THUMB, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        square = QPixmap(THUMB, THUMB)
        square.fill(Qt.transparent)
        p = QPainter(square)
        p.drawPixmap((THUMB - pm.width()) // 2, (THUMB - pm.height()) // 2, pm)
        p.end()
        return square

    # ---- state refresh ---------------------------------------------------
    def _refresh(self):
        n = self.list.count()
        self.count_label.setText(f"{n} page{'s' if n != 1 else ''}" if n else "")
        self.btn_export.setEnabled(n > 0 and self.worker is None)
        self.btn_clear.setEnabled(n > 0)
        self.btn_sort.setEnabled(n > 1)
        has_sel = bool(self.selected_keys())
        for b in (self.btn_up, self.btn_down, self.btn_remove):
            b.setEnabled(has_sel)
        for w in self.settings_widgets:
            w.setEnabled(has_sel)

        key = self.current_key()
        if key is None or key not in self.items:
            self.preview.set_page(None, None)
            self.sel_label.setText("No page selected" if n else "Add some images to begin")
            self.info_label.setText("")
            self.quality_label.setText(
                "Zevo never re-compresses your photos. JPEGs go into the PDF byte-for-byte; "
                "everything else is stored lossless."
            )
            return

        item = self.items[key]
        s = item.settings
        self._updating = True
        self.size_combo.setCurrentIndex(max(0, self.size_combo.findData(s.page_size)))
        self.orient.set_value(s.orientation)
        self.fit.set_value(s.fit)
        self.margin.setValue(s.margin_mm)
        self._updating = False
        self.fit.setEnabled(s.page_size != E.MATCH_IMAGE)

        sel = self.selected_keys()
        page_no = self.ordered_keys().index(key) + 1
        self.sel_label.setText(item.name if len(sel) <= 1 else f"{len(sel)} pages selected")
        lay = E.compute_layout(item)
        w_mm, h_mm = lay.page_w / E.MM_TO_PT, lay.page_h / E.MM_TO_PT
        self.info_label.setText(
            f"{item.fmt} · {int(item.width)}×{int(item.height)} px"
            + (f" · {item.dpi:.0f} dpi" if item.kind == "raster" else "")
            + (" · changes apply to all selected" if len(sel) > 1 else "")
        )
        self.quality_label.setText("✓ " + item.quality_note())
        size_name = "Custom (matches image)" if s.page_size == E.MATCH_IMAGE else s.page_size
        orient = "Landscape" if lay.page_w > lay.page_h else "Portrait" if lay.page_h > lay.page_w else "Square"
        self.preview.set_page(
            item, self.previews.get(key),
            f"Page {page_no} of {n}  ·  {size_name}  ·  {orient}  ·  {w_mm:.0f} × {h_mm:.0f} mm",
        )

    # window-level drops (anywhere in the app)
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        self.add_files([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])


def main(argv=None):
    argv = list(sys.argv if argv is None else argv)
    if sys.platform == "win32":
        try:  # own taskbar icon instead of python.exe's
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Zevo.ImagesToPDF")
        except Exception:
            pass
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(argv)
    app.setApplicationName("Zevo")
    app.setApplicationVersion(__version__)
    app.setStyle("Fusion")
    app.setStyleSheet(T.stylesheet(resource_path("assets")))
    win = MainWindow()
    win.show()
    files = [a for a in argv[1:] if os.path.exists(a)]
    if files:
        win.add_files(files)
    return app.exec()
