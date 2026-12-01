# SPDX-License-Identifier: GPL-3.0-or-later
"""Icon Studio window: macOS 26 icon styles, for the whole theme or per app."""
from __future__ import annotations

import copy
import sys
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QObject, QRunnable, QSize, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QCheckBox, QColorDialog, QComboBox, QFileDialog,
    QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
    QProgressBar, QPushButton, QScrollArea, QSlider, QSplitter, QToolButton, QVBoxLayout, QWidget,
)

from . import core

THEME_KEYS = list(core.THEMES)
THEME_LABELS = {key: value[1].title() for key, value in core.THEMES.items()}
STYLE_FAMILIES = [("default", "Default"), ("dark", "Dark"), ("clear", "Clear"), ("tinted", "Tinted"), ("liquid", "Liquid Glass")]
TWO_MODE = ("clear", "tinted", "liquid")
GLASS_FAMILIES = ("clear", "liquid")
SAMPLE_ICON = "org.kde.dolphin"

CSS = """
QWidget#Root { background: palette(window); }
QFrame[class="Card"] { background: rgba(127,127,127,0.10); border: 1px solid rgba(127,127,127,0.22); border-radius: 14px; }
QLabel[class="H1"] { font-size: 20px; font-weight: 600; }
QLabel[class="H2"] { font-size: 14px; font-weight: 600; }
QLabel[class="Dim"] { color: palette(placeholder-text); }
QToolButton[class="Tile"] { border: 2px solid transparent; border-radius: 14px; padding: 6px; }
QToolButton[class="Tile"]:hover { background: rgba(127,127,127,0.14); }
QToolButton[class="Tile"]:checked { border: 2px solid #0a84ff; background: rgba(10,132,255,0.12); }
QPushButton[class~="Seg"] { border: 1px solid rgba(127,127,127,0.35); padding: 4px 14px; border-radius: 0; }
QPushButton[class~="Seg"]:checked { background: #0a84ff; color: white; border-color: #0a84ff; }
QPushButton[class~="SegL"] { border-top-left-radius: 7px; border-bottom-left-radius: 7px; }
QPushButton[class~="SegR"] { border-top-right-radius: 7px; border-bottom-right-radius: 7px; }
QPushButton[class="Primary"] { background: #0a84ff; color: white; border: none; border-radius: 7px; padding: 6px 16px; font-weight: 600; }
QPushButton[class="Primary"]:disabled { background: rgba(10,132,255,0.4); }
QListWidget { border: none; background: transparent; }
QListWidget::item { padding: 4px; border-radius: 8px; }
QListWidget::item:selected { background: rgba(10,132,255,0.85); color: white; }
"""


# ---------------------------------------------------------------- helpers
def pil_to_pixmap(image: Image.Image | None, size: int) -> QPixmap:
    if image is None:
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        return pm
    img = image.resize((size, size), Image.Resampling.LANCZOS) if image.width != size else image
    img = img.convert("RGBA")
    qimg = QImage(img.tobytes("raw", "RGBA"), img.width, img.height, img.width * 4, QImage.Format_RGBA8888)
    return QPixmap.fromImage(qimg.copy())


_BACKDROP = {}


