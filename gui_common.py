# -*- coding: utf-8 -*-
"""Shared look and plumbing for every GUI in this folder (Concentration_GUI.py,
maps_analysis_corner.py and the ones that follow), so they look and behave as one
family.  Nothing here is specific to one window: each GUI keeps its own
settings (DEFAULTS, dialogs) in its own file and takes only the common parts
from here.

    STYLESHEET, palette    the look (same family as Voigt_GUI.py / Alignment_GUI.py)
    FIG_*, new_figure, fig_axes, raw_style, line_style, series_style,
    fig_legend, fig_rule, save_figure
                           THE plot format for new GUIs (the MTF Plot of
                           Alignment_GUI.py, extended) - see "Plots" below
    InteractiveFigure      a data plot that can be zoomed (wheel / box) with the
                           house and disk icons under it
    FigureView             a static picture of a figure (Help, previews)
    svg_icon, icon_button, ICON_HOME, ICON_SAVE
                           icon-only buttons drawn as SVG outlines
    fit_to_screen, block_border_resize
                           a main window with a fixed aspect ratio that can still
                           be maximised
    PlotCanvas             matplotlib figure + zoom/pan toolbar (older GUIs)
    style_axes, legend     axis and legend styling (older GUIs)
    PUB_*, PubCanvas, pub_axes, pub_legend, pub_figure, pub_savefig, figure_png_bytes
                           the publication plot style of Camera_calibration_GUI
                           (compact 7/6 pt, grid, framed legend, 120 dpi) -
                           opt-in, see "Publication plots" below
    style_table, table_cell
    JobWorker              runs (state, callable) jobs off the GUI thread
    fmt                    'value ± error'
    config_dir, results_dir, load_json, save_json
                           Config/ and Results/ in the program's root (the folder
                           of the .exe in a frozen build, else of this file)

GUI conventions (decided while building maps_analysis_corner.py; new GUIs follow them)
-------------------------------------------------------------------------------
Window
  * The main window keeps its aspect ratio: fit_to_screen() gives the normal
    size (scaled to fit the screen), block_border_resize() in nativeEvent()
    stops dragging the edges.  Maximise / full screen stays possible.
  * Panels on the left of a fixed width in a QScrollArea, no horizontal scroll
    bar; plots and tables on the right in a vertical QSplitter.
Menus (menu bar, left to right)
  * File: the Save actions first (Save Analysis, Save Plot), a separator, then
    Load ..., a separator, Exit.  Shortcuts Ctrl+S / Ctrl+P / Ctrl+O.
  * A connected device's own window is an item of its own on the menu bar that
    opens it directly (e.g. "MAPS Sensor", Ctrl+M) - not a panel in the main
    window and not inside File.  Closing that window only hides it, so the
    device stays connected (MAPSSensorControlGUI.hide_on_close).
  * Settings of an analysis: an item of its own ("Analysis Setting", Ctrl+T)
    that opens a non-modal dialog; every change applies at once.
  * Help: one item, "How to use" (F1), one page: how to use, how it works (with
    figures made by the program's own code), what every setting does and when
    to change it.
Dialogs
  * Non-modal, closed with the window's (x) - no Close buttons.
Saving
  * Every Save action opens a file dialog.  Its default folder is Root/Results
    (results_dir()), its default name TYPE_YYMMDD.ext (Raw_data_YYMMDD.csv,
    Data_analysis_YYMMDD.csv, Plot_position_YYMMDD.png); an existing file is
    never overwritten - -2, -3, ... is added (maps_analysis_corner.unique_path).
  * CSV files are written as UTF-8 with BOM (Excel reads µ, °); a column header
    carries its unit in brackets: "M1 Y [µm]"; times as hh:mm:ss.fff.
Panels (QGroupBox cards)
  * A card never changes height while the program runs: a status is one line
    of fixed height (state on the left, file name on the right, elided in the
    middle with the full path as tooltip - maps_analysis_corner.ElidedLabel), never a
    word-wrapped label that grows.
  * Buttons are sized to their text, not stretched over the card; a button
    whose text changes (Start / Stop recording) gets a fixed width that fits
    the longer text.  A row of buttons is right-aligned, so it lines up with
    the buttons above (Browse).  Short labels ("Browse", not "…" - a 36 px
    button cannot show it under the stylesheet's padding).
  * Primary action blue (default QPushButton), others objectName "secondary"
    (grey); a running action turns its button red (Stop recording).
  * Check boxes that choose plot series carry the series' colour in their
    header, so the panel and the plot read the same.
Text
  * A '&' in a QGroupBox / QLabel / tab text is a shortcut marker: write '&&'.
  * Ordinals as rich text: QLabel("1<sup>st</sup> MAPS (M1):").
  * Label columns of a fixed width are checked against the real font (Arial
    13 px bold) - a cut-off label is a bug.
Data
  * A reading is time-stamped when the reader thread receives it, not when the
    GUI slot runs (a busy GUI thread delivers several at once).

A new window starts from:

    from gui_common import STYLESHEET, PlotCanvas, JobWorker, config_dir, load_json, save_json

    DEFAULTS = {...}                                       # this GUI's own settings
    SETTINGS = os.path.join(config_dir(), "mygui_settings.json")

    class MyWindow(QMainWindow):
        def __init__(self):
            super().__init__()
            self.setStyleSheet(STYLESHEET)
            self._settings = load_json(SETTINGS, DEFAULTS)
            ...
            b = QPushButton("Run")                          # primary (blue)
            b = QPushButton("Open…"); b.setObjectName("secondary")   # secondary (grey)
"""

import json
import math
import os
import time

from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QSizePolicy, QHeaderView,
                             QAbstractItemView, QTableWidgetItem, QLabel)
from PyQt5.QtCore import Qt, QThread, QTimer, pyqtSignal
from PyQt5.QtGui import QFont, QImage, QPixmap

from matplotlib.figure import Figure
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT

