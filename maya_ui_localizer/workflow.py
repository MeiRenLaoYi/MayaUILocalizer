# -*- coding: utf-8 -*-
"""Offline translation workflow: export worksheet + AI prompt, import translations."""
from __future__ import print_function

import csv
import hashlib
import io
import os
import re
import time

from . import protection, settings
from .prompt import build_export_prompt
from .store import CJK_RE, validate_translation
from .xlsx import read_xlsx, write_xlsx

WORKSHEET_COLUMNS = [
    "id", "source", "translation", "context_plugin", "context_window",
    "context_widget", "context_type", "domain", "term_hit", "notes",
]
COLUMN_WIDTHS = [11, 34, 34, 14, 28, 34, 12, 12, 34, 36]


def export_dir():
    path = settings.data_path("exports")
    if not os.path.isdir(path):
        try:
            os.makedirs(path)
        except Exception:
            pass
    return path


def default_export_basename(ext="xlsx"):
    return "maya_ui_untranslated_%s.%s" % (time.strftime("%Y%m%d_%H%M%S"), ext)


def _primary_context(item, source):
    contexts = item.get("contexts") or []
    if contexts:
        c = dict(contexts[0])
        # Merge fields from other contexts when the primary is missing something.
        for other in contexts[1:]:
            for k, v in other.items():
                if v and not c.get(k):
                    c[k] = v
        return c
    return {"plugin": protection.guess_plugin(source), "window": "", "widget": "", "prop": "", "type": ""}


def _worksheet_rows(pool, store, limit=None):
    rows = []
    pending = pool.pending(store, limit=limit)
    for idx, (key, item) in enumerate(pending, 1):
        source = item.get("source") or key
        ctx = _primary_context(item, source)
        plugin = ctx.get("plugin") or protection.guess_plugin(source, ctx.get("window", ""), ctx.get("widget", ""))
        window = ctx.get("window") or ""
        widget = ctx.get("widget") or ""
        ctype = ctx.get("type") or ctx.get("prop") or ""
        if not ctype and ctx.get("prop"):
            ctype = ctx.get("prop")
        suggest = store.term_suggest(source)
        domain = ""
        if suggest.get("domains"):
            domain = suggest["domains"][0]
        if not domain:
            domain = protection.domain_for_plugin(plugin, source)
        translation = suggest.get("translation", "") if suggest.get("exact") else ""
        hit_text = suggest.get("hit_text", "")
        if suggest.get("exact"):
            notes = u"内置术语库精确命中，已预填译文（黄色高亮），请结合上下文复核"
        elif hit_text:
            notes = u"命中术语参考，请结合上下文完成整句翻译"
        else:
            notes = u"结合插件与控件上下文翻译；不确定时保留英文"
        row_id = hashlib.md5(("%s|%s" % (key, source)).encode("utf-8")).hexdigest()[:10]
        rows.append({
            "id": row_id,
            "source": source,
            "translation": translation,
            "context_plugin": plugin,
            "context_window": window,
            "context_widget": widget,
            "context_type": ctype,
            "domain": domain,
            "term_hit": hit_text,
            "notes": notes,
            "_highlight": bool(hit_text),  # prefill OR term reference gets visual highlight
            "_exact": bool(suggest.get("exact")),
        })
    return rows


def preview_pending(pool, store, limit=200):
    rows = _worksheet_rows(pool, store, limit=limit)
    out = []
    for r in rows:
        out.append({
            "source": r["source"], "count": 1, "plugin": r["context_plugin"],
            "window": r["context_window"], "type": r["context_type"], "domain": r["domain"],
            "term_hit": r["term_hit"], "translation": r["translation"],
        })
    # attach real counts
    counts = dict(pool.pending(store, limit=limit))
    for r in out:
        key = protection.normalize_key(r["source"])
        info = counts.get(key)
        if info:
            r["count"] = int(info.get("count", 1))
    return out


