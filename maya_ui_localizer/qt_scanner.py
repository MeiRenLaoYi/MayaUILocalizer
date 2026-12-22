# -*- coding: utf-8 -*-
"""Qt6/PySide6 UI scanner for Maya 2027+.

Design goals vs. the old plugin:
- event/poll driven incremental queue (low CPU; never blocks Maya for long);
- covers QMenu titles/actions, tooltips, placeholders, window titles, tabs, combos;
- never edits user-editable table/text fields (safe by default);
- full restore bookkeeping without restoring on normal exit.
"""
from __future__ import print_function

import time
import weakref
from collections import deque

from . import compat, protection
from .capture import make_context

if compat.has_qt():
    QtWidgets = compat.QtWidgets
    QtCore = compat.QtCore
    QtGui = compat.QtGui
else:  # pragma: no cover
    QtWidgets = QtCore = QtGui = None

try:
    _DISPLAY_ROLE = getattr(QtCore.Qt, "DisplayRole", None) or getattr(QtCore.Qt.ItemDataRole, "DisplayRole", None)
except Exception:
    _DISPLAY_ROLE = 0


def _alive(obj):
    return obj is not None and compat.object_alive(obj)


def _text_value(value):
    return protection.normalize_text(value)


def _widget_class(widget):
    try:
        return widget.__class__.__name__ or "QWidget"
    except Exception:
        return "QWidget"


def _obj_name(widget):
    try:
        return widget.objectName() or ""
    except Exception:
        return ""


def _window_title(widget):
    try:
        if isinstance(widget, QtWidgets.QMenu):
            return _text_value(widget.title())
        top = widget.window() if hasattr(widget, "window") else widget
        if isinstance(top, QtWidgets.QMenu):
            return _text_value(top.title())
        if top is not None and hasattr(top, "windowTitle"):
            return _text_value(top.windowTitle())
    except Exception:
        pass
    return u""


def describe_widget(widget, prop="", depth=3):
    """Short human-readable location, e.g. QPushButton#createProxyBtn ← QDialog#vrayDialog."""
    parts = []
    cur = widget
    steps = 0
    while cur is not None and steps <= depth:
        try:
            cls = _widget_class(cur)
            name = _obj_name(cur)
            title = ""
            try:
                if isinstance(cur, QtWidgets.QMenu):
                    title = cur.title()
                elif cur.isWindow() if hasattr(cur, "isWindow") else False:
                    title = cur.windowTitle()
            except Exception:
                title = ""
            piece = cls
            if name:
                piece += "#" + name[:28]
            if title:
                piece += u"《%s》" % title[:30]
            parts.append(piece)
        except Exception:
            pass
        try:
            cur = cur.parent()
        except Exception:
            cur = None
        steps += 1
    base = " ← ".join(parts)
    if prop:
        base += " [%s]" % prop
    return base[:90]


