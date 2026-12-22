# -*- coding: utf-8 -*-
"""MEL / maya.cmds UI scanner (third-party MEL dialogs, shelves, custom frames)."""
from __future__ import print_function

import time

from . import protection
from .capture import make_context

try:
    import maya.cmds as cmds
except Exception:  # pragma: no cover
    cmds = None


def _q(command_name, control):
    try:
        return getattr(cmds, command_name)(control, query=True, label=True)
    except Exception:
        return None


def _s(command_name, control, value):
    try:
        getattr(cmds, command_name)(control, edit=True, label=value)
        return True
    except Exception:
        return False


GETTERS = {
    "frameLayout": lambda c: cmds.frameLayout(c, query=True, label=True),
    "button": lambda c: cmds.button(c, query=True, label=True),
    "text": lambda c: cmds.text(c, query=True, label=True),
    "staticText": lambda c: cmds.text(c, query=True, label=True),
    "iconTextButton": lambda c: cmds.iconTextButton(c, query=True, label=True),
    "iconTextCheckBox": lambda c: cmds.iconTextCheckBox(c, query=True, label=True),
    "iconTextRadioButton": lambda c: cmds.iconTextRadioButton(c, query=True, label=True),
    "iconTextStaticLabel": lambda c: cmds.iconTextStaticLabel(c, query=True, label=True),
    "checkBox": lambda c: cmds.checkBox(c, query=True, label=True),
    "shelfButton": lambda c: cmds.shelfButton(c, query=True, annotation=True),
    "symbolButton": lambda c: cmds.symbolButton(c, query=True, annotation=True),
    "menuItem": lambda c: cmds.menuItem(c, query=True, label=True),
    "menu": lambda c: cmds.menu(c, query=True, label=True),
    "popupMenu": lambda c: cmds.popupMenu(c, query=True, label=True),
    "optionMenu": lambda c: cmds.optionMenu(c, query=True, label=True),
    "toolBar": lambda c: cmds.toolBar(c, query=True, label=True),
    "attrFieldGrp": lambda c: _q("attrFieldGrp", c),
    "attrFieldSliderGrp": lambda c: _q("attrFieldSliderGrp", c),
    "attrColorSliderGrp": lambda c: _q("attrColorSliderGrp", c),
    "floatFieldGrp": lambda c: _q("floatFieldGrp", c),
    "floatSliderGrp": lambda c: _q("floatSliderGrp", c),
    "intFieldGrp": lambda c: _q("intFieldGrp", c),
    "intSliderGrp": lambda c: _q("intSliderGrp", c),
    "colorSliderGrp": lambda c: _q("colorSliderGrp", c),
    "textFieldGrp": lambda c: _q("textFieldGrp", c),
    "optionMenuGrp": lambda c: _q("optionMenuGrp", c),
    "radioButtonGrp": lambda c: _q("radioButtonGrp", c),
    "checkBoxGrp": lambda c: _q("checkBoxGrp", c),
}

SETTERS = {
    "frameLayout": lambda c, v: cmds.frameLayout(c, edit=True, label=v),
    "button": lambda c, v: cmds.button(c, edit=True, label=v),
    "text": lambda c, v: cmds.text(c, edit=True, label=v),
    "staticText": lambda c, v: cmds.text(c, edit=True, label=v),
    "iconTextButton": lambda c, v: cmds.iconTextButton(c, edit=True, label=v),
    "iconTextCheckBox": lambda c, v: cmds.iconTextCheckBox(c, edit=True, label=v),
    "iconTextRadioButton": lambda c, v: cmds.iconTextRadioButton(c, edit=True, label=v),
    "iconTextStaticLabel": lambda c, v: cmds.iconTextStaticLabel(c, edit=True, label=v),
    "checkBox": lambda c, v: cmds.checkBox(c, edit=True, label=v),
    "shelfButton": lambda c, v: cmds.shelfButton(c, edit=True, annotation=v),
    "symbolButton": lambda c, v: cmds.symbolButton(c, edit=True, annotation=v),
    "menuItem": lambda c, v: cmds.menuItem(c, edit=True, label=v),
    "menu": lambda c, v: cmds.menu(c, edit=True, label=v),
    "popupMenu": lambda c, v: cmds.popupMenu(c, edit=True, label=v),
    "optionMenu": lambda c, v: cmds.optionMenu(c, edit=True, label=v),
    "toolBar": lambda c, v: cmds.toolBar(c, edit=True, label=v),
    "attrFieldGrp": lambda c, v: _s("attrFieldGrp", c, v),
    "attrFieldSliderGrp": lambda c, v: _s("attrFieldSliderGrp", c, v),
    "attrColorSliderGrp": lambda c, v: _s("attrColorSliderGrp", c, v),
    "floatFieldGrp": lambda c, v: _s("floatFieldGrp", c, v),
    "floatSliderGrp": lambda c, v: _s("floatSliderGrp", c, v),
    "intFieldGrp": lambda c, v: _s("intFieldGrp", c, v),
    "intSliderGrp": lambda c, v: _s("intSliderGrp", c, v),
    "colorSliderGrp": lambda c, v: _s("colorSliderGrp", c, v),
    "textFieldGrp": lambda c, v: _s("textFieldGrp", c, v),
    "optionMenuGrp": lambda c, v: _s("optionMenuGrp", c, v),
    "radioButtonGrp": lambda c, v: _s("radioButtonGrp", c, v),
    "checkBoxGrp": lambda c, v: _s("checkBoxGrp", c, v),
}


