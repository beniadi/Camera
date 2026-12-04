# -*- coding: utf-8 -*-
"""Language of the GUI (Help -> Language): English (as written in the code) or Korean.

The code keeps writing English everywhere.  This module sits between the code and
Qt / matplotlib and puts the Korean text on the screen:

  tr(text)      English -> Korean (i18n_ko.KO): an exact entry, else an entry with
                %s / %d / %g ... placeholders (the formatted text is matched and its
                values put into the Korean sentence), else line by line; text with
                no entry stays English.
  install()     once, before the windows are built: the Qt setters (setText,
                setToolTip, setTitle, addItem, setTabText, setItem, drawText ...)
                and matplotlib's Text.set_text go through tr().  The English text is
                kept with the widget, and the getters (text(), currentText(),
                title(), tabText() ...) give it back, so the code still compares and
                stores English - also in Korean.
  set_language  switch every open window at once (and every window opened later).

Data files (Raw_data / Data_analysis CSV, settings) stay English."""

import re

from PyQt5.QtCore import QEvent, QObject, Qt
from PyQt5.QtGui import QFontMetrics, QFontMetricsF, QPainter
from PyQt5.QtWidgets import (QAbstractButton, QAbstractSpinBox, QAction, QApplication, QComboBox, QDoubleSpinBox,
                             QFileDialog, QGroupBox, QLabel, QLineEdit, QMenu, QMessageBox, QSpinBox, QTabWidget,
                             QTableWidget, QTableWidgetItem, QWidget)

LANGUAGES = (("en", "English"), ("ko", "한국어"))
LANG = "en"
ROLE = Qt.UserRole + 731              # item data: the English text of a combo / table item

_ALPHA = re.compile(r"[A-Za-z]{2}")
_PH = re.compile(r"%(?:\([^)]*\))?[-+ #0]*\d*(?:\.\d+)?[sdifgeExXrc]")
_cache = {}
_patterns = None
_table = {}


def _load():
    global _patterns, _table
    if _patterns is not None:
        return
    from i18n_ko import KO
    _table = dict(KO)
    pats = []
    for en, ko in _table.items():
        if not _PH.search(en.replace("%%", "")):
            continue
        parts, last, rx = [], 0, ["^"]
        for m in _PH.finditer(en):
            if en[max(0, m.start() - 1):m.start()] == "%":       # %%s is a literal
                continue
            rx.append(re.escape(en[last:m.start()].replace("%%", "%")))
            rx.append(r"([-+]?\d+)" if m.group()[-1] in "di" else "(.*?)")
            last = m.end()
        rx.append(re.escape(en[last:].replace("%%", "%")) + "$")
        lit = len(_PH.sub("", en))
        if lit < 3:                                           # "%s" alone matches anything
            continue
        pats.append((lit, re.compile("".join(rx), re.S), ko))
    pats.sort(key=lambda p: -p[0])
    _patterns = pats


def _fill(ko, args):
    """The Korean template with the values: {0} {1} ... by number, else the
    placeholders in order."""
    args = [tr(a) if _ALPHA.search(a or "") else a for a in args]
    if re.search(r"\{\d\}", ko):
        return re.sub(r"\{(\d)\}", lambda m: args[int(m.group(1))], ko)
    it = iter(args)
    out = _PH.sub(lambda m: next(it, ""), ko.replace("%%", "\x00"))
    return out.replace("\x00", "%")


def tr(text):
    """text in the language chosen (English: unchanged)."""
    if LANG == "en" or not isinstance(text, str) or not _ALPHA.search(text):
        return text
    hit = _cache.get(text)
    if hit is not None:
        return hit
    _load()
    out = _translate(text)
    if len(_cache) > 20000:
        _cache.clear()
        _rev.clear()
    _cache[text] = out
    if out != text:
        _rev[out] = text
    return out


_rev = {}


def en(text):
    """The English text a translated text came from (for code that reads a text
    back from matplotlib, which keeps only what it shows)."""
    return _rev.get(text, text) if isinstance(text, str) else text


def _translate(text):
    ko = _table.get(text)
    if ko is not None:
        return ko
    core = text.strip()
    if core != text and core in _table:
        a = text.index(core)
        return text[:a] + _table[core] + text[a + len(core):]
    for _lit, rx, ko in _patterns:
        m = rx.match(text)
        if m:
            return _fill(ko, m.groups())
    if "<" in text:                                  # a long rich-text label: its parts
        from i18n_ko import FRAGMENTS
        out = text
        for a, b in FRAGMENTS:
            out = out.replace(a, b)
        if out != text:
            return out
    if "\n" in text:
        lines = text.split("\n")
        out = [tr(x) for x in lines]
        if out != lines:
            return "\n".join(out)
    return text


