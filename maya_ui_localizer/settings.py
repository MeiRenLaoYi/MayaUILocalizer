# -*- coding: utf-8 -*-
"""User data paths, persistent settings and logging.

All mutable data lives outside the plugin package (Documents/maya/MayaUILocalizer)
so upgrading or reinstalling the plugin never wipes the user's dictionary.
"""
from __future__ import print_function

import io
import json
import os
import shutil
import threading
import time

APP_DIR_NAME = "MayaUILocalizer"
LEGACY_DIR_NAME = "MayaRuntimeTranslator"
DEFAULTS = {
    "schema": 1,
    "enabled": True,
    "auto_start": True,
    "auto_apply": True,
    "auto_capture": True,
    "scan_interval_ms": 2000,
    "api_enabled": False,
    "api_base_url": "https://api.openai.com/v1",
    "api_key": "",
    "api_model": "gpt-4o-mini",
    "api_batch_size": 20,
    "api_timeout": 45,
    "api_auto_apply": True,
    "unknown_pool_limit": 6000,
    "legacy_migrated": False,
}

_LOCK = threading.RLock()
_SETTINGS_CACHE = None
_DATA_DIR_OVERRIDE = None


def set_data_dir_override(path):
    """Testing / portable mode helper."""
    global _DATA_DIR_OVERRIDE, _SETTINGS_CACHE
    _DATA_DIR_OVERRIDE = os.path.abspath(path) if path else None
    _SETTINGS_CACHE = None


def user_app_dir():
    """Maya's version-independent user app directory (usually Documents/maya)."""
    base = None
    try:
        import maya.cmds as cmds
        base = cmds.internalVar(userAppDir=True)
    except Exception:
        base = None
    if not base:
        home = os.path.expanduser("~")
        base = os.path.join(home, "Documents", "maya")
        if not os.path.isdir(os.path.join(home, "Documents")):
            base = os.path.join(home, "maya")
    return os.path.abspath(base)


def user_data_dir():
    global _DATA_DIR_OVERRIDE
    if _DATA_DIR_OVERRIDE:
        path = _DATA_DIR_OVERRIDE
    else:
        path = os.path.join(user_app_dir(), APP_DIR_NAME)
    if not os.path.isdir(path):
        try:
            os.makedirs(path)
        except Exception:
            pass
    return path


def user_scripts_dir():
    """Canonical shared user scripts directory: Documents/maya/scripts."""
    path = os.path.join(user_app_dir(), "scripts")
    if not os.path.isdir(path):
        try:
            os.makedirs(path)
        except Exception:
            pass
    return path


def data_path(*parts):
    path = os.path.join(user_data_dir(), *parts)
    parent = os.path.dirname(path)
    if parent and not os.path.isdir(parent):
        try:
            os.makedirs(parent)
        except Exception:
            pass
    return path


def config_path():
    return data_path("config.json")


def _atomic_write_json(path, data):
    parent = os.path.dirname(path)
    if parent and not os.path.isdir(parent):
        os.makedirs(parent)
    payload = json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)
    tmp = path + ".tmp"
    with io.open(tmp, "w", encoding="utf-8") as f:
        f.write(payload)
        f.write(u"\n")
    for attempt in range(5):
        try:
            os.replace(tmp, path)
            break
        except Exception:
            if attempt == 4:
                try:
                    os.remove(tmp)
                except Exception:
                    pass
                raise
            time.sleep(0.05)


def load_settings(force=False):
    global _SETTINGS_CACHE
    with _LOCK:
        if _SETTINGS_CACHE is not None and not force:
            return dict(_SETTINGS_CACHE)
        data = dict(DEFAULTS)
        path = config_path()
        try:
            if os.path.isfile(path):
                with io.open(path, "r", encoding="utf-8-sig") as f:
                    saved = json.load(f)
                if isinstance(saved, dict):
                    data.update(saved)
        except Exception:
            pass
        data = _coerce_settings(data)
        _SETTINGS_CACHE = dict(data)
        return data


def _coerce_settings(data):
    for key in ("enabled", "auto_start", "auto_apply", "auto_capture", "api_enabled", "api_auto_apply", "legacy_migrated"):
        data[key] = bool(data.get(key, DEFAULTS.get(key, False)))
    try:
        data["scan_interval_ms"] = max(800, min(30000, int(data.get("scan_interval_ms", 2000))))
    except Exception:
        data["scan_interval_ms"] = 2000
    try:
        data["api_batch_size"] = max(1, min(40, int(data.get("api_batch_size", 20))))
    except Exception:
        data["api_batch_size"] = 20
    try:
        data["api_timeout"] = max(10, min(180, int(data.get("api_timeout", 45))))
    except Exception:
        data["api_timeout"] = 45
    try:
        data["unknown_pool_limit"] = max(500, min(20000, int(data.get("unknown_pool_limit", 6000))))
    except Exception:
        data["unknown_pool_limit"] = 6000
    for key in ("api_base_url", "api_key", "api_model"):
        data[key] = (data.get(key) or "").strip()
    data["api_base_url"] = data["api_base_url"] or DEFAULTS["api_base_url"]
    data["api_model"] = data["api_model"] or DEFAULTS["api_model"]
    return data