def _root_dir():
    """The program's root: the folder of the .exe when it is a frozen build
    (PyInstaller; __file__ would then point into a temporary unpack folder that
    is deleted on exit), else the folder of this file.  Config/ and Results/
    are made there."""
    import sys
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


HERE = _root_dir()

# Same reference palette as Alignment_GUI.py, assigned in fixed order.
SERIES_COLOURS = ("#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4",
                  "#7b61c9", "#3fb6c6", "#a36a3d")
SERIES_MARKERS = ("o", "s", "^", "D", "v", "P", "X", "*")
INK_PRIMARY, INK_SECONDARY, INK_MUTED = "#0b0b0b", "#52514e", "#8a8983"
GRID_INK, SURFACE = "#e6e6e3", "#ffffff"
C_DATA, C_FIT, C_DECONV, C_RESID, C_REGION = "#2a78d6", "#eb6834", "#1baf7a", "#52514e", "#dbeafe"


def ensure_dir(p): os.makedirs(p, exist_ok=True); return p
def config_dir():  return ensure_dir(os.path.join(HERE, "Config"))
def results_dir(): return ensure_dir(os.path.join(HERE, "Results"))


def load_json(path, defaults):
    """Settings from path, with every missing key taken from defaults."""
    try:
        s = json.load(open(path, "r", encoding="utf-8")) if os.path.isfile(path) else {}
        if not isinstance(s, dict): s = {}
    except Exception:
        s = {}
    for k, v in defaults.items():
        s.setdefault(k, v)
    return s


def save_json(path, s):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f: json.dump(s, f, indent=2)
    os.replace(tmp, path)


# =============================================================================
# Window size: fixed aspect ratio, but can be maximised
# =============================================================================
# Qt's setFixedSize() also takes away the maximise button on Windows.  For a
# window that keeps its shape (cannot be dragged to another size or aspect
# ratio) and can still be maximised / full screen:
#
#     class MyWindow(QMainWindow):
#         def __init__(self):
#             ...
#             fit_to_screen(self, 1500, 950)        # normal size, this aspect ratio
#         def nativeEvent(self, event_type, message):
#             r = block_border_resize(event_type, message)
#             return r if r is not None else super().nativeEvent(event_type, message)
_HT_RESIZE = {10, 11, 12, 13, 14, 15, 16, 17}     # HTLEFT ... HTBOTTOMRIGHT
_HTBORDER = 18


def fit_to_screen(window, width, height, share=0.92):
    """Resize window to width x height, scaled down (same aspect ratio) to fit
    `share` of the screen's free area - the user cannot make it smaller."""
    from PyQt5.QtWidgets import QApplication
    screen = window.screen() if hasattr(window, "screen") else QApplication.primaryScreen()
    area = (screen or QApplication.primaryScreen()).availableGeometry()
    k = min(1.0, share * area.width() / width, share * area.height() / height)
    window.resize(int(width * k), int(height * k))


def block_border_resize(event_type, message):
    """For nativeEvent(): on Windows, the window's edges and corners are not
    resize handles (no resize cursor, no drag) - the title bar, the buttons
    and maximise stay as they are.  Returns (True, result) when it handled the
    message, else None."""
    if event_type != b"windows_generic_MSG":
        return None
    import ctypes
    from ctypes import wintypes
    msg = wintypes.MSG.from_address(int(message))
    if msg.message != 0x0084:                      # WM_NCHITTEST
        return None
    proc = ctypes.windll.user32.DefWindowProcW
    proc.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    proc.restype = ctypes.c_ssize_t                # LRESULT (64-bit safe)
    hit = proc(msg.hWnd, msg.message, msg.wParam, msg.lParam)
    if hit in _HT_RESIZE:
        return True, _HTBORDER                    # an edge, but not one to drag
    return None


def fmt(v, err=None, digits=6):
    """'1.2345e-02 ± 3.1e-04', or '—' for nothing."""
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "—"
    s = "%.*g" % (digits, v)
    if err is not None and not (isinstance(err, float) and math.isnan(err)):
        s += " ± %.2g" % err
    return s


# =============================================================================
# Workers
# =============================================================================
class JobWorker(QThread):
    """Runs a list of (state, callable returning a result dict) in order."""
    done = pyqtSignal(object, object)
    failed = pyqtSignal(str)

    def __init__(self, jobs, parent=None):
        super().__init__(parent)
        self._jobs = jobs

    def run(self):
        for st, job in self._jobs:
            t = time.perf_counter()
            try:
                r = job()
            except Exception as e:
                self.failed.emit("%s: %s: %s" % (st.name, type(e).__name__, e)); continue
            r["elapsed_s"] = time.perf_counter() - t
            self.done.emit(st, r)