# =============================================================================
# Qt: setters translate, getters give the English back
# =============================================================================
_PROPS = []          # (class, key, original setter, original getter)
_installed = False


def _wrap(cls, setter, getter, key):
    oset, oget = getattr(cls, setter), getattr(cls, getter)

    def set_(self, text, *a):
        if isinstance(text, str):
            self.setProperty(key, text)
            text = tr(text)
        return oset(self, text, *a)

    def get_(self, *a):
        shown = oget(self, *a)
        src = self.property(key)
        if isinstance(src, str) and (shown == src or shown == tr(src)):
            return src
        return shown

    setattr(cls, setter, set_)
    setattr(cls, getter, get_)
    _PROPS.append((cls, key, oset, oget))


def _first_str(args):
    for i, a in enumerate(args):
        if isinstance(a, str):
            return i
    return -1


def _wrap_combo():
    o = {k: getattr(QComboBox, k) for k in ("addItem", "addItems", "insertItem", "setItemText", "itemText",
                                            "currentText", "findText", "setCurrentText")}

    def add_item(self, *a):
        i = _first_str(a)
        if i < 0:
            return o["addItem"](self, *a)
        a = list(a); en = a[i]; a[i] = tr(en)
        o["addItem"](self, *a)
        self.setItemData(self.count() - 1, en, ROLE)

    def add_items(self, texts):
        for t in texts:
            add_item(self, t)

    def insert_item(self, index, *a):
        i = _first_str(a)
        if i < 0:
            return o["insertItem"](self, index, *a)
        a = list(a); en = a[i]; a[i] = tr(en)
        o["insertItem"](self, index, *a)
        k = index if 0 <= index < self.count() else self.count() - 1
        self.setItemData(k, en, ROLE)

    def set_item_text(self, index, text):
        self.setItemData(index, text, ROLE)
        o["setItemText"](self, index, tr(text))

    def item_text(self, index):
        en = self.itemData(index, ROLE)
        return en if isinstance(en, str) else o["itemText"](self, index)

    def current_text(self):
        k = self.currentIndex()
        if k >= 0 and not self.isEditable():
            return item_text(self, k)
        return o["currentText"](self)

    def find_text(self, text, *a):
        for k in range(self.count()):
            if item_text(self, k) == text:
                return k
        return o["findText"](self, text, *a)

    def set_current_text(self, text):
        k = find_text(self, text)
        if k >= 0 and not self.isEditable():
            self.setCurrentIndex(k)
        else:
            o["setCurrentText"](self, text)

    QComboBox.addItem, QComboBox.addItems, QComboBox.insertItem = add_item, add_items, insert_item
    QComboBox.setItemText, QComboBox.itemText, QComboBox.currentText = set_item_text, item_text, current_text
    QComboBox.findText, QComboBox.setCurrentText = find_text, set_current_text


def _wrap_tabs():
    o_add, o_ins, o_set, o_get = QTabWidget.addTab, QTabWidget.insertTab, QTabWidget.setTabText, QTabWidget.tabText

    def add_tab(self, page, *a):
        i = _first_str(a)
        if i >= 0:
            page.setProperty("i18n_tab", a[i]); a = list(a); a[i] = tr(a[i])
        return o_add(self, page, *a)

    def insert_tab(self, index, page, *a):
        i = _first_str(a)
        if i >= 0:
            page.setProperty("i18n_tab", a[i]); a = list(a); a[i] = tr(a[i])
        return o_ins(self, index, page, *a)

    def set_tab_text(self, index, text):
        w = self.widget(index)
        if w is not None:
            w.setProperty("i18n_tab", text)
        return o_set(self, index, tr(text))

    def tab_text(self, index):
        w = self.widget(index)
        en = w.property("i18n_tab") if w is not None else None
        return en if isinstance(en, str) else o_get(self, index)

    QTabWidget.addTab, QTabWidget.insertTab = add_tab, insert_tab
    QTabWidget.setTabText, QTabWidget.tabText = set_tab_text, tab_text
    _wrap_tabs.o_set = o_set


def _item_set(it):
    """A table item: keep its English text in ROLE, show it translated."""
    if it is None:
        return it
    en = it.data(ROLE)
    if not isinstance(en, str):
        en = it.text()
        if not _ALPHA.search(en or ""):
            return it
        it.setData(ROLE, en)
    shown = tr(en)
    if it.text() != shown:
        it.setText(shown)
    return it


