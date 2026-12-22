# -*- coding: utf-8 -*-
"""Built-in fallback icon data.

The release package ships PNG files under icons/, while the GitHub source
repository keeps this small base64 copy so a fresh checkout is still
self-contained (install.py / the UI restore icon.png on first use).
"""
from __future__ import print_function

import base64
import os

_ICON_B64 = (
    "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"
    "YII="
)


def icon_bytes():
    return base64.b64decode(_ICON_B64)


def ensure_icon_files(package_dir=None):
    """Write the default icon files when they are missing or empty."""
    package_dir = package_dir or os.path.dirname(os.path.abspath(__file__))
    icons_dir = os.path.join(package_dir, "icons")
    try:
        os.makedirs(icons_dir, exist_ok=True)
        data = icon_bytes()
        for name in ("icon.png", "icon_64.png", "ui_translator_icon.png"):
            path = os.path.join(icons_dir, name)
            if not os.path.isfile(path) or os.path.getsize(path) == 0:
                with open(path, "wb") as f:
                    f.write(data)
        return True
    except Exception:
        return False
