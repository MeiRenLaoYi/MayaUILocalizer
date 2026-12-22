# -*- coding: utf-8 -*-
"""Qt / Maya binding compatibility for Maya 2027+ (PySide6 / Qt6) with PySide2 fallback."""
from __future__ import print_function

import sys

QT_BINDING = None
QtWidgets = QtCore = QtGui = None
_shiboken = None

try:
    from PySide6 import QtWidgets, QtCore, QtGui  # type: ignore
    QT_BINDING = "PySide6"
    try:
        import shiboken6 as _shiboken  # type: ignore
    except Exception:
        _shiboken = None
except Exception:
    try:
        from PySide2 import QtWidgets, QtCore, QtGui  # type: ignore
        QT_BINDING = "PySide2"
        try:
            import shiboken2 as _shiboken  # type: ignore
        except Exception:
            _shiboken = None
    except Exception:
        QT_BINDING = None


def ensure_text(value):
    """Convert exceptions/strings safely to str for UI messages."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    try:
        return str(value)
    except Exception:
        try:
            return value.decode("utf-8", "replace")
        except Exception:
            return ""


def has_qt():
    return QtWidgets is not None and QtCore is not None


def qt_version():
    try:
        return QtCore.qVersion()
    except Exception:
        return "?"


def qevent_type(name):
    """Return int event type value across PySide6/PySide2."""
    if QtCore is None:
        return -1
    ev = getattr(QtCore.QEvent, name, None)
    if ev is None:
        typ = getattr(QtCore.QEvent, "Type", None)
        ev = getattr(typ, name, None) if typ is not None else None
    try:
        return int(getattr(ev, "value", ev))
    except Exception:
        try:
            return int(ev)
        except Exception:
            return -1


def event_int(event):
    """Return the integer type of a QEvent."""
    try:
        t = event.type()
    except Exception:
        return -1
    try:
        return int(getattr(t, "value", t))
    except Exception:
        try:
            return int(t)
        except Exception:
            return -1


def object_alive(obj):
    if obj is None:
        return False
    if _shiboken is not None:
        try:
            return bool(_shiboken.isValid(obj))
        except Exception:
            return True
    return True


def wrap_instance(ptr, cls):
    if _shiboken is None or not ptr:
        return None
    try:
        return _shiboken.wrapInstance(int(ptr), cls)
    except Exception:
        return None


def maya_main_window():
    """Return Maya's main QWidget, wrapped as a plain QWidget, or None."""
    if not has_qt():
        return None
    try:
        from maya import OpenMayaUI as omui  # type: ignore
        ptr = omui.MQtUtil.mainWindow()
        if ptr:
            return wrap_instance(ptr, QtWidgets.QWidget)
    except Exception:
        pass
    return None


def is_batch_mode():
    try:
        import maya.cmds as cmds  # type: ignore
        return bool(cmds.about(batch=True))
    except Exception:
        return False


def get_open_file_name(parent, title, directory, file_filter):
    if not has_qt():
        return "", ""
    try:
        result = QtWidgets.QFileDialog.getOpenFileName(parent, title, directory, file_filter)
    except Exception:
        return "", ""
    if isinstance(result, tuple):
        return result[0] or "", result[1] or ""
    return result or "", ""


def get_save_file_name(parent, title, directory, file_filter):
    if not has_qt():
        return "", ""
    try:
        result = QtWidgets.QFileDialog.getSaveFileName(parent, title, directory, file_filter)
    except Exception:
        return "", ""
    if isinstance(result, tuple):
        return result[0] or "", result[1] or ""
    return result or "", ""


def exec_dialog(dialog):
    """PySide6 uses exec(); PySide2 uses exec_()."""
    fn = getattr(dialog, "exec", None) or getattr(dialog, "exec_", None)
    return fn() if fn else 0


def clipboard_set_text(text):
    if not has_qt() or QtGui is None:
        return False
    try:
        app = QtWidgets.QApplication.instance()
        if app is None:
            return False
        cb = app.clipboard()
        if cb is not None:
            cb.setText(text)
            return True
    except Exception:
        pass
    return False


def enum_value(enum_holder, *names):
    """Resolve nested Qt enum values in PySide6 (Qt.X.Y) and PySide2."""
    obj = enum_holder
    for name in names:
        if obj is None:
            return None
        obj = getattr(obj, name, None)
    return obj


def password_echo_mode():
    if QtWidgets is None:
        return None
    try:
        return QtWidgets.QLineEdit.EchoMode.Password
    except Exception:
        return getattr(QtWidgets.QLineEdit, "Password", None)


def open_url(path):
    try:
        from PySide6 import QtGui as G  # type: ignore
        G.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(path))
        return True
    except Exception:
        pass
    try:
        import webbrowser
        webbrowser.open("file://" + path)
        return True
    except Exception:
        return False