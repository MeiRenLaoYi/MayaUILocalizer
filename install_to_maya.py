# -*- coding: utf-8 -*-
"""Maya UI 汉化中心 5.0 安装器。

用法：把本文件拖进 Maya 视窗，或在 Maya 脚本编辑器里运行：
    exec(open(r".../install_to_maya.py", encoding="utf-8").read())

安装器会：
1. 把插件复制到 Documents/maya/scripts/MayaUILocalizer（跨 Maya 版本共享）；
2. 写入自启动钩子到 Documents/maya/scripts/userSetup.py 和 bootstrap；
3. 自动清理旧版 MayaRuntimeTranslator 的残留自启动块；
4. 创建/修复 shelf 标签页「MayaUILocalizer」与「汉化中心」按钮；
5. 立即启动后台服务并打开管理器，无需重启 Maya。
"""
from __future__ import print_function

import inspect
import os
import sys
import traceback


def _source_root():
    candidates = []
    path = globals().get("__file__")
    if path:
        candidates.append(path)
    try:
        candidates.append(inspect.currentframe().f_code.co_filename)
    except Exception:
        pass
    # Maya 拖拽执行时，执行后的 globals 里可能留下安装脚本路径变量
    for value in list(globals().values()):
        if isinstance(value, str) and value.lower().endswith("install_to_maya.py") and os.path.isfile(value):
            candidates.append(value)
    for cand in candidates:
        try:
            if cand and os.path.isfile(cand):
                return os.path.dirname(os.path.abspath(cand))
        except Exception:
            continue
    return os.path.dirname(os.path.abspath("install_to_maya.py"))


def install():
    root = _source_root()
    try:
        import maya.cmds as cmds  # noqa: F401
    except Exception:
        print("[MayaUILocalizer] 请在 Maya 中运行本安装脚本（把 install_to_maya.py 拖进 Maya 视窗）。")
        print("安装包目录：%s" % root)
        return None
    while root in sys.path:
        sys.path.remove(root)
    sys.path.insert(0, root)
    # Stop a previously loaded instance, then force-import the installer shipped in
    # THIS folder (sys.modules may still hold an older installed copy).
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
    for _name in list(sys.modules.keys()):
        if _name == "maya_ui_localizer" or _name.startswith("maya_ui_localizer."):
            sys.modules.pop(_name, None)
    try:
        import maya_ui_localizer.install as installer
    except Exception:
        for name in list(sys.modules.keys()):
            if name == "maya_ui_localizer" or name.startswith("maya_ui_localizer."):
                sys.modules.pop(name, None)
        import maya_ui_localizer.install as installer
    try:
        info = installer.install(source_root=root, show_window=True, start_service=True)
    except Exception as exc:
        traceback.print_exc()
        _display(u"安装失败：%s" % exc, warning=True)
        return {"errors": [str(exc)]}
    status = info.get("status", {})
    lines = [
        u"Maya UI 汉化中心 5.0 安装完成。",
        u"插件目录：%s" % info.get("target", ""),
        u"自启动钩子：%s" % (u"已就绪" if status.get("ok") else u"未就绪（请检查权限）"),
        u"userSetup：%s" % status.get("user_setup", ""),
        u"Shelf 按钮：%s" % (u"已创建 / 汉化中心" if info.get("shelf") else u"未创建（可手动运行 import maya_ui_localizer; maya_ui_localizer.show()）"),
    ]
    if status.get("legacy_found"):
        lines.append(u"已清理旧版 MayaRuntimeTranslator 残留自启动钩子。")
    if info.get("errors"):
        lines.append(u"警告：%s" % u"；".join(info.get("errors")[:3]))
    msg = u"\n".join(lines)
    print("[MayaUILocalizer] " + msg.replace(u"\n", u" | "))
    _display(msg, warning=False)
    globals()["LAST_INSTALL_RESULT"] = info
    return info


def _display(message, warning=False):
    try:
        import maya.api.OpenMaya as om
        if warning:
            om.MGlobal.displayWarning(message)
        else:
            om.MGlobal.displayInfo(message)
    except Exception:
        pass


def onMayaDroppedPythonFile(*args, **kwargs):
    for value in list(args) + list(kwargs.values()):
        try:
            if isinstance(value, str) and value.lower().endswith(".py") and os.path.isfile(value):
                globals()["__file__"] = value
                break
        except Exception:
            continue
    return install()


if __name__ == "__main__":
    install()