# =============================================================================
# Plots - the format for new GUIs
# =============================================================================
# Started from the MTF Plot of Alignment_GUI.py (build_mtf_figure + MtfPlot)
# and extended in maps_analysis_corner.py.  New code draws its plots this way.
#
# Building and showing
#  1. ONE builder function makes the whole figure from the data:
#         def build_x_figure(data, width_in, height_in, dpi, base_font=FIG_FONT,
#                            fig=None, focus=None) -> Figure
#     fig: draw into this figure (new_figure(..., fig=fig) clears and reuses it);
#     focus: the x range the user zoomed to, to draw at full resolution.  The
#     window shows it in an InteractiveFigure; Save calls the SAME builder at
#     publication size (save_figure, FIG_SAVE_W x FIG_SAVE_H in, 300 dpi) with
#     the zoomed limits - so what is saved is what was looked at, and fonts /
#     hairlines are sized to survive 300 dpi rather than tuned to the screen.
#  2. Rendering is off the event: a live view calls refresh() from a timer
#     (about 1 Hz) and only when it is visible; never in the middle of a drag.
#     Long records are decimated to a few thousand points per series
#     (PLOT_POINTS) - except the zoomed range (focus), drawn sample by sample.
#
# Frame
#  3. new_figure(): white surface, constrained layout, NO title - the tab or
#     panel around it names the plot, a figure in a paper carries a caption.
#  4. fig_axes(): a full box with ticks pointing IN on all four sides, minor
#     ticks on, hairline grid (GRID_INK, 0.6) under the data, lower-case axis
#     labels with the unit in brackets: "time (s)", "position (µm)".
#  5. Stacked axes share x (sharex) - one time axis, labelled once at the
#     bottom - and are named by a small bold tag in a corner, not by titles:
#     fig_axes(..., tag="M1 · S1 & S2", tag_loc="lower left").  The tag goes to
#     the LOWER left when the top edge carries other labels (stop / region
#     names).  Give every axes empty bands for those labels (ax.margins(y=0.16
#     to 0.24)), so no label, tag or legend ever covers a sample.
#  6. Linear scales, unless a log scale is asked for.  A quantity that cannot
#     be negative (a speed) starts at 0; if it gets a band below 0 for its
#     tag, that band shows no tick numbers.
#
# Series
#  7. WHAT is drawn decides HOW:
#       raw_style(i)       one value per sample - measured samples, and values
#                          computed per sample (smoothed, speed): markers only,
#                          no line (scatter); gaps in the data stay gaps;
#       line_style(i)      a continuous computed curve (a fit, a model): a line,
#                          no markers;
#       series_style(i, n) a continuous measured curve (an MTF): a line with
#                          ~8 identity markers (markevery).  Never for data with
#                          gaps: the markers land at random places and look
#                          like data.
#  8. Colour = the quantity.  A program fixes one colour per quantity and uses
#     it in EVERY plot, window and check box (maps_analysis_corner.AXIS_COLOUR, from
#     the Okabe-Ito palette, colour-blind safe):
#         X / Tx  #0072B2 dark blue    Y / Ty  #009E73 bluish green
#         Z / Tz  #D55E00 vermilion
#     The same quantity in different panels (raw, smoothed, speed of Y) keeps
#     its colour; the panel tag tells them apart.  Without such a mapping:
#     SERIES_COLOURS / SERIES_MARKERS in fixed order, never cycled differently
#     from the table or check boxes next to the plot.
#
# Marks on the plot
#  9. A decision threshold (e.g. the stationary speed) is a red dashed line
#     (#dc2626) with its value written at its right end; a reference value is a
#     thin muted dotted rule with a small label (fig_rule).
# 10. A region (e.g. a stop) is a light axvspan over all stacked axes, the part
#     the statistics are taken over a darker one, its edges dotted lines through
#     every panel; hues no series uses (#7b61c9, #a36a3d).  Its name sits in the
#     top band, centred, in TWO short lines ("S1" over "U"), not one long one.
# 11. fig_legend(): a key under the plot ("outside lower center"), no frame, as
#     many columns as fit the width.  An entry only when it tells something
#     apart - series that look alike get none (their panel tag names them).
#
# Interaction (InteractiveFigure)
# 12. No toolbar.  Mouse wheel in a plot or over its x labels zooms the time
#     axis around the cursor, over a plot's y labels that plot's y axis only;
#     dragging a box (left button) zooms straight to it.  A refresh keeps the
#     zoom until the house icon is pressed.  The house (full view) and disk
#     (save) icons sit on a slim row UNDER the plot, right-aligned - never over
#     the data - with tooltips and no text; no hint text ("scroll to zoom") -
#     users know.  FigureView (a static pixmap) is only for pictures that are
#     looked at, not studied (Help, previews).
#
#     view = InteractiveFigure("No data yet.", on_save=self.save_plot)
#     view.set_builder(lambda fig: build_x_figure(data, *fig.get_size_inches(), fig.dpi,
#                                                 fig=fig, focus=view.focus()))
#     ...
#     save_figure(build_x_figure(data, FIG_SAVE_W, FIG_SAVE_H, FIG_SAVE_DPI), path)
FIG_FONT = 9.0                       # base font (pt); ticks -1, legend -1.5
FIG_LW, FIG_MARKER, FIG_GRID_LW = 1.5, 4.0, 0.6
FIG_RULE_INK = "#94a3b8"             # threshold / reference rules
FIG_SAVE_W, FIG_SAVE_H, FIG_SAVE_DPI = 7.0, 4.6, 300


def new_figure(width_in=6.2, height_in=4.2, dpi=100, fig=None):
    """An empty figure of the style (white, constrained layout, no title);
    fig: clear and reuse this one (InteractiveFigure) instead of a new one."""
    if fig is not None:
        fig.clear()
        fig.set_facecolor(SURFACE)
        return fig
    return Figure(figsize=(max(1.0, width_in), max(1.0, height_in)), dpi=dpi,
                  facecolor=SURFACE, layout="constrained")


FIG_RAW_MARKER = 2.6                 # raw samples (scatter)


def raw_style(i, colour=None, marker=None):
    """plot() keywords for measured samples: markers only, no line (scatter)."""
    return {"color": colour or SERIES_COLOURS[i % len(SERIES_COLOURS)],
            "marker": marker or SERIES_MARKERS[i % len(SERIES_MARKERS)],
            "linestyle": "none", "markersize": FIG_RAW_MARKER, "markeredgewidth": 0.0}


def line_style(i, colour=None, lw=FIG_LW):
    """plot() keywords for computed data (smoothed, fit, speed): a line, no markers."""
    return {"color": colour or SERIES_COLOURS[i % len(SERIES_COLOURS)], "linewidth": lw,
            "solid_capstyle": "round", "solid_joinstyle": "round"}


