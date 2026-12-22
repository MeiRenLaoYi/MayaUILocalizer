# -*- coding: utf-8 -*-
"""Maya UI 汉化中心 (MayaUILocalizer) 5.0.0 — persistent UI localization for Maya 2027+."""
from __future__ import print_function

from .settings import APP_DIR_NAME

__version__ = "5.0.0"
__all__ = ["__version__", "show", "start_background", "schedule_autostart", "shutdown", "get_service"]


def show():
    from . import app
    return app.show()


def start_background(started_by_autostart=False):
    from . import app
    return app.start_background(started_by_autostart=started_by_autostart)


def schedule_autostart():
    from . import app
    return app.schedule_autostart()


def get_service():
    from . import app
    return app.get_service()


def shutdown(restore=False):
    from . import app
    return app.shutdown(restore=restore)