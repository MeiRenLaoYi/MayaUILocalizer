# -*- coding: utf-8 -*-
"""Install / uninstall / repair the persistent MayaUILocalizer autostart hooks."""
from __future__ import print_function

import io
import os
import re
import shutil
import sys
import time

from . import settings

SHELF_NAME = "MayaUILocalizer"
SHELF_LABEL = u"汉化中心"
MARK_START = "# >>> MayaUILocalizer auto-start >>>"
MARK_END = "# <<< MayaUILocalizer auto-start <<<"
LEGACY_PATTERNS = [
    re.compile(r"#\s*>>>\s*Maya Runtime Translator auto-start\s*>>>.*?#\s*<<<\s*Maya Runtime Translator auto-start\s*<<<", re.S),
    re.compile(r"#\s*>>>\s*MayaRuntimeTranslator autostart[^\n]*\n.*?#\s*<<<\s*MayaRuntimeTranslator autostart[^\n]*<<<", re.S),
]
LEGACY_IMPORT_RE = re.compile(r"^\s*(?:import\s+maya_runtime_translator_bootstrap|from\s+maya_runtime_translator\.autostart\s+import\b|import\s+maya_runtime_translator\.autostart\b)", re.M)
OWN_BLOCK_RE = re.compile(re.escape(MARK_START) + r".*?" + re.escape(MARK_END) + r"\s*", re.S)


def package_dir():
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def target_package_dir(scripts_dir=None):
    scripts_dir = scripts_dir or settings.user_scripts_dir()
    return os.path.join(scripts_dir, "MayaUILocalizer")


def bootstrap_path(scripts_dir=None):
    scripts_dir = scripts_dir or settings.user_scripts_dir()
    return os.path.join(scripts_dir, "maya_ui_localizer_bootstrap.py")


def _read_text(path):
    try:
        with io.open(path, "r", encoding="utf-8-sig", errors="replace") as f:
            return f.read()
    except Exception:
        try:
            with io.open(path, "r", encoding="gbk", errors="replace") as f:
                return f.read()
        except Exception:
            return u""


def _write_text(path, text):
    parent = os.path.dirname(path)
    if parent and not os.path.isdir(parent):
        os.makedirs(parent)
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def find_setup_files(user_app_dir=None):
    """All userSetup.py files that Maya may execute (shared + version/locale specific)."""
    base = user_app_dir or settings.user_app_dir()
    found = []
    shared = os.path.join(base, "scripts", "userSetup.py")
    if os.path.isfile(shared):
        found.append(shared)
    try:
        for name in sorted(os.listdir(base)):
            version_dir = os.path.join(base, name)
            if not os.path.isdir(version_dir):
                continue
            candidates = [
                os.path.join(version_dir, "scripts", "userSetup.py"),
            ]
            try:
                for sub in sorted(os.listdir(version_dir)):
                    sub_dir = os.path.join(version_dir, sub)
                    if os.path.isdir(sub_dir):
                        candidates.append(os.path.join(sub_dir, "scripts", "userSetup.py"))
            except Exception:
                pass
            for c in candidates:
                if os.path.isfile(c) and c not in found:
                    found.append(c)
    except Exception:
        pass
    return found


def _clean_legacy_text(text):
    """Remove old MayaRuntimeTranslator autostart blocks line by line (3.1 and 3.2 variants)."""
    pairs = [
        ("# >>> Maya Runtime Translator auto-start", "# <<< Maya Runtime Translator auto-start"),
        ("# >>> MayaRuntimeTranslator autostart", "# <<< MayaRuntimeTranslator autostart"),
    ]
    out = []
    end_token = None
    legacy_found = False
    for line in text.splitlines(True):
        stripped = line.strip()
        if end_token is not None:
            if stripped.startswith(end_token):
                end_token = None
            continue
        opened = False
        for start_token, end in pairs:
            if start_token in stripped:
                end_token = end
                legacy_found = True
                opened = True
                break
        if opened:
            continue
        out.append(line)
    cleaned = "".join(out)
    before_import = cleaned
    cleaned = LEGACY_IMPORT_RE.sub("", cleaned)
    if cleaned != before_import:
        legacy_found = True
    # Remove leftover generated _mrt_* helper lines (if any sat outside the block).
    cleaned2 = re.sub(r"^\s*_mrt_[A-Za-z0-9_]+\s*=.*$\n?", "", cleaned, flags=re.M)
    if cleaned2 != cleaned:
        legacy_found = True
        cleaned = cleaned2
    return cleaned, legacy_found


def _backup_file(path, backup_root, user_app_dir):
    try:
        rel = os.path.relpath(path, user_app_dir)
    except Exception:
        rel = os.path.basename(path)
    dst = os.path.join(backup_root, rel.replace(":", "_"))
    parent = os.path.dirname(dst)
    if parent and not os.path.isdir(parent):
        os.makedirs(parent)
    shutil.copy2(path, dst)
    return dst