class CmdsScanner(object):
    def __init__(self, store, pool, settings_getter=None):
        self.store = store
        self.pool = pool
        self.settings_getter = settings_getter or (lambda: {})
        self.records = {}
        self.last_scan_at = 0.0
        self.last_controls = 0
        self.total_translated = 0
        self.total_restored = 0
        self.last_timed_out = False

    def _ui_type(self, control):
        try:
            t = cmds.objectTypeUI(control)
            if isinstance(t, (list, tuple)):
                return t[0] if t else ""
            return t or ""
        except Exception:
            return ""

    def _context(self, text, control, ui_type, prop):
        desc = "cmds:%s#%s [%s]" % (ui_type, control, prop)
        plugin = protection.guess_plugin(text, control)
        return make_context(plugin, "", desc[:90], prop, "cmds")

    def _remember(self, control, ui_type, prop, index, child, original, applied):
        rid = "cmds:%s:%s:%s:%s" % (control, ui_type, prop, index if index is not None else "")
        self.records[rid] = {
            "id": rid, "control": control, "ui_type": ui_type, "prop": prop, "index": index,
            "child": child, "original": original, "applied": applied,
        }

    def _get_current(self, rec):
        control, ui_type, prop, index = rec["control"], rec["ui_type"], rec["prop"], rec["index"]
        try:
            if not cmds.control(control, exists=True):
                return None
            if ui_type == "tabLayout":
                tabs = cmds.tabLayout(control, query=True, tabLabel=True) or []
                if index is not None and index < len(tabs):
                    return protection.normalize_text(tabs[index])
                return None
            val = GETTERS[ui_type](control)
            return protection.normalize_text(val) if val is not None else None
        except Exception:
            return None

    def _set_value(self, rec, value):
        control, ui_type, prop, index = rec["control"], rec["ui_type"], rec["prop"], rec["index"]
        try:
            if not cmds.control(control, exists=True):
                return False
            if ui_type == "tabLayout":
                children = cmds.tabLayout(control, query=True, childArray=True) or []
                if index is None or index >= len(children):
                    return False
                cmds.tabLayout(control, edit=True, tabLabel=(children[index], value))
                return True
            res = SETTERS[ui_type](control, value)
            return res is not False
        except Exception:
            return False

    def scan_now(self, capture=True, apply=True, budget_s=0.35):
        if not cmds:
            return {"processed": 0, "translated": 0, "timed_out": False}
        started = time.perf_counter()
        self.last_timed_out = False
        translated = 0
        processed = 0
        try:
            controls = cmds.lsUI(controls=True) or []
        except Exception:
            controls = []
        for control in controls:
            if processed and (processed & 15) == 0 and (time.perf_counter() - started) >= budget_s:
                self.last_timed_out = True
                break
            try:
                ui_type = self._ui_type(control)
                if ui_type == "tabLayout":
                    tabs = cmds.tabLayout(control, query=True, tabLabel=True) or []
                    children = cmds.tabLayout(control, query=True, childArray=True) or []
                    processed += 1
                    for i, text in enumerate(tabs[:60]):
                        txt = protection.normalize_text(text)
                        if not txt.strip():
                            continue
                        if not protection.has_english(txt.strip()) or protection.has_cjk(txt.strip()):
                            continue
                        prop = "tab"
                        rec_id = "cmds:%s:%s:%s:%s" % (control, ui_type, prop, i)
                        rec = self.records.get(rec_id)
                        if rec is not None and rec.get("applied") == txt:
                            continue
                        zh, meta = self.store.lookup(txt)
                        if zh is not None and zh != txt:
                            if apply and self._set_value({"control": control, "ui_type": ui_type, "prop": prop, "index": i}, zh):
                                self._remember(control, ui_type, prop, i, children[i] if i < len(children) else None, txt, zh)
                                translated += 1
                        elif meta is None and capture and protection.looks_like_ui_text(txt):
                            self.pool.record(txt.strip(), self._context(txt, control, ui_type, "tab"))
                    continue
                if ui_type not in GETTERS or ui_type not in SETTERS:
                    continue
                processed += 1
                val = GETTERS[ui_type](control)
                if val is None:
                    continue
                txt = protection.normalize_text(val)
                if not txt.strip():
                    continue
                if not protection.has_english(txt.strip()) or protection.has_cjk(txt.strip()):
                    continue
                rec_id = "cmds:%s:%s:label:" % (control, ui_type)
                rec = self.records.get(rec_id)
                if rec is not None and rec.get("applied") == txt:
                    continue
                zh, meta = self.store.lookup(txt)
                if zh is not None and zh != txt:
                    if apply and self._set_value({"control": control, "ui_type": ui_type, "prop": "label", "index": None}, zh):
                        self._remember(control, ui_type, "label", None, None, txt, zh)
                        translated += 1
                elif meta is None and capture and protection.looks_like_ui_text(txt):
                    self.pool.record(txt.strip(), self._context(txt, control, ui_type, "label"))
            except Exception:
                continue
        self.last_scan_at = time.time()
        self.last_controls = processed
        self.total_translated += translated
        return {"processed": processed, "translated": translated, "timed_out": self.last_timed_out}

    def restore_all(self, force=True):
        restored = skipped = errors = 0
        for rid, rec in list(self.records.items()):
            current = self._get_current(rec)
            if current is None:
                self.records.pop(rid, None)
                skipped += 1
                continue
            if not force and current != rec["applied"]:
                skipped += 1
                continue
            if self._set_value(rec, rec["original"]):
                restored += 1
            else:
                errors += 1
            self.records.pop(rid, None)
        self.total_restored += restored
        return {"restored": restored, "skipped": skipped, "errors": errors, "active": len(self.records)}

    def active_count(self):
        return len(self.records)