def _wrap_table():
    o_item, o_hh, o_vh = QTableWidget.setItem, QTableWidget.setHorizontalHeaderLabels, QTableWidget.setVerticalHeaderLabels
    o_hhi = QTableWidget.setHorizontalHeaderItem

    def set_item(self, r, c, it):
        if LANG != "en":
            _item_set(it)
        return o_item(self, r, c, it)

    def set_h(self, labels):
        o_hh(self, list(labels))
        for k in range(self.columnCount()):
            it = self.horizontalHeaderItem(k)
            if it is not None:
                it.setData(ROLE, it.text()); _item_set(it)

    def set_v(self, labels):
        o_vh(self, list(labels))
        for k in range(self.rowCount()):
            it = self.verticalHeaderItem(k)
            if it is not None:
                it.setData(ROLE, it.text()); _item_set(it)

    def set_hhi(self, c, it):
        if LANG != "en":
            _item_set(it)
        return o_hhi(self, c, it)

    QTableWidget.setItem, QTableWidget.setHorizontalHeaderLabels = set_item, set_h
    QTableWidget.setVerticalHeaderLabels, QTableWidget.setHorizontalHeaderItem = set_v, set_hhi


def _wrap_painter():
    o_draw = QPainter.drawText

    def draw_text(self, *a):
        if LANG != "en":
            a = tuple(tr(x) if isinstance(x, str) else x for x in a)
        return o_draw(self, *a)

    QPainter.drawText = draw_text
    for cls in (QFontMetrics, QFontMetricsF):            # measured as it is drawn
        for name in ("width", "horizontalAdvance", "boundingRect", "tightBoundingRect", "elidedText", "size"):
            if not hasattr(cls, name):
                continue
            o = getattr(cls, name)

            def m(self, *a, _o=o):
                if LANG != "en":
                    a = tuple(tr(x) if isinstance(x, str) else x for x in a)
                return _o(self, *a)
            setattr(cls, name, m)


def _wrap_dialogs():
    for name in ("information", "warning", "critical", "question"):
        o = getattr(QMessageBox, name)

        def f(*a, _o=o, **k):
            a = tuple(tr(x) if isinstance(x, str) else x for x in a)
            return _o(*a, **k)
        setattr(QMessageBox, name, staticmethod(f))
    for name in ("getOpenFileName", "getOpenFileNames", "getSaveFileName", "getExistingDirectory"):
        o = getattr(QFileDialog, name)

        def f(parent=None, caption="", *a, _o=o, **k):
            a = list(a)
            if len(a) >= 2 and isinstance(a[1], str):          # the filter
                a[1] = tr(a[1])
            res = _o(parent, tr(caption), *a, **k)
            if isinstance(res, tuple) and len(res) == 2 and isinstance(res[1], str):
                res = (res[0], _filter_back(res[1]))
            return res
        setattr(QFileDialog, name, staticmethod(f))


def _filter_back(chosen):
    """A file filter chosen in Korean, given back in English."""
    _load()
    for en, ko in _table.items():
        if ko == chosen:
            return en
    return chosen


def _wrap_matplotlib():
    try:
        from matplotlib.text import Text
    except ImportError:
        return
    o = Text.set_text

    def set_text(self, s):
        if LANG != "en" and isinstance(s, str):
            if "$" not in s:
                s = tr(s)
            else:                                   # mathtext: only a text given in full
                _load()
                s = _table.get(s, s)
        return o(self, s)

    Text.set_text = set_text


def _wrap_log():
    from PyQt5.QtWidgets import QTextEdit
    o = QTextEdit.append

    stamp = re.compile(r"^(\[\d\d:\d\d:\d\d\] )(.*)$", re.S)

    def append(self, text):
        if LANG != "en" and isinstance(text, str):
            m = stamp.match(text)
            text = m.group(1) + tr(m.group(2)) if m else tr(text)
        return o(self, text)

    QTextEdit.append = append


def install():
    """Route the Qt and matplotlib texts through tr() (once, before the windows)."""
    global _installed
    if _installed:
        return
    _installed = True
    _wrap(QLabel, "setText", "text", "i18n_text")
    _wrap(QAbstractButton, "setText", "text", "i18n_text")
    _wrap(QGroupBox, "setTitle", "title", "i18n_title")
    _wrap(QMenu, "setTitle", "title", "i18n_title")
    _wrap(QWidget, "setToolTip", "toolTip", "i18n_tip")
    _wrap(QWidget, "setWindowTitle", "windowTitle", "i18n_wtitle")
    _wrap(QLineEdit, "setPlaceholderText", "placeholderText", "i18n_ph")
    _wrap(QAbstractSpinBox, "setSpecialValueText", "specialValueText", "i18n_special")
    for cls in (QSpinBox, QDoubleSpinBox):
        _wrap(cls, "setSuffix", "suffix", "i18n_suffix")
    _wrap(QAction, "setText", "text", "i18n_text")
    _wrap(QAction, "setToolTip", "toolTip", "i18n_tip")
    _wrap_combo()
    _wrap_tabs()
    _wrap_table()
    _wrap_painter()
    _wrap_dialogs()
    _wrap_matplotlib()
    _wrap_log()


