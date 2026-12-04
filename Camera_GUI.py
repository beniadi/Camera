# -*- coding: utf-8 -*-
"""
Camera_GUI.py - GUI for a Basler camera (pypylon).

  * Camera card: connect / disconnect, pixel format, exposure time (µs) + auto,
    gain (dB) + auto
  * Save card: save folder (suggested <program folder>/Result/Images/YYMMDD, the
    user can choose another one), file type, Capture (one image from the live
    stream, with the camera settings as a .pfs file next to it)
  * Burst shoot: exposures Start .. End, linear (Start + k*Interval) or log
    spaced (N exposures), F averaged frames; for every exposure
        connect -> set exposure -> capture F frames -> disconnect -> save
    each burst in its own subfolder Burst_<n>_<HHMMSS> of the save folder;
    plus, per burst (each switched on / off in Settings -> Burst Analysis), a
    CSV (exposure, gain, mean, std, max, p99.9, saturated - of the frame and of
    the ROI), one plot per statistic (mean / max / p99.9 vs exposure, the
    whole frame and the ROI in the same plot) and the camera settings (.pfs)
  * Live preview (always the whole frame): an ROI drawn with the left mouse
    button opens a window with the ROI enlarged; stats and histogram are then of
    the ROI; saturated pixels marked red
  * Histogram (log scale), Settings -> Language (English / 한국어 - i18n.py,
    i18n_ko.py), Help -> How to use (F1)

All camera access runs in one worker thread (CameraWorker); the GUI only posts
commands to it and receives frames / status through Qt signals.
"""
from __future__ import annotations

import contextlib
import csv
import io
import math
import os
import queue
import sys
import threading
import time
from datetime import datetime

import numpy as np

try:
    import cv2
except Exception:
    cv2 = None

try:
    from pypylon import pylon
except Exception:
    pylon = None

from PyQt5.QtCore import QPointF, QRectF, Qt, QThread, QTimer, QUrl, pyqtSignal
from PyQt5.QtGui import QColor, QDesktopServices, QImage, QKeySequence, QPainter, QPen, QPixmap
from PyQt5.QtWidgets import (QAction, QActionGroup, QApplication, QCheckBox, QComboBox, QDialog,
                             QDoubleSpinBox, QFileDialog, QFormLayout, QFrame, QGroupBox, QHBoxLayout,
                             QLabel, QMainWindow, QMenu, QMessageBox, QProgressBar, QPushButton,
                             QScrollArea, QSizePolicy, QSpinBox, QSplitter, QTextBrowser, QVBoxLayout,
                             QWidget)

import i18n
from i18n import tr
from gui_common import (HERE as APP_DIR, STYLESHEET, C_DATA, FIG_SAVE_DPI, FIG_SAVE_H, FIG_SAVE_W,
                        InteractiveFigure, block_border_resize, config_dir, fig_axes, fig_legend, fig_rule,
                        fit_to_screen, line_style, load_json, new_figure, save_figure, save_json, series_style)

SETTINGS_FILE = os.path.join(config_dir(), "camera_gui_settings.json")

PIXEL_BITS = {"Mono8": 8, "Mono10": 10, "Mono12": 12, "Mono16": 16}

DEFAULTS = {
    "device_serial": "",
    "pixel_format": "Mono8",
    "exposure_us": 1000.0,
    "auto_exposure": False,
    "gain_db": 0.0,
    "auto_gain": False,
    "burst_spacing": "Linear",   # Linear: Start + k*Interval; Log: burst_count exposures, log spaced
    "burst_start_us": 100.0,
    "burst_interval_us": 100.0,
    "burst_end_us": 1000.0,
    "burst_count": 10,
    "burst_frames": 1,           # frames captured per exposure
    "burst_format": "PNG",
    "image_folder": "",          # "" = the suggested folder Result/Images/YYMMDD
    "mark_saturated": True,
    "save_pfs": True,            # camera settings (.pfs) next to every capture / burst
    # Settings -> Burst Analysis: what is made from a burst besides its images
    "burst_csv": True,           # burst_<time>.csv: exposure, gain, statistics per image
    "plot_mean": True,           # burst_<time>_mean.png (whole frame + ROI)
    "plot_max": True,            # burst_<time>_max.png
    "plot_pct": True,            # burst_<time>_p99.9.png
    "burst_percentile": 99.9,    # the percentile of the CSV column and of its plot
    "language": "en",
}

PANEL_W = 330
CAPTURE_OK = "✓ Saved"           # the Capture button for a moment after a capture
CAPTURE_FAIL = "✗ Not saved"
SAT_RGB = (220, 38, 38)          # saturated pixels in the preview (#dc2626)


def suggested_folder(day: datetime | None = None) -> str:
    day = day or datetime.now()
    return os.path.join(APP_DIR, "Result", "Images", day.strftime("%y%m%d"))


def next_burst_folder(parent: str, when: datetime | None = None) -> str:
    """parent/Burst_N_HHMMSS for a new burst (HHMMSS = start time, the same as in
    the burst's file names): N = 1 + the highest Burst_N.. already in parent (so
    numbers are never reused, even after a folder was deleted)."""
    n = 0
    if os.path.isdir(parent):
        for d in os.listdir(parent):
            num = d[6:].split("_")[0]
            if d.startswith("Burst_") and num.isdigit() and os.path.isdir(os.path.join(parent, d)):
                n = max(n, int(num))
    return os.path.join(parent, "Burst_%d_%s" % (n + 1, (when or datetime.now()).strftime("%H%M%S")))


def exposure_list(start: float, end: float, spacing: str, interval: float = 0.0, count: int = 0) -> list:
    """Exposures (µs) of a burst: Linear Start, Start+Interval, .. <= End;
    Log `count` exposures from Start to End, equal ratios (0.1 µs steps, no doubles)."""
    if end < start:
        return []
    if spacing == "Log":
        if count < 1:
            return []
        if count == 1 or end == start:
            return [round(start, 1)]
        out = []
        for v in np.geomspace(start, end, int(count)):
            v = round(float(v), 1)
            if not out or v > out[-1]:
                out.append(v)
        return out
    if interval <= 0:
        return []
    n = int(np.floor((end - start) / interval + 1e-9)) + 1
    return [round(start + i * interval, 6) for i in range(n)]


def fmt_name(v: float) -> str:
    """A number for a file name: 1.5 -> '1p5', 20 -> '20'."""
    s = ("%.3f" % v).rstrip("0").rstrip(".")
    return s.replace(".", "p")


def save_image(path: str, img: np.ndarray):
    """Lossless save (PNG / TIFF), 8- or 16-bit, safe for any Windows path."""
    ext = os.path.splitext(path)[1].lower()
    if cv2 is not None:
        ok, buf = cv2.imencode(ext, img)
        if not ok:
            raise RuntimeError("image encoding failed")
        buf.tofile(path)
        return
    from PIL import Image
    Image.fromarray(img).save(path)


def unique_path(path: str) -> str:
    """path, or path with -2, -3, .. before the extension if it exists."""
    if not os.path.exists(path):
        return path
    base, ext = os.path.splitext(path)
    k = 2
    while os.path.exists("%s-%d%s" % (base, k, ext)):
        k += 1
    return "%s-%d%s" % (base, k, ext)


def crop(img: np.ndarray, roi):
    """The ROI [x, y, w, h] of img (clipped to the image), or img without one."""
    if not roi:
        return img
    h, w = img.shape[:2]
    x0, y0 = max(0, int(roi[0])), max(0, int(roi[1]))
    x1, y1 = min(w, int(roi[0] + roi[2])), min(h, int(roi[1] + roi[3]))
    if x1 - x0 < 1 or y1 - y0 < 1:
        return img
    return img[y0:y1, x0:x1]


def pct_name(p: float) -> str:
    """99.9 -> 'p99.9' (file names, CSV header)."""
    return "p%g" % p


def frame_stats(frames: list, avg: np.ndarray, full: int, pct: float) -> dict:
    """Statistics of one exposure of a burst.
    mean / std: mean of the frame means and their std (frame to frame);
    max / pct: of the AVERAGED image avg, so averaging frames makes them steadier;
    sat: share of pixels at full scale in the raw frames (a pixel clipped in one
    frame makes the average wrong even when the average is below full scale)."""
    means = [float(f.mean()) for f in frames]
    return {"mean": float(np.mean(means)),
            "std": float(np.std(means, ddof=1)) if len(means) > 1 else 0.0,
            "max": float(avg.max()),
            "pct": float(np.percentile(avg, pct)),
            "sat": float(np.mean([100.0 * np.count_nonzero(f >= full) / f.size for f in frames]))}


# the burst plots: (settings key, stat, file suffix, y label); one file per stat,
# the whole frame and the ROI in the same plot
BURST_PLOTS = (("plot_mean", "mean", "mean", "mean intensity (DN)"),
               ("plot_max", "max", "max", "max intensity (DN)"),
               ("plot_pct", "pct", None, "%s percentile intensity (DN)"))


BURST_DISCARD = 1      # frames thrown away at the start of each burst grab (first frame is off)
SAT_LIMIT = 0.001     # % of pixels at full scale still counted as "not saturated" (hot pixels)