def _own_block():
    return (
        MARK_START + "\n"
        "try:\n"
        "    import maya_ui_localizer_bootstrap\n"
        "except Exception as _myl_err:\n"
        "    print('[MayaUILocalizer] startup hook failed: %s' % _myl_err)\n"
        + MARK_END + "\n"
    )


def _bootstrap_source():
    return '''# -*- coding: utf-8 -*-
# Generated by MayaUILocalizer installer. Do not edit this file.
import io as _io
import os as _os
import sys as _sys

_PLUGIN_DIR = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "MayaUILocalizer")
if _os.path.isdir(_PLUGIN_DIR) and _PLUGIN_DIR not in _sys.path:
    _sys.path.insert(0, _PLUGIN_DIR)


def _myl_autostart():
    try:
        import maya_ui_localizer
        maya_ui_localizer.schedule_autostart()
    except Exception as _exc:
        try:
            import traceback
            _log = _os.path.join(_PLUGIN_DIR, "autostart_error.log")
            with _io.open(_log, "a", encoding="utf-8") as _f:
                _f.write("[%s] %s\\n%s\\n" % (__import__("time").strftime("%Y-%m-%d %H:%M:%S"), _exc, traceback.format_exc()))
        except Exception:
            pass
        print("[MayaUILocalizer] startup failed: %s" % _exc)


try:
    import maya.utils as _maya_utils
    _maya_utils.executeDeferred(_myl_autostart)
except Exception:
    _myl_autostart()
'''