# =============================================================================
# Switching: every open window now, every new window when it is shown
# =============================================================================
def _retranslate_widget(w):
    if hasattr(w, "i18n_refresh"):              # a widget that draws its own text (ElidedLabel)
        w.i18n_refresh()
    for cls, key, oset, oget in _PROPS:
        if not isinstance(w, cls) or cls is QAction:
            continue
        src = w.property(key)
        if not isinstance(src, str):
            cur = oget(w)
            if not isinstance(cur, str) or not _ALPHA.search(cur):
                continue
            src = cur
            w.setProperty(key, src)
        want = tr(src)
        if oget(w) != want:
            oset(w, want)
    if isinstance(w, QComboBox):
        for k in range(w.count()):
            en = w.itemData(k, ROLE)
            if not isinstance(en, str):
                en = w.model().index(k, 0).data()
                if not isinstance(en, str):
                    continue
                w.setItemData(k, en, ROLE)
            w.model().setData(w.model().index(k, 0), tr(en), Qt.DisplayRole)
    elif isinstance(w, QTabWidget):
        for k in range(w.count()):
            page = w.widget(k)
            en = page.property("i18n_tab") if page is not None else None
            if not isinstance(en, str):
                en = w.tabBar().tabText(k)
                if page is not None:
                    page.setProperty("i18n_tab", en)
            _wrap_tabs.o_set(w, k, tr(en))
    elif isinstance(w, QTableWidget):
        for k in range(w.columnCount()):
            _item_set(w.horizontalHeaderItem(k))
        for k in range(w.rowCount()):
            _item_set(w.verticalHeaderItem(k))
            for c in range(w.columnCount()):
                _item_set(w.item(k, c))


def _retranslate_action(a):
    for cls, key, oset, oget in _PROPS:
        if cls is not QAction:
            continue
        src = a.property(key)
        if not isinstance(src, str):
            cur = oget(a)
            if not isinstance(cur, str) or not _ALPHA.search(cur):
                continue
            src = cur
            a.setProperty(key, src)
        oset(a, tr(src))


def retranslate(root):
    """Every widget and action under root (a window) in the language chosen."""
    ws = [root] + root.findChildren(QWidget)
    for w in ws:
        _retranslate_widget(w)
    for a in root.findChildren(QAction):
        if a.menu() is None:                      # a menu's own action follows its title
            _retranslate_action(a)


class _ShowFilter(QObject):
    """A window shown while Korean is chosen (a dialog, a message box) is
    translated as it appears; a widget shown later inside one, by itself."""

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Show and isinstance(obj, QWidget):
            try:
                if obj.isWindow():
                    retranslate(obj)
                else:
                    _retranslate_widget(obj)
            except RuntimeError:
                pass
        return False


_filter = None


def set_language(lang):
    """Switch the GUI: every open window, and every one opened later."""
    global LANG, _filter
    if lang not in dict(LANGUAGES):
        lang = "en"
    install()
    LANG = lang
    _cache.clear()
    app = QApplication.instance()
    _font_fallback()
    if app is None:
        return
    if lang != "en" and _filter is None:
        _filter = _ShowFilter(app)
        app.installEventFilter(_filter)
    elif lang == "en" and _filter is not None:
        app.removeEventFilter(_filter)
        _filter = None
    for w in app.topLevelWidgets():
        retranslate(w)


def _font_fallback():
    """matplotlib: Hangul from Malgun Gothic where the main font has no glyph."""
    try:
        import matplotlib
        from matplotlib import font_manager
        have = {f.name for f in font_manager.fontManager.ttflist}
        ko = [f for f in ("Malgun Gothic", "NanumGothic", "AppleGothic", "Noto Sans CJK KR") if f in have][:1]
        # a list of real families: matplotlib takes a glyph the first one lacks from the next
        matplotlib.rcParams["font.family"] = (["DejaVu Sans"] + ko) if LANG != "en" and ko else ["sans-serif"]
        import logging
        logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
    except Exception:
        pass