def log_axis_ticks(axis, values):
    """Readable labels on a log axis instead of only 10^1, 10^2: plain numbers at
    the measured values when the range is under a decade (and there are not too
    many), else at 1-2-5 x 10^k."""
    from matplotlib.ticker import FixedLocator, FuncFormatter, NullFormatter
    lo, hi = min(values), max(values)
    if lo <= 0:
        return
    vals = sorted(set(round(v, 1) for v in values))
    if hi / lo < 10 and len(vals) <= 12:
        ticks = vals
    else:
        k0, k1 = math.floor(math.log10(lo)), math.ceil(math.log10(hi))
        ticks = [m * 10.0 ** k for k in range(k0, k1 + 1) for m in (1, 2, 5)
                 if lo / 1.05 <= m * 10.0 ** k <= hi * 1.05]
    axis.set_major_locator(FixedLocator(ticks))
    axis.set_major_formatter(FuncFormatter(lambda v, _: "%g" % v))
    axis.set_minor_formatter(NullFormatter())


OPT_COLOR = "#16a34a"
HIST_TOP = "#eb6834"    # the brightest pixels above the percentile in the live histogram


def hist_percentile(counts: np.ndarray, pct: float) -> float:
    """The pct-th percentile of the pixels behind a histogram (bin i = value i),
    the same value as np.percentile(pixels, pct) (linear interpolation)."""
    cdf = np.cumsum(counts)
    total = int(cdf[-1])
    if total == 0:
        return 0.0
    r = pct / 100.0 * (total - 1)                     # rank in the sorted pixels
    lo = int(np.searchsorted(cdf, math.floor(r) + 1))
    hi = int(np.searchsorted(cdf, math.ceil(r) + 1))
    return lo + (hi - lo) * (r - math.floor(r))


def optimum_row(rows: list, has_roi: bool):
    """The burst row with the longest exposure that is not saturated (ROI if
    there is one, else the whole frame); None when every exposure saturates."""
    area = "roi" if has_roi else "frame"
    ok = [r for r in rows if r[area]["sat"] <= SAT_LIMIT]
    return max(ok, key=lambda r: r["exposure_read"]) if ok else None


def save_burst_plot(path: str, rows: list, has_roi: bool, stat: str, ylabel: str, full: int, log_x: bool):
    """One statistic (mean / max / pct) vs exposure time (gui_common plot format,
    300 dpi): the whole frame and, with an ROI, the ROI in the same plot (legend
    under it).  The mean carries the frame-to-frame std as error bar.
    The optimum exposure is marked: the longest one whose raw frames are not
    saturated (at most SAT_LIMIT % of pixels at full scale) in the ROI, or in the
    whole frame without an ROI - the brightest image that is still valid."""
    fig = new_figure(FIG_SAVE_W, FIG_SAVE_H, FIG_SAVE_DPI)
    ax = fig.add_subplot(111)
    x = [r["exposure_read"] for r in rows]
    series = [("whole frame", "frame")] + ([("ROI", "roi")] if has_roi else [])
    for i, (label, area) in enumerate(series):
        y = [r[area][stat] for r in rows]
        st = series_style(i, len(x), len(series))
        st["markevery"] = 1                      # every point is a measurement
        e = [r[area]["std"] for r in rows] if stat == "mean" else []
        ax.errorbar(x, y, yerr=e if any(e) else None, capsize=2, elinewidth=0.8, label=label, **st)
    fig_rule(ax, full, "full scale", axis="y")
    if log_x:
        ax.set_xscale("log")
    ax.set_ylim(0, full * 1.08)
    fig_axes(ax, "exposure time (µs)", ylabel)
    if log_x:
        log_axis_ticks(ax.xaxis, x)
    opt = optimum_row(rows, has_roi)
    if opt is not None:
        area = "roi" if has_roi else "frame"
        xo, yo = opt["exposure_read"], opt[area][stat]
        ax.axvline(xo, color=OPT_COLOR, lw=1.0, ls=":", zorder=1)
        ax.plot([xo], [yo], "o", ms=10, mfc="none", mec=OPT_COLOR, mew=1.6, zorder=5)
        ax.get_xlim()                                    # settle the autoscaled limits
        right = ax.transAxes.inverted().transform(ax.transData.transform((xo, yo)))[0] > 0.6
        ax.annotate("optimum: %g µs\n%.0f DN, not saturated" % (round(xo, 1), yo), (xo, yo),
                    (-10 if right else 10, -28), textcoords="offset points", ha="right" if right else "left",
                    fontsize=8, fontweight="bold", color=OPT_COLOR,
                    bbox=dict(boxstyle="round,pad=0.25", fc="white", ec=OPT_COLOR, lw=0.6, alpha=0.9))
    if has_roi:
        h, l = ax.get_legend_handles_labels()
        fig_legend(fig, h, l, FIG_SAVE_W)
    save_figure(fig, path)


# ─────────────────────────────────────────────────────────────────────────────
# Camera worker (µs)
# ─────────────────────────────────────────────────────────────────────────────
def _node(cam, *names):
    """First of `names` that exists and is readable on this camera, else None."""
    for n in names:
        try:
            nd = getattr(cam, n)
            nd.GetValue()
            return nd
        except Exception:
            continue
    return None


def _set_clamped(nd, v):
    try:
        v = min(max(float(v), nd.GetMin()), nd.GetMax())
    except Exception:
        pass
    nd.SetValue(v)