def fig_axes(ax, xlabel=None, ylabel=None, base_font=FIG_FONT, tag=None, tag_loc="upper left"):
    """Box with ticks in on all four sides, minor ticks, hairline grid, labels;
    tag: a small bold name in a corner (for stacked axes) - 'upper left', or
    'lower left' when the top edge carries other labels."""
    ax.set_facecolor(SURFACE)
    if xlabel is not None:
        ax.set_xlabel(xlabel, fontsize=base_font, color=INK_PRIMARY)
    if ylabel is not None:
        ax.set_ylabel(ylabel, fontsize=base_font, color=INK_PRIMARY)
    ax.minorticks_on()
    ax.tick_params(which="both", direction="in", top=True, right=True,
                   labelsize=base_font - 1, colors=INK_SECONDARY)
    ax.grid(True, color=GRID_INK, lw=FIG_GRID_LW)
    ax.set_axisbelow(True)
    for s in ax.spines.values():
        s.set_visible(True); s.set_color(INK_MUTED); s.set_linewidth(0.8)
    ax.yaxis.get_offset_text().set_fontsize(base_font - 1)
    ax.xaxis.get_offset_text().set_fontsize(base_font - 1)
    if tag:
        low = tag_loc == "lower left"
        ax.text(0.008, 0.03 if low else 0.97, tag, transform=ax.transAxes, ha="left",
                va="bottom" if low else "top",
                fontsize=base_font, fontweight="bold", color=INK_PRIMARY,
                bbox=dict(boxstyle="round,pad=0.25", fc=SURFACE, ec=GRID_INK, lw=0.6), zorder=6)


