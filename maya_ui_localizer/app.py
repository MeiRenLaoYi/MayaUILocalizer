# -*- coding: utf-8 -*-
"""Application entry points: singleton service + manager window."""
from __future__ import print_function

import os

from . import compat, settings

_SERVICE = None
_WINDOW = None


def package_root():
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def get_service():
    global _SERVICE
    if _SERVICE is None:
        from .service import LocalizerService
        _SERVICE = LocalizerService()
    return _SERVICE


def start_background(started_by_autostart=True):
    svc = get_service()
    if not svc.started:
        svc.start(started_by_autostart=started_by_autostart)
    return svc


def schedule_autostart():
    """Called from maya_ui_localizer_bootstrap.py via maya.utils.executeDeferred."""
    cfg = settings.load_settings()
    if not cfg.get("auto_start", True):
        settings.log_event("autostart skipped: auto_start is disabled in settings")
        return None
    # When the GUI is ready, start immediately; the service defers the first sweep.
    svc = start_background(started_by_autostart=True)
    return svc


def show():
    global _WINDOW
    svc = start_background(started_by_autostart=False) if _SERVICE is None else get_service()
    if not svc.started:
        # In GUI Maya, start() can still succeed if service exists but stopped.
        svc.start(started_by_autostart=False)
    if not compat.has_qt() or compat.is_batch_mode():
        print("[MayaUILocalizer] GUI unavailable; manager window not shown.")
        return None
    from .ui.main_window import show_window
    _WINDOW = show_window(svc)
    return _WINDOW


def autostart():
    """Convenience entry used by older bootstrap variants."""
    return schedule_autostart()


def shutdown(restore=False):
    global _SERVICE
    if _SERVICE is None:
        return
    try:
        if restore:
            _SERVICE.restore_now()
        _SERVICE.stop()
    finally:
        _SERVICE = None