class CameraWorker(QThread):
    devices_found = pyqtSignal(list)            # [(label, serial)]
    connected_changed = pyqtSignal(bool, dict)  # connected, camera info
    frame_ready = pyqtSignal(object, dict)      # image (np.ndarray), info
    readback = pyqtSignal(dict)                 # exposure / gain while in auto mode
    message = pyqtSignal(str)
    burst_progress = pyqtSignal(int, int)       # done, total (exposures)
    burst_finished = pyqtSignal(str, int, int, bool)  # folder, saved, total, cancelled
    capture_done = pyqtSignal(bool, str)        # saved?, path (or the reason it was not)

    def __init__(self):
        super().__init__()
        self._q: queue.Queue = queue.Queue()
        self._quit = threading.Event()
        self.cancel_burst = threading.Event()
        self._capture = None             # (folder, fmt, pfs) of a pending single capture
        self.cam = None
        self.s = {"device_serial": "", "pixel_format": "Mono8", "exposure_us": 1000.0,
                  "auto_exposure": False, "gain_db": 0.0, "auto_gain": False}

    # ---- called from the GUI thread ----
    def post(self, cmd: str, **kw):
        self._q.put((cmd, kw))

    def shutdown(self):
        self.cancel_burst.set()
        self._quit.set()
        self.post("quit")
        self.wait(5000)

    # ---- thread ----
    def run(self):
        n_frames, t_fps, fps = 0, time.time(), 0.0
        last_emit = last_rb = 0.0
        while not self._quit.is_set():
            live = self._grabbing()
            try:
                cmd, kw = self._q.get(timeout=0.001 if live else 0.05)
            except queue.Empty:
                cmd = None
            if cmd is not None:
                if cmd == "quit":
                    break
                try:
                    getattr(self, "_cmd_" + cmd)(**kw)
                except Exception as e:
                    self.message.emit("%s failed: %s" % (cmd, e))
                continue
            if not live:
                continue
            try:
                res = self.cam.RetrieveResult(500, pylon.TimeoutHandling_Return)
            except Exception as e:
                self.message.emit("Camera lost: %s" % e)
                self._close()
                self.connected_changed.emit(False, {})
                continue
            if not res:
                continue
            try:
                if not res.GrabSucceeded():
                    continue
                img = res.Array.copy()
            finally:
                res.Release()
            if self._capture is not None:
                folder, fmt, pfs = self._capture
                self._capture = None
                self._save_capture(img, folder, fmt, pfs)
            n_frames += 1
            now = time.time()
            if now - t_fps >= 1.0:
                fps = n_frames / (now - t_fps)
                n_frames, t_fps = 0, now
            if now - last_emit >= 0.03:                 # ~30 Hz to the screen
                last_emit = now
                self.frame_ready.emit(img, {"pixel_format": self.s["pixel_format"], "fps": fps})
            if now - last_rb >= 0.5 and (self.s["auto_exposure"] or self.s["auto_gain"]):
                last_rb = now
                self.readback.emit(self._read_values())
        self._close()

    # ---- helpers ----
    def _grabbing(self) -> bool:
        try:
            return self.cam is not None and self.cam.IsGrabbing()
        except Exception:
            return False

    def _open(self):
        if pylon is None:
            raise RuntimeError("pypylon is not installed")
        tl = pylon.TlFactory.GetInstance()
        devs = tl.EnumerateDevices()
        if not devs:
            raise RuntimeError("no Basler camera found")
        dev = next((d for d in devs if d.GetSerialNumber() == self.s["device_serial"]), devs[0])
        cam = pylon.InstantCamera(tl.CreateDevice(dev))
        cam.Open()
        self.cam = cam

    def _close(self):
        if self.cam is None:
            return
        try:
            if self.cam.IsGrabbing():
                self.cam.StopGrabbing()
        except Exception:
            pass
        try:
            if self.cam.IsOpen():
                self.cam.Close()
        except Exception:
            pass
        try:
            self.cam.DestroyDevice()
        except Exception:
            pass
        self.cam = None

    def _configure(self, exposure_us=None, manual=False):
        """Apply self.s to the open camera (pixel format only while not grabbing).
        manual=True forces auto exposure and auto gain off (burst)."""
        cam = self.cam
        pf = self.s["pixel_format"]
        try:
            if not cam.IsGrabbing() and cam.PixelFormat.GetValue() != pf:
                cam.PixelFormat.SetValue(pf)
        except Exception as e:
            self.message.emit("Pixel format %s not set: %s" % (pf, e))
            self.s["pixel_format"] = cam.PixelFormat.GetValue()

        auto_exp = False if manual else self.s["auto_exposure"]
        auto_gain = False if manual else self.s["auto_gain"]
        try:
            cam.ExposureAuto.SetValue("Continuous" if auto_exp else "Off")
        except Exception:
            pass
        if not auto_exp:
            nd = _node(cam, "ExposureTime", "ExposureTimeAbs")
            if nd is not None:
                _set_clamped(nd, self.s["exposure_us"] if exposure_us is None else exposure_us)
        try:
            cam.GainAuto.SetValue("Continuous" if auto_gain else "Off")
        except Exception:
            pass
        if not auto_gain:
            nd = _node(cam, "Gain")
            if nd is not None:
                _set_clamped(nd, self.s["gain_db"])

    def _read_values(self) -> dict:
        out = {}
        nd = _node(self.cam, "ExposureTime", "ExposureTimeAbs") if self.cam else None
        if nd is not None:
            out["exposure_us"] = float(nd.GetValue())
        nd = _node(self.cam, "Gain") if self.cam else None
        if nd is not None:
            out["gain_db"] = float(nd.GetValue())
        return out

    def _save_pfs(self, path: str):
        """The camera's settings as a pylon feature file (opens in pylon Viewer)."""
        try:
            pylon.FeaturePersistence.Save(path, self.cam.GetNodeMap())
        except Exception as e:
            self.message.emit("Camera settings not saved: %s" % e)

    def _info(self) -> dict:
        cam = self.cam
        di = cam.GetDeviceInfo()
        info = {"model": di.GetModelName(), "serial": di.GetSerialNumber()}
        nd = _node(cam, "ExposureTime", "ExposureTimeAbs")
        if nd is not None:
            info["exposure_range_us"] = (float(nd.GetMin()), float(nd.GetMax()))
        nd = _node(cam, "Gain")
        if nd is not None:
            info["gain_range"] = (float(nd.GetMin()), float(nd.GetMax()))
        try:
            info["pixel_formats"] = [p for p in cam.PixelFormat.Symbolics if p in PIXEL_BITS]
        except Exception:
            info["pixel_formats"] = ["Mono8"]
        info["pixel_format"] = self.s["pixel_format"]
        info["width"], info["height"] = int(cam.Width.GetValue()), int(cam.Height.GetValue())
        info.update(self._read_values())
        return info

    # ---- commands ----
    def _cmd_enumerate(self):
        if pylon is None:
            self.devices_found.emit([])
            self.message.emit("pypylon is not installed")
            return
        devs = pylon.TlFactory.GetInstance().EnumerateDevices()
        self.devices_found.emit([("%s  (%s)" % (d.GetModelName(), d.GetSerialNumber()),
                                  d.GetSerialNumber()) for d in devs])

    def _cmd_connect(self, settings: dict):
        self.s.update(settings)
        self._close()
        try:
            self._open()
            self._configure()
            info = self._info()
            self.cam.StartGrabbing(pylon.GrabStrategy_LatestImageOnly)
        except Exception:
            self._close()
            self.connected_changed.emit(False, {})
            raise
        self.connected_changed.emit(True, info)
        self.message.emit("Connected: %s (%s)" % (info["model"], info["serial"]))

    def _cmd_capture(self, folder: str, fmt: str, pfs: bool = True):
        """Save the next live frame (normal shoot, current settings)."""
        if not self._grabbing():
            self.message.emit("Connect the camera first")
            self.capture_done.emit(False, "Connect the camera first")
            return
        self._capture = (folder, fmt, pfs)

    def _save_capture(self, img, folder, fmt, pfs=True):
        exp = self._read_values().get("exposure_us", self.s["exposure_us"])
        name = "%s_exp%sus%s" % (datetime.now().strftime("%y%m%d_%H%M%S"), fmt_name(exp),
                                 ".tif" if fmt == "TIFF" else ".png")
        try:
            os.makedirs(folder, exist_ok=True)
            path = unique_path(os.path.join(folder, name))
            save_image(path, img)
        except Exception as e:
            self.message.emit("Save %s failed: %s" % (name, e))
            self.capture_done.emit(False, str(e))
            return
        if pfs:
            self._save_pfs(os.path.splitext(path)[0] + ".pfs")
        self.message.emit("Saved %s" % os.path.basename(path))
        self.capture_done.emit(True, path)

    def _cmd_disconnect(self):
        was = self.cam is not None
        self._close()
        self.connected_changed.emit(False, {})
        if was:
            self.message.emit("Disconnected")

    def _cmd_apply(self, settings: dict):
        pf_changed = settings.get("pixel_format", self.s["pixel_format"]) != self.s["pixel_format"]
        self.s.update(settings)
        if self.cam is None:
            return
        if pf_changed:
            self.cam.StopGrabbing()
        self._configure()
        if pf_changed:
            self.cam.StartGrabbing(pylon.GrabStrategy_LatestImageOnly)
        self.readback.emit(self._read_values())

    def _cmd_burst(self, settings: dict, exposures_us: list, frames: int, fmt: str, folder: str,
                   roi, log_x: bool, pfs: bool = True, analysis: dict | None = None):
        """analysis: which outputs (Settings -> Burst Analysis): burst_csv, plot_mean,
        plot_max, plot_pct (True / False) and pct (the percentile, e.g. 99.9)."""
        an = dict(burst_csv=True, plot_mean=True, plot_max=True, plot_pct=True, pct=99.9)
        an.update(analysis or {})
        pct = float(an["pct"])
        do_stats = any(an[k] for k in ("burst_csv", "plot_mean", "plot_max", "plot_pct"))
        self.s.update(settings)
        self.cancel_burst.clear()
        resume_live = self.cam is not None
        self._close()
        if resume_live:
            self.connected_changed.emit(False, {})

        start = datetime.now()
        stamp = start.strftime("%y%m%d_%H%M%S")
        ext = ".tif" if fmt == "TIFF" else ".png"
        frames = max(1, int(frames))
        total, saved = len(exposures_us), 0
        full = (1 << PIXEL_BITS.get(self.s["pixel_format"], 8)) - 1
        digits = max(2, len(str(total)))
        try:
            folder = next_burst_folder(folder, start)   # every burst in its own Burst_N_HHMMSS
            os.makedirs(folder, exist_ok=True)
            fh = (open(os.path.join(folder, "burst_%s.csv" % stamp), "w", newline="", encoding="utf-8-sig")
                  if an["burst_csv"] else contextlib.nullcontext(io.StringIO()))
        except Exception as e:
            self.message.emit("Save folder not usable: %s" % e)
            self.burst_finished.emit(folder, 0, total, False)
            if resume_live:
                self._cmd_connect(settings={})
            return
        self.message.emit("Burst: %d images to %s" % (total, folder))
        self.burst_progress.emit(0, total)

        rows, pfs_saved = [], not pfs
        pn = pct_name(pct)
        with fh as f_csv:
            wr = csv.writer(f_csv)
            head = ["index", "exposure set [µs]", "exposure read [µs]", "gain [dB]", "pixel format",
                    "averaged frames", "mean [DN]", "frame mean std [DN]", "max [DN]", "%s [DN]" % pn,
                    "saturated [%]"]
            if roi:
                head += ["ROI x [px]", "ROI y [px]", "ROI width [px]", "ROI height [px]",
                         "ROI mean [DN]", "ROI frame mean std [DN]", "ROI max [DN]", "ROI %s [DN]" % pn,
                         "ROI saturated [%]"]
            wr.writerow(head + ["file"])
            for i, exp in enumerate(exposures_us, 1):
                if self.cancel_burst.is_set() or self._quit.is_set():
                    break
                imgs = []
                try:
                    # 1. connect  2. set exposure  3. capture the frames
                    self._open()
                    self._configure(exposure_us=exp, manual=True)
                    vals = self._read_values()
                    exp_read = vals.get("exposure_us", exp)
                    if not pfs_saved:
                        self._save_pfs(os.path.join(folder, "burst_%s.pfs" % stamp))
                        pfs_saved = True
                    # the first frame after the grab starts is not like the others
                    # (measured: brighter or darker by up to 30 %, partly saturated):
                    # grab BURST_DISCARD extra frames and throw them away
                    self.cam.StartGrabbingMax(frames + BURST_DISCARD)
                    for k in range(frames + BURST_DISCARD):
                        res = self.cam.RetrieveResult(int(exp / 1000.0) + 5000,
                                                      pylon.TimeoutHandling_ThrowException)
                        try:
                            if not res.GrabSucceeded():
                                raise RuntimeError(res.GetErrorDescription())
                            if k >= BURST_DISCARD:
                                imgs.append(res.Array.copy())
                        finally:
                            res.Release()
                except Exception as e:
                    self.message.emit("Image %d (%.1f µs) failed: %s" % (i, exp, e))
                    self.burst_progress.emit(i, total)
                    continue
                finally:
                    # 4. disconnect (also when the capture failed)
                    self._close()
                # 5. save
                # the frames averaged pixel by pixel into ONE image: TIFF keeps the
                # average exactly (32-bit float), PNG rounds it to the camera's bit depth
                if frames > 1:
                    avg = np.mean(np.stack(imgs).astype(np.float64), axis=0)
                    shown = np.clip(np.rint(avg), 0, full).astype(imgs[0].dtype)
                    out = avg.astype(np.float32) if fmt == "TIFF" else shown
                else:
                    avg = shown = out = imgs[0]
                name = "%s_%0*d_exp%sus%s%s" % (stamp, digits, i, fmt_name(exp_read),
                                                "_avg%d" % frames if frames > 1 else "", ext)
                try:
                    save_image(os.path.join(folder, name), out)
                except Exception as e:
                    self.message.emit("Save %s failed: %s" % (name, e))
                    continue
                saved += 1
                if do_stats:
                    st = frame_stats(imgs, avg, full, pct)
                    row = {"exposure_read": exp_read, "frame": st}
                    line = [i, "%.3f" % exp, "%.3f" % exp_read, "%.3f" % vals.get("gain_db", float("nan")),
                            self.s["pixel_format"], frames, "%.3f" % st["mean"], "%.3f" % st["std"],
                            "%.3f" % st["max"], "%.3f" % st["pct"], "%.4f" % st["sat"]]
                    if roi:
                        rs = frame_stats([crop(f, roi) for f in imgs], crop(avg, roi), full, pct)
                        row["roi"] = rs
                        line += [int(roi[0]), int(roi[1]), int(roi[2]), int(roi[3]), "%.3f" % rs["mean"],
                                 "%.3f" % rs["std"], "%.3f" % rs["max"], "%.3f" % rs["pct"],
                                 "%.4f" % rs["sat"]]
                    wr.writerow(line + [name])
                    f_csv.flush()
                    rows.append(row)
                self.frame_ready.emit(shown, {"pixel_format": self.s["pixel_format"],
                                                 "burst": (i, total, exp_read)})
                self.burst_progress.emit(i, total)

        # one plot per statistic: burst_<time>_mean.png, _max.png, _p99.9.png,
        # each with the whole frame and (if drawn) the ROI
        for key, stat, suffix, ylabel in BURST_PLOTS:
            if not rows or not an[key]:
                continue
            suffix = suffix or pn
            if "%s" in ylabel:
                ylabel = ylabel % (pn[1:] + "th")
            try:
                save_burst_plot(os.path.join(folder, "burst_%s_%s.png" % (stamp, suffix)),
                                rows, bool(roi), stat, ylabel, full, log_x)
            except Exception as e:
                self.message.emit("Plot not saved: %s" % e)
        cancelled = self.cancel_burst.is_set()
        self.message.emit(("Burst stopped: %d of %d exposures saved" if cancelled else
                           "Burst done: %d of %d exposures saved") % (saved, total))
        self.burst_finished.emit(folder, saved, total, cancelled)
        if resume_live and not self._quit.is_set():
            self._cmd_connect(settings={})