def series_style(i, n_points=0, n_series=1, colour=None, marker=None):
    """plot() keywords of series i: colour + marker in fixed order, ~8 markers
    per line (staggered between series), white marker edge, round caps."""
    every = max(1, int(n_points) // 8) if n_points else 1
    return {"color": colour or SERIES_COLOURS[i % len(SERIES_COLOURS)],
            "marker": marker or SERIES_MARKERS[i % len(SERIES_MARKERS)],
            "markersize": FIG_MARKER, "markevery": (i * every // max(1, n_series), every),
            "markeredgecolor": SURFACE, "markeredgewidth": 0.6, "linewidth": FIG_LW,
            "solid_capstyle": "round", "solid_joinstyle": "round"}


def fig_legend(fig, handles, labels, width_in, base_font=FIG_FONT, title=None):
    """The key under the plot: no frame, as many columns as fit the width."""
    if not handles:
        return None
    fs = base_font - 1.5
    entry_in = (2.0 + 0.8 + 1.5 + 0.62 * max(len(l) for l in labels)) * fs / 72.0
    ncol = max(1, min(len(handles), int(width_in * 0.96 / entry_in)))
    return fig.legend(handles, labels, fontsize=fs, loc="outside lower center", frameon=False,
                      ncol=ncol, handlelength=2.0, columnspacing=1.5, handletextpad=0.6,
                      title=title, title_fontsize=base_font - 1.0 if title else None)


def fig_rule(ax, value, label=None, axis="x", base_font=FIG_FONT):
    """A threshold / reference value: thin muted dotted rule with a small label."""
    if axis == "x":
        ax.axvline(value, color=FIG_RULE_INK, lw=0.9, ls=":", zorder=2)
        if label:
            ax.text(value, 0.99, " " + label, transform=ax.get_xaxis_transform(),
                    fontsize=base_font - 2, color="#64748b", va="top", ha="left")
    else:
        ax.axhline(value, color=FIG_RULE_INK, lw=0.9, ls=":", zorder=2)
        if label:
            ax.text(0.995, value, label + " ", transform=ax.get_yaxis_transform(),
                    fontsize=base_font - 2, color="#64748b", va="bottom", ha="right")


def save_figure(fig, path, dpi=FIG_SAVE_DPI):
    """PNG at dpi, or PDF / SVG with the text kept as text."""
    import matplotlib
    with matplotlib.rc_context({"pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none"}):
        fig.savefig(path, dpi=dpi, facecolor=SURFACE)


class FigureView(QLabel):
    """A figure from a builder(width_in, height_in, dpi), rendered at the
    label's pixel size as a pixmap (the MtfPlot of Alignment_GUI).  Re-rendered
    on a single-shot timer after a resize, not on every resize event."""

    def __init__(self, placeholder="", min_height=220, parent=None):
        super().__init__(parent)
        self._builder = None
        self._placeholder = placeholder
        self.fig = None
        self.setAlignment(Qt.AlignCenter)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.setMinimumHeight(min_height)
        self.setStyleSheet("background:#ffffff; border:1px solid #dde3ea; "
                           "border-radius:8px; color:#8a8983;")
        self.setText(placeholder)
        self._timer = QTimer(self); self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.refresh)

    def set_builder(self, builder, render=True):
        self._builder = builder
        if builder is None:
            self.fig = None
            self.setPixmap(QPixmap()); self.setText(self._placeholder)
        elif render:
            self.refresh()

    def refresh(self):
        if self._builder is None:
            return
        dpi = 100.0
        w, h = max(240, self.width()), max(180, self.height())
        try:
            from matplotlib.backends.backend_agg import FigureCanvasAgg
            fig = self._builder(w / dpi, h / dpi, dpi)
            canvas = FigureCanvasAgg(fig); canvas.draw()
            buf = canvas.buffer_rgba()
            img = QImage(bytes(buf), int(canvas.get_width_height()[0]), int(canvas.get_width_height()[1]),
                         QImage.Format_RGBA8888)
        except Exception as e:                       # a plot is never worth a crash
            self.setPixmap(QPixmap()); self.setText("could not draw the plot: %s" % e)
            return
        self.fig = fig
        self.setText(""); self.setPixmap(QPixmap.fromImage(img))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self._builder is not None:
            self._timer.start(120)


# Icons: 24 x 24 outline drawings (round caps and joins, stroke = ink), drawn for
# this family of GUIs; svg_icon() renders them crisp at any screen scale.
ICON_HOME = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none"
 stroke="{ink}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
 <path d="M3.5 10.6 12 3.6l8.5 7"/>
 <path d="M5.8 9v10.2a1.3 1.3 0 0 0 1.3 1.3h3.1v-5.4a1 1 0 0 1 1-1h1.6a1 1 0 0 1 1 1v5.4h3.1
          a1.3 1.3 0 0 0 1.3-1.3V9"/></svg>"""
ICON_SAVE = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none"
 stroke="{ink}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
 <path d="M5.5 3.5h10.3l4.7 4.7v10.3a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2v-13a2 2 0 0 1 2-2z"/>
 <path d="M7.5 3.5v4.2a.8.8 0 0 0 .8.8h6.4a.8.8 0 0 0 .8-.8V3.5"/>
 <path d="M7 20.5v-5.2a1 1 0 0 1 1-1h8a1 1 0 0 1 1 1v5.2"/></svg>"""
ICON_INK = "#334155"


def svg_icon(svg, size=20, ink=ICON_INK):
    """A QIcon from one of the SVG drawings above, rendered at 1x and 2x."""
    from PyQt5.QtSvg import QSvgRenderer
    from PyQt5.QtGui import QIcon, QPainter
    from PyQt5.QtCore import QByteArray, QSize
    renderer = QSvgRenderer(QByteArray(svg.replace("{ink}", ink).encode("utf-8")))
    icon = QIcon()
    for scale in (1, 2):
        pm = QPixmap(size * scale, size * scale); pm.fill(Qt.transparent)
        p = QPainter(pm); renderer.render(p); p.end()
        pm.setDevicePixelRatio(scale)
        icon.addPixmap(pm)
    return icon


def icon_button(svg, tooltip, slot, size=20):
    """A small round-cornered icon-only button (white, blue on hover)."""
    from PyQt5.QtWidgets import QToolButton
    from PyQt5.QtCore import QSize
    b = QToolButton()
    b.setIcon(svg_icon(svg, size)); b.setIconSize(QSize(size, size))
    b.setToolTip(tooltip); b.setCursor(Qt.PointingHandCursor)
    b.setFixedSize(size + 14, size + 14)
    b.setStyleSheet("QToolButton { background: rgba(255,255,255,0.92); border: 1px solid #dde3ea;"
                    " border-radius: 9px; }"
                    "QToolButton:hover { background: #dbeafe; border-color: #93c5fd; }"
                    "QToolButton:pressed { background: #bfdbfe; }")
    b.clicked.connect(slot)
    return b


class InteractiveFigure(QWidget):
    """A figure that can be zoomed (Plots, rule 12 above), with no toolbar:

        mouse wheel          in a plot or over its x labels: zoom the time (x)
                             axis around the cursor; over a plot's y labels:
                             zoom that plot's y axis
        drag a box (left)    zoom straight to that box (x and y of that axes)
        house icon           back to the full view       } a slim row under
        disk icon            save the plot (on_save, or   } the plot, right-
                             the figure as shown)         } aligned

    builder(fig) draws the whole figure into fig.  refresh() redraws it from the
    data; after the user zoomed, the limits of every axes are kept over
    refreshes until Home is pressed (reset_zoom).  A refresh never comes in
    the middle of a drag."""

    WHEEL_STEP = 1.25
    MIN_DRAG_PX = 6                       # smaller is a click, not a box

    def __init__(self, placeholder="", min_height=220, parent=None, on_save=None):
        super().__init__(parent)
        self._builder = None
        self._placeholder = placeholder
        self._on_save = on_save
        self._drag = None                 # (axes, x0, y0) in display pixels while dragging
        self.zoomed = False
        self._home = None                 # [(xlim, ylim)] of every axes in the full view
        self.fig = Figure(dpi=100, facecolor=SURFACE, layout="constrained")
        self.canvas = FigureCanvasQTAgg(self.fig)
        self.canvas.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.canvas.setMinimumHeight(min_height)
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
        v.addWidget(self.canvas, 1)
        self.setStyleSheet("InteractiveFigure { background: #ffffff; }")
        # Home and Save: icon-only buttons on their own slim row under the plot,
        # right-aligned - never on top of the data
        self.tools = QWidget(self)
        self.tools.setStyleSheet("background: #ffffff;")
        th = QHBoxLayout(self.tools); th.setContentsMargins(0, 2, 8, 6); th.setSpacing(6)
        self.home_btn = icon_button(ICON_HOME, "Full view (Home)", self.reset_zoom)
        self.save_btn = icon_button(ICON_SAVE, "Save the plot (PNG, PDF or SVG)", self.save)
        th.addStretch(1); th.addWidget(self.home_btn); th.addWidget(self.save_btn)
        v.addWidget(self.tools)
        self.canvas.mpl_connect("button_press_event", self._on_press)
        self.canvas.mpl_connect("motion_notify_event", self._on_motion)
        self.canvas.mpl_connect("button_release_event", self._on_release)
        self.canvas.mpl_connect("scroll_event", self._on_scroll)
        self._draw_placeholder()

    def _draw_placeholder(self):
        self.fig.clear()
        self.fig.text(0.5, 0.5, self._placeholder, ha="center", va="center", color=INK_MUTED, fontsize=11)
        self.canvas.draw_idle()

    def set_builder(self, builder, render=True):
        self._builder = builder
        if builder is None:
            self._draw_placeholder()
        elif render:
            self.refresh()

    def refresh(self):
        if self._builder is None or self._drag is not None:     # not while a box is drawn
            return
        keep = [(ax.get_xlim(), ax.get_ylim()) for ax in self.fig.axes] if self.zoomed else None
        try:
            self._builder(self.fig)
        except Exception as e:                       # a plot is never worth a crash
            self.fig.clear()
            self.fig.text(0.5, 0.5, "could not draw the plot: %s" % e, ha="center", va="center",
                          color=INK_MUTED)
        if keep and len(keep) == len(self.fig.axes):
            for ax, (xl, yl) in zip(self.fig.axes, keep):
                ax.set_xlim(xl); ax.set_ylim(yl)
        elif not self.zoomed:
            # the full view: the zoom may not go below MIN_ZOOM of it
            self._home = [(ax.get_xlim(), ax.get_ylim()) for ax in self.fig.axes]
        self.canvas.draw_idle()

    # The narrowest zoom, as a fraction of the full view.  Deeper, a text far
    # outside the view (a stop label, a band value) lands hundreds of millions of
    # pixels away and Agg's text position overflows (TypeError in _set_transform).
    MIN_ZOOM = 1e-4

    def _limited(self, ax, which, lo, hi):
        """(lo, hi) widened about its centre to at least MIN_ZOOM of the full view."""
        home = getattr(self, "_home", None)
        i = self.fig.axes.index(ax) if ax in self.fig.axes else -1
        if not home or i < 0 or i >= len(home):
            return lo, hi
        h_lo, h_hi = home[i][0] if which == "x" else home[i][1]
        need = self.MIN_ZOOM * abs(h_hi - h_lo)
        if hi - lo >= need or need <= 0:
            return lo, hi
        c = 0.5 * (lo + hi)
        return c - 0.5 * need, c + 0.5 * need

    def limits(self):
        """[(xlim, ylim)] of every axes while the user has zoomed, else None."""
        return [(ax.get_xlim(), ax.get_ylim()) for ax in self.fig.axes] if self.zoomed else None

    def focus(self):
        """The x range the user zoomed to (of the first axes), or None.  A builder
        can use it to draw that range at full resolution instead of decimated."""
        if not self.zoomed or not self.fig.axes:
            return None
        return tuple(self.fig.axes[0].get_xlim())

    def reset_zoom(self):
        self.zoomed = False
        self.refresh()

    def save(self):
        """Save button: the host's on_save, or the figure as shown (300 dpi)."""
        if self._on_save is not None:
            self._on_save()
            return
        from PyQt5.QtWidgets import QFileDialog
        path, _ = QFileDialog.getSaveFileName(self, "Save plot", os.path.join(results_dir(), "plot.png"),
                                              "PNG (*.png);;PDF (*.pdf);;SVG (*.svg)")
        if path:
            save_figure(self.fig, path)

    # ---- drag a box to zoom (left button), drawn as Qt's rubber band
    def _on_press(self, event):
        if event.button == 1 and event.inaxes is not None:
            self._drag = (event.inaxes, event.x, event.y)

    def _on_motion(self, event):
        if self._drag is None or event.x is None:
            return
        _ax, x0, y0 = self._drag
        h = self.fig.bbox.height                    # matplotlib y runs up, Qt y runs down
        self.canvas.drawRectangle([int(v) for v in (x0, h - y0, event.x - x0, y0 - event.y)])

    def _on_release(self, event):
        if self._drag is None:
            return
        ax, x0, y0 = self._drag
        self._drag = None
        self.canvas.drawRectangle(None)
        if event.x is None or (abs(event.x - x0) < self.MIN_DRAG_PX and abs(event.y - y0) < self.MIN_DRAG_PX):
            self.canvas.draw_idle()
            return
        inv = ax.transData.inverted()
        (xa, ya), (xb, yb) = inv.transform([(x0, y0), (event.x, event.y)])
        # a box that is almost a vertical line zooms y only, almost a horizontal line
        # x only: a thin box would squeeze the other axis to nearly nothing
        if abs(event.x - x0) >= self.MIN_DRAG_PX:         # shared x: every stacked axes follows
            ax.set_xlim(*self._limited(ax, "x", min(xa, xb), max(xa, xb)))
        if abs(event.y - y0) >= self.MIN_DRAG_PX:
            ax.set_ylim(*self._limited(ax, "y", min(ya, yb), max(ya, yb)))
        self.zoomed = True
        self.canvas.draw_idle()

    def _axis_under(self, event):
        """(axes, 'x' | 'y', data value under the cursor) for a wheel turn:
        inside a plot -> its x axis; over the tick labels below a plot -> its x
        axis; over the tick labels left of a plot -> that plot's y axis."""
        if event.inaxes is not None and event.xdata is not None:
            return event.inaxes, "x", event.xdata
        if event.x is None or event.y is None:
            return None
        band_x = 0.55 * self.fig.dpi             # tick labels + axis label below a plot
        band_y = 0.85 * self.fig.dpi             # tick labels + axis label left of a plot
        for ax in self.fig.axes:
            bb = ax.bbox
            inv = ax.transData.inverted()
            if bb.x0 <= event.x <= bb.x1 and bb.y0 - band_x <= event.y < bb.y0:
                return ax, "x", inv.transform((event.x, bb.y0))[0]
            if bb.y0 <= event.y <= bb.y1 and bb.x0 - band_y <= event.x < bb.x0:
                return ax, "y", inv.transform((bb.x0, event.y))[1]
        return None

    def _on_scroll(self, event):
        """Mouse wheel: up zooms in, down zooms out - the time axis inside a plot
        or over its x labels, one plot's y axis over its y labels."""
        hit = self._axis_under(event)
        if hit is None:
            return
        ax, which, c = hit
        f = 1.0 / self.WHEEL_STEP if event.button == "up" else self.WHEEL_STEP
        lo, hi = ax.get_xlim() if which == "x" else ax.get_ylim()
        new = self._limited(ax, which, c - (c - lo) * f, c + (hi - c) * f)
        (ax.set_xlim if which == "x" else ax.set_ylim)(*new)
        self.zoomed = True
        self.canvas.draw_idle()


