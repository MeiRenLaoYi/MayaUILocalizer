# -*- coding: utf-8 -*-
"""Layered dictionary store: user override > built-in curated > AI suggestion cache.

Lookup is a plain dict hit (O(1)); only the offline export term-suggestion runs a
small n-gram scan over dictionary keys.
"""
from __future__ import print_function

import csv
import io
import json
import os
import re
import shutil
import threading
import time

from . import protection, settings
from .xlsx import read_xlsx, write_xlsx

PLACEHOLDER_RE = re.compile(r"%(?:\d+\$)?[sdif]|\{[A-Za-z0-9_!:.\[\]]+\}|\$\{[^}]+\}")
CJK_RE = re.compile(u"[\u3400-\u9fff]")
ALLOWED_ID_RE = re.compile(r"^[\w\-. ]+$")


def _atomic_json(path, data):
    parent = os.path.dirname(path)
    if parent and not os.path.isdir(parent):
        os.makedirs(parent)
    payload = json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)
    tmp = path + ".tmp"
    with io.open(tmp, "w", encoding="utf-8") as f:
        f.write(payload)
        f.write(u"\n")
    os.replace(tmp, path)


def placeholders(text):
    return PLACEHOLDER_RE.findall(protection.normalize_text(text))


def validate_translation(source, target, require_cjk=True):
    source = protection.normalize_text(source).strip()
    target = protection.normalize_text(target).strip()
    if not source or not target:
        return False, u"空译文"
    if u"\n" in target or u"\r" in target:
        return False, u"译文包含换行"
    if len(target) > 160:
        return False, u"译文过长"
    if target.lower() == source.lower():
        return False, u"与原词相同，未翻译"
    if require_cjk and not CJK_RE.search(target):
        return False, u"译文不含中文"
    if sorted(placeholders(source)) != sorted(placeholders(target)):
        return False, u"占位符不一致"
    return True, u""


def _to_zh_list_hits(store, text):
    return store.term_suggest(text)


