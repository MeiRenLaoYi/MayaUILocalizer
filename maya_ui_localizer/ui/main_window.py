# -*- coding: utf-8 -*-
from __future__ import print_function

import os
import time

from .. import compat, install, settings as settings_mod
from . import theme
from .tab_ai import AITab
from .tab_diagnostics import DiagnosticsTab
from .tab_dictionary import DictionaryTab
from .tab_overview import OverviewTab
from .tab_workflow import WorkflowTab

QtWidgets = compat.QtWidgets
QtCore = compat.QtCore
QtGui = compat.QtGui

_WINDOW = None


def _window_flags():
    C = QtCore
    try:
        T = C.Qt.WindowType if hasattr(C.Qt, "WindowType") else C.Qt
        return T.Window | T.WindowCloseButtonHint | T.WindowMinimizeButtonHint | T.WindowMaximizeButtonHint
    except Exception:
        return None


def _align(flag_name):
    try:
        return getattr(QtCore.Qt, flag_name)
    except Exception:
        return getattr(QtCore.Qt.AlignmentFlag, flag_name)


class ManagerWindow(object):
    def __init__(self, service):
        self.service = service
        self._closing = False
        self._refreshing = False
        self._last_auto_refresh = 0.0
        self._build()
        self._timer = QtCore.QTimer(self.window)
        self._timer.setInterval(900)
        self._timer.timeout.connect(lambda: self.refresh_all(light=True))
        self._timer.start()
        self.refresh_all(light=False)

    def _build(self):
        W = QtWidgets
        parent = compat.maya_main_window()
        self.window = W.QWidget(parent)
        self.window.setObjectName("MayaUILocalizerMainWindow")
        self.window.setProperty("mylOwn", True)
        self.window.setWindowTitle(u"Maya UI 汉化中心 v5.0")
        flags = _window_flags()
        if flags is not None:
            try:
                self.window.setWindowFlags(flags)
            except Exception:
                pass
        self.window.resize(1080, 800)
        self.window.setMinimumSize(960, 690)
        self.window.setObjectName("MayaUILocalizerMainWindow")
        self.window.setProperty("mylOwn", True)
        self.window.closeEvent = self._on_close_event
        theme.apply_theme(self.window)
        try:
            self.window.setStyleSheet(
                theme.QSS + "\n"
                "QWidget#MayaUILocalizerMainWindow { background-color: #0c121a; color: #e6edf3; "
                "font-family: \"Microsoft YaHei UI\", \"Microsoft YaHei\", \"Segoe UI\", sans-serif; font-size: 13px; }\n"
            )
        except Exception:
            pass
        root = W.QVBoxLayout(self.window)
        root.setContentsMargins(22, 18, 22, 14)
        root.setSpacing(8)

        # Header
        header = W.QHBoxLayout()
        header.setSpacing(12)
        try:
            from .. import icon_data as _icon_data
            _icon_data.ensure_icon_files()
        except Exception:
            pass
        try:
            icon_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "icons", "icon.png")
            if os.path.isfile(icon_path):
                pix = QtGui.QPixmap(icon_path)
                if not pix.isNull():
                    self.window.setWindowIcon(QtGui.QIcon(pix))
                    icon_label = W.QLabel()
                    icon_label.setPixmap(pix.scaled(38, 38, _aspect_keep(), _smooth()))
                    header.addWidget(icon_label, 0)
        except Exception:
            pass
        title_col = W.QVBoxLayout()
        title_col.setSpacing(1)
        title_col.addWidget(theme.label(u"Maya UI 汉化中心", "mylTitle"))
        title_col.addWidget(theme.label(u"Maya 2027+ · 一次汉化，重启自动生效 · 本地术语库 + 离线工作流 + API 辅助翻译", "mylSubtitle"))
        header.addLayout(title_col, 1)
        ver = theme.label(u"v5.0.0", "mylBadgeInfo")
        ver.setAlignment(_align("AlignCenter"))
        ver.setMinimumWidth(68)
        header.addWidget(ver, 0)
        root.addLayout(header)

        # Tabs
        self.tabs = W.QTabWidget()
        self.tabs.setObjectName("mylTabs")
        self.tabs.setDocumentMode(True)
        self.overview = OverviewTab(self.service, self)
        self.dictionary = DictionaryTab(self.service, self)
        self.workflow = WorkflowTab(self.service, self)
        self.ai = AITab(self.service, self)
        self.diagnostics = DiagnosticsTab(self.service, self)
        self.tabs.addTab(self.overview.widget, u"总览")
        self.tabs.addTab(self.dictionary.widget, u"词典管理")
        self.tabs.addTab(self.workflow.widget, u"离线翻译")
        self.tabs.addTab(self.ai.widget, u"AI 接口")
        self.tabs.addTab(self.diagnostics.widget, u"诊断 / 关于")
        self.tabs.currentChanged.connect(self._on_tab_changed)
        root.addWidget(self.tabs, 1)

        # Footer
        footer = W.QHBoxLayout()
        self.status_label = theme.label(u"就绪。修改设置后会自动保存；关闭本窗口不会撤销当前汉化。", "mylMuted")
        self.status_label.setWordWrap(False)
        footer.addWidget(self.status_label, 1)
        data_lbl = theme.label(u"数据目录：%s" % settings_mod.user_data_dir(), "mylHint")
        data_lbl.setToolTip(u"词典、设置、待翻译池、导出文件、备份与日志均保存在这里，重装插件不会丢失。")
        footer.addWidget(data_lbl, 0)
        root.addLayout(footer)

    def _on_tab_changed(self, index):
        try:
            widget = self.tabs.widget(index)
            if widget is self.dictionary.widget:
                self.dictionary.refresh()
            elif widget is self.workflow.widget:
                self.workflow.refresh_preview()
            elif widget is self.diagnostics.widget:
                self.diagnostics.refresh()
            elif widget is self.ai.widget:
                self.ai.tick(self.service.stats())
        except Exception:
            pass

    def _on_close_event(self, event):
        # Closing the manager is NOT "restore English". Background service keeps running.
        try:
            settings_mod.log_event("manager window closed by user; background service keeps running")
        except Exception:
            pass
        try:
            self._timer.stop()
        except Exception:
            pass
        global _WINDOW
        _WINDOW = None
        try:
            event.accept()
        except Exception:
            pass

    def show(self):
        self.window.show()
        self.window.raise_()
        self.window.activateWindow()

    def set_status(self, text):
        try:
            self.status_label.setText(compat.ensure_text(text))
        except Exception:
            pass

    def refresh_all(self, light=False):
        if self._refreshing:
            return
        self._refreshing = True
        try:
            stats = self.service.stats()
            self.overview.refresh(stats)
            self.ai.tick(stats)
            if not light:
                self.dictionary.refresh()
                self.workflow.refresh_preview()
                self.diagnostics.refresh()
        except Exception as exc:
            try:
                settings_mod.log_event("UI refresh error: %s" % exc)
            except Exception:
                pass
        finally:
            self._refreshing = False

    def repair_autostart(self):
        try:
            info = install.install(source_root=install.package_dir(), show_window=False, start_service=False, restart_runtime=False)
            status = info.get("status", {})
            if status.get("ok"):
                legacy = u"已清理旧版 MayaRuntimeTranslator 钩子；" if status.get("legacy_found") else u""
                self.set_status(u"自启动已修复：%suserSetup、引导脚本、Shelf 按钮均已就绪，下次启动 Maya 会自动汉化。" % legacy)
                theme.info_box(self.window, u"自启动已修复",
                               u"自启动钩子、引导脚本与 Shelf 按钮已重新写入：\n%s\n\n%s本次启动无需重启；下次启动 Maya 会自动加载并应用汉化。" % (
                                   status.get("user_setup", ""), legacy))
            else:
                self.set_status(u"自启动修复未完成，请查看诊断报告。")
                theme.warn_box(self.window, u"修复未完成", u"状态异常：%r\n错误：%r" % (status, info.get("errors")))
        except Exception as exc:
            theme.warn_box(self.window, u"修复失败", compat.ensure_text(exc))
        self.refresh_all(light=False)


def _aspect_keep():
    try:
        return QtCore.Qt.AspectRatioMode.KeepAspectRatio
    except Exception:
        return QtCore.Qt.KeepAspectRatio


def _smooth():
    try:
        return QtCore.Qt.TransformationMode.SmoothTransformation
    except Exception:
        return QtCore.Qt.SmoothTransformation


def show_window(service):
    global _WINDOW
    if _WINDOW is not None:
        try:
            _WINDOW.service = service
            _WINDOW.show()
            _WINDOW.refresh_all(light=False)
            return _WINDOW
        except Exception:
            _WINDOW = None
    _WINDOW = ManagerWindow(service)
    _WINDOW.show()
    return _WINDOW