# =============================================================================
# Plots (older PlotCanvas style, kept for the GUIs that use it)
# =============================================================================
def style_axes(ax, base_font=9.0):
    ax.set_facecolor(SURFACE)
    ax.grid(True, color=GRID_INK, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID_INK); ax.spines[side].set_linewidth(0.8)
    ax.tick_params(labelsize=base_font, colors=INK_SECONDARY, length=3, width=0.8)
    ax.xaxis.label.set_color(INK_PRIMARY); ax.yaxis.label.set_color(INK_PRIMARY)
    ax.ticklabel_format(useOffset=False, axis="x")


def legend(ax, base_font=9.0, loc="best"):
    h, l = ax.get_legend_handles_labels()
    if not h:
        return
    leg = ax.legend(loc=loc, fontsize=base_font - 0.5, frameon=True, framealpha=1.0,
                    edgecolor=GRID_INK, facecolor=SURFACE, handlelength=1.8)
    for t in leg.get_texts():
        t.set_color(INK_SECONDARY)


class PlotCanvas(QWidget):
    """A matplotlib figure with the standard zoom/pan toolbar."""

    def __init__(self, height_in=4.0, toolbar=True, parent=None):
        super().__init__(parent)
        # constrained layout is recomputed at every draw, so the axes always
        # fill the canvas at its current size (tight_layout ran once, too early)
        self.fig = Figure(figsize=(6, height_in), dpi=100, facecolor=SURFACE, layout="constrained")
        self.canvas = FigureCanvasQTAgg(self.fig)
        self.canvas.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(2)
        if toolbar:
            self.toolbar = NavigationToolbar2QT(self.canvas, self)
            self.toolbar.setStyleSheet("QToolBar { background: #ffffff; border: none; }")
            v.addWidget(self.toolbar)
        v.addWidget(self.canvas, 1)

    def draw(self):
        self.canvas.draw_idle()


