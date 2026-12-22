# -*- coding: utf-8 -*-
"""Maya UI 汉化中心 5.0 卸载器（保留 Documents/maya/MayaUILocalizer 下的词典与设置）。

用法：把本文件拖进 Maya 视窗，或在 Maya 脚本编辑器中运行：
    exec(open(r".../uninstall_from_maya.py", encoding="utf-8").read())
卸载后重启 Maya 生效；如需彻底清除数据，可在卸载后手动删除 Documents/maya/MayaUILocalizer。
"""
from __future__ import print_function

import inspect
import os
import sys
import traceback


def _source_root():
    path = globals().get("__file__")
    if not path or not os.path.isfile(path):
        try:
            path = inspect.currentframe().f_code.co_filename
        except Exception:
            path = ""
    return os.path.dirname(os.path.abspath(path)) if path and os.path.isfile(path) else os.getcwd()


def uninstall():
    root = _source_root()
    try:
        import maya.cmds as cmds  # noqa: F401
    except Exception:
        print("[MayaUILocalizer] 请在 Maya 中运行卸载脚本。")
        return None
    if root not in sys.path:
        sys.path.insert(0, root)
    try:
        import maya_ui_localizer.install as installer
    except Exception:
        for name in list(sys.modules.keys()):
            if name == "maya_ui_localizer" or name.startswith("maya_ui_localizer."):
                sys.modules.pop(name, None)
        import maya_ui_localizer.install as installer
    try:
        info = installer.uninstall(remove_package=True, remove_data=False)
    except Exception as exc:
        traceback.print_exc()
        print("[MayaUILocalizer] 卸载失败：%s" % exc)
        return {"errors": [str(exc)]}
    msg = u"Maya UI 汉化中心已卸载（词典与设置已保留）。\n已清理 userSetup：%d 个\n已删除文件：%d 个\n请重启 Maya 生效。" % (
        len(info.get("removed_from_setup", [])), len(info.get("removed_files", [])))
    print("[MayaUILocalizer] " + msg.replace(u"\n", u" | "))
    try:
        import maya.api.OpenMaya as om
        om.MGlobal.displayInfo(msg)
    except Exception:
        pass
    return info


def onMayaDroppedPythonFile(*args, **kwargs):
    for value in list(args) + list(kwargs.values()):
        try:
            if isinstance(value, str) and value.lower().endswith(".py") and os.path.isfile(value):
                globals()["__file__"] = value
                break
        except Exception:
            continue
    return uninstall()


if __name__ == "__main__":
    uninstall()