def save_settings(data):
    global _SETTINGS_CACHE
    with _LOCK:
        merged = dict(DEFAULTS)
        merged.update(data or {})
        merged = _coerce_settings(merged)
        _atomic_write_json(config_path(), merged)
        _SETTINGS_CACHE = dict(merged)
        return merged


def update_settings(**kwargs):
    data = load_settings()
    data.update(kwargs)
    return save_settings(data)


def log_event(message):
    """Append a line to logs/runtime.log (no API keys or secrets)."""
    try:
        path = data_path("logs", "runtime.log")
        line = u"[%s] %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), message)
        with io.open(path, "a", encoding="utf-8") as f:
            f.write(line)
        # Trim very old logs (> 400 KB) so the file stays light.
        try:
            if os.path.getsize(path) > 400 * 1024:
                with io.open(path, "r", encoding="utf-8", errors="replace") as f:
                    lines = f.readlines()[-1200:]
                with io.open(path, "w", encoding="utf-8") as f:
                    f.writelines(lines)
        except Exception:
            pass
    except Exception:
        pass


def read_log_tail(max_lines=80):
    try:
        path = data_path("logs", "runtime.log")
        if not os.path.isfile(path):
            return u""
        with io.open(path, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
        return u"".join(lines[-max_lines:])
    except Exception:
        return u""


def backup_user_files(tag="backup", files=None):
    """Copy selected data files to backups/<tag>_<timestamp>/; returns dir."""
    stamp = time.strftime("%Y%m%d_%H%M%S")
    folder = data_path("backups", "%s_%s" % (tag, stamp))
    try:
        os.makedirs(folder)
    except Exception:
        pass
    names = files or ("user_words.json", "config.json", "unknown_pool.json", "ai_words.json")
    for name in names:
        src = os.path.join(user_data_dir(), name)
        if os.path.isfile(src):
            try:
                shutil.copy2(src, os.path.join(folder, name))
            except Exception:
                pass
    return folder


def migrate_legacy():
    """One-time import of API settings and user dictionary from MayaRuntimeTranslator 3.x/4.x."""
    with _LOCK:
        cfg = load_settings()
        if cfg.get("legacy_migrated"):
            return False
        changed = False
        legacy_dir = os.path.join(user_app_dir(), LEGACY_DIR_NAME)
        old_cfg_path = os.path.join(legacy_dir, "config.json")
        if os.path.isfile(old_cfg_path) and not os.path.isfile(config_path()):
            try:
                with io.open(old_cfg_path, "r", encoding="utf-8-sig") as f:
                    old = json.load(f)
                if isinstance(old, dict):
                    for key in ("api_base_url", "api_key", "api_model", "api_enabled", "api_batch_size"):
                        if key in old and old.get(key) not in (None, ""):
                            cfg[key] = old.get(key)
                            changed = True
            except Exception:
                pass

        # Import old user words from likely locations (never import old unknown_roots).
        old_word_files = []
        for base, dirs, files in os.walk(user_app_dir()):
            depth = base[len(user_app_dir()):].count(os.sep)
            if depth > 5:
                dirs[:] = []
                continue
            dirs[:] = [d for d in dirs if d not in ("backups", "MayaUILocalizer", "__pycache__", "projects")]
            if "user_words.json" in files and "dictionaries" in base.replace("\\", "/").split("/"):
                old_word_files.append(os.path.join(base, "user_words.json"))
        new_user_path = data_path("user_words.json")
        existing = {}
        if os.path.isfile(new_user_path):
            try:
                with io.open(new_user_path, "r", encoding="utf-8-sig") as f:
                    existing = json.load(f) or {}
            except Exception:
                existing = {}
        imported = 0
        if isinstance(existing, dict):
            for path in old_word_files:
                try:
                    with io.open(path, "r", encoding="utf-8-sig") as f:
                        old_words = json.load(f)
                except Exception:
                    continue
                if not isinstance(old_words, dict):
                    continue
                for k, v in old_words.items():
                    if isinstance(v, str) and v.strip() and k.strip():
                        key = k.strip().lower()
                        if key not in existing:
                            existing[key] = {"source": k.strip(), "zh": v.strip(), "updated": time.strftime("%Y-%m-%d %H:%M:%S"), "origin": "legacy"}
                            imported += 1
        if imported:
            _atomic_write_json(new_user_path, existing)
            changed = True
        cfg["legacy_migrated"] = True
        _SETTINGS_CACHE = None
        save_settings(cfg)
        if changed or imported:
            log_event("legacy migration finished: imported_user_words=%d, api_imported=%s" % (imported, bool(changed)))
        return changed or bool(imported)