# ─────────────────────────────────────────────────────────────────────────────
# Widgets
# ─────────────────────────────────────────────────────────────────────────────
def _spin(lo, hi, dec, step, suffix):
    sb = QDoubleSpinBox()
    sb.setRange(lo, hi)
    sb.setDecimals(dec)
    sb.setSingleStep(step)
    sb.setSuffix(suffix)
    sb.setKeyboardTracking(False)
    sb.setAlignment(Qt.AlignRight)
    return sb


def _ispin(lo, hi):
    sb = QSpinBox()
    sb.setRange(lo, hi)
    sb.setKeyboardTracking(False)
    sb.setAlignment(Qt.AlignRight)
    return sb


def _secondary(text):
    b = QPushButton(text)
    b.setObjectName("secondary")
    return b


def _fit_width(button, texts):
    """Minimum width that fits the longest of texts (every language) in the
    stylesheet's bold 13 px Arial with its 14 px padding - sizeHint() cannot be
    used: the button has no parent yet, so the stylesheet does not apply."""
    from PyQt5.QtGui import QFont, QFontMetrics
    f = QFont("Arial")
    f.setPixelSize(13)
    f.setBold(True)
    fm = QFontMetrics(f)
    button.setMinimumWidth(max(fm.horizontalAdvance(t) for t in texts) + 2 * 14 + 16)


def _right_row(*widgets):
    row = QHBoxLayout()
    row.addStretch(1)
    for w in widgets:
        row.addWidget(w)
    return row


def short_folder(path: str) -> str:
    """The save folder as shown: relative to the program folder when inside it
    (Result/Images/261204), else its last two parts (Data/Exposure_test)."""
    path = os.path.normpath(path)
    try:
        rel = os.path.relpath(path, APP_DIR)
        if not rel.startswith(".."):
            return rel
    except ValueError:                    # another drive
        pass
    parts = [p for p in path.replace("/", "\\").split("\\") if p]
    return "\\".join(parts[-2:])


class FolderLabel(QLabel):
    """The save folder, short (short_folder); full path as tooltip; a click
    opens the folder."""

    def __init__(self, on_click):
        super().__init__("")
        self._on_click = on_click
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setStyleSheet("color: #1d4ed8;")

    def set_folder(self, path):
        self.setText(short_folder(path))
        self.setToolTip(os.path.normpath(path))

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._on_click()
        super().mousePressEvent(e)


class ImageView(QWidget):
    """The live image, always whole with its aspect ratio kept.  A drag with
    the left mouse button draws the ROI (roi_changed)."""
    roi_changed = pyqtSignal(object)      # [x, y, w, h] in image pixels, or None

    def __init__(self, placeholder=""):
        super().__init__()
        self._pix = None
        self._placeholder = placeholder
        self._drag = None                 # ROI start (image px) while drawing
        self._drag_now = None
        self.roi = None
        self._flash = 0.0                 # white shutter flash over the image, 1 -> 0
        self._flash_timer = QTimer(self)
        self._flash_timer.setInterval(16)
        self._flash_timer.timeout.connect(self._fade_flash)
        self.setMinimumSize(240, 180)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.setCursor(Qt.CrossCursor)

    def flash(self):
        """A short white flash over the image, like a camera shutter (~0.3 s)."""
        self._flash = 1.0
        self._flash_timer.start()
        self.update()

    def _fade_flash(self):
        self._flash = max(0.0, self._flash - 0.055)
        if self._flash <= 0.0:
            self._flash_timer.stop()
        self.update()

    def set_placeholder(self, text):
        self._placeholder = text
        self._pix = None
        self.update()

    def set_image(self, pixmap):
        self._pix = pixmap
        if self.roi and pixmap is not None and (self.roi[0] >= pixmap.width() or self.roi[1] >= pixmap.height()):
            self.set_roi(None)
        self.update()

    def set_roi(self, roi):
        self.roi = list(roi) if roi else None
        self.update()
        self.roi_changed.emit(self.roi)

    def _view(self):
        """(scale, ox, oy): screen = o + scale * image."""
        iw, ih = self._pix.width(), self._pix.height()
        s = min(self.width() / iw, self.height() / ih)
        return s, (self.width() - iw * s) / 2.0, (self.height() - ih * s) / 2.0

    def _to_image(self, pos):
        s, ox, oy = self._view()
        return (pos.x() - ox) / s, (pos.y() - oy) / s

    def _rect_from(self, a, b):
        iw, ih = self._pix.width(), self._pix.height()
        x0, x1 = sorted((min(max(a[0], 0), iw), min(max(b[0], 0), iw)))
        y0, y1 = sorted((min(max(a[1], 0), ih), min(max(b[1], 0), ih)))
        return [int(x0), int(y0), int(round(x1 - x0)), int(round(y1 - y0))]

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#0f172a"))
        if self._pix is None:
            p.setPen(QColor("#94a3b8"))
            p.drawText(self.rect(), Qt.AlignCenter, self._placeholder)
            return
        s, ox, oy = self._view()
        p.setRenderHint(QPainter.SmoothPixmapTransform, s < 1.0)
        p.drawPixmap(QRectF(ox, oy, self._pix.width() * s, self._pix.height() * s), self._pix,
                     QRectF(0, 0, self._pix.width(), self._pix.height()))
        if self._flash > 0.0:
            p.fillRect(QRectF(ox, oy, self._pix.width() * s, self._pix.height() * s),
                       QColor(255, 255, 255, int(220 * self._flash)))
        roi = self.roi
        if self._drag is not None and self._drag_now is not None:
            roi = self._rect_from(self._drag, self._drag_now)
        if roi:
            pen = QPen(QColor("#facc15"))
            pen.setWidthF(1.5)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawRect(QRectF(ox + roi[0] * s, oy + roi[1] * s, roi[2] * s, roi[3] * s))

    def mousePressEvent(self, e):
        if self._pix is not None and e.button() == Qt.LeftButton:
            self._drag = self._to_image(e.pos())
            self._drag_now = None

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            self._drag_now = self._to_image(e.pos())
            self.update()

    def mouseReleaseEvent(self, e):
        if self._drag is not None and e.button() == Qt.LeftButton:
            a, b = self._drag, self._to_image(e.pos())
            self._drag = self._drag_now = None
            r = self._rect_from(a, b)
            if r[2] >= 4 and r[3] >= 4:         # smaller is a click, not an ROI
                self.set_roi(r)
            else:
                self.update()


