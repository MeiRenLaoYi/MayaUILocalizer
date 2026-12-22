# -*- coding: utf-8 -*-
"""无 Shelf 时的手动启动器：在 Maya 脚本编辑器中运行本文件即可打开管理器。"""
from __future__ import print_function

import os
import sys

_root = os.path.dirname(os.path.abspath(__file__))
if _root not in sys.path:
    sys.path.insert(0, _root)

import maya_ui_localizer

maya_ui_localizer.show()