def backdrop(size: int) -> Image.Image:
    """Blue wallpaper-like backdrop with a light streak, so see-through glass shows."""
    if size not in _BACKDROP:
        from PIL import ImageDraw, ImageFilter
        bg = Image.new("RGB", (size, size))
        dr = ImageDraw.Draw(bg)
        for y in range(size):
            dr.line([(0, y), (size, y)], fill=(18 + 40 * y // size, 60 + 80 * y // size, 205))
        dr.line([(0, size * 0.95), (size * 0.75, 0)], fill=(205, 220, 245), width=max(4, size // 9))
        bg = bg.filter(ImageFilter.GaussianBlur(size / 22)).convert("RGBA")
        mask = Image.new("L", (size, size), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, size - 1, size - 1], radius=size // 7, fill=255)
        bg.putalpha(mask)
        _BACKDROP[size] = bg
    return _BACKDROP[size].copy()


def swatch_icon(hexcolor: str, size: int = 22, ring: bool = False) -> QIcon:
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(hexcolor))
    p.setPen(QColor(255, 255, 255, 220) if ring else Qt.NoPen)
    p.drawEllipse(2, 2, size - 4, size - 4)
    p.end()
    return QIcon(pm)


def card() -> tuple[QFrame, QVBoxLayout]:
    frame = QFrame()
    frame.setProperty("class", "Card")
    frame.setObjectName("Card")
    frame.setStyleSheet("")  # class selector via dynamic property
    lay = QVBoxLayout(frame)
    lay.setContentsMargins(16, 14, 16, 14)
    lay.setSpacing(10)
    return frame, lay


def label(text: str, cls: str = "") -> QLabel:
    lab = QLabel(text)
    if cls:
        lab.setProperty("class", cls)
    return lab


class Segmented(QWidget):
    changed = Signal(str)

    def __init__(self, options: list[tuple[str, str]]):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.group = QButtonGroup(self)
        self.buttons = {}
        for i, (key, text) in enumerate(options):
            b = QPushButton(text)
            b.setCheckable(True)
            cls = "Seg" + (" SegL" if i == 0 else "") + (" SegR" if i == len(options) - 1 else "")
            b.setProperty("class", cls)
            self.group.addButton(b)
            self.buttons[key] = b
            lay.addWidget(b)
            b.clicked.connect(lambda _=False, k=key: self.changed.emit(k))
        lay.addStretch(1)

    def set(self, key: str) -> None:
        if key in self.buttons:
            self.buttons[key].setChecked(True)

    def value(self) -> str:
        return next((k for k, b in self.buttons.items() if b.isChecked()), "")


class Swatches(QWidget):
    changed = Signal(str)

    def __init__(self):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        self.value = core.TINTS[0]
        self.buttons = []
        for color in core.TINTS:
            b = QToolButton()
            b.setAutoRaise(True)
            b.setIconSize(QSize(22, 22))
            b.clicked.connect(lambda _=False, c=color: self._pick(c))
            self.buttons.append((color, b))
            lay.addWidget(b)
        self.custom = QToolButton()
        self.custom.setText("Custom…")
        self.custom.setAutoRaise(True)
        self.custom.clicked.connect(self._custom)
        lay.addWidget(self.custom)
        lay.addStretch(1)
        self.set(self.value)

    def _custom(self):
        c = QColorDialog.getColor(QColor(self.value), self, "Tint color")
        if c.isValid():
            self._pick(c.name())

    def _pick(self, color: str):
        self.set(color)
        self.changed.emit(color)

    def set(self, color: str):
        self.value = color
        for c, b in self.buttons:
            b.setIcon(swatch_icon(c, ring=c.lower() == color.lower()))
        known = any(c.lower() == color.lower() for c, _ in self.buttons)
        self.custom.setIcon(QIcon() if known else swatch_icon(color, ring=True))


class Job(QRunnable):
    class Signals(QObject):
        done = Signal(object, object)
        progress = Signal(int, int)

    def __init__(self, fn, token=None):
        super().__init__()
        self.fn, self.token = fn, token
        self.signals = Job.Signals()

    def run(self):
        try:
            result = self.fn(self.signals.progress.emit)
        except Exception as error:  # surfaced in the UI
            result = error
        self.signals.done.emit(self.token, result)


# ---------------------------------------------------------------- glass sliders (Icon Composer names)
class GlassControls(QWidget):
    changed = Signal()
    SPECS = [("specular", "Specular"), ("frost", "Blur"), ("translucency", "Translucency"),
             ("dark", "Dark"), ("shadow", "Shadow")]

    def __init__(self):
        super().__init__()
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(12)
        self.sliders = {}
        for row, (key, text) in enumerate(self.SPECS):
            sl = QSlider(Qt.Horizontal)
            sl.setRange(0, 100)
            sl.setValue(round(core.DEFAULT_APP[key] * 100))
            val = label("", "Dim")
            val.setMinimumWidth(44)
            sl.valueChanged.connect(self._changed)
            grid.addWidget(label(text), row, 0)
            grid.addWidget(sl, row, 1)
            grid.addWidget(val, row, 2)
            self.sliders[key] = (sl, val)
        self._labels()

    def _labels(self):
        for sl, val in self.sliders.values():
            val.setText(f"{sl.value()}%")

    def _changed(self):
        self._labels()
        self.changed.emit()

    def values(self) -> dict:
        return {k: sl.value() / 100 for k, (sl, _v) in self.sliders.items()}

    def set(self, values: dict):
        for k, (sl, _v) in self.sliders.items():
            sl.blockSignals(True)
            sl.setValue(round(values.get(k, core.DEFAULT_APP[k]) * 100))
            sl.blockSignals(False)
        self._labels()


# ---------------------------------------------------------------- style picker (shared by theme + app)
class StylePicker(QWidget):
    """macOS 26 'Icon & widget style': Default / Dark / Clear / Tinted, Light/Dark, colour."""
    changed = Signal()

    def __init__(self, with_auto: bool):
        super().__init__()
        self.with_auto = with_auto
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        tiles = QHBoxLayout()
        tiles.setSpacing(8)
        self.group = QButtonGroup(self)
        self.tiles: dict[str, QToolButton] = {}
        families = ([("auto", "Automatic"), ("asis", "Original")] if with_auto else []) + STYLE_FAMILIES
        for key, text in families:
            b = QToolButton()
            b.setCheckable(True)
            b.setText(text)
            b.setProperty("class", "Tile")
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            b.setIconSize(QSize(64, 64))
            b.setMinimumWidth(92)
            self.group.addButton(b)
            self.tiles[key] = b
            tiles.addWidget(b)
            b.clicked.connect(self._family_clicked)
        tiles.addStretch(1)
        lay.addLayout(tiles)
        row = QHBoxLayout()
        self.mode_label = label("Appearance", "Dim")
        self.mode = Segmented([("light", "Light"), ("dark", "Dark")])
        self.mode.changed.connect(lambda _: self._emit())
        row.addWidget(self.mode_label)
        row.addWidget(self.mode)
        row.addSpacing(18)
        self.tint_label = label("Color", "Dim")
        self.swatches = Swatches()
        self.swatches.changed.connect(lambda _: self._emit())
        row.addWidget(self.tint_label)
        row.addWidget(self.swatches, 1)
        lay.addLayout(row)
        self.mode.set("light")

    def _family_clicked(self):
        if self.family() in TWO_MODE and not self.mode.value():
            self.mode.set("light")
        self._emit()

    def _emit(self):
        self._sync()
        self.changed.emit()

    def _sync(self):
        fam = self.family()
        two_mode = fam in TWO_MODE
        self.mode.setVisible(two_mode)
        self.mode_label.setVisible(two_mode)
        self.swatches.setVisible(fam == "tinted")
        self.tint_label.setVisible(fam == "tinted")

    def family(self) -> str:
        return next((k for k, b in self.tiles.items() if b.isChecked()), "default")

    def look(self) -> str:
        fam = self.family()
        if fam == "auto":
            return "theme"
        if fam in TWO_MODE:
            return f"{fam}-{self.mode.value() or 'light'}"
        return fam

    def tint(self) -> str:
        return self.swatches.value

    def set(self, look: str, tint: str | None):
        fam = {"theme": "auto"}.get(look, look.split("-")[0])
        if fam not in self.tiles:
            fam = "default"
        self.tiles[fam].setChecked(True)
        if "-" in look:
            self.mode.set(look.split("-")[1])
        if tint:
            self.swatches.set(tint)
        self._sync()

    def set_previews(self, images: dict[str, Image.Image | None]):
        for key, b in self.tiles.items():
            if key in images:
                b.setIcon(QIcon(pil_to_pixmap(images[key], 64)))


# ---------------------------------------------------------------- main window
class Studio(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("Root")
        self.setWindowTitle("Icon Studio")
        self.setWindowIcon(QIcon.fromTheme("preferences-desktop-icons"))
        self.resize(1120, 820)
        self.pool = QThreadPool.globalInstance()
        self._jobs = set()
        self.data = core.load_settings()
        active = core.current_theme()
        self.theme = active if active in core.THEMES else THEME_KEYS[0]
        self.icon: str | None = None
        self.preview_token = 0
        self.loading = False

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 14, 18, 14)
        root.setSpacing(12)

        # header
        head = QHBoxLayout()
        head.addWidget(label("Icon Studio", "H1"))
        head.addStretch(1)
        head.addWidget(label("Icon theme", "Dim"))
        self.theme_seg = Segmented([(k, THEME_LABELS[k]) for k in THEME_KEYS])
        self.theme_seg.changed.connect(self.switch_theme)
        head.addWidget(self.theme_seg)
        self.use_btn = QPushButton("Use this theme")
        self.use_btn.clicked.connect(self.use_theme)
        head.addWidget(self.use_btn)
        self.png_btn = QPushButton("PNG folder…")
        self.png_btn.setToolTip(str(core.PNG_ROOT))
        self.png_btn.clicked.connect(self.choose_png_dir)
        head.addWidget(self.png_btn)
        root.addLayout(head)

        # theme-wide style card
        frame, lay = card()
        top = QHBoxLayout()
        top.addWidget(label("Icon & widget style", "H2"))
        top.addStretch(1)
        self.use_pngs = QCheckBox("Keep my own PNGs where I have them")
        self.use_pngs.toggled.connect(self.theme_changed)
        top.addWidget(self.use_pngs)
        lay.addLayout(top)
        lay.addWidget(label("Applies to every app in this theme. Apps you change below keep their own style.", "Dim"))
        self.theme_style = StylePicker(with_auto=False)
        self.theme_style.changed.connect(self.theme_changed)
        lay.addWidget(self.theme_style)
        self.theme_glass_title = label("Liquid Glass", "H2")
        self.theme_glass = GlassControls()
        self.theme_glass.changed.connect(self.theme_changed)
        lay.addWidget(self.theme_glass_title)
        lay.addWidget(self.theme_glass)
        brow = QHBoxLayout()
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setMaximumHeight(6)
        self.progress.hide()
        brow.addWidget(self.progress, 1)
        brow.addStretch(1)
        self.theme_apply = QPushButton("Apply to whole theme")
        self.theme_apply.setProperty("class", "Primary")
        self.theme_apply.clicked.connect(self.apply_theme)
        brow.addWidget(self.theme_apply)
        lay.addLayout(brow)
        root.addWidget(frame)

        # apps
        split = QSplitter()
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search apps")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.filter_apps)
        ll.addWidget(self.search)
        self.list = QListWidget()
        self.list.setIconSize(QSize(36, 36))
        self.list.currentItemChanged.connect(self.select_app)
        ll.addWidget(self.list, 1)
        split.addWidget(left)

        detail_frame, dl = card()
        hdr = QHBoxLayout()
        self.preview = QLabel()
        self.preview.setFixedSize(168, 168)
        self.preview.setAlignment(Qt.AlignCenter)
        hdr.addWidget(self.preview)
        info = QVBoxLayout()
        self.app_title = label("", "H1")
        self.app_sub = label("", "Dim")
        self.app_sub.setWordWrap(True)
        info.addWidget(self.app_title)
        info.addWidget(self.app_sub)
        src_row = QHBoxLayout()
        src_row.addWidget(label("Artwork", "Dim"))
        self.source = QComboBox()
        self.source.currentIndexChanged.connect(self.app_changed)
        src_row.addWidget(self.source, 1)
        self.pick_image = QPushButton("Choose image…")
        self.pick_image.clicked.connect(self.choose_image)
        src_row.addWidget(self.pick_image)
        info.addLayout(src_row)
        info.addStretch(1)
        hdr.addLayout(info, 1)
        dl.addLayout(hdr)

        dl.addWidget(label("Style", "H2"))
        self.app_style = StylePicker(with_auto=True)
        self.app_style.changed.connect(self.app_changed)
        dl.addWidget(self.app_style)
        self.app_glass_title = label("Liquid Glass", "H2")
        self.app_glass = GlassControls()
        self.app_glass.changed.connect(self.app_changed)
        dl.addWidget(self.app_glass_title)
        dl.addWidget(self.app_glass)

        dl.addWidget(label("Adjust", "H2"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        self.sliders = {}
        specs = [("opacity", "Transparency", 20, 100, 100, True), ("frost", "Frost / blur", 0, 100, 0, False),
                 ("brightness", "Brightness", 30, 170, 100, False), ("saturation", "Color", 0, 200, 100, False)]
        for row, (key, text, lo, hi, default, invert) in enumerate(specs):
            s = QSlider(Qt.Horizontal)
            s.setRange(lo, hi)
            s.setValue(default)
            s.valueChanged.connect(self.app_changed)
            val = label("", "Dim")
            val.setMinimumWidth(44)
            name_label = label(text)
            grid.addWidget(name_label, row, 0)
            grid.addWidget(s, row, 1)
            grid.addWidget(val, row, 2)
            self.sliders[key] = (s, val, default, invert)
            if key == "frost":
                self.frost_row = (name_label, s, val)
        dl.addLayout(grid)

        actions = QHBoxLayout()
        self.reset_btn = QPushButton("Reset")
        self.reset_btn.clicked.connect(self.reset_app)
        actions.addWidget(self.reset_btn)
        actions.addStretch(1)
        self.all_themes = QCheckBox("All three themes")
        actions.addWidget(self.all_themes)
        self.apply_btn = QPushButton("Apply")
        self.apply_btn.setProperty("class", "Primary")
        self.apply_btn.clicked.connect(self.apply_app)
        actions.addWidget(self.apply_btn)
        dl.addLayout(actions)
        dl.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(detail_frame)
        split.addWidget(scroll)
        split.setSizes([300, 800])
        root.addWidget(split, 1)

        self.status = label("", "Dim")
        root.addWidget(self.status)

        self.preview_timer = QTimer(self, singleShot=True, interval=120)
        self.preview_timer.timeout.connect(self.render_preview)
        self.theme_timer = QTimer(self, singleShot=True, interval=120)
        self.theme_timer.timeout.connect(self.render_theme_samples)

        self.apps = core.discover_apps()
        self.load_theme()

    def start(self, job):
        """Keep a reference until the result arrives, so the signal is never lost."""
        job.setAutoDelete(False)
        self._jobs.add(job)
        job.signals.done.connect(lambda *_: self._jobs.discard(job))
        self.pool.start(job)

    # ---------------- theme level
    def load_theme(self):
        self.loading = True
        t = self.data["themes"][self.theme]
        self.theme_seg.set(self.theme)
        self.use_pngs.setChecked(t["use_pngs"])
        self.theme_style.set(t["look"], t["tint"])
        self.theme_glass.set(t["glass"])
        self.sync_glass_visibility()
        self.loading = False
        self.update_use_button()
        self.fill_list()
        self.render_theme_samples()
        self.theme_apply.setEnabled(False)

    def update_use_button(self):
        active = core.current_theme() == self.theme
        self.use_btn.setEnabled(not active)
        self.use_btn.setText("In use" if active else "Use this theme")

    def switch_theme(self, key: str):
        self.theme = key
        current = self.icon
        self.load_theme()
        if current:
            self.select_icon(current)

    def use_theme(self):
        core.activate(self.theme)
        self.update_use_button()
        self.status.setText(f"{core.THEMES[self.theme][0]} is now your icon theme.")

    def choose_png_dir(self):
        path = QFileDialog.getExistingDirectory(self, "Folder with your Clear / Dark / Light PNG folders",
                                                str(core.PNG_ROOT if core.PNG_ROOT.is_dir() else Path.home()))
        if not path:
            return
        core.set_png_dir(Path(path), self.data)
        self.png_btn.setToolTip(path)
        found = [s for s in core.STYLE_DIRS if core.style_dir(s)]
        self.status.setText(f"PNG folder: {path} – found: {', '.join(found) or 'no Clear/Dark/Light folders'}. "
                            "Press “Apply to whole theme” to rebuild.")
        self.theme_apply.setEnabled(True)
        self.load_app() if self.icon else None

    def sync_glass_visibility(self):
        on = self.theme_style.family() in GLASS_FAMILIES
        self.theme_glass.setVisible(on)
        self.theme_glass_title.setVisible(on)
        if hasattr(self, "app_glass"):
            fam = self.app_style.family()
            app_on = fam in GLASS_FAMILIES or (fam == "auto" and on)
            self.app_glass.setVisible(app_on)
            self.app_glass_title.setVisible(app_on)
            for w in self.frost_row:
                w.setVisible(not app_on)

    def theme_changed(self, *_):
        self.sync_glass_visibility()
        if self.loading:
            return
        self.theme_apply.setEnabled(True)
        self.theme_timer.start()

    def render_theme_samples(self):
        look_mode = self.theme_style.mode.value() or "light"
        tint = self.theme_style.tint()
        data = copy.deepcopy(self.data)
        params = {**core.DEFAULT_APP, **self.theme_glass.values()}

        def work(_progress):
            src = core.sources_for(SAMPLE_ICON).get("macos")
            out = {}
            for fam, _ in STYLE_FAMILIES:
                look = fam if fam in ("default", "dark") else f"{fam}-{look_mode}"
                out[fam] = core.render_custom(src, look, tint, params, 128) if src else None
            return out
        job = Job(work, "samples")
        job.signals.done.connect(lambda _t, r: isinstance(r, dict) and self.theme_style.set_previews(r))
        self.start(job)
        del data

    def apply_theme(self):
        t = self.data["themes"][self.theme]
        t["look"] = self.theme_style.look()
        t["tint"] = self.theme_style.tint()
        t["use_pngs"] = self.use_pngs.isChecked()
        t["glass"] = self.theme_glass.values()
        core.save_settings(self.data)
        data = copy.deepcopy(self.data)
        theme = self.theme
        self.theme_apply.setEnabled(False)
        self.progress.show()
        self.progress.setValue(0)
        self.status.setText(f"Rebuilding {core.THEMES[theme][0]}…")
        job = Job(lambda progress: core.build_theme(data, theme, progress), "theme")
        job.signals.progress.connect(lambda d, n: (self.progress.setMaximum(n), self.progress.setValue(d)))
        job.signals.done.connect(self.theme_built)
        self.start(job)

    def theme_built(self, _token, result):
        self.progress.hide()
        if isinstance(result, Exception):
            QMessageBox.warning(self, "Icon Studio", f"Could not rebuild the theme:\n{result}")
            return
        if core.current_theme() == self.theme:
            core.reload_desktop_icons()
        self.status.setText(f"{core.THEMES[self.theme][0]}: {result} icons rebuilt.")
        self.fill_list()

    # ---------------- app list
    def fill_list(self):
        selected = self.icon
        self.list.blockSignals(True)
        self.list.clear()
        folder = core.ICONS / self.theme / "256x256"
        for name, icon in self.apps:
            path = folder / ("places" if icon in core.PLACES else "apps") / f"{icon}.png"
            qicon = QIcon(str(path)) if path.is_file() else QIcon.fromTheme(icon)
            custom = core.main_name(icon) in self.data["themes"][self.theme]["apps"]
            item = QListWidgetItem(qicon, name + ("  •" if custom else ""))
            item.setData(Qt.UserRole, icon)
            item.setToolTip(icon + ("\n(customised)" if custom else ""))
            self.list.addItem(item)
        self.list.blockSignals(False)
        self.filter_apps(self.search.text())
        if selected:
            self.select_icon(selected)
        elif self.list.count():
            self.list.setCurrentRow(0)

    def filter_apps(self, text: str):
        text = text.lower().strip()
        for i in range(self.list.count()):
            item = self.list.item(i)
            item.setHidden(bool(text) and text not in item.text().lower() and text not in item.data(Qt.UserRole).lower())

    def select_icon(self, icon: str):
        for i in range(self.list.count()):
            if self.list.item(i).data(Qt.UserRole) == icon:
                self.list.setCurrentRow(i)
                return

    def select_app(self, item, _prev=None):
        if item is None:
            return
        self.icon = item.data(Qt.UserRole)
        self.load_app()

    # ---------------- app detail
    def load_app(self):
        icon = self.icon
        self.loading = True
        s = core.app_settings(self.data, self.theme, icon)
        name = next((n for n, i in self.apps if i == icon), icon)
        self.app_title.setText(name)
        self.app_sub.setText(icon)
        self.source.clear()
        self.source.addItem("Automatic", "auto")
        for key in core.sources_for(icon):
            self.source.addItem(core.SOURCE_LABELS.get(key, key), key)
        idx = self.source.findData(s["source"])
        self.source.setCurrentIndex(max(0, idx))
        tint = s["tint"] or self.data["themes"][self.theme]["tint"]
        self.app_style.set(s["look"], tint)
        for key, (slider, _val, _default, _inv) in self.sliders.items():
            slider.setValue(round(s[key] * 100))
        glass_values = dict(s)
        if s["look"] == "theme":
            glass_values.update(self.data["themes"][self.theme]["glass"])
        self.app_glass.set(glass_values)
        self.sync_glass_visibility()
        self.loading = False
        self.update_slider_labels()
        self.render_preview()
        self.render_app_samples()

    def current_app_settings(self) -> dict:
        look = self.app_style.look()
        s = {"source": self.source.currentData() or "auto", "look": look,
             "tint": self.app_style.tint() if look.startswith("tinted") else None}
        for key, (slider, _val, _default, _inv) in self.sliders.items():
            s[key] = slider.value() / 100
        if self.app_style.family() in GLASS_FAMILIES:
            s.update(self.app_glass.values())  # includes Blur (= frost)
        else:
            for k in core.GLASS_KEYS:
                s[k] = core.DEFAULT_APP[k]
            if self.app_glass.isVisible():  # Automatic on a glass theme: the theme decides
                s["frost"] = 0.0
        return s

    def update_slider_labels(self):
        for key, (slider, val, _default, invert) in self.sliders.items():
            v = slider.value()
            val.setText(f"{100 - v}%" if invert else f"{v}%")

    def app_changed(self, *_):
        if self.loading or not self.icon:
            return
        if self.sender() is self.app_glass and self.app_style.family() == "auto":
            # tweaking glass on an Automatic app: make it the theme's look, then customise
            t = self.data["themes"][self.theme]
            self.loading = True
            self.app_style.set(t["look"], t["tint"])
            self.loading = False
        self.sync_glass_visibility()
        self.update_slider_labels()
        self.preview_timer.start()
        if self.sender() in (self.source, self.app_style):
            self.render_app_samples()

    def staged_data(self) -> dict:
        data = copy.deepcopy(self.data)
        s = self.current_app_settings()
        apps = data["themes"][self.theme]["apps"]
        if s == {k: v for k, v in core.DEFAULT_APP.items()}:
            apps.pop(core.main_name(self.icon), None)
        else:
            apps[core.main_name(self.icon)] = s
        return data

    def render_preview(self):
        if not self.icon:
            return
        self.preview_token += 1
        token, data, theme, icon = self.preview_token, self.staged_data(), self.theme, self.icon
        job = Job(lambda _p: core.render_icon(data, theme, icon, 256), token)
        job.signals.done.connect(self.preview_ready)
        self.start(job)

    def preview_ready(self, token, result):
        if token != self.preview_token:
            return
        if isinstance(result, Exception):
            self.preview.setText(f"Can't render:\n{result}")
            return
        if result is None:
            self.preview.setText("No artwork")
            return
        canvas = backdrop(168)
        icon = result.resize((128, 128), Image.Resampling.LANCZOS)
        canvas.alpha_composite(icon, (20, 20))
        self.preview.setPixmap(pil_to_pixmap(canvas, 168))

    def render_app_samples(self):
        icon, theme = self.icon, self.theme
        data = self.staged_data()
        tint = self.app_style.tint()
        mode = self.app_style.mode.value() or "light"
        params = {**core.DEFAULT_APP, **self.app_glass.values()}

        def work(_p):
            path, _look, _t, _s = core.resolve(data, theme, icon)
            out = {}
            if path is None:
                return out
            for fam in ("asis", "default", "dark", "clear", "tinted", "liquid"):
                look = fam if fam in ("asis", "default", "dark") else f"{fam}-{mode}"
                try:
                    out[fam] = core.render_custom(path, look, tint, params, 128)
                except Exception:
                    out[fam] = None
            auto = copy.deepcopy(data)
            auto["themes"][theme]["apps"].pop(core.main_name(icon), None)
            out["auto"] = core.render_icon(auto, theme, icon, 128)
            return out
        job = Job(work, icon)
        job.signals.done.connect(lambda t, r: t == self.icon and isinstance(r, dict) and self.app_style.set_previews(r))
        self.start(job)

    def choose_image(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose an icon image", str(core.PNG_ROOT if core.PNG_ROOT.is_dir() else Path.home()),
                                              "Images (*.png *.svg *.jpg *.jpeg *.webp *.icns)")
        if not path or not self.icon:
            return
        core.CUSTOM_IMAGES.mkdir(parents=True, exist_ok=True)
        target = core.CUSTOM_IMAGES / f"{core.main_name(self.icon)}.png"
        try:
            if path.lower().endswith(".svg"):
                img = core.M.raster(Path(path), 512)
            else:
                img = Image.open(path).convert("RGBA")
            img.save(target)
        except Exception as error:
            QMessageBox.warning(self, "Icon Studio", f"Could not read that image:\n{error}")
            return
        keep = self.current_app_settings()
        keep["source"] = "custom"
        if keep["look"] == "theme":
            keep["look"] = "asis"
        self.data["themes"][self.theme]["apps"][core.main_name(self.icon)] = keep
        self.load_app()
        self.status.setText("Custom image loaded – press Apply to use it.")

    def reset_app(self):
        if not self.icon:
            return
        self.loading = True
        self.source.setCurrentIndex(0)
        self.app_style.set("theme", self.data["themes"][self.theme]["tint"])
        for key, (slider, _val, default, _inv) in self.sliders.items():
            slider.setValue(default)
        self.app_glass.set(self.data["themes"][self.theme]["glass"])
        self.sync_glass_visibility()
        self.loading = False
        self.update_slider_labels()
        self.render_preview()
        self.render_app_samples()

    def apply_app(self):
        if not self.icon:
            return
        s = self.current_app_settings()
        icon = self.icon
        themes = THEME_KEYS if self.all_themes.isChecked() else [self.theme]
        for theme in themes:
            apps = self.data["themes"][theme]["apps"]
            if s == core.DEFAULT_APP:
                apps.pop(core.main_name(icon), None)
            else:
                apps[core.main_name(icon)] = dict(s)
        core.save_settings(self.data)
        data = copy.deepcopy(self.data)
        self.apply_btn.setEnabled(False)

        def work(_p):
            for theme in themes:
                core.build_icon(data, theme, icon)
                core.refresh_cache(theme)
            return themes
        job = Job(work, icon)
        job.signals.done.connect(self.app_applied)
        self.start(job)

    def app_applied(self, _icon, result):
        self.apply_btn.setEnabled(True)
        if isinstance(result, Exception):
            QMessageBox.warning(self, "Icon Studio", f"Could not save the icon:\n{result}")
            return
        if core.current_theme() in result:
            core.reload_desktop_icons()
        names = ", ".join(THEME_LABELS[t] for t in result)
        self.status.setText(f"Saved {self.app_title.text()} in: {names}. Running apps may need a restart to show it.")
        self.fill_list()


def main(argv: list[str] | None = None) -> int:
    app = QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName("Icon Studio")
    app.setDesktopFileName("icon-studio")
    app.setStyleSheet(CSS)
    if core.TOOLSET_ERROR:
        QMessageBox.critical(None, "Icon Studio", core.TOOLSET_ERROR)
        return 1
    window = Studio()
    window.show()
    return app.exec()