# =============================================================================
# Publication plots (the Camera_calibration_GUI style)
# =============================================================================
# The plots of Camera_calibration_GUI (scale_factor.py) as building blocks:
# matplotlib's own colours (tab10: C0 blue, C1 orange, ...) and font, full
# frame, grid, compact 7 pt labels and 6 pt ticks/legend, a framed legend with
# tight spacing, units in square brackets, the figure drawn at 120 dpi at the
# exact pixel size of the widget, no toolbar.  Every setting is applied to
# the axes explicitly, so the look does not depend on when the rcParams were
# active.  Use:
#
#     canvas = PubCanvas()                       # in the window, instead of PlotCanvas
#     fig = canvas.fig; fig.clear()
#     ax = fig.add_subplot(111)
#     ax.plot(x, y, "o", ms=PUB_MARKER, label="Data")
#     ax.plot(x, fit, "-", lw=PUB_FIT_LW, label="Fit")
#     pub_axes(ax, "Wavelength [nm]", "Optical depth [-]")
#     pub_legend(ax)
#     canvas.draw()
#
#     fig = pub_figure(1000, 650)                # the same for a file
#     ... ; pub_savefig(fig, "plot.png")         # 300 dpi PNG, or .pdf / .svg with real text
PUB_DPI = 120
PUB_FONT, PUB_LABEL, PUB_TICK, PUB_LEGEND, PUB_TITLE = 7.0, 7.0, 6.0, 6.0, 8.0
PUB_LW, PUB_FIT_LW, PUB_MARKER, PUB_GRID_LW = 1.2, 1.0, 3.0, 0.6
PUB_RC = {
    "font.size": PUB_FONT, "axes.labelsize": PUB_LABEL, "axes.titlesize": PUB_TITLE,
    "xtick.labelsize": PUB_TICK, "ytick.labelsize": PUB_TICK,
    "legend.fontsize": PUB_LEGEND, "legend.framealpha": 0.9,
    "lines.linewidth": PUB_LW, "grid.linewidth": PUB_GRID_LW,
    "savefig.dpi": 300, "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
}


def pub_style():
    """with pub_style(): ... - the rcParams of the style, for code that makes
    its own artists (pub_axes / pub_legend set everything explicitly anyway)."""
    import matplotlib
    return matplotlib.rc_context(PUB_RC)


def pub_axes(ax, xlabel=None, ylabel=None, title=None, grid=True):
    """Labels (labelpad 2), ticks (6 pt, pad 1), grid and frame of the style."""
    if xlabel is not None:
        ax.set_xlabel(xlabel, fontsize=PUB_LABEL, labelpad=2)
    if ylabel is not None:
        ax.set_ylabel(ylabel, fontsize=PUB_LABEL, labelpad=2)
    if title is not None:
        ax.set_title(title, fontsize=PUB_TITLE)
    ax.tick_params(axis="both", which="both", labelsize=PUB_TICK, pad=1)
    for t in (ax.xaxis.get_offset_text(), ax.yaxis.get_offset_text()):
        t.set_fontsize(PUB_TICK)
    ax.xaxis.label.set_fontsize(PUB_LABEL); ax.yaxis.label.set_fontsize(PUB_LABEL)
    if grid:
        ax.grid(True, linewidth=PUB_GRID_LW)
    for s in ax.spines.values():
        s.set_visible(True)
    ax.set_facecolor("white")


def pub_legend(ax, loc="upper left", **kw):
    """The style's compact framed legend (nothing when no artist has a label)."""
    h, l = ax.get_legend_handles_labels()
    if not h:
        return None
    opts = dict(loc=loc, frameon=True, framealpha=0.9, fontsize=PUB_LEGEND, borderpad=0.3,
                handlelength=1.2, handletextpad=0.4, labelspacing=0.25)
    opts.update(kw)
    return ax.legend(**opts)


def pub_layout(fig, pad_px=3):
    """Tight constrained-layout margins (the style's narrow borders)."""
    eng = fig.get_layout_engine()
    if eng is not None and hasattr(eng, "set"):
        eng.set(w_pad=pad_px / PUB_DPI, h_pad=pad_px / PUB_DPI, wspace=0.02, hspace=0.02)


def pub_figure(px_w=1000, px_h=650, dpi=PUB_DPI):
    """A Figure of exactly px_w x px_h pixels at the style's dpi (no pyplot)."""
    fig = Figure(figsize=(max(200, px_w) / dpi, max(140, px_h) / dpi), dpi=dpi, facecolor="white",
                 layout="constrained")
    pub_layout(fig)
    return fig