class PixmapView(QWidget):
    """A pixmap scaled to the widget with its aspect ratio kept; enlarged
    pixels stay sharp (no smoothing), so single pixels can be seen."""

    def __init__(self):
        super().__init__()
        self._pix = None
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_pixmap(self, pix):
        self._pix = pix
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#0f172a"))
        if self._pix is None or self._pix.isNull():
            return
        iw, ih = self._pix.width(), self._pix.height()
        s = min(self.width() / iw, self.height() / ih)
        p.setRenderHint(QPainter.SmoothPixmapTransform, s < 1.0)
        p.drawPixmap(QRectF((self.width() - iw * s) / 2.0, (self.height() - ih * s) / 2.0, iw * s, ih * s),
                     self._pix, QRectF(0, 0, iw, ih))


class RoiWindow(QDialog):
    """The ROI, enlarged and live, in a window of its own.  Closing it removes
    the ROI (back to the whole frame)."""
    closed = pyqtSignal()
    MAX_SIDE = 560                    # px, the longer side when the window opens

    def __init__(self, parent):
        super().__init__(parent)
        self.setStyleSheet(STYLESHEET)
        v = QVBoxLayout(self)
        v.setContentsMargins(6, 6, 6, 6)
        self.view = PixmapView()
        v.addWidget(self.view)

    def open_for(self, roi):
        self.setWindowTitle("ROI  x %d  y %d  %d × %d px" % tuple(roi))
        k = self.MAX_SIDE / max(roi[2], roi[3])
        self.resize(max(200, int(roi[2] * k)) + 12, max(150, int(roi[3] * k)) + 12)
        self.view.set_pixmap(None)
        self.show()
        self.raise_()

    def set_pixmap(self, pix):
        self.view.set_pixmap(pix)

    def reject(self):                 # (x) and Esc both end here
        self.closed.emit()
        super().reject()


class CameraPanel(QGroupBox):
    """The Camera card: connection and camera settings; every change applies at once."""

    def __init__(self, gui: "CameraGUI"):
        super().__init__("Camera")
        self.gui = gui
        s = gui.s
        f = QFormLayout(self)

        self.cb_device = QComboBox()
        f.addRow(self.cb_device)
        self.btn_refresh = _secondary("Refresh")
        self.btn_refresh.clicked.connect(lambda: gui.worker.post("enumerate"))
        self.btn_connect = QPushButton("Connect")
        _fit_width(self.btn_connect, ("Connect", "Disconnect", "연결", "연결 해제"))
        self.btn_connect.clicked.connect(gui.toggle_connect)
        f.addRow(_right_row(self.btn_refresh, self.btn_connect))

        self.cb_pixfmt = QComboBox()
        self.cb_pixfmt.addItems(list(PIXEL_BITS))
        self.cb_pixfmt.setCurrentText(s["pixel_format"])
        self.cb_pixfmt.currentTextChanged.connect(gui.settings_changed)
        f.addRow(QLabel("Pixel format"), self.cb_pixfmt)

        self.sb_exp = _spin(1.0, 10_000_000.0, 1, 100.0, " µs")
        self.sb_exp.setValue(s["exposure_us"])
        self.sb_exp.valueChanged.connect(gui.settings_changed)
        self.chk_auto_exp = QCheckBox("Auto")
        self.chk_auto_exp.setChecked(s["auto_exposure"])
        self.chk_auto_exp.toggled.connect(gui.settings_changed)
        row = QHBoxLayout()
        row.addWidget(self.sb_exp, 1)
        row.addWidget(self.chk_auto_exp)
        f.addRow(QLabel("Exposure"), row)

        self.sb_gain = _spin(0.0, 48.0, 2, 0.5, " dB")
        self.sb_gain.setValue(s["gain_db"])
        self.sb_gain.valueChanged.connect(gui.settings_changed)
        self.chk_auto_gain = QCheckBox("Auto")
        self.chk_auto_gain.setChecked(s["auto_gain"])
        self.chk_auto_gain.toggled.connect(gui.settings_changed)
        row = QHBoxLayout()
        row.addWidget(self.sb_gain, 1)
        row.addWidget(self.chk_auto_gain)
        f.addRow(QLabel("Gain"), row)

    def values(self) -> dict:
        return {
            "device_serial": self.cb_device.currentData() or self.gui.s.get("device_serial", ""),
            "pixel_format": self.cb_pixfmt.currentText(),
            "exposure_us": self.sb_exp.value(),
            "auto_exposure": self.chk_auto_exp.isChecked(),
            "gain_db": self.sb_gain.value(),
            "auto_gain": self.chk_auto_gain.isChecked(),
        }


HELP_HTML = """
<h2>Basler Camera - how to use</h2>
<h3>1. Connect</h3>
<p>Choose the camera in the <b>Camera</b> card (<b>Refresh</b> lists the cameras again)
and press <b>Connect</b>. The live image appears on the right. Pixel format, exposure
time and gain apply at once; <b>Auto</b> lets the camera choose the value (the box then
shows what the camera uses).</p>
<h3>2. Live image</h3>
<ul>
<li>The live image always shows the whole frame.</li>
<li><b>Left mouse button</b>: drag a rectangle to set the <b>ROI</b>. A window opens with
the ROI enlarged and live (single pixels stay sharp). min, max, mean, saturated and the
histogram are then of the ROI only, and every burst also writes the ROI values. Closing
the ROI window goes back to the whole frame.</li>
<li><b>saturated</b>: share of pixels at full scale (255 for Mono8, 4095 for Mono12) -
green when there is none, red when there is one or more. <b>Mark saturated</b> paints
those pixels red in the image.</li>
<li>The histogram has a log scale, so a few pixels at low or high intensity still show.
The orange dashed line is the percentile of the burst analysis (p99.9: 99.9 % of the pixels
are at or below it); the orange area right of it is the brightest 0.1 %. The red line on the
right is saturation. The percentile shows how bright the bright part is; it does not detect
saturation (up to 0.1 % of the pixels can be saturated while p99.9 is still below full scale).
For saturation watch <b>saturated %</b> under the image: keep it at 0.00 %.</li>
</ul>
<h3>3. Save</h3>
<p><b>Save to</b>: the folder for every image (suggested: Result/Images/YYMMDD in the
program folder). <b>Change</b> chooses another folder; File &rarr; Reset Image Folder goes
back to the suggested one; a click on the folder name opens it.
<b>Capture</b> saves one image from the live stream with the current settings as
<i>YYMMDD_HHMMSS_exp&lt;µs&gt;us</i>, and the camera settings next to it (.pfs) - switched
on or off in Settings &rarr; Save Camera Settings (.pfs) with Images.
When the image is on the disk the button turns green (<b>&#10003; Saved</b>) for a second and the
preview flashes white; red (<b>&#10007; Not saved</b>) means it was not saved - the reason is in
the status bar and in the button's tooltip.</p>
<h3>4. Burst shoot</h3>
<p>For every exposure time of the burst the program connects to the camera, sets the
exposure, captures the frames, disconnects and saves them. Auto exposure and auto gain
are off during the burst; the gain is the value in the Camera card.</p>
<ul>
<li><b>Spacing Linear</b>: Exposure start, start + interval, start + 2&times;interval,
.. up to Exposure end.</li>
<li><b>Spacing Log</b>: <b>Exposures</b> exposure times from start to end with equal
ratios - dense at short exposures, sparse at long ones (e.g. 10 µs to 100 ms).</li>
<li><b>Averaged frames</b>: frames captured one after the other at each exposure time
(default 1) and averaged pixel by pixel into one image (_avg10 in its name); the
measuring time is exposure time &times; frames (1 ms &times; 10 = 10 ms). TIFF keeps the
average exactly (32-bit float), PNG rounds it to the camera's bit depth. The CSV also
gives the standard deviation of the frame means.</li>
<li><b>Images</b>: one per exposure time.</li>
</ul>
<p>Every burst gets its own folder in the save folder: <i>Burst_&lt;n&gt;_&lt;HHMMSS&gt;</i>,
e.g. <i>Burst_1_103010</i>, <i>Burst_2_141522</i> - the number of the burst (counted per
save folder, so per day with the suggested folder) and its start time. Captures stay directly
in the save folder.</p>
<p>Files of one burst (same time stamp): the images and, each one switched on or off in
Settings &rarr; Burst Analysis:</p>
<ul>
<li><i>burst_&lt;time&gt;.csv</i>: exposure set and read back, gain, mean, std of the frame
means, max, 99.9th percentile (p99.9) and saturated share - of the whole frame and of the ROI.</li>
<li>one plot per statistic vs exposure time, each in its own file:
<i>burst_&lt;time&gt;_mean.png</i>, <i>_max.png</i>, <i>_p99.9.png</i>. Each plot shows the
<b>whole frame</b> (all pixels of the image) and, when an ROI is drawn, the <b>ROI</b>
(only the pixels inside it) as a second line. A green circle marks the <b>optimum</b>:
the longest exposure that is not yet saturated (in the ROI, or the whole frame without
an ROI) - the brightest valid image. A log-spaced burst keeps readable numbers on the
exposure axis.</li>
</ul>
<p><b>mean</b>: average of all pixels (a dark background pulls it down - draw an ROI on the
bright part). <b>max</b>: the brightest pixel; <b>p99.9</b>: the value 99.9 % of the pixels
are below - the bright part without the single odd pixel. Max and p99.9 are taken from the
averaged image, so Averaged frames makes them steadier; saturated is counted in the raw frames.
<i>burst_&lt;time&gt;.pfs</i>: camera settings, opens in pylon Viewer (only when Settings &rarr;
Save Camera Settings (.pfs) with Images is on).</p>
<h3>5. Settings</h3>
<p>Settings &rarr; Language: English or Korean. Every setting of this window is kept
for the next start (Config/camera_gui_settings.json).</p>
"""