def export_pending(pool, store, out_path, prompt_path=None):
    """Export pending entries to CSV or XLSX and generate the matching System Prompt."""
    out_path = os.path.abspath(out_path)
    parent = os.path.dirname(out_path)
    if parent and not os.path.isdir(parent):
        os.makedirs(parent)
    pool.clean_against(store)
    rows = _worksheet_rows(pool, store)
    ext = os.path.splitext(out_path)[1].lower()
    if ext not in (".xlsx", ".csv"):
        out_path += ".xlsx"
        ext = ".xlsx"
    headers = list(WORKSHEET_COLUMNS)
    matrix = [[r[c] for c in headers] for r in rows]
    highlight = [i for i, r in enumerate(rows) if r.get("_highlight")]
    if ext == ".xlsx":
        write_xlsx(out_path, headers, matrix, highlight_rows=highlight, widths=COLUMN_WIDTHS, sheet_name=u"待翻译")
    else:
        with io.open(out_path, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(headers)
            for row in matrix:
                w.writerow(row)
    base_name = os.path.basename(out_path)
    if not prompt_path:
        prompt_path = os.path.splitext(out_path)[0] + u".system_prompt.txt"
    prompt_path = os.path.abspath(prompt_path)
    sample = []
    for r in rows[:6]:
        sample.append({"context_plugin": r["context_plugin"], "source": r["source"]})
    prompt_text = build_export_prompt(base_name, len(rows), sample)
    with io.open(prompt_path, "w", encoding="utf-8") as f:
        f.write(prompt_text)
    summary = {
        "path": out_path,
        "prompt_path": prompt_path,
        "count": len(rows),
        "prefilled": sum(1 for r in rows if r["translation"]),
        "term_hits": sum(1 for r in rows if r["term_hit"]),
        "highlighted": len(highlight),
        "columns": headers,
        "format": "xlsx" if ext == ".xlsx" else "csv",
        "exported_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    settings.log_event("exported %d pending rows to %s (prefilled=%d, term_hits=%d)" % (len(rows), out_path, summary["prefilled"], summary["term_hits"]))
    return summary


def _read_csv_rows(path):
    last_error = None
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            with io.open(path, "r", encoding=enc, newline="") as f:
                text = f.read()
            if not text.strip():
                return []
            sample = text[:4096]
            first_line = sample.splitlines()[0] if sample.splitlines() else ""
            if "\t" in first_line and "," not in first_line:
                delim = "\t"
            elif ";" in first_line and "," not in first_line:
                delim = ";"
            else:
                delim = ","
            return list(csv.reader(io.StringIO(text), delimiter=delim))
        except Exception as exc:
            last_error = exc
            continue
    raise ValueError(u"读取 CSV 失败：%s" % last_error)


def _read_matrix(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".xlsx":
        return read_xlsx(path)
    if ext in (".xlsm",):
        return read_xlsx(path)
    return _read_csv_rows(path)


def _map_header(row):
    header = [protection.normalize_text(c).strip().lower().lstrip(u"\ufeff") for c in row]
    src_aliases = ("source", "original", "english", "en", "key", u"英文", u"原文", u"英文原文", u"英文词条")
    zh_aliases = ("translation", "translated", "chinese", "zh", "zh-cn", u"译文", u"中文", u"中文译文", u"翻译")
    src_i = zh_i = None
    for i, h in enumerate(header):
        if src_i is None and h in src_aliases:
            src_i = i
        if zh_i is None and h in zh_aliases:
            zh_i = i
    return src_i, zh_i, header


def import_pending_result(path, store, pool, overwrite=True):
    """Incrementally import translated rows; empty rows stay in the pending pool."""
    path = os.path.abspath(path)
    matrix = _read_matrix(path)
    stats = {
        "path": path, "total_rows": 0, "added": 0, "updated": 0, "unchanged": 0,
        "skipped_empty": 0, "skipped_untranslated": 0, "skipped_invalid": 0,
        "removed_from_pool": 0, "remaining_pending": 0, "errors": [],
    }
    if not matrix:
        stats["remaining_pending"] = len(pool.pending(store))
        return stats
    src_i, zh_i, _header = _map_header(matrix[0])
    if src_i is None or zh_i is None:
        # Headerless CSV/TSV: first two columns are source/translation.
        if len(matrix[0]) >= 2:
            src_i, zh_i = 0, 1
            data_rows = matrix
        else:
            stats["errors"].append(u"找不到 source / translation 列")
            stats["remaining_pending"] = len(pool.pending(store))
            return stats
    else:
        data_rows = matrix[1:]
    touched = set()
    with store.lock:
        for r in data_rows:
            if not r:
                continue
            source = r[src_i] if src_i < len(r) else ""
            target = r[zh_i] if zh_i < len(r) else ""
            source = protection.normalize_text(source).strip()
            target = protection.normalize_text(target).strip()
            if not source and not target:
                continue
            stats["total_rows"] += 1
            if not source:
                stats["skipped_invalid"] += 1
                continue
            key = protection.normalize_key(source)
            if not target:
                # Empty translation keeps the entry in the pending pool.
                stats["skipped_empty"] += 1
                continue
            if target.lower() == source.lower() or not CJK_RE.search(target):
                stats["skipped_untranslated"] += 1
                continue
            ok, reason = validate_translation(source, target)
            if not ok:
                stats["skipped_invalid"] += 1
                if len(stats["errors"]) < 12:
                    stats["errors"].append(u"%s：%s" % (source, reason))
                continue
            existing = store.user.get(key)
            if existing is not None:
                if existing.get("zh") == target:
                    stats["unchanged"] += 1
                    touched.add(key)
                    continue
                if not overwrite:
                    stats["unchanged"] += 1
                    continue
                stats["updated"] += 1
            else:
                stats["added"] += 1
            old_base = store.base.get(key)
            display = old_base.get("source") if old_base and old_base.get("source") else source
            store.user[key] = {
                "source": display, "zh": target,
                "updated": time.strftime("%Y-%m-%d %H:%M:%S"), "origin": "import",
            }
            touched.add(key)
        if stats["added"] or stats["updated"] or stats["unchanged"]:
            store.save_user()
            store.backup_user("import")
    removed = 0
    with pool.lock:
        for key in touched:
            if key in pool.items:
                pool.items.pop(key, None)
                removed += 1
    if removed:
        pool.save_now()
    pool.clean_against(store)
    stats["removed_from_pool"] = removed
    stats["remaining_pending"] = len(pool.pending(store))
    settings.log_event(
        "imported translation table %s: added=%d updated=%d unchanged=%d empty=%d untranslated=%d invalid=%d remaining=%d" % (
            path, stats["added"], stats["updated"], stats["unchanged"], stats["skipped_empty"],
            stats["skipped_untranslated"], stats["skipped_invalid"], stats["remaining_pending"],
        )
    )
    return stats