def pub_savefig(fig, path, dpi=300):
    """PNG at dpi (the figure keeps its layout, only the resolution goes up),
    or PDF / SVG with the text kept as text."""
    import matplotlib
    with matplotlib.rc_context({"pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none"}):
        fig.savefig(path, dpi=dpi, facecolor="white")


def figure_png_bytes(fig, dpi=None):
    """The figure as PNG bytes (e.g. for QPixmap.loadFromData)."""
    import io
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi or fig.dpi, facecolor="white")
    return buf.getvalue()


class PubCanvas(QWidget):
    """A matplotlib canvas in the publication style: 120 dpi, so 7/6 pt text
    looks on screen as in the Camera_calibration_GUI images; no toolbar; the
    figure always fills the widget at its pixel size."""

    def __init__(self, parent=None, min_height=140):
        super().__init__(parent)
        self.fig = Figure(dpi=PUB_DPI, facecolor="white", layout="constrained")
        pub_layout(self.fig)
        self.canvas = FigureCanvasQTAgg(self.fig)
        self.canvas.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.canvas.setMinimumHeight(min_height)
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
        v.addWidget(self.canvas, 1)
        self.setStyleSheet("background: #ffffff;")

    def draw(self):
        self.canvas.draw_idle()


# =============================================================================
# Widgets
# =============================================================================
STYLESHEET = """
    QMainWindow, QDialog { background-color: #f3f5f7; }
    QWidget { font-family: 'Arial'; font-size: 13px; color: #0f172a; }
    QLabel { font-family: 'Arial'; font-size: 13px; color: #0f172a; }
    QLabel[muted="true"] { color: #64748b; font-size: 12px; }
    QLabel[cap="true"]   { color: #0f172a; font-weight: 700; }
    QLineEdit {
        font-family: 'Courier New'; font-size: 13px; padding: 7px 10px;
        border: 1px solid #d7dee8; border-radius: 10px; background-color: #fff; color: #0f172a;
    }
    QLineEdit:focus { border: 1px solid #3b82f6; background-color: #eff6ff; }
    QSpinBox, QDoubleSpinBox, QComboBox {
        font-family: 'Arial'; font-size: 13px; padding: 6px 8px;
        border: 1px solid #d7dee8; border-radius: 10px; background-color: #fff; color: #0f172a;
    }
    QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus { border: 1px solid #3b82f6; }
    QTextEdit {
        background: #f7fafc; border: 1px solid #dde3ea;
        border-radius: 8px; padding: 8px; font-size: 12px; color: #334155;
    }
    QListWidget {
        background: #ffffff; border: 1px solid #dde3ea; border-radius: 8px; padding: 4px;
    }
    QListWidget::item:selected { background: #dbeafe; color: #1e3a8a; }
    QPushButton {
        font-family: 'Arial'; font-size: 13px; font-weight: 750; padding: 6px 14px;
        border: none; border-radius: 10px;
        background-color: #3b82f6; color: white;
    }
    QPushButton:hover    { background-color: #2563eb; }
    QPushButton:pressed  { background-color: #1d4ed8; }
    QPushButton:disabled { background-color: #cbd5e1; color: #f1f5f9; }
    QPushButton:checked  { background-color: #1d4ed8; }
    QPushButton#secondary {
        background-color: #eef2f7; color: #223046;
        border: 1px solid #d7dee8;
    }
    QPushButton#secondary:hover { background-color: #dde6f2; }
    QPushButton#secondary:checked { background-color: #bfdbfe; color: #1e3a8a; }
    QGroupBox {
        font-family: 'Arial'; font-size: 13px; font-weight: 650; color: #223046;
        background-color: #ffffff; border: 1px solid #dde3ea;
        border-radius: 14px; margin-top: 14px; padding-top: 10px;
    }
    QGroupBox::title {
        subcontrol-origin: margin; left: 14px; padding: 2px 10px;
        background-color: #dbeafe; color: #1e3a8a;
        border: 1px solid #bfdbfe; border-radius: 10px;
    }
    QTabWidget::pane { border: 1px solid #ccc; background-color: #fff; border-radius: 4px; }
    QTabBar::tab {
        background-color: #e0e0e0; padding: 6px 14px; margin-right: 2px;
        border-top-left-radius: 5px; border-top-right-radius: 5px;
    }
    QTabBar::tab:selected { background-color: #0078d7; color: white; }
    QCheckBox { spacing: 6px; font-size: 13px; }
    QMenuBar { background-color: #ffffff; }
    QMenuBar::item:selected { background-color: #dbeafe; }
"""


def style_table(t, editable=False):
    t.verticalHeader().setVisible(False)
    h = t.horizontalHeader()
    for c in range(t.columnCount()):
        h.setSectionResizeMode(c, QHeaderView.Stretch)
    if t.columnCount() > 4 and not editable:
        h.setSectionResizeMode(0, QHeaderView.ResizeToContents)
    if not editable:
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setAlternatingRowColors(True); t.setShowGrid(True)
    t.setStyleSheet("""
        QTableWidget {
            background-color: #ffffff; border: 1px solid #dde3ea; border-radius: 0px;
            gridline-color: #dde3ea; alternate-background-color: #f7fafc;
            selection-background-color: #dbeafe; selection-color: #0f172a;
        }
    """)
    h.setStyleSheet("""
        QHeaderView::section {
            background-color: #f0f4f8; color: #475569; font-weight: 800;
            border: none; border-right: 1px solid #dde3ea; border-bottom: 2px solid #94a3b8;
            padding: 6px 10px; font-size: 12px;
        }
    """)
    t.verticalHeader().setDefaultSectionSize(26)


def table_cell(text, align=Qt.AlignCenter):
    it = QTableWidgetItem(text); it.setTextAlignment(align)
    f = QFont("Consolas"); f.setPointSize(9); it.setFont(f)
    return it