def _copy_package(source_root, target_root, backup_root=None):
    source_root = os.path.abspath(source_root)
    target_root = os.path.abspath(target_root)
    if os.path.normcase(source_root) == os.path.normcase(target_root):
        return False
    if os.path.isdir(target_root) and backup_root:
        try:
            dst = os.path.join(backup_root, "MayaUILocalizer_previous")
            if os.path.isdir(dst):
                shutil.rmtree(dst, ignore_errors=True)
            shutil.copytree(target_root, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"))
        except Exception:
            pass
    if os.path.isdir(target_root):
        shutil.rmtree(target_root)
    shutil.copytree(
        source_root, target_root,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo", "*.tmp", ".git", ".pytest_cache"),
    )
    return True


def _remove_legacy_shelf(user_app_dir=None):
    """Remove the old MayaRuntimeTranslator shelf tab/file so it cannot load the old plugin next to ours."""
    try:
        import maya.cmds as cmds
        try:
            if cmds.shelfLayout("MayaRuntimeTranslator", exists=True):
                cmds.deleteUI("MayaRuntimeTranslator")
        except Exception:
            pass
    except Exception:
        pass
    base = user_app_dir or settings.user_app_dir()
    candidates = []
    try:
        for name in os.listdir(base):
            version_dir = os.path.join(base, name)
            if not os.path.isdir(version_dir):
                continue
            try:
                for sub in os.listdir(version_dir):
                    sub_dir = os.path.join(version_dir, sub)
                    if os.path.isdir(sub_dir):
                        candidates.append(os.path.join(sub_dir, "prefs", "shelves", "shelf_MayaRuntimeTranslator.mel"))
            except Exception:
                pass
    except Exception:
        pass
    for path in candidates:
        try:
            if os.path.isfile(path):
                os.remove(path)
        except Exception:
            pass


def _install_shelf(target_root):
    try:
        import maya.cmds as cmds
        import maya.mel as mel
    except Exception:
        return False
    try:
        shelf_parent = "ShelfLayout"
        try:
            shelf_parent = mel.eval("global string $gShelfTopLevel; string $temp = $gShelfTopLevel;") or shelf_parent
        except Exception:
            pass
        if not cmds.shelfLayout(SHELF_NAME, exists=True):
            cmds.shelfLayout(SHELF_NAME, parent=shelf_parent)
        else:
            try:
                for child in (cmds.shelfLayout(SHELF_NAME, query=True, childArray=True) or []):
                    try:
                        label = cmds.shelfButton(child, query=True, label=True)
                        if label == SHELF_LABEL:
                            cmds.deleteUI(child)
                    except Exception:
                        pass
            except Exception:
                pass
        icon = os.path.join(target_root, "maya_ui_localizer", "icons", "icon.png")
        if not os.path.isfile(icon):
            icon = os.path.join(target_root, "maya_ui_localizer", "icons", "ui_translator_icon.png")
        if not os.path.isfile(icon):
            icon = "commandButton.png"
        root_fwd = target_root.replace("\\", "/")
        command = (
            "import sys\n"
            "root = r'%s'\n"
            "if root not in sys.path:\n"
            "    sys.path.insert(0, root)\n"
            "import maya_ui_localizer\n"
            "maya_ui_localizer.show()\n"
        ) % root_fwd
        cmds.shelfButton(
            parent=SHELF_NAME,
            label=SHELF_LABEL,
            annotation=u"Maya UI 汉化中心 — 打开管理器（一次汉化，重启自动生效）",
            image=icon.replace("\\", "/"),
            command=command,
            sourceType="python",
        )
        # Switch to our shelf tab and persist the shelf file immediately.
        try:
            cmds.tabLayout(shelf_parent, edit=True, selectTab=SHELF_NAME)
        except Exception:
            pass
        try:
            shelf_dir = cmds.internalVar(userShelfDir=True)
            if shelf_dir:
                cmds.saveShelf(SHELF_NAME, os.path.join(shelf_dir, "shelf_" + SHELF_NAME))
        except Exception:
            pass
        return True
    except Exception:
        return False


def autostart_status(scripts_dir=None, user_app_dir=None):
    scripts_dir = scripts_dir or settings.user_scripts_dir()
    user_app_dir = user_app_dir or settings.user_app_dir()
    setup_path = os.path.join(scripts_dir, "userSetup.py")
    boot = bootstrap_path(scripts_dir)
    target = target_package_dir(scripts_dir)
    text = _read_text(setup_path) if os.path.isfile(setup_path) else u""
    own_installed = MARK_START in text and MARK_END in text
    boot_exists = os.path.isfile(boot)
    pkg_exists = os.path.isfile(os.path.join(target, "maya_ui_localizer", "__init__.py"))
    legacy_found = False
    legacy_files = []
    for path in find_setup_files(user_app_dir):
        t = _read_text(path)
        cleaned, has_legacy = _clean_legacy_text(t)
        if has_legacy:
            legacy_found = True
            legacy_files.append(path)
    return {
        "ok": bool(own_installed and boot_exists and pkg_exists),
        "own_hook": own_installed,
        "bootstrap": boot,
        "bootstrap_exists": boot_exists,
        "user_setup": setup_path,
        "package_root": target,
        "package_exists": pkg_exists,
        "legacy_found": legacy_found,
        "legacy_files": legacy_files,
        "scripts_dir": scripts_dir,
    }


def install(source_root=None, show_window=True, start_service=True, verbose=False, restart_runtime=True):
    """Install/repair everything. Safe to run repeatedly (e.g. drag the installer again)."""
    source_root = os.path.abspath(source_root or package_dir())
    user_app_dir = settings.user_app_dir()
    scripts_dir = settings.user_scripts_dir()
    target_root = target_package_dir(scripts_dir)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    backup_root = os.path.join(settings.user_data_dir(), "backups", "install_%s" % stamp)
    try:
        os.makedirs(backup_root)
    except Exception:
        pass
    info = {"source": source_root, "target": target_root, "backup": backup_root, "modified_setup_files": [], "shelf": False, "errors": []}

    # One-time data migration before touching the package.
    try:
        settings.migrate_legacy()
    except Exception as exc:
        info["errors"].append("migrate: %s" % exc)

    # Stop any already-running localizer instance (upgrade / repair while Maya is open).
    if restart_runtime:
        try:
            import maya_ui_localizer as _old_pkg
            try:
                from maya_ui_localizer import app as _old_app
                _old_win = getattr(_old_app, "_WINDOW", None)
                if _old_win is not None:
                    try:
                        _old_win._timer.stop()
                    except Exception:
                        pass
                    try:
                        _old_win.window.close()
                    except Exception:
                        pass
                    _old_app._WINDOW = None
            except Exception:
                pass
            try:
                _old_pkg.shutdown(restore=False)
            except Exception:
                pass
        except Exception:
            pass

    # 1) Backup and clean all userSetup files; add our hook only to the shared scripts/userSetup.py.
    shared_setup = os.path.join(scripts_dir, "userSetup.py")
    for path in find_setup_files(user_app_dir):
        text = _read_text(path)
        cleaned, has_legacy = _clean_legacy_text(text)
        cleaned = OWN_BLOCK_RE.sub("", cleaned)
        is_shared = os.path.normcase(os.path.abspath(path)) == os.path.normcase(os.path.abspath(shared_setup))
        had_own = MARK_START in text
        new_text = cleaned.rstrip() + "\n"
        if is_shared:
            if new_text.strip():
                new_text = new_text.rstrip() + "\n\n"
            else:
                new_text = u"# -*- coding: utf-8 -*-\n"
            new_text = new_text.rstrip() + "\n\n" + _own_block()
        # Only write if something actually changed, or shared file lacks our hook.
        if is_shared or has_legacy or had_own:
            try:
                _backup_file(path, backup_root, user_app_dir)
            except Exception:
                pass
            if new_text != text:
                _write_text(path, new_text)
                info["modified_setup_files"].append(path)
    if not os.path.isfile(shared_setup):
        _write_text(shared_setup, u"# -*- coding: utf-8 -*-\n\n" + _own_block())
        info["modified_setup_files"].append(shared_setup)

    # 2) Bootstrap script.
    boot = bootstrap_path(scripts_dir)
    _write_text(boot, _bootstrap_source())
    info["bootstrap"] = boot

    # 3) Copy package to shared user scripts directory.
    try:
        info["copied"] = _copy_package(source_root, target_root, backup_root=backup_root)
        try:
            from . import icon_data as _icon_data
            _icon_data.ensure_icon_files(os.path.join(target_root, "maya_ui_localizer"))
        except Exception:
            pass
    except Exception as exc:
        info["errors"].append("copy: %s" % exc)
        raise

    # 4) Shelf button.
    try:
        _remove_legacy_shelf(user_app_dir)
        info["shelf"] = _install_shelf(target_root)
    except Exception as exc:
        info["errors"].append("shelf: %s" % exc)

    # 5) Load the installed copy in the current Maya session.
    if target_root not in sys.path:
        sys.path.insert(0, target_root)
    else:
        try:
            sys.path.remove(target_root)
        except Exception:
            pass
        sys.path.insert(0, target_root)
    if restart_runtime and os.path.normcase(os.path.abspath(source_root)) != os.path.normcase(os.path.abspath(target_root)):
        for name in list(sys.modules.keys()):
            if name == "maya_ui_localizer" or name.startswith("maya_ui_localizer."):
                sys.modules.pop(name, None)
    try:
        settings.log_event("installed v5.0.0 to %s (backup=%s)" % (target_root, backup_root))
    except Exception:
        pass
    info["status"] = autostart_status(scripts_dir, user_app_dir)

    if start_service:
        try:
            import maya_ui_localizer
            svc = None
            try:
                from maya_ui_localizer import app as app_module
                svc = app_module.get_service()
                if not svc.started:
                    svc.start(started_by_autostart=False)
            except Exception as exc:
                info["errors"].append("start_service: %s" % exc)
            if show_window:
                try:
                    import maya_ui_localizer
                    maya_ui_localizer.show()
                except Exception as exc:
                    info["errors"].append("show_window: %s" % exc)
        except Exception as exc:
            info["errors"].append("import_installed: %s" % exc)
    return info


def uninstall(remove_package=True, remove_data=False, scripts_dir=None, user_app_dir=None):
    """Remove hooks, bootstrap, shelf and (optionally) the package. User data is preserved by default."""
    scripts_dir = scripts_dir or settings.user_scripts_dir()
    user_app_dir = user_app_dir or settings.user_app_dir()
    target_root = target_package_dir(scripts_dir)
    info = {"removed_from_setup": [], "removed_files": [], "errors": []}

    # Best-effort stop/restore in the current session.
    try:
        import maya_ui_localizer
        try:
            maya_ui_localizer.shutdown(restore=True)
        except Exception:
            pass
    except Exception:
        pass

    for path in find_setup_files(user_app_dir):
        text = _read_text(path)
        cleaned, _ = _clean_legacy_text(text)
        cleaned = OWN_BLOCK_RE.sub("", cleaned).rstrip() + "\n"
        if cleaned != text:
            try:
                _write_text(path, cleaned)
                info["removed_from_setup"].append(path)
            except Exception as exc:
                info["errors"].append("%s: %s" % (path, exc))
    boot = bootstrap_path(scripts_dir)
    for p in (boot,):
        try:
            if os.path.isfile(p):
                os.remove(p)
                info["removed_files"].append(p)
        except Exception as exc:
            info["errors"].append("%s: %s" % (p, exc))

    # Shelf tab / mel file
    try:
        import maya.cmds as cmds
        if cmds.shelfLayout(SHELF_NAME, exists=True):
            cmds.deleteUI(SHELF_NAME)
            info["removed_shelf"] = True
    except Exception:
        pass
    try:
        shelf_dir = None
        try:
            import maya.cmds as cmds
            shelf_dir = cmds.internalVar(userShelfDir=True)
        except Exception:
            shelf_dir = None
        if shelf_dir:
            shelf_file = os.path.join(shelf_dir, "shelf_%s.mel" % SHELF_NAME)
            if os.path.isfile(shelf_file):
                os.remove(shelf_file)
    except Exception:
        pass

    if remove_package and os.path.isdir(target_root):
        try:
            shutil.rmtree(target_root)
            info["removed_package"] = target_root
        except Exception as exc:
            info["errors"].append("remove package: %s" % exc)
    if remove_data:
        try:
            shutil.rmtree(settings.user_data_dir())
            info["removed_data"] = True
        except Exception as exc:
            info["errors"].append("remove data: %s" % exc)
    return info