class HelpDialog(QDialog):
    """Help -> How to use: one page, non-modal, closed with the window's (x)."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("How to use")
        self.setStyleSheet(STYLESHEET)
        self.resize(640, 720)
        v = QVBoxLayout(self)
        self.text = QTextBrowser()
        self.text.setOpenExternalLinks(False)
        v.addWidget(self.text)
        self.refresh()

    def refresh(self):
        html = HELP_HTML
        if i18n.LANG == "ko":
            try:
                from i18n_ko import CAMERA_GUI_HELP
                html = CAMERA_GUI_HELP
            except ImportError:
                pass
        self.text.setHtml(html)


# ─────────────────────────────────────────────────────────────────────────────
# Main window
# ─────────────────────────────────────────────────────────────────────────────
class CameraGUI(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Basler Camera")
        self.setStyleSheet(STYLESHEET)
        self.s = {k: v for k, v in load_json(SETTINGS_FILE, DEFAULTS).items() if k in DEFAULTS}
        self.connected = False
        self.bursting = False
        self._last = None            # (image or ROI, bits) for the histogram
        self._hist_new = False
        self._help = None

        self.worker = CameraWorker()
        self.worker.devices_found.connect(self._on_devices)
        self.worker.connected_changed.connect(self._on_connected)
        self.worker.frame_ready.connect(self._on_frame)
        self.worker.readback.connect(self._on_readback)
        self.worker.message.connect(self.status)
        self.worker.burst_progress.connect(self._on_burst_progress)
        self.worker.burst_finished.connect(self._on_burst_finished)
        self.worker.capture_done.connect(self._on_capture_done)

        self._build()
        self._build_menus()
        fit_to_screen(self, 1170, 908)

        self._hist_timer = QTimer(self)
        self._hist_timer.timeout.connect(self._refresh_histogram)
        self._hist_timer.start(500)

        self.worker.start()
        self.worker.post("enumerate")
        if pylon is None:
            self.status("pypylon is not installed: pip install pypylon")

    # ---- layout ----
    def _build(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)

        # left: panels of a fixed width, vertical scroll only
        panel = QWidget()
        pv = QVBoxLayout(panel)
        pv.setContentsMargins(0, 0, 6, 0)

        self.cam_panel = CameraPanel(self)
        pv.addWidget(self.cam_panel)

        g = QGroupBox("Save")
        f = QFormLayout(g)
        self.lbl_folder = FolderLabel(self._open_folder)
        self.btn_change = _secondary("Change")
        self.btn_change.clicked.connect(self._browse_folder)
        row = QHBoxLayout()
        row.addWidget(self.lbl_folder, 1)
        row.addWidget(self.btn_change)
        f.addRow(QLabel("Save to"), row)
        self.cb_fmt = QComboBox()
        self.cb_fmt.addItems(["PNG", "TIFF"])
        self.cb_fmt.setCurrentText(self.s["burst_format"])
        f.addRow(QLabel("File type"), self.cb_fmt)
        self.btn_capture = QPushButton("Capture")
        self.btn_capture.setToolTip("Save one image with the current camera settings")
        self.btn_capture.clicked.connect(self._capture_clicked)
        _fit_width(self.btn_capture, ("Capture", CAPTURE_OK, CAPTURE_FAIL, "촬영", "✓ 저장됨", "✗ 저장 실패"))
        self._capture_pending = False
        self._capture_reset = QTimer(self)          # the button back to "Capture"
        self._capture_reset.setSingleShot(True)
        self._capture_reset.timeout.connect(self._capture_feedback_end)
        self._capture_wait = QTimer(self)           # no frame came: not saved
        self._capture_wait.setSingleShot(True)
        self._capture_wait.timeout.connect(lambda: self._on_capture_done(False, "No image from the camera"))
        f.addRow(_right_row(self.btn_capture))
        pv.addWidget(g)

        g = QGroupBox("Burst shoot")
        f = QFormLayout(g)
        self.cb_spacing = QComboBox()
        self.cb_spacing.addItems(["Linear", "Log"])
        self.cb_spacing.setCurrentText(self.s["burst_spacing"])
        self.cb_spacing.setToolTip("Linear: start + k × interval\nLog: equal ratios from start to end")
        self.cb_spacing.currentTextChanged.connect(self._update_burst_count)
        f.addRow(QLabel("Spacing"), self.cb_spacing)
        self.sb_b_start = _spin(1.0, 10_000_000.0, 1, 100.0, " µs")
        self.sb_b_int = _spin(1.0, 10_000_000.0, 1, 100.0, " µs")
        self.sb_b_end = _spin(1.0, 10_000_000.0, 1, 100.0, " µs")
        self.sb_b_count = _ispin(1, 1000)
        self.sb_b_frames = _ispin(1, 100)
        self.sb_b_start.setValue(self.s["burst_start_us"])
        self.sb_b_int.setValue(self.s["burst_interval_us"])
        self.sb_b_end.setValue(self.s["burst_end_us"])
        self.sb_b_count.setValue(int(self.s["burst_count"]))
        self.sb_b_frames.setValue(int(self.s["burst_frames"]))
        for sb in (self.sb_b_start, self.sb_b_int, self.sb_b_end, self.sb_b_count, self.sb_b_frames):
            sb.valueChanged.connect(self._update_burst_count)
        self.sb_b_start.setToolTip("Exposure time of the first image")
        self.sb_b_int.setToolTip("Exposure time added from one image to the next")
        self.sb_b_end.setToolTip("Exposure time of the last image")
        self.sb_b_count.setToolTip("Number of exposure times from start to end")
        self.sb_b_frames.setToolTip("Frames captured at each exposure time and averaged into one image.\n"
                                    "Measuring time = exposure time × frames.")
        f.addRow(QLabel("Exposure start"), self.sb_b_start)
        self.lbl_b_int = QLabel("Exposure interval")
        f.addRow(self.lbl_b_int, self.sb_b_int)
        self.lbl_b_count = QLabel("Exposures")
        f.addRow(self.lbl_b_count, self.sb_b_count)
        f.addRow(QLabel("Exposure end"), self.sb_b_end)
        f.addRow(QLabel("Averaged frames"), self.sb_b_frames)
        self.lbl_count = QLabel("")
        f.addRow(QLabel("Images"), self.lbl_count)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setValue(0)
        self.btn_burst = QPushButton("Start burst")
        _fit_width(self.btn_burst, ("Start burst", "Stop burst", "버스트 시작", "버스트 정지"))
        self.btn_burst.setToolTip("For each exposure: connect, set exposure, capture, disconnect, save.\n"
                                  "Auto exposure and auto gain are off during the burst.")
        self.btn_burst.clicked.connect(self._burst_clicked)
        row = QHBoxLayout()
        row.addWidget(self.progress, 1)
        row.addWidget(self.btn_burst)
        f.addRow(row)
        pv.addWidget(g)

        pv.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidget(panel)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setFixedWidth(PANEL_W)
        root.addWidget(scroll)

        # right: preview over histogram
        split = QSplitter(Qt.Vertical)
        top = QWidget()
        tv = QVBoxLayout(top)
        tv.setContentsMargins(0, 0, 0, 0)
        self.preview = ImageView("No camera")
        self.preview.roi_changed.connect(self._on_roi_changed)
        tv.addWidget(self.preview, 1)

        self.lbl_area = QLabel("")
        self.lbl_area.setStyleSheet("font-family: Consolas; color: #a16207; font-weight: bold;")
        self.lbl_readout = QLabel("")
        self.lbl_readout.setStyleSheet("font-family: Consolas; color: #334155;")
        self.lbl_sat = QLabel("")
        self.chk_mark = QCheckBox("Mark saturated")
        self.chk_mark.setChecked(bool(self.s["mark_saturated"]))
        # one row of fixed height; the labels' text never changes the size of
        # anything (a longer readout is cut, not a wider window)
        for lb in (self.lbl_area, self.lbl_readout, self.lbl_sat):
            lb.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        bar = QWidget()
        bar.setFixedHeight(30)
        row = QHBoxLayout(bar)
        row.setContentsMargins(4, 0, 4, 0)
        row.addWidget(self.lbl_area, 2)
        row.addWidget(self.lbl_readout, 6)
        row.addWidget(self.lbl_sat, 3)
        row.addWidget(self.chk_mark)
        tv.addWidget(bar)
        split.addWidget(top)
        self.hist = InteractiveFigure("No image yet", min_height=120)
        split.addWidget(self.hist)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 1)
        split.setSizes([520, 160])
        root.addWidget(split, 1)

        self.roi_win = RoiWindow(self)
        self.roi_win.closed.connect(lambda: self.preview.set_roi(None))
        self._show_area()
        self._show_folder()
        self._update_enable()
        self._update_burst_count()

    def _action(self, text, slot, shortcut=None, parent=None):
        a = QAction(parent or self)
        a.setText(text)
        if shortcut:
            a.setShortcut(QKeySequence(shortcut))
        a.triggered.connect(slot)
        return a

    def _build_menus(self):
        mb = self.menuBar()
        m = QMenu(self)
        m.setTitle("&File")
        m.addAction(self._action("Open Image Folder", self._open_folder, "Ctrl+O", m))
        m.addAction(self._action("Change Image Folder", self._browse_folder, None, m))
        self.act_reset = self._action("Reset Image Folder", self._default_folder, None, m)
        self.act_reset.setToolTip("Back to Result/Images/YYMMDD in the program folder")
        m.addAction(self.act_reset)
        m.addSeparator()
        m.addAction(self._action("Exit", self.close, "Ctrl+Q", m))
        mb.addMenu(m)

        m = QMenu(self)
        m.setTitle("&Settings")
        lang = QMenu(m)
        lang.setTitle("Language")
        grp = QActionGroup(lang)
        grp.setExclusive(True)
        for code, name in i18n.LANGUAGES:
            a = QAction(lang)
            a.setText(name)
            a.setCheckable(True)
            a.setChecked(code == self.s["language"])
            a.triggered.connect(lambda _=False, c=code: self._set_language(c))
            grp.addAction(a)
            lang.addAction(a)
        m.addMenu(lang)
        a = QAction(m)
        a.setText("Save Camera Settings (.pfs) with Images")
        a.setToolTip("Also save the camera settings as a .pfs file (opens in pylon Viewer)\n"
                     "next to every captured image and once per burst")
        a.setCheckable(True)
        a.setChecked(bool(self.s["save_pfs"]))
        a.toggled.connect(lambda on: self.s.update(save_pfs=on))
        m.addAction(a)
        m.setToolTipsVisible(True)

        # what a burst makes besides its images; each one on / off
        an = QMenu(m)
        an.setTitle("Burst Analysis")
        an.setToolTipsVisible(True)
        pn = pct_name(float(self.s["burst_percentile"]))
        for key, text, tip in (
                ("burst_csv", "CSV File", "burst_<time>.csv: exposure set and read, gain, mean, std, max,\n"
                                          "percentile and saturated share of every image"),
                ("plot_mean", "Mean Intensity Plot", "burst_<time>_mean.png (whole frame and ROI)"),
                ("plot_max", "Max Intensity Plot", "burst_<time>_max.png (whole frame and ROI)"),
                ("plot_pct", "Percentile Plot (%s)" % pn,
                 "burst_<time>_%s.png (whole frame and ROI)" % pn)):
            a = QAction(an)
            a.setText(text)
            a.setToolTip(tip)
            a.setCheckable(True)
            a.setChecked(bool(self.s[key]))
            a.toggled.connect(lambda on, k=key: self.s.update({k: on}))
            an.addAction(a)
        m.addMenu(an)
        mb.addMenu(m)

        m = QMenu(self)
        m.setTitle("&Help")
        m.addAction(self._action("How to use", self.show_help, "F1", m))
        mb.addMenu(m)

    # ---- settings ----
    def _save_settings(self):
        self.s.update(self.cam_panel.values())
        self.s.update(burst_spacing=self.cb_spacing.currentText(), burst_start_us=self.sb_b_start.value(),
                      burst_interval_us=self.sb_b_int.value(), burst_end_us=self.sb_b_end.value(),
                      burst_count=self.sb_b_count.value(), burst_frames=self.sb_b_frames.value(),
                      burst_format=self.cb_fmt.currentText(),
                      mark_saturated=self.chk_mark.isChecked())
        try:
            save_json(SETTINGS_FILE, self.s)
        except Exception as e:
            self.status("Settings not saved: %s" % e)

    def _worker_settings(self) -> dict:
        d = self.cam_panel.values()
        return {"device_serial": d["device_serial"], "pixel_format": d["pixel_format"],
                "exposure_us": d["exposure_us"], "auto_exposure": d["auto_exposure"],
                "gain_db": d["gain_db"], "auto_gain": d["auto_gain"]}

    def settings_changed(self, *_):
        self._update_enable()
        if self.connected and not self.bursting:
            self.worker.post("apply", settings=self._worker_settings())

    def _set_language(self, code):
        self.s["language"] = code
        i18n.set_language(code)
        self._update_burst_count()
        self._show_area()
        if self._help is not None:
            self._help.refresh()

    def show_help(self):
        if self._help is None:
            self._help = HelpDialog(self)
        self._help.refresh()
        self._help.show()
        self._help.raise_()
        self._help.activateWindow()

    # ---- folder ----
    def save_folder(self) -> str:
        return self.s["image_folder"] or suggested_folder()

    def _show_folder(self):
        self.lbl_folder.set_folder(self.save_folder())
        self._update_enable()

    def _browse_folder(self):
        start = self.save_folder()
        while start and not os.path.isdir(start):
            start = os.path.dirname(start)
        path = QFileDialog.getExistingDirectory(self, "Select image folder", start or APP_DIR)
        if path:
            self.s["image_folder"] = os.path.normpath(path)
            self._show_folder()

    def _default_folder(self):
        self.s["image_folder"] = ""
        self._show_folder()

    def _open_folder(self):
        folder = self.save_folder()
        os.makedirs(folder, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    # ---- ROI ----
    def _on_roi_changed(self, roi):
        self._show_area()
        if roi:
            self.roi_win.open_for(roi)
        elif self.roi_win.isVisible():
            self.roi_win.hide()

    def _show_area(self):
        roi = self.preview.roi
        self.lbl_area.setText("ROI %d × %d px" % (roi[2], roi[3]) if roi else "Frame")
        self.lbl_area.setToolTip("x %d, y %d" % (roi[0], roi[1]) if roi else "")

    # ---- state ----
    def _update_enable(self):
        busy = self.bursting
        d = self.cam_panel
        d.btn_connect.setEnabled(not busy and pylon is not None)
        d.btn_connect.setText("Disconnect" if self.connected else "Connect")
        d.cb_device.setEnabled(not busy and not self.connected)
        d.btn_refresh.setEnabled(not busy and not self.connected)
        d.cb_pixfmt.setEnabled(not busy)
        d.chk_auto_exp.setEnabled(not busy)
        d.chk_auto_gain.setEnabled(not busy)
        d.sb_exp.setEnabled(not busy and not d.chk_auto_exp.isChecked())
        d.sb_gain.setEnabled(not busy and not d.chk_auto_gain.isChecked())
        if not hasattr(self, "btn_burst"):
            return
        self.btn_capture.setEnabled(self.connected and not busy)
        for w in (self.cb_spacing, self.sb_b_start, self.sb_b_int, self.sb_b_end, self.sb_b_count,
                  self.sb_b_frames, self.cb_fmt, self.btn_change):
            w.setEnabled(not busy)
        if hasattr(self, "act_reset"):
            self.act_reset.setEnabled(bool(self.s["image_folder"]) and not busy)
        self.btn_burst.setText("Stop burst" if busy else "Start burst")
        self.btn_burst.setStyleSheet("QPushButton { background-color: #dc2626; }"
                                     "QPushButton:hover { background-color: #b91c1c; }" if busy else "")
        self.btn_burst.setEnabled(busy or (pylon is not None and bool(self._exposures())
                                           and d.cb_device.count() > 0))

    def _exposures(self) -> list:
        return exposure_list(self.sb_b_start.value(), self.sb_b_end.value(), self.cb_spacing.currentText(),
                             interval=self.sb_b_int.value(), count=self.sb_b_count.value())

    def _update_burst_count(self, *_):
        log = self.cb_spacing.currentText() == "Log"
        for w in (self.lbl_b_int, self.sb_b_int):
            w.setVisible(not log)
        for w in (self.lbl_b_count, self.sb_b_count):
            w.setVisible(log)
        n = len(self._exposures())
        self.lbl_count.setText(str(n) if n else "End must be ≥ Start")
        self._update_enable()

    def status(self, text: str):
        self.statusBar().showMessage(tr(text))

    # ---- actions ----
    def toggle_connect(self):
        if self.connected:
            self.worker.post("disconnect")
            return
        if self.cam_panel.cb_device.count() == 0:
            self.status("No camera in the list - press Refresh")
            return
        self.cam_panel.btn_connect.setEnabled(False)
        self.worker.post("connect", settings=self._worker_settings())

    def _capture_clicked(self):
        self._capture_reset.stop()
        self._capture_feedback_end()
        self._capture_pending = True
        # no answer within 2 exposure times + 3 s: the frame did not come
        exp_ms = self.cam_panel.values().get("exposure_us", 0) / 1000.0
        self._capture_wait.start(int(3000 + 2 * exp_ms))
        self.worker.post("capture", folder=self.save_folder(), fmt=self.cb_fmt.currentText(),
                         pfs=self.s["save_pfs"])

    def _on_capture_done(self, ok: bool, info: str):
        """Feedback right on the Capture button: green "✓ Saved" and a shutter
        flash on the preview, or red "✗ Not saved" (reason in the status bar)."""
        if not self._capture_pending and not ok:     # a late failure: nothing to show
            return
        self._capture_pending = False
        self._capture_wait.stop()
        b = self.btn_capture
        if ok:
            b.setText(CAPTURE_OK)
            b.setStyleSheet("QPushButton { background-color: #16a34a; }")
            b.setToolTip(info)
            self.preview.flash()
            self._capture_reset.start(1000)
        else:
            b.setText(CAPTURE_FAIL)
            b.setStyleSheet("QPushButton { background-color: #dc2626; }")
            b.setToolTip(info)
            self.status("Not saved: %s" % info)
            self._capture_reset.start(2000)

    def _capture_feedback_end(self):
        self.btn_capture.setText("Capture")
        self.btn_capture.setStyleSheet("")
        self.btn_capture.setToolTip("Save one image with the current camera settings")

    def _burst_clicked(self):
        if self.bursting:
            self.worker.cancel_burst.set()
            self.btn_burst.setEnabled(False)
            self.status("Stopping burst after the current image")
            return
        exps = self._exposures()
        if not exps:
            return
        frames = self.sb_b_frames.value()
        n_img = len(exps)
        if n_img > 500 and QMessageBox.question(
                self, "Burst shoot", "%d images will be taken. Continue?" % n_img) != QMessageBox.Yes:
            return
        self.bursting = True
        self._update_enable()
        self.progress.setRange(0, len(exps))
        self.progress.setValue(0)
        self.worker.cancel_burst.clear()
        self.worker.post("burst", settings=self._worker_settings(), exposures_us=exps, frames=frames,
                         fmt=self.cb_fmt.currentText(), folder=self.save_folder(),
                         roi=self.preview.roi, log_x=self.cb_spacing.currentText() == "Log",
                         pfs=self.s["save_pfs"],
                         analysis={k: self.s[k] for k in ("burst_csv", "plot_mean", "plot_max", "plot_pct")}
                         | {"pct": float(self.s["burst_percentile"])})

    # ---- worker signals ----
    def _on_devices(self, devs: list):
        cb = self.cam_panel.cb_device
        cb.clear()
        for label, serial in devs:
            cb.addItem(label, serial)
        i = cb.findData(self.s.get("device_serial", ""))
        if i >= 0:
            cb.setCurrentIndex(i)
        if not devs:
            self.status("No Basler camera found")
        self._update_enable()

    def _on_connected(self, ok: bool, info: dict):
        self.connected = ok
        d = self.cam_panel
        if ok:
            if "exposure_range_us" in info:
                lo, hi = info["exposure_range_us"]
                for sb in (d.sb_exp, self.sb_b_start, self.sb_b_end):
                    sb.blockSignals(True)
                    sb.setRange(lo, hi)
                    sb.blockSignals(False)
                d.sb_exp.setToolTip("Camera range %.1f to %.1f µs" % (lo, hi))
                self._update_burst_count()
            if "gain_range" in info:
                lo, hi = info["gain_range"]
                d.sb_gain.blockSignals(True)
                d.sb_gain.setRange(lo, hi)
                d.sb_gain.blockSignals(False)
                d.sb_gain.setToolTip("Camera range %.2f to %.2f dB" % (lo, hi))
            pfs = info.get("pixel_formats") or []
            if pfs:
                cur = info.get("pixel_format", d.cb_pixfmt.currentText())
                d.cb_pixfmt.blockSignals(True)
                d.cb_pixfmt.clear()
                d.cb_pixfmt.addItems(pfs)
                d.cb_pixfmt.setCurrentText(cur if cur in pfs else pfs[0])
                d.cb_pixfmt.blockSignals(False)
            self._on_readback(info)
            self.s["device_serial"] = info.get("serial", self.s["device_serial"])
        elif not self.bursting:
            self.preview.set_placeholder("No camera")
            self.lbl_readout.setText("")
            self.lbl_sat.setText("")
        self._update_enable()

    def _on_readback(self, vals: dict):
        d = self.cam_panel
        if d.chk_auto_exp.isChecked() and "exposure_us" in vals:
            d.sb_exp.blockSignals(True)
            d.sb_exp.setValue(vals["exposure_us"])
            d.sb_exp.blockSignals(False)
        if d.chk_auto_gain.isChecked() and "gain_db" in vals:
            d.sb_gain.blockSignals(True)
            d.sb_gain.setValue(vals["gain_db"])
            d.sb_gain.blockSignals(False)

    def _on_frame(self, img: np.ndarray, info: dict):
        if img.ndim == 3:
            img = img[:, :, 0]
        bits = PIXEL_BITS.get(info.get("pixel_format", "Mono8"), 8)
        full = (1 << bits) - 1
        disp = img if img.dtype == np.uint8 else (img >> max(0, bits - 8)).astype(np.uint8)
        h, w = disp.shape
        if self.chk_mark.isChecked():
            sat_mask = img >= full
            if sat_mask.any():
                rgb = np.repeat(disp[:, :, None], 3, axis=2)
                rgb[sat_mask] = SAT_RGB
                rgb = np.ascontiguousarray(rgb)
                qimg = QImage(rgb.data, w, h, 3 * w, QImage.Format_RGB888).copy()
            else:
                disp = np.ascontiguousarray(disp)
                qimg = QImage(disp.data, w, h, w, QImage.Format_Grayscale8).copy()
        else:
            disp = np.ascontiguousarray(disp)
            qimg = QImage(disp.data, w, h, w, QImage.Format_Grayscale8).copy()
        pix = QPixmap.fromImage(qimg)
        self.preview.set_image(pix)
        roi = self.preview.roi
        if roi and self.roi_win.isVisible():
            self.roi_win.set_pixmap(pix.copy(*roi))

        area = crop(img, self.preview.roi)
        self._last = (area, bits)
        self._hist_new = True
        n_sat = int(np.count_nonzero(area >= full))
        if "burst" in info:
            i, n, exp_us = info["burst"]
            self.lbl_readout.setText("Burst %d / %d   %.1f µs   min %d   max %d   mean %.1f"
                                     % (i, n, exp_us, int(area.min()), int(area.max()), float(area.mean())))
        else:
            self.lbl_readout.setText("min %d   max %d   mean %.1f   %.1f fps"
                                     % (int(area.min()), int(area.max()), float(area.mean()),
                                        info.get("fps", 0.0)))
        self.lbl_sat.setText("saturated %.2f %%" % (100.0 * n_sat / area.size))
        self.lbl_sat.setStyleSheet("font-family: Consolas; font-weight: bold; color: %s;"
                                   % ("#dc2626" if n_sat else "#16a34a"))

    def _refresh_histogram(self):
        if not self._hist_new or self._last is None or not self.hist.isVisible():
            return
        self._hist_new = False
        img, bits = self._last
        n = 1 << bits
        counts = np.bincount(img.ravel(), minlength=n)[:n]
        pct = float(self.s["burst_percentile"])
        pv = hist_percentile(counts, pct)
        pn = pct_name(pct)

        def build(fig):
            new_figure(fig=fig)
            ax = fig.add_subplot(111)
            x = np.arange(n)
            # log scale, so the few pixels at low / high intensity stay visible;
            # empty bins (0) sit on the floor of the axis (0.5) instead of -inf
            floor = 0.5
            y = np.maximum(counts.astype(float), floor)
            ax.set_yscale("log")
            ax.fill_between(x, y, floor, step="mid", color=C_DATA, alpha=0.25, linewidth=0)
            # the brightest (100 - pct) % of the pixels: the part above the value the
            # burst's percentile plot shows (where the optimum exposure is read)
            top = x >= pv
            ax.fill_between(x, y, floor, where=top, step="mid", color=HIST_TOP, alpha=0.55, linewidth=0)
            ax.plot(x, y, drawstyle="steps-mid", **line_style(0, colour=C_DATA, lw=1.0))
            ax.set_xlim(0, n - 1)
            ymax = max(1, int(counts.max())) * 2.0
            ax.set_ylim(floor, ymax)
            ax.axvline(pv, color=HIST_TOP, lw=1.2, ls="--")
            ax.axvline(n - 1, color="#dc2626", lw=1.0)
            right = pv > 0.75 * (n - 1)
            ax.text(pv + (-0.006 if right else 0.006) * n, ymax * 0.6,
                    "%s = %.0f DN\nbrightest %g %% →" % (pn, pv, round(100.0 - pct, 4)),
                    ha="right" if right else "left", va="top", fontsize=8, color=HIST_TOP,
                    fontweight="bold")
            fig_axes(ax, "intensity (DN)", "pixels")

        self.hist.set_builder(build)

    def _on_burst_progress(self, done: int, total: int):
        self.progress.setRange(0, total)
        self.progress.setValue(done)

    def _on_burst_finished(self, folder: str, saved: int, total: int, cancelled: bool):
        self.bursting = False
        self._show_folder()
        self._update_enable()

    # ---- Qt events ----
    def nativeEvent(self, event_type, message):
        r = block_border_resize(event_type, message)
        return r if r is not None else super().nativeEvent(event_type, message)

    def closeEvent(self, ev):
        self._save_settings()
        self._hist_timer.stop()
        self.worker.shutdown()
        super().closeEvent(ev)


def main():
    app = QApplication(sys.argv)
    i18n.install()                       # before any window is built
    win = CameraGUI()
    i18n.set_language(win.s["language"])
    win.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