class DictionaryStore(object):
    def __init__(self, data_dir=None, terms_path=None):
        self.lock = threading.RLock()
        self.data_dir = data_dir or settings.user_data_dir()
        self.terms_path = terms_path or os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "base_terms.json")
        self.user_path = os.path.join(self.data_dir, "user_words.json")
        self.ai_path = os.path.join(self.data_dir, "ai_words.json")
        self.base = {}
        self.base_meta = {"version": "?", "schema": "?", "count": 0}
        self.user = {}
        self.ai = {}
        self.protected_keys = set()
        self._suggest_index = None
        self._load_base()
        self._load_user()
        self._load_ai()

    # ------------------------------------------------------------------ load/save
    def _load_base(self):
        try:
            with io.open(self.terms_path, "r", encoding="utf-8") as f:
                payload = json.load(f)
        except Exception as exc:
            raise RuntimeError("Cannot load built-in dictionary %s: %s" % (self.terms_path, exc))
        terms = payload.get("terms", []) if isinstance(payload, dict) else []
        self.base = {}
        self.protected_keys = set()
        for item in terms:
            if not isinstance(item, dict):
                continue
            source = protection.normalize_text(item.get("source"))
            key = protection.normalize_key(source or item.get("key"))
            if not key:
                continue
            entry = {
                "key": key,
                "source": source or key,
                "zh": protection.normalize_text(item.get("zh")),
                "domain": item.get("domain") or u"通用",
                "plugin": item.get("plugin") or u"通用",
                "note": item.get("note") or u"",
                "protected": bool(item.get("protected")),
                "priority": int(item.get("priority", 50) or 50),
                "origin": item.get("origin") or u"builtin",
            }
            old = self.base.get(key)
            if old is None or entry["priority"] > old["priority"]:
                self.base[key] = entry
        for key, entry in self.base.items():
            if entry["protected"]:
                self.protected_keys.add(key)
        self.base_meta = {
            "version": payload.get("version", "?") if isinstance(payload, dict) else "?",
            "schema": payload.get("schema", "?") if isinstance(payload, dict) else "?",
            "count": len(self.base),
            "generated": payload.get("generated", "") if isinstance(payload, dict) else "",
        }

    def _load_user(self):
        self.user = {}
        try:
            if os.path.isfile(self.user_path):
                with io.open(self.user_path, "r", encoding="utf-8-sig") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    for k, v in data.items():
                        key = protection.normalize_key(k)
                        if not key:
                            continue
                        if isinstance(v, dict):
                            zh = protection.normalize_text(v.get("zh"))
                            src = protection.normalize_text(v.get("source") or k)
                            updated = v.get("updated") or ""
                            origin = v.get("origin") or "manual"
                        elif isinstance(v, str):
                            zh = v.strip()
                            src = k.strip()
                            updated = ""
                            origin = "manual"
                        else:
                            continue
                        if zh:
                            self.user[key] = {"source": src, "zh": zh, "updated": updated, "origin": origin}
        except Exception:
            self.user = {}

    def _load_ai(self):
        self.ai = {}
        try:
            if os.path.isfile(self.ai_path):
                with io.open(self.ai_path, "r", encoding="utf-8-sig") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    for k, v in data.items():
                        key = protection.normalize_key(k)
                        if not key:
                            continue
                        if isinstance(v, dict):
                            zh = protection.normalize_text(v.get("zh"))
                            src = protection.normalize_text(v.get("source") or k)
                            model = v.get("model") or ""
                            updated = v.get("updated") or ""
                        elif isinstance(v, str):
                            zh = v.strip()
                            src = k.strip()
                            model = ""
                            updated = ""
                        else:
                            continue
                        if zh:
                            self.ai[key] = {"source": src, "zh": zh, "model": model, "updated": updated}
        except Exception:
            self.ai = {}

    def save_user(self):
        with self.lock:
            _atomic_json(self.user_path, self.user)

    def save_ai(self):
        with self.lock:
            _atomic_json(self.ai_path, self.ai)

    def backup_user(self, tag="user"):
        """Rotate a small backup copy of user_words.json (keep latest 12)."""
        try:
            folder = os.path.join(self.data_dir, "backups")
            if not os.path.isdir(folder):
                os.makedirs(folder)
            dst = os.path.join(folder, "user_words_%s.json" % time.strftime("%Y%m%d_%H%M%S"))
            _atomic_json(dst, self.user)
            files = sorted([f for f in os.listdir(folder) if f.startswith("user_words_") and f.endswith(".json")])
            for old in files[:-12]:
                try:
                    os.remove(os.path.join(folder, old))
                except Exception:
                    pass
        except Exception:
            pass

    # ------------------------------------------------------------------ lookup
    def _lookup_key(self, key):
        u = self.user.get(key)
        if u and u.get("zh"):
            return u["zh"], {"layer": "user", "key": key, "source": u.get("source") or key, "entry": u}
        b = self.base.get(key)
        if b is not None:
            if b.get("protected"):
                return None, {"layer": "protected", "key": key, "source": b.get("source") or key, "entry": b}
            return b.get("zh"), {"layer": "base", "key": key, "source": b.get("source") or key, "entry": b}
        a = self.ai.get(key)
        if a and a.get("zh"):
            return a["zh"], {"layer": "ai", "key": key, "source": a.get("source") or key, "entry": a}
        return None, None

    def is_protected_text(self, text):
        raw = protection.normalize_text(text).strip()
        if not raw:
            return False
        key = protection.normalize_key(raw)
        if key in self.user:
            return False
        if key in self.protected_keys:
            return True
        if protection.is_dynamic_protected(raw):
            return True
        return False

    def lookup(self, text):
        """Return (translated_text_or_None, meta).

        meta['layer'] may be 'user' / 'base' / 'ai' / 'protected' / None.
        """
        raw = protection.normalize_text(text)
        if not raw or not raw.strip():
            return None, None
        stripped = raw.strip()
        if not protection.has_english(stripped) or protection.has_cjk(stripped):
            return None, None
        if len(stripped) > 150 or u"\n" in stripped or u"\r" in stripped:
            return None, None
        leading = raw[:len(raw) - len(raw.lstrip())]
        if protection.is_dynamic_protected(stripped):
            return None, {"layer": "protected", "key": protection.normalize_key(stripped), "source": stripped, "entry": None}
        suffix = ""
        source_text = stripped
        if stripped.endswith(":") and not stripped.endswith("::"):
            suffix = ":"
            source_text = stripped[:-1].rstrip()
        elif stripped.endswith("..."):
            suffix = "..."
            source_text = stripped[:-3].rstrip()
        elif stripped.endswith(u"\u2026"):
            suffix = "..."
            source_text = stripped[:-1].rstrip()
        key = protection.normalize_key(source_text)
        zh, meta = self._lookup_key(key)
        if zh is None and meta is None and suffix:
            # Some legacy entries keep the ellipsis in the key (e.g. "bake...").
            zh2, meta2 = self._lookup_key(protection.normalize_key(stripped))
            if zh2 is not None or (meta2 and meta2.get("layer") == "protected"):
                zh, meta, suffix, source_text = zh2, meta2, "", stripped
        if meta and meta.get("layer") == "protected":
            return None, meta
        if zh is None:
            return None, meta
        zh = protection.normalize_text(zh).strip()
        if not zh or zh.lower() == source_text.strip().lower():
            return None, meta
        if sorted(placeholders(source_text)) != sorted(placeholders(zh)):
            return None, {"layer": "invalid", "key": key, "source": stripped, "entry": meta.get("entry") if meta else None}
        # Re-apply UI punctuation that was stripped during lookup.
        if suffix == ":" and not zh.endswith((u":", u"\uff1a", u".", u"\u3002")):
            zh += u":"
        elif suffix == "..." and not zh.endswith((u"...", u"\u2026")):
            zh += u"..."
        return leading + zh, meta

    def translate(self, text):
        zh, _meta = self.lookup(text)
        return zh if zh is not None else protection.normalize_text(text)

    # ------------------------------------------------------------------ term suggestions
    def _build_suggest_index(self):
        idx = {}
        for key, entry in self.base.items():
            if entry.get("protected"):
                continue
            zh = entry.get("zh") or ""
            if not zh or not CJK_RE.search(zh):
                continue
            words = key.split()
            if len(words) > 5:
                continue
            if len(words) == 1 and len(key) < 5:
                continue
            idx[key] = {"key": key, "source": entry.get("source") or key, "zh": zh, "domain": entry.get("domain") or u"通用", "words": len(words), "chars": len(key)}
        self._suggest_index = idx

    def term_suggest(self, text):
        """Return {'exact': bool, 'translation': str, 'hits': [..], 'hit_text': str, 'domains': [..]}."""
        result = {"exact": False, "translation": "", "hits": [], "hit_text": "", "domains": []}
        raw = protection.normalize_text(text).strip()
        if not raw:
            return result
        zh, meta = self.lookup(raw)
        if zh is not None and meta and meta.get("layer") != "protected":
            entry = meta.get("entry") or {}
            result["exact"] = True
            result["translation"] = zh
            hit = {
                "key": meta.get("key", ""),
                "source": meta.get("source", raw),
                "zh": zh,
                "domain": entry.get("domain") or protection.domain_for_plugin("Maya", raw),
            }
            result["hits"].append(hit)
            result["hit_text"] = u"%s→%s" % (hit["source"], hit["zh"])
            result["domains"].append(hit["domain"])
            return result
        if self._suggest_index is None:
            self._build_suggest_index()
        idx = self._suggest_index
        tokens = re.findall(r"[A-Za-z][A-Za-z0-9'-]*", raw)
        lowered = [t.lower() for t in tokens]
        found = []
        used = set()
        # Longest n-grams first so multi-word terms win over single words.
        for n in range(min(5, len(lowered)), 0, -1):
            for i in range(0, len(lowered) - n + 1):
                span = set(range(i, i + n))
                if span & used:
                    continue
                phrase = " ".join(lowered[i:i + n])
                entry = idx.get(phrase)
                if entry is None:
                    # also try de-hyphenated spelling
                    phrase2 = " ".join(lowered[i:i + n]).replace("-", " ")
                    entry = idx.get(phrase2)
                    if entry is None:
                        phrase3 = " ".join(lowered[i:i + n]).replace("-", " ")
                        entry = idx.get(phrase3)
                if entry is None and n == 1 and len(lowered[i]) >= 5:
                    entry = idx.get(lowered[i])
                if entry:
                    used |= span
                    found.append((i, n, entry))
        found.sort(key=lambda x: (x[0], -x[1]))
        hits = []
        seen = set()
        for _i, _n, entry in found:
            if entry["key"] in seen:
                continue
            seen.add(entry["key"])
            hits.append(entry)
            if len(hits) >= 4:
                break
        result["hits"] = hits
        result["hit_text"] = u"；".join([u"%s→%s" % (h["source"], h["zh"]) for h in hits])
        result["domains"] = [h["domain"] for h in hits if h.get("domain")]
        return result

    # ------------------------------------------------------------------ user CRUD
    def add_user(self, source, zh, origin="manual", save=True, backup=False):
        with self.lock:
            source = protection.normalize_text(source).strip()
            zh = protection.normalize_text(zh).strip()
            key = protection.normalize_key(source)
            if not key:
                raise ValueError(u"英文原文不能为空")
            ok, reason = validate_translation(source, zh)
            if not ok:
                raise ValueError(reason)
            old_base = self.base.get(key)
            display = old_base.get("source") if old_base and old_base.get("source") else source
            self.user[key] = {
                "source": display,
                "zh": zh,
                "updated": time.strftime("%Y-%m-%d %H:%M:%S"),
                "origin": origin or "manual",
            }
            if save:
                self.save_user()
            if backup:
                self.backup_user("user")
            return key

    def remove_user(self, key_or_source):
        with self.lock:
            key = protection.normalize_key(key_or_source)
            existed = key in self.user
            if existed:
                self.user.pop(key, None)
                self.save_user()
                self.backup_user("user")
            return existed

    def clear_user(self):
        with self.lock:
            count = len(self.user)
            self.user = {}
            self.save_user()
            self.backup_user("user")
            return count

    def add_ai_batch(self, results, model=""):
        """results: {source: zh}; returns (accepted, rejected_list)."""
        with self.lock:
            accepted = 0
            rejected = []
            changed = False
            for source, zh in (results or {}).items():
                key = protection.normalize_key(source)
                if not key:
                    continue
                if key in self.user:
                    rejected.append((source, u"已有用户译文"))
                    continue
                b = self.base.get(key)
                if b is not None:
                    rejected.append((source, u"已有内置词条"))
                    continue
                ok, reason = validate_translation(source, zh)
                if not ok:
                    rejected.append((source, reason))
                    continue
                self.ai[key] = {
                    "source": protection.normalize_text(source).strip(),
                    "zh": protection.normalize_text(zh).strip(),
                    "model": model or "",
                    "updated": time.strftime("%Y-%m-%d %H:%M:%S"),
                }
                accepted += 1
                changed = True
            if changed:
                self.save_ai()
            return accepted, rejected

    def promote_ai(self, key_or_source, zh=None, save=True):
        with self.lock:
            key = protection.normalize_key(key_or_source)
            entry = self.ai.get(key)
            if entry is None and zh is None:
                raise ValueError(u"没有找到 AI 暂存词条")
            source = entry.get("source") if entry else key_or_source
            target = zh if zh is not None else entry.get("zh")
            self.add_user(source, target, origin="adopted-ai", save=save)
            if entry is not None:
                self.ai.pop(key, None)
                self.save_ai()
            return key

    def remove_ai(self, key_or_source):
        with self.lock:
            key = protection.normalize_key(key_or_source)
            existed = key in self.ai
            if existed:
                self.ai.pop(key, None)
                self.save_ai()
            return existed

    def clear_ai(self):
        with self.lock:
            n = len(self.ai)
            self.ai = {}
            self.save_ai()
            return n

    # ------------------------------------------------------------------ views / stats
    def counts(self):
        return {
            "base": len(self.base),
            "base_translatable": len(self.base) - len(self.protected_keys),
            "protected": len(self.protected_keys),
            "user": len(self.user),
            "ai": len(self.ai),
            "total_active": len([k for k, v in self.base.items() if not v.get("protected")]) + len(self.ai) + len(self.user),
            "version": self.base_meta.get("version", "?"),
        }

    def list_entries(self, layer="all"):
        """Return display rows for the dictionary UI."""
        rows = []
        with self.lock:
            base_keys = set(self.base.keys())

            def base_row(k, e, overridden=False):
                return {
                    "key": k, "source": e.get("source") or k, "zh": e.get("zh") or u"保留原文",
                    "layer": "base", "layer_label": u"内置术语库", "domain": e.get("domain") or u"通用",
                    "plugin": e.get("plugin") or u"通用", "note": e.get("note") or u"",
                    "protected": bool(e.get("protected")), "priority": e.get("priority", 0),
                    "origin": e.get("origin") or u"builtin", "overridden": overridden,
                }

            def user_row(k, e):
                b = self.base.get(k)
                return {
                    "key": k, "source": e.get("source") or k, "zh": e.get("zh") or "",
                    "layer": "user", "layer_label": u"我的词库", "domain": (b or {}).get("domain") or u"自定义",
                    "plugin": (b or {}).get("plugin") or u"自定义", "note": u"用户译文优先于内置词条与 AI 暂存",
                    "protected": False, "priority": 200, "origin": e.get("origin") or "manual", "overridden": False,
                }

            def ai_row(k, e):
                return {
                    "key": k, "source": e.get("source") or k, "zh": e.get("zh") or "",
                    "layer": "ai", "layer_label": u"AI 暂存", "domain": u"AI 建议", "plugin": u"AI",
                    "note": (u"模型：%s（建议审核后采纳）" % e.get("model")) if e.get("model") else u"AI 建议，审核后可采纳",
                    "protected": False, "priority": 10, "origin": "ai", "overridden": False,
                }

            if layer == "user":
                for k in sorted(self.user.keys()):
                    rows.append(user_row(k, self.user[k]))
            elif layer == "base":
                for k in sorted(self.base.keys()):
                    rows.append(base_row(k, self.base[k], overridden=(k in self.user)))
            elif layer == "ai":
                for k in sorted(self.ai.keys()):
                    rows.append(ai_row(k, self.ai[k]))
            else:
                for k in sorted(self.user.keys()):
                    rows.append(user_row(k, self.user[k]))
                for k in sorted(self.base.keys()):
                    if k in self.user:
                        continue
                    rows.append(base_row(k, self.base[k]))
                for k in sorted(self.ai.keys()):
                    if k in self.user or k in self.base:
                        continue
                    rows.append(ai_row(k, self.ai[k]))
        return rows

    # ------------------------------------------------------------------ file import/export
    def export_user_file(self, path):
        path = os.path.abspath(path)
        parent = os.path.dirname(path)
        if parent and not os.path.isdir(parent):
            os.makedirs(parent)
        rows = [[self.user[k].get("source") or k, self.user[k].get("zh") or ""] for k in sorted(self.user.keys())]
        ext = os.path.splitext(path)[1].lower()
        if ext == ".json":
            data = dict((k, self.user[k]) for k in sorted(self.user.keys()))
            _atomic_json(path, data)
        elif ext == ".xlsx":
            write_xlsx(path, [u"英文原文", u"中文译文"], rows, widths=[36, 38], sheet_name=u"我的词库")
        elif ext == ".csv":
            with io.open(path, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow(["source", "translation"])
                for r in rows:
                    w.writerow(r)
        else:
            with io.open(path, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f, delimiter="\t")
                w.writerow(["source", "translation"])
                for r in rows:
                    w.writerow(r)
        return len(rows)

    def import_user_file(self, path, overwrite=True):
        path = os.path.abspath(path)
        ext = os.path.splitext(path)[1].lower()
        records = []
        if ext == ".json":
            try:
                with io.open(path, "r", encoding="utf-8-sig") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    for k, v in data.items():
                        if isinstance(v, dict):
                            records.append((v.get("source") or k, v.get("zh") or ""))
                        elif isinstance(v, str):
                            records.append((k, v))
            except Exception as exc:
                raise ValueError(u"读取 JSON 失败：%s" % exc)
        elif ext == ".xlsx":
            raw_rows = read_xlsx(path)
            records = self._rows_to_pairs(raw_rows)
        else:
            with io.open(path, "r", encoding="utf-8-sig", newline="") as f:
                sample = f.read(2048)
                f.seek(0)
                delim = "\t" if "\t" in sample and "," not in sample.splitlines()[0] else ","
                records = self._rows_to_pairs(list(csv.reader(f, delimiter=delim)))
        stats = {"added": 0, "updated": 0, "unchanged": 0, "skipped_invalid": 0, "skipped_same": 0, "errors": []}
        with self.lock:
            for source, zh in records:
                source = protection.normalize_text(source).strip()
                zh = protection.normalize_text(zh).strip()
                if not source:
                    continue
                if not zh:
                    stats["skipped_invalid"] += 1
                    continue
                key = protection.normalize_key(source)
                if zh.lower() == source.lower() or not CJK_RE.search(zh):
                    stats["skipped_same"] += 1
                    continue
                ok, reason = validate_translation(source, zh)
                if not ok:
                    stats["skipped_invalid"] += 1
                    if len(stats["errors"]) < 10:
                        stats["errors"].append(u"%s：%s" % (source, reason))
                    continue
                existing = self.user.get(key)
                if existing and existing.get("zh") == zh:
                    stats["unchanged"] += 1
                    continue
                old_base = self.base.get(key)
                display = old_base.get("source") if old_base and old_base.get("source") else source
                self.user[key] = {"source": display, "zh": zh, "updated": time.strftime("%Y-%m-%d %H:%M:%S"), "origin": "import"}
                if existing and not overwrite:
                    # keep existing; undo assignment
                    self.user[key] = existing
                    stats["unchanged"] += 1
                elif existing:
                    stats["updated"] += 1
                else:
                    stats["added"] += 1
            self.save_user()
            self.backup_user("import")
        return stats

    def _rows_to_pairs(self, rows):
        if not rows:
            return []
        header = [protection.normalize_text(c).strip().lower() for c in rows[0]]
        src_i = None
        zh_i = None
        aliases_src = ("source", "english", "en", u"英文", u"原文", u"英文原文", u"英文词条")
        aliases_zh = ("translation", "chinese", "zh", "zh-cn", u"译文", u"中文", u"中文译文", u"翻译")
        for i, h in enumerate(header):
            if src_i is None and h in aliases_src:
                src_i = i
            if zh_i is None and h in aliases_zh:
                zh_i = i
        if src_i is None or zh_i is None:
            # single-row two-column sheet without header
            src_i, zh_i = 0, 1
            data_rows = rows
        else:
            data_rows = rows[1:]
        out = []
        for r in data_rows:
            if not r or len(r) <= max(src_i, zh_i):
                if r and src_i < len(r) and zh_i < len(r):
                    pass
                else:
                    continue
            out.append((r[src_i] if src_i < len(r) else "", r[zh_i] if zh_i < len(r) else ""))
        return out