class QtScanner(object):
    def __init__(self, store, pool, settings_getter=None):
        self.store = store
        self.pool = pool
        self.settings_getter = settings_getter or (lambda: {})
        self.records = {}
        self.queue = deque()
        self._queued_ids = set()
        self._in_scan = False
        self._translating = False
        self.last_scan_at = 0.0
        self.last_scan_count = 0
        self.last_translated = 0
        self.total_translated = 0
        self.total_restored = 0
        self.total_captured = 0
        self._action_visit = set()

    # ------------------------------------------------------------------ queue helpers
    def _top_level_roots(self):
        if not compat.has_qt():
            return []
        roots = []
        app = QtWidgets.QApplication.instance()
        if app is None:
            return roots
        try:
            for w in app.topLevelWidgets():
                try:
                    if w.isVisible() and _alive(w) and not protection.is_own_widget(w):
                        roots.append(w)
                except Exception:
                    pass
        except Exception:
            pass
        return roots

    def enqueue_roots(self, roots=None, front=False):
        if roots is None:
            roots = self._top_level_roots()
        added = 0
        for w in roots:
            if w is None or not _alive(w):
                continue
            if protection.is_own_widget(w) or protection.is_blocked_window(w):
                continue
            wid = id(w)
            if wid in self._queued_ids:
                continue
            if front:
                self.queue.appendleft(w)
            else:
                self.queue.append(w)
            self._queued_ids.add(wid)
            added += 1
        return added

    def ensure_sweep_enqueued(self, min_interval=4.0):
        now = time.time()
        if self.queue:
            return 0
        if now - self.last_scan_at < min_interval:
            return 0
        return self.enqueue_roots(None)

    def queue_size(self):
        return len(self.queue)

    def _enqueue_children(self, widget):
        try:
            for child in widget.children():
                if isinstance(child, QtWidgets.QWidget):
                    cid = id(child)
                    if cid not in self._queued_ids:
                        self.queue.append(child)
                        self._queued_ids.add(cid)
        except Exception:
            pass

    def process_queue(self, max_widgets=1400, budget_s=0.06, capture=True, apply=True):
        """Process a small chunk of the pending sweep; yields frequently."""
        if not compat.has_qt() or self._in_scan or self._translating:
            return {"processed": 0, "translated": 0, "partial": bool(self.queue)}
        self._in_scan = True
        started = time.perf_counter()
        processed = 0
        translated = 0
        try:
            while self.queue and processed < max_widgets:
                if processed and (processed & 31) == 0 and (time.perf_counter() - started) >= budget_s:
                    break
                w = self.queue.popleft()
                self._queued_ids.discard(id(w))
                if not _alive(w):
                    continue
                if protection.is_own_widget(w):
                    continue
                if protection.is_blocked_window(w):
                    continue
                processed += 1
                try:
                    translated += self._process_widget(w, capture=capture, apply=apply)
                except Exception:
                    pass
                self._enqueue_children(w)
        finally:
            self._in_scan = False
        self.last_scan_at = time.time()
        self.last_scan_count = processed
        self.last_translated = translated
        self.total_translated += translated
        return {"processed": processed, "translated": translated, "partial": bool(self.queue)}

    def scan_immediate(self, widget, budget_s=0.04, capture=True, apply=True, enqueue_remaining=True):
        """Synchronously translate a small subtree (new dialog/menu) before painting."""
        if not compat.has_qt() or widget is None or not _alive(widget):
            return 0
        if protection.is_own_widget(widget) or protection.is_blocked_window(widget):
            return 0
        if self._in_scan or self._translating:
            self.enqueue_roots([widget], front=True)
            return 0
        self._in_scan = True
        started = time.perf_counter()
        stack = [widget]
        seen = set()
        translated = 0
        processed = 0
        remaining = []
        try:
            while stack:
                w = stack.pop()
                wid = id(w)
                if wid in seen or not _alive(w):
                    continue
                seen.add(wid)
                if protection.is_own_widget(w) or protection.is_blocked_window(w):
                    continue
                if processed and (processed & 15) == 0 and (time.perf_counter() - started) >= budget_s:
                    remaining = stack
                    break
                processed += 1
                try:
                    translated += self._process_widget(w, capture=capture, apply=apply)
                except Exception:
                    pass
                try:
                    children = [c for c in w.children() if isinstance(c, QtWidgets.QWidget)]
                    stack.extend(children)
                except Exception:
                    pass
        finally:
            self._in_scan = False
        if remaining and enqueue_remaining:
            for w in remaining:
                wid = id(w)
                if wid not in self._queued_ids and _alive(w):
                    self.queue.appendleft(w)
                    self._queued_ids.add(wid)
        self.last_translated = translated
        self.total_translated += translated
        return translated

    def scan_roots_now(self, roots=None, capture=True, apply=True, budget_s=None):
        """Synchronous scan used by explicit buttons (capture-only or apply-now)."""
        if not compat.has_qt():
            return {"processed": 0, "translated": 0, "captured_before": 0}
        if self._in_scan or self._translating:
            return {"processed": 0, "translated": 0, "captured_before": 0}
        if roots is None:
            roots = self._top_level_roots()
        self._in_scan = True
        started = time.perf_counter()
        seen = set()
        stack = list(roots)
        processed = translated = 0
        captured_before = len(self.pool.items)
        try:
            while stack:
                w = stack.pop()
                wid = id(w)
                if wid in seen or not _alive(w):
                    continue
                seen.add(wid)
                if protection.is_own_widget(w) or protection.is_blocked_window(w):
                    continue
                if budget_s is not None and processed and (processed & 31) == 0 and (time.perf_counter() - started) >= budget_s:
                    break
                processed += 1
                try:
                    translated += self._process_widget(w, capture=capture, apply=apply)
                except Exception:
                    pass
                try:
                    stack.extend([c for c in w.children() if isinstance(c, QtWidgets.QWidget)])
                except Exception:
                    pass
        finally:
            self._in_scan = False
        self.last_scan_at = time.time()
        self.last_scan_count = processed
        self.last_translated = translated
        self.total_translated += translated
        newly = max(0, len(self.pool.items) - captured_before)
        self.total_captured += newly
        return {"processed": processed, "translated": translated, "new_captured": newly}

    # ------------------------------------------------------------------ text translation core
    def _translate_text(self, text, target_ref, prop, extra, widget_for_context, capture, apply, prop_label, explicit_context=None, current_holder=None):
        """Translate one piece of text. Returns 1 if applied, else 0."""
        before = _text_value(text)
        if not before or not before.strip():
            return 0
        stripped = before.strip()
        if not protection.has_english(stripped) or protection.has_cjk(stripped):
            return 0
        zh, meta = self.store.lookup(before)
        if zh is not None and zh != before:
            if apply:
                try:
                    if current_holder is not None:
                        current_holder(zh)
                    else:
                        self._set_record_value({"target_ref": target_ref, "prop": prop, "extra": extra}, zh)
                except Exception:
                    return 0
                self._remember(target_ref, prop, extra, before, zh)
                return 1
            return 0
        if meta is not None and meta.get("layer") in ("protected", "invalid"):
            return 0
        if not capture:
            return 0
        # Skip formats that the dictionary/lookup could not handle and that are code-like.
        if self.store.is_protected_text(stripped):
            return 0
        if not protection.looks_like_ui_text(stripped):
            return 0
        ctx = explicit_context
        if ctx is None:
            win_title = _window_title(widget_for_context)
            desc = describe_widget(widget_for_context, prop_label)
            plugin = protection.guess_plugin(stripped, win_title, desc)
            ctx = make_context(plugin, win_title, desc, prop_label, prop_label)
        self.pool.record(stripped, ctx)
        return 0

    def _translate_simple(self, widget, prop, getter, setter, capture, apply, prop_label=None):
        try:
            before = getter()
        except Exception:
            return 0
        if before is None:
            return 0
        before = _text_value(before)
        if not before.strip():
            return 0
        if not protection.has_english(before.strip()) or protection.has_cjk(before.strip()):
            return 0
        zh, meta = self.store.lookup(before)
        if zh is not None and zh != before:
            if not apply:
                return 0
            try:
                setter(zh)
            except Exception:
                return 0
            self._remember(widget, prop, None, before, zh)
            return 1
        if meta is not None and meta.get("layer") in ("protected", "invalid"):
            return 0
        if capture and self._should_capture(before):
            win_title = _window_title(widget)
            desc = describe_widget(widget, prop_label or prop)
            plugin = protection.guess_plugin(before, win_title, desc)
            self.pool.record(before.strip(), make_context(plugin, win_title, desc, prop_label or prop, prop_label or prop))
        return 0

    def _should_capture(self, text):
        stripped = _text_value(text).strip()
        if not stripped or not protection.looks_like_ui_text(stripped):
            return False
        return not self.store.is_protected_text(stripped)

    # ------------------------------------------------------------------ widget handling
    def _process_widget(self, w, capture=True, apply=True):
        if protection.is_own_widget(w):
            return 0
        count = 0
        # Primary text / title
        try:
            if isinstance(w, QtWidgets.QGroupBox):
                count += self._translate_simple(w, "title", w.title, w.setTitle, capture, apply, "groupTitle")
            elif isinstance(w, QtWidgets.QMenu):
                count += self._translate_simple(w, "title", w.title, w.setTitle, capture, apply, "menuTitle")
            elif isinstance(w, QtWidgets.QLabel):
                txt = _text_value(w.text())
                if txt.strip() and not (txt.lstrip().startswith("<") and ("<html" in txt.lower() or "<img" in txt.lower() or "<a " in txt.lower())):
                    count += self._translate_simple(w, "text", w.text, w.setText, capture, apply, "label")
            elif isinstance(w, QtWidgets.QAbstractButton):
                count += self._translate_simple(w, "text", w.text, w.setText, capture, apply, "button")
            elif isinstance(w, QtWidgets.QLineEdit):
                # Only read-only fields are display text; editable inputs stay untouched.
                try:
                    if w.isReadOnly():
                        count += self._translate_simple(w, "text", w.text, w.setText, capture, apply, "lineEdit")
                except Exception:
                    pass
        except Exception:
            pass
        # Tooltips and accessibility / placeholder texts
        for getter_name, setter_name, prop_name, label in (
            ("placeholderText", "setPlaceholderText", "placeholderText", "placeholder"),
            ("toolTip", "setToolTip", "toolTip", "tooltip"),
            ("statusTip", "setStatusTip", "statusTip", "statusTip"),
            ("whatsThis", "setWhatsThis", "whatsThis", "whatsThis"),
            ("accessibleName", "setAccessibleName", "accessibleName", "accessibleName"),
        ):
            try:
                getter = getattr(w, getter_name, None)
                setter = getattr(w, setter_name, None)
                if callable(getter) and callable(setter):
                    # Tooltips are often empty; skip method creation overhead when empty.
                    val = getter()
                    if val:
                        count += self._translate_simple(w, prop_name, getter, setter, capture, apply, label)
            except Exception:
                pass
        # Window / dock titles
        try:
            is_window = bool(w.isWindow())
            is_dock = hasattr(QtWidgets, "QDockWidget") and isinstance(w, QtWidgets.QDockWidget)
            if is_window or is_dock:
                title = w.windowTitle()
                if title:
                    count += self._translate_simple(w, "windowTitle", w.windowTitle, w.setWindowTitle, capture, apply, "windowTitle")
        except Exception:
            pass
        # Combo items
        if isinstance(w, QtWidgets.QComboBox):
            try:
                n = w.count()
                for i in range(min(n, 500)):
                    txt = _text_value(w.itemText(i))
                    if not txt.strip():
                        continue
                    if not protection.has_english(txt.strip()) or protection.has_cjk(txt.strip()):
                        continue
                    zh, meta = self.store.lookup(txt)
                    prop = "combo:%d" % i
                    if zh is not None and zh != txt:
                        if apply:
                            try:
                                w.setItemText(i, zh)
                                self._remember(w, prop, None, txt, zh)
                                count += 1
                            except Exception:
                                pass
                    elif meta is None and capture and self._should_capture(txt):
                        win_title = _window_title(w)
                        desc = describe_widget(w, "comboItem")
                        plugin = protection.guess_plugin(txt, win_title, desc)
                        self.pool.record(txt.strip(), make_context(plugin, win_title, desc, "comboItem", "combo"))
            except Exception:
                pass
        # Tabs
        if isinstance(w, QtWidgets.QTabWidget):
            try:
                for i in range(min(w.count(), 200)):
                    txt = _text_value(w.tabText(i))
                    if txt.strip():
                        count += self._translate_indexed(w, "tab:%d" % i, txt, lambda v, w=w, i=i: w.setTabText(i, v), capture, apply, "tab")
            except Exception:
                pass
        if hasattr(QtWidgets, "QToolBox") and isinstance(w, QtWidgets.QToolBox):
            try:
                for i in range(min(w.count(), 200)):
                    txt = _text_value(w.itemText(i))
                    if txt.strip():
                        count += self._translate_indexed(w, "toolbox:%d" % i, txt, lambda v, w=w, i=i: w.setItemText(i, v), capture, apply, "toolboxItem")
            except Exception:
                pass
        # Item views (models) & headers
        if isinstance(w, QtWidgets.QAbstractItemView):
            count += self._process_item_view(w, capture, apply)
        # Headers for table/tree widgets
        if isinstance(w, (QtWidgets.QTableWidget, QtWidgets.QTreeWidget)):
            count += self._process_headers(w, capture, apply)
        # Menu bars / menus / toolbars: QActions
        if isinstance(w, (QtWidgets.QMenuBar, QtWidgets.QMenu, QtWidgets.QToolBar)):
            self._action_visit.clear()
            count += self._process_actions_container(w, capture, apply)
        return count

    def _translate_indexed(self, widget, prop, current_text, setter, capture, apply, prop_label):
        txt = _text_value(current_text)
        if not txt.strip():
            return 0
        stripped = txt.strip()
        if not protection.has_english(stripped) or protection.has_cjk(stripped):
            return 0
        zh, meta = self.store.lookup(txt)
        if zh is not None and zh != txt:
            if not apply:
                return 0
            try:
                setter(zh)
            except Exception:
                return 0
            self._remember(widget, prop, None, txt, zh)
            return 1
        if meta is not None and meta.get("layer") in ("protected", "invalid"):
            return 0
        if capture and self._should_capture(stripped):
            win_title = _window_title(widget)
            desc = describe_widget(widget, prop_label)
            plugin = protection.guess_plugin(stripped, win_title, desc)
            self.pool.record(stripped, make_context(plugin, win_title, desc, prop_label, prop_label))
        return 0

    _SKIP_VIEW_HINTS = (
        "outliner", "channelbox", "channel box", "channelbox", "layereditor", "layer editor",
        "hypershade", "nodeeditor", "node editor", "renderview", "render view", "scripteditor",
        "script editor", "console", "grapheditor", "graph editor", "dopesheet", "dope sheet",
        "timeeditor", "time editor", "attributspreadsheet", "attribute spreadsheet", "ae...",
        "aerepresentation", "spreadsheet", "componenteditor", "component editor",
        "hierarchy", "dagoutliner", "renderlayer", "render layer", "displaylayer", "display layer",
    )

    def _view_blocked(self, view):
        pieces = []
        cur = view
        for _ in range(6):
            if cur is None:
                break
            try:
                pieces.append((cur.objectName() or "").lower())
                if cur.isWindow() if hasattr(cur, "isWindow") else False:
                    pieces.append((cur.windowTitle() or "").lower())
            except Exception:
                pass
            try:
                cur = cur.parent()
            except Exception:
                cur = None
        joined = " ".join(pieces)
        return any(h in joined for h in self._SKIP_VIEW_HINTS)

    def _process_item_view(self, view, capture, apply):
        if self._view_blocked(view):
            return 0
        count = 0
        try:
            model = view.model()
            if model is None:
                return 0
            rows = min(int(model.rowCount()), 120)
            cols = min(int(model.columnCount()), 24)
            budget = 500
            for r in range(rows):
                for c in range(cols):
                    if budget <= 0:
                        return count
                    idx = model.index(r, c)
                    if idx is None or not idx.isValid():
                        continue
                    try:
                        if protection.is_editable_model_index(model, idx, QtCore):
                            continue
                    except Exception:
                        pass
                    raw = model.data(idx, _DISPLAY_ROLE)
                    if not isinstance(raw, str) or not raw.strip():
                        continue
                    if not protection.has_english(raw.strip()) or protection.has_cjk(raw.strip()):
                        continue
                    budget -= 1
                    prop = "model:%d:%d" % (r, c)
                    zh, meta = self.store.lookup(raw)
                    if zh is not None and zh != raw:
                        if apply:
                            try:
                                ok = model.setData(idx, zh, _DISPLAY_ROLE)
                                if ok is False:
                                    continue
                                self._remember(model, "modelData", (r, c), raw, zh)
                                count += 1
                            except Exception:
                                pass
                    elif meta is None and capture and self._should_capture(raw):
                        win_title = _window_title(view)
                        desc = describe_widget(view, "item")
                        plugin = protection.guess_plugin(raw, win_title, desc)
                        self.pool.record(raw.strip(), make_context(plugin, win_title, desc, "item", "item"))
        except Exception:
            pass
        return count

    def _process_headers(self, widget, capture, apply):
        count = 0
        for orientation, prop_prefix, getter_name in (("h", "header_h", "horizontalHeaderItem"), ("v", "header_v", "verticalHeaderItem")):
            try:
                n = widget.columnCount() if orientation == "h" else widget.rowCount()
                n = min(int(n), 60)
                getter = getattr(widget, getter_name, None)
                if not callable(getter):
                    continue
                for i in range(n):
                    item = getter(i)
                    if item is None:
                        continue
                    txt = _text_value(item.text())
                    if not txt.strip():
                        continue
                    if not protection.has_english(txt.strip()) or protection.has_cjk(txt.strip()):
                        continue
                    prop = "%s:%d" % (prop_prefix, i)
                    zh, meta = self.store.lookup(txt)
                    if zh is not None and zh != txt:
                        if apply:
                            try:
                                item.setText(zh)
                                self._remember(widget, prop, None, txt, zh)
                                count += 1
                            except Exception:
                                pass
                    elif meta is None and capture and self._should_capture(txt):
                        win_title = _window_title(widget)
                        desc = describe_widget(widget, "header")
                        plugin = protection.guess_plugin(txt, win_title, desc)
                        self.pool.record(txt.strip(), make_context(plugin, win_title, desc, "header", "header"))
            except Exception:
                pass
        return count

    def _process_actions_container(self, widget, capture, apply, depth=0):
        count = 0
        if depth > 8:
            return 0
        try:
            actions = widget.actions()
        except Exception:
            return 0
        for action in actions:
            try:
                if action is None or id(action) in self._action_visit:
                    continue
                self._action_visit.add(id(action))
                if action.isSeparator():
                    continue
                txt = _text_value(action.text())
                if txt.strip():
                    zh, meta = self.store.lookup(txt)
                    if zh is not None and zh != txt:
                        if apply:
                            try:
                                action.setText(zh)
                                self._remember(action, "actionText", None, txt, zh)
                                count += 1
                            except Exception:
                                pass
                    elif meta is None and capture and self._should_capture(txt):
                        parent = action.parent()
                        win_title = _window_title(widget)
                        desc = describe_widget(widget, "action")
                        menu_titles = []
                        cur = parent
                        for _ in range(4):
                            if cur is None:
                                break
                            if isinstance(cur, QtWidgets.QMenu):
                                menu_titles.append(cur.title() or "")
                            cur = cur.parent() if hasattr(cur, "parent") else None
                        plugin = protection.guess_plugin(txt, win_title, desc, " ".join(menu_titles))
                        self.pool.record(txt.strip(), make_context(plugin, win_title, desc, "action", "action"))
                sub = action.menu()
                if sub is not None:
                    count += self._process_actions_container(sub, capture, apply, depth + 1)
            except Exception:
                continue
        return count

    # ------------------------------------------------------------------ records/restore
    def _record_id(self, target, prop, extra):
        base = "qt:%s:%s" % (id(target), prop)
        if extra:
            base += ":%s" % (":".join(str(x) for x in extra) if isinstance(extra, (tuple, list)) else str(extra))
        return base

    def _remember(self, target, prop, extra, original, applied):
        # Keep a strong Python reference to the wrapper. PySide6 creates temporary
        # wrappers for child widgets returned from children(); a weakref would die
        # immediately even though the C++ widget is still alive, breaking restore.
        rid = self._record_id(target, prop, extra)
        self.records[rid] = {
            "id": rid, "target": target, "prop": prop, "extra": extra,
            "original": original, "applied": applied,
        }

    @staticmethod
    def _record_target(rec):
        target = rec.get("target")
        if target is not None and _alive(target):
            return target
        return None

    def _get_record_value(self, rec):
        target = self._record_target(rec)
        if target is None:
            return None
        prop = rec["prop"]
        extra = rec["extra"]
        try:
            if prop == "modelData":
                r, c = extra
                idx = target.index(int(r), int(c))
                if idx is None or not idx.isValid():
                    return None
                return _text_value(target.data(idx, _DISPLAY_ROLE))
            if prop == "actionText":
                return _text_value(target.text())
            if prop.startswith("combo:"):
                return _text_value(target.itemText(int(prop.split(":", 1)[1])))
            if prop.startswith("tab:"):
                return _text_value(target.tabText(int(prop.split(":", 1)[1])))
            if prop.startswith("toolbox:"):
                return _text_value(target.itemText(int(prop.split(":", 1)[1])))
            if prop.startswith("header_h:"):
                item = target.horizontalHeaderItem(int(prop.split(":", 1)[1]))
                return _text_value(item.text()) if item is not None else None
            if prop.startswith("header_v:"):
                item = target.verticalHeaderItem(int(prop.split(":", 1)[1]))
                return _text_value(item.text()) if item is not None else None
            if prop == "text":
                return _text_value(target.text())
            if prop == "title":
                return _text_value(target.title())
            if prop == "windowTitle":
                return _text_value(target.windowTitle())
            if prop == "toolTip":
                return _text_value(target.toolTip())
            if prop == "statusTip":
                return _text_value(target.statusTip())
            if prop == "whatsThis":
                return _text_value(target.whatsThis())
            if prop == "accessibleName":
                return _text_value(target.accessibleName())
            if prop == "placeholderText":
                return _text_value(target.placeholderText())
            if prop == "accessibleDescription":
                return _text_value(target.accessibleDescription())
        except Exception:
            return None
        return None

    def _set_record_value(self, rec, value):
        target = self._record_target(rec)
        if target is None:
            return False
        prop = rec["prop"]
        extra = rec.get("extra")
        try:
            if prop == "modelData":
                r, c = extra
                idx = target.index(int(r), int(c))
                if idx is None or not idx.isValid():
                    return False
                res = target.setData(idx, value, _DISPLAY_ROLE)
                return res is not False
            if prop == "actionText":
                target.setText(value)
                return True
            if prop.startswith("combo:") or prop.startswith("toolbox:"):
                target.setItemText(int(prop.split(":", 1)[1]), value)
                return True
            if prop.startswith("tab:"):
                target.setTabText(int(prop.split(":", 1)[1]), value)
                return True
            if prop.startswith("header_h:"):
                item = target.horizontalHeaderItem(int(prop.split(":", 1)[1]))
                if item is None:
                    return False
                item.setText(value)
                return True
            if prop.startswith("header_v:"):
                item = target.verticalHeaderItem(int(prop.split(":", 1)[1]))
                if item is None:
                    return False
                item.setText(value)
                return True
            if prop == "text":
                target.setText(value)
                return True
            if prop == "title":
                target.setTitle(value)
                return True
            if prop == "windowTitle":
                target.setWindowTitle(value)
                return True
            if prop == "toolTip":
                target.setToolTip(value)
                return True
            if prop == "statusTip":
                target.setStatusTip(value)
                return True
            if prop == "whatsThis":
                target.setWhatsThis(value)
                return True
            if prop == "accessibleName":
                target.setAccessibleName(value)
                return True
            if prop == "accessibleDescription":
                target.setAccessibleDescription(value)
                return True
            if prop == "placeholderText":
                target.setPlaceholderText(value)
                return True
        except Exception:
            return False
        return False

    def restore_all(self, force=True):
        restored = 0
        skipped = 0
        errors = 0
        for rid, rec in list(self.records.items()):
            current = self._get_record_value(rec)
            if current is None:
                self.records.pop(rid, None)
                skipped += 1
                continue
            if not force and current != rec["applied"]:
                skipped += 1
                continue
            try:
                if self._set_record_value(rec, rec["original"]):
                    restored += 1
                else:
                    errors += 1
            except Exception:
                errors += 1
            self.records.pop(rid, None)
        self.total_restored += restored
        return {"restored": restored, "skipped": skipped, "errors": errors, "active": self.active_count()}

    def active_count(self):
        # Drop records whose C++ widget/action has been destroyed.
        dead = []
        for rid, rec in self.records.items():
            if self._record_target(rec) is None:
                dead.append(rid)
        for rid in dead:
            self.records.pop(rid, None)
        return len(self.records)

    def clear_queue(self):
        self.queue.clear()
        self._queued_ids.clear()