# -*- coding: utf-8 -*-
"""Captured untranslated UI phrase pool with lightweight UI context."""
from __future__ import print_function

import io
import json
import os
import threading
import time

from . import protection, settings


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def make_context(plugin="", window="", widget="", prop="", widget_type=""):
    return {
        "plugin": protection.normalize_text(plugin)[:40] or u"Maya",
        "window": protection.normalize_text(window).replace(u"\n", " ")[:90],
        "widget": protection.normalize_text(widget).replace(u"\n", " ")[:90],
        "prop": protection.normalize_text(prop)[:30],
        "type": protection.normalize_text(widget_type or prop)[:30],
    }


def _merge_context(old, new):
    if not isinstance(old, dict):
        return dict(new)
    for k, v in new.items():
        if v and not old.get(k):
            old[k] = v
    return old


class UnknownPool(object):
    def __init__(self, data_dir=None):
        self.lock = threading.RLock()
        self.data_dir = data_dir or settings.user_data_dir()
        self.path = os.path.join(self.data_dir, "unknown_pool.json")
        self.items = {}
        self._dirty = False
        self._last_flush = 0.0
        self._load()

    def _load(self):
        try:
            if os.path.isfile(self.path):
                with io.open(self.path, "r", encoding="utf-8-sig") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    for k, v in data.items():
                        key = protection.normalize_key(k)
                        if not key or not isinstance(v, dict):
                            continue
                        source = protection.normalize_text(v.get("source") or k).strip()
                        if not source:
                            continue
                        self.items[key] = {
                            "source": source,
                            "count": int(v.get("count", 1) or 1),
                            "first_seen": v.get("first_seen") or _now(),
                            "last_seen": v.get("last_seen") or _now(),
                            "contexts": [c for c in (v.get("contexts") or []) if isinstance(c, dict)][:5],
                            "ai_tried": float(v.get("ai_tried", 0) or 0),
                            "ai_attempts": int(v.get("ai_attempts", 0) or 0),
                            "ai_error": protection.normalize_text(v.get("ai_error"))[:160],
                        }
        except Exception:
            self.items = {}

    def save_now(self):
        with self.lock:
            payload = {"schema": "maya-ui-localizer.unknown/1", "updated": _now(), "items": self.items}
            tmp = self.path + ".tmp"
            try:
                parent = os.path.dirname(self.path)
                if parent and not os.path.isdir(parent):
                    os.makedirs(parent)
                with io.open(tmp, "w", encoding="utf-8") as f:
                    json.dump(payload, f, ensure_ascii=False, indent=1)
                    f.write(u"\n")
                os.replace(tmp, self.path)
                self._dirty = False
                self._last_flush = time.time()
            except Exception:
                try:
                    if os.path.exists(tmp):
                        os.remove(tmp)
                except Exception:
                    pass

    def flush(self, force=False):
        if not self._dirty:
            return
        if force or (time.time() - self._last_flush >= 2.0):
            self.save_now()

    def record(self, text, context=None, limit=None):
        """Record one unknown phrase. Returns True if it was newly added."""
        source = protection.normalize_text(text).strip()
        if not source:
            return False
        key = protection.normalize_key(source)
        if not protection.looks_like_ui_text(source, key):
            return False
        ctx = dict(context or {})
        with self.lock:
            item = self.items.get(key)
            is_new = item is None
            if is_new:
                max_items = int(limit or settings.load_settings().get("unknown_pool_limit", 6000))
                if len(self.items) >= max_items:
                    return False
                item = {
                    "source": source, "count": 0, "first_seen": _now(), "last_seen": _now(),
                    "contexts": [], "ai_tried": 0.0, "ai_attempts": 0, "ai_error": "",
                }
                self.items[key] = item
            item["count"] = int(item.get("count", 0)) + 1
            item["last_seen"] = _now()
            if ctx:
                ctx = make_context(ctx.get("plugin"), ctx.get("window"), ctx.get("widget"), ctx.get("prop"), ctx.get("type"))
                contexts = item.get("contexts") or []
                # Update the most relevant context if same plugin+widget, else append.
                matched = None
                for c in contexts:
                    if c.get("plugin") == ctx.get("plugin") and c.get("widget") == ctx.get("widget") and c.get("prop") == ctx.get("prop"):
                        matched = c
                        break
                if matched is not None:
                    matched["count"] = int(matched.get("count", 1) or 1) + 1
                    _merge_context(matched, ctx)
                elif len(contexts) < 5:
                    ctx["count"] = 1
                    contexts.append(ctx)
                item["contexts"] = contexts
            self._dirty = True
        self.flush()
        return is_new

    def remove(self, key_or_source):
        key = protection.normalize_key(key_or_source)
        with self.lock:
            existed = self.items.pop(key, None) is not None
            if existed:
                self._dirty = True
        if existed:
            self.flush(force=True)
        return existed

    def clear(self):
        with self.lock:
            n = len(self.items)
            self.items = {}
            self._dirty = True
        self.save_now()
        return n

    def clean_against(self, store):
        """Drop entries already covered by user/base/AI dictionary or protected names."""
        removed = 0
        with self.lock:
            for key in list(self.items.keys()):
                if key in store.user or key in store.protected_keys:
                    self.items.pop(key, None)
                    removed += 1
                    continue
                b = store.base.get(key)
                if b is not None and not b.get("protected"):
                    self.items.pop(key, None)
                    removed += 1
                    continue
                if key in store.ai:
                    self.items.pop(key, None)
                    removed += 1
                    continue
                if protection.is_dynamic_protected(self.items[key].get("source", "")):
                    self.items.pop(key, None)
                    removed += 1
            if removed:
                self._dirty = True
        if removed:
            self.save_now()
        return removed

    def pending(self, store=None, limit=None):
        """Return pending entries sorted by frequency (highest first)."""
        with self.lock:
            items = []
            for key, item in self.items.items():
                if store is not None:
                    if key in store.user or key in store.protected_keys or key in store.ai:
                        continue
                    b = store.base.get(key)
                    if b is not None and not b.get("protected"):
                        continue
                    if protection.is_dynamic_protected(item.get("source", "")):
                        continue
                items.append((key, dict(item)))
            items.sort(key=lambda kv: (-int(kv[1].get("count", 0)), kv[0]))
            if limit is not None:
                items = items[:int(limit)]
            return items

    def mark_ai_attempt(self, key_or_source, error="", force_time=None):
        key = protection.normalize_key(key_or_source)
        with self.lock:
            item = self.items.get(key)
            if item is None:
                return
            item["ai_tried"] = float(force_time if force_time is not None else time.time())
            item["ai_attempts"] = int(item.get("ai_attempts", 0)) + 1
            item["ai_error"] = protection.normalize_text(error)[:160]
            self._dirty = True
        self.flush(force=True)

    def eligible_for_ai(self, store, batch_size, retry_seconds=6 * 3600, force=False):
        now = time.time()
        selected = []
        for key, item in self.pending(store):
            if not force:
                attempts = int(item.get("ai_attempts", 0))
                tried = float(item.get("ai_tried", 0) or 0)
                # Exponential backoff on failed attempts, capped at 6 hours.
                wait = min(retry_seconds, 60 * (2 ** min(attempts, 8))) if attempts else 0
                if tried and (now - tried) < wait:
                    continue
            selected.append((key, item))
            if len(selected) >= batch_size:
                break
        return selected

    def stats(self):
        with self.lock:
            return {"total": len(self.items), "dirty": self._dirty}