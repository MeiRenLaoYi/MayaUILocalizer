# -*- coding: utf-8 -*-
from __future__ import print_function

import io
import os
import time

from .. import compat, install, settings as settings_mod
from . import theme

QtWidgets = compat.QtWidgets
QtCore = compat.QtCore
QtGui = compat.QtGui


class DiagnosticsTab(object):
    def __init__(self, service, host):
        self.service = service
        self.host = host
        self._build()
        self.refresh()

    def _build(self):
        W = QtWidgets
        root = W.QWidget()
        self.widget = root
        layout = W.QVBoxLayout(root)
        layout.setContentsMargins(0, 10, 0, 0)
        layout.setSpacing(10)

        card, clay = theme.card(margins=(18, 14, 18, 14), spacing=8)
        head = W.QHBoxLayout()
        head.addWidget(theme.label(u"诊断与维护", "mylSectionTitle"))
        head.addStretch(1)
        self.btn_refresh = theme.button(u"刷新诊断", "mylSmall", None, self.refresh)
        self.btn_copy = theme.button(u"复制报告", "mylSmall", None, self.on_copy)
        self.btn_save = theme.button(u"保存报告", "mylSmall", None, self.on_save)
        head.addWidget(self.btn_refresh)
        head.addWidget(self.btn_copy)
        head.addWidget(self.btn_save)
        clay.addLayout(head)
        clay.addWidget(theme.label(
            u"排查「重启后是否自动汉化」时，重点看下方 [持久化 / 自启动] 与 [最近日志]："
            u"如果「本次是否由自启动拉起」为 True、且日志里有 initial scan finished，就说明自启动钩子已生效。",
            "mylMuted", wrap=True))

        row = W.QHBoxLayout()
        row.setSpacing(8)
        self.btn_open_data = theme.button(u"打开数据目录", None, u"打开 Documents/maya/MayaUILocalizer（词典、设置、导出、备份、日志）", self.on_open_data)
        self.btn_open_log = theme.button(u"打开日志文件", None, None, self.on_open_log)
        self.btn_repair = theme.button(u"修复 / 重装自启动", "mylPrimary", u"重新写入 userSetup 钩子、引导脚本与 Shelf 按钮；不覆盖词典与设置", self.on_repair)
        self.btn_uninstall = theme.button(u"卸载插件（保留词典）", "mylDanger", u"移除插件包、自启动钩子与 Shelf 按钮；保留 Documents/maya/MayaUILocalizer 数据", self.on_uninstall)
        row.addWidget(self.btn_open_data)
        row.addWidget(self.btn_open_log)
        row.addStretch(1)
        row.addWidget(self.btn_repair)
        row.addWidget(self.btn_uninstall)
        clay.addLayout(row)
        layout.addWidget(card)

        self.report = W.QPlainTextEdit()
        self.report.setReadOnly(True)
        self.report.setStyleSheet("QPlainTextEdit { font-family: Consolas, 'Microsoft YaHei UI', monospace; font-size: 12px; color: #b9cbdd; background-color: #0b131c; }")
        layout.addWidget(self.report, 1)

    def refresh(self):
        text = self.service.build_diagnostics_text()
        self.report.setPlainText(text)
        sb = self.report.verticalScrollBar()
        if sb is not None:
            sb.setValue(0)

    def on_copy(self):
        if compat.clipboard_set_text(self.report.toPlainText()):
            self.host.set_status(u"诊断报告已复制到剪贴板。")
        else:
            theme.warn_box(self.widget, u"复制失败", u"无法访问剪贴板。")

    def on_save(self):
        default = os.path.join(settings_mod.data_path("logs"), "diagnostics_%s.txt" % time.strftime("%Y%m%d_%H%M%S"))
        path, _flt = compat.get_save_file_name(self.widget, u"保存诊断报告", default, u"文本文件 (*.txt);;所有文件 (*.*)")
        if not path:
            return
        if not os.path.splitext(path)[1]:
            path += ".txt"
        try:
            with io.open(path, "w", encoding="utf-8") as f:
                f.write(self.report.toPlainText())
            self.host.set_status(u"诊断报告已保存：%s" % path)
            theme.info_box(self.widget, u"保存成功", u"诊断报告已保存：\n%s" % path)
        except Exception as exc:
            theme.warn_box(self.widget, u"保存失败", compat.ensure_text(exc))

    def on_open_data(self):
        compat.open_url(settings_mod.user_data_dir())
        self.host.set_status(u"已打开数据目录：%s" % settings_mod.user_data_dir())

    def on_open_log(self):
        path = os.path.join(settings_mod.user_data_dir(), "logs", "runtime.log")
        if not os.path.isfile(path):
            self.host.set_status(u"暂无日志文件：%s" % path)
            return
        compat.open_url(path)

    def on_repair(self):
        self.host.repair_autostart()
        self.refresh()

    def on_uninstall(self):
        if not theme.confirm_box(self.widget, u"卸载插件（保留词典）",
                                 u"将移除：插件包（Documents/maya/scripts/MayaUILocalizer）、自启动钩子、Shelf 按钮。\n"
                                 u"将保留：Documents/maya/MayaUILocalizer 下的词典、设置、导出文件、备份与日志。\n\n"
                                 u"卸载后需要重启 Maya 才能完全生效。确定继续吗？"):
            return
        try:
            res = install.uninstall(remove_package=True, remove_data=False)
        except Exception as exc:
            theme.warn_box(self.widget, u"卸载失败", compat.ensure_text(exc))
            return
        msg = u"卸载完成。\n\n已修改 userSetup：%d 个\n已删除文件：%d 个\n已删除插件包：%s\n数据目录保留：%s" % (
            len(res.get("removed_from_setup", [])), len(res.get("removed_files", [])),
            res.get("removed_package", u"否"), settings_mod.user_data_dir())
        if res.get("errors"):
            msg += u"\n\n警告：\n" + u"\n".join(compat.ensure_text(e) for e in res["errors"][:5])
        theme.info_box(self.widget, u"卸载完成", msg + u"\n\n请重启 Maya。")
        try:
            self.host.window.close()
        except Exception:
            pass


def _unused():
    return QtCore, QtGui