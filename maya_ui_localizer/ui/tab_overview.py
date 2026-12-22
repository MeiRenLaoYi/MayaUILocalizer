# -*- coding: utf-8 -*-
from __future__ import print_function

import time

from .. import compat, settings as settings_mod
from . import theme

QtWidgets = compat.QtWidgets
QtCore = compat.QtCore
QtGui = compat.QtGui


class OverviewTab(object):
    def __init__(self, service, host):
        self.service = service
        self.host = host
        self._updating = False
        self._last_log = u""
        self._build()
        self.refresh(service.stats())

    def _build(self):
        W = QtWidgets
        root = W.QWidget()
        self.widget = root
        outer = W.QVBoxLayout(root)
        outer.setContentsMargins(0, 10, 0, 0)
        outer.setSpacing(12)

        # ---------------- Hero ----------------
        hero, hlay = theme.card(margins=(22, 18, 22, 18), spacing=10, hero=True)
        top = W.QHBoxLayout()
        title_col = W.QVBoxLayout()
        title_col.setSpacing(4)
        title_col.addWidget(theme.label(u"一次汉化，重启自动生效", "mylTitle"))
        title_col.addWidget(theme.label(
            u"本地词库随 Maya 启动自动应用，新窗口与新菜单持续捕捉、自动翻译。关闭管理器或重启 Maya 都不会丢失汉化效果。",
            "mylSubtitle", wrap=True))
        top.addLayout(title_col, 1)
        self.badge = theme.label(u"● 正在启动", "mylBadgeInfo")
        self.badge.setAlignment(QtCore.Qt.AlignCenter if hasattr(QtCore.Qt, "AlignCenter") else QtCore.Qt.AlignmentFlag.AlignCenter)
        self.badge.setMinimumWidth(150)
        top.addWidget(self.badge, 0)
        hlay.addLayout(top)

        btns = W.QHBoxLayout()
        btns.setSpacing(10)
        self.btn_apply = theme.button(u"立即汉化当前界面", "mylPrimary", u"立即用本地词库扫描并汉化当前所有可见界面", self.on_apply)
        self.btn_restore = theme.button(u"还原英文（暂停）", "mylDanger", u"恢复本次会话中由插件修改的界面文字，并暂停自动汉化", self.on_restore)
        self.btn_capture = theme.button(u"扫描并捕捉新词条", None, u"只读扫描当前界面，把未翻译词条加入待翻译池", self.on_capture)
        btns.addWidget(self.btn_apply)
        btns.addWidget(self.btn_restore)
        btns.addWidget(self.btn_capture)
        btns.addStretch(1)
        self.lbl_action = theme.label(u"", "mylMuted")
        btns.addWidget(self.lbl_action)
        hlay.addLayout(btns)
        outer.addWidget(hero)

        # ---------------- Stats ----------------
        stats_row = W.QHBoxLayout()
        stats_row.setSpacing(12)
        self.card_base, self.val_base, self.sub_base = theme.stat_card(u"内置术语库", "0", u"可翻译词条 + 保留原文")
        self.card_user, self.val_user, self.sub_user = theme.stat_card(u"我的词库", "0", u"优先级最高，重装不丢失")
        self.card_pending, self.val_pending, self.sub_pending = theme.stat_card(u"待翻译池", "0", u"未命中词条，可导出离线翻译")
        self.card_applied, self.val_applied, self.sub_applied = theme.stat_card(u"已汉化控件", "0", u"Qt 0 · cmds 0（可还原）")
        for c in (self.card_base, self.card_user, self.card_pending, self.card_applied):
            stats_row.addWidget(c, 1)
        outer.addLayout(stats_row)

        # ---------------- Automation switches ----------------
        card1, lay1 = theme.card()
        lay1.addWidget(theme.label(u"自动运行", "mylSectionTitle"))
        grid = W.QGridLayout()
        grid.setHorizontalSpacing(28)
        grid.setVerticalSpacing(9)
        self.chk_auto_start = W.QCheckBox(u"随 Maya 自动启动（写入 userSetup 自启动钩子）")
        self.chk_auto_apply = W.QCheckBox(u"自动应用本地词库（启动时 + 新窗口出现时）")
        self.chk_auto_capture = W.QCheckBox(u"自动捕捉新词条（只读收集到待翻译池）")
        self.chk_api = W.QCheckBox(u"自动翻译新词条（调用 AI 接口，译文先进入 AI 暂存）")
        self.chk_auto_start.toggled.connect(self.on_toggle_auto_start)
        self.chk_auto_apply.toggled.connect(self.on_toggle_auto_apply)
        self.chk_auto_capture.toggled.connect(self.on_toggle_auto_capture)
        self.chk_api.toggled.connect(self.on_toggle_api)
        grid.addWidget(self.chk_auto_start, 0, 0)
        grid.addWidget(self.chk_auto_apply, 0, 1)
        grid.addWidget(self.chk_auto_capture, 1, 0)
        grid.addWidget(self.chk_api, 1, 1)
        lay1.addLayout(grid)
        lay1.addWidget(theme.label(
            u"提示：关闭管理器窗口只会隐藏窗口，不会撤销汉化；只有在点击「还原英文」时才会恢复原文并暂停自动汉化。",
            "mylHint", wrap=True))
        outer.addWidget(card1)

        # ---------------- Persistence state + log ----------------
        bottom = W.QHBoxLayout()
        bottom.setSpacing(12)
        card2, lay2 = theme.card()
        head2 = W.QHBoxLayout()
        head2.addWidget(theme.label(u"持久化状态", "mylSectionTitle"))
        head2.addStretch(1)
        self.btn_repair = theme.button(u"修复自启动", "mylSmall", u"重新写入自启动引导与 Shelf 按钮，不删除词典和设置", self.on_repair)
        head2.addWidget(self.btn_repair)
        lay2.addLayout(head2)
        self.lbl_hook = theme.label(u"自启动钩子：检查中…", wrap=True)
        self.lbl_hook.setStyleSheet("color: #b9c9da; font-size: 12px;")
        self.lbl_run = theme.label(u"", "mylMuted", wrap=True)
        self.lbl_scan = theme.label(u"", "mylMuted", wrap=True)
        lay2.addWidget(self.lbl_hook)
        lay2.addWidget(self.lbl_run)
        lay2.addWidget(self.lbl_scan)
        lay2.addStretch(1)
        bottom.addWidget(card2, 5)

        card3, lay3 = theme.card()
        lay3.addWidget(theme.label(u"运行日志", "mylSectionTitle"))
        self.log_box = W.QPlainTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setMinimumHeight(122)
        self.log_box.setMaximumHeight(150)
        self.log_box.setStyleSheet("QPlainTextEdit { font-family: Consolas, 'Microsoft YaHei UI', monospace; font-size: 11px; color: #a9bccf; }")
        lay3.addWidget(self.log_box)
        bottom.addWidget(card3, 7)
        outer.addLayout(bottom)
        outer.addStretch(1)

    # ------------------------------------------------------------------ actions
    def _status(self, text):
        try:
            self.lbl_action.setText(text)
        except Exception:
            pass
        self.host.set_status(text)

    def on_apply(self):
        res = self.service.apply_now()
        self._status(u"已应用本地词库：本次新翻译 %d 处，当前累计 %d 处。" % (res.get("translated", 0), res.get("applied", 0)))
        self.host.refresh_all()

    def on_restore(self):
        if not theme.confirm_box(self.widget, u"还原英文",
                                 u"将把本次会话中插件修改过的界面文字恢复为英文，并暂停自动汉化。\n\n词典、待翻译池和 API 设置不会丢失。确定继续吗？"):
            return
        res = self.service.restore_now()
        self._status(u"已还原英文：恢复 %d 处，自动汉化已暂停。点击「立即汉化」可重新启用。" % res.get("restored", 0))
        self.host.refresh_all()

    def on_capture(self):
        res = self.service.scan_capture_now()
        self._status(u"扫描完成：新增 %d 条，待翻译池共 %d 条（处理 %d 个控件）。" % (
            res.get("new_captured", 0), res.get("pending", 0), res.get("processed", 0)))
        self.host.refresh_all()

    def on_repair(self):
        self.host.repair_autostart()

    def on_toggle_auto_start(self, checked):
        if self._updating:
            return
        val = self.service.set_auto_start(bool(checked))
        self._status(u"随 Maya 自动启动：%s" % (u"已开启，下次启动自动生效" if val else u"已关闭，下次启动不再自动汉化"))
        self.host.refresh_all()

    def on_toggle_auto_apply(self, checked):
        if self._updating:
            return
        val = self.service.set_auto_apply(bool(checked))
        self._status(u"自动应用本地词库：%s" % (u"已开启" if val else u"已关闭（当前已有汉化保留，新窗口需手动点「立即汉化」）"))
        self.host.refresh_all()

    def on_toggle_auto_capture(self, checked):
        if self._updating:
            return
        val = self.service.set_auto_capture(bool(checked))
        self._status(u"自动捕捉新词条：%s" % (u"已开启" if val else u"已关闭"))
        self.host.refresh_all()

    def on_toggle_api(self, checked):
        if self._updating:
            return
        ok, msg = self.service.set_api_enabled(bool(checked))
        if not ok:
            self._updating = True
            try:
                self.chk_api.setChecked(False)
            finally:
                self._updating = False
            theme.warn_box(self.widget, u"无法开启 API 自动翻译", msg + u"\n\n请到「AI 接口」页填写并保存后再开启。")
            return
        self._status(u"API 自动翻译：%s" % (u"已开启，新捕捉词条将自动请求模型" if checked else u"已关闭"))
        self.host.refresh_all()

    # ------------------------------------------------------------------ refresh
    def refresh(self, stats):
        self._updating = True
        try:
            cfg = self.service.settings
            enabled = bool(stats.get("enabled", True))
            auto_apply = bool(stats.get("auto_apply", True))
            started = bool(stats.get("started", False))
            if not enabled:
                theme.set_badge(self.badge, "off", u"● 已暂停（英文）")
            elif not started:
                theme.set_badge(self.badge, "info", u"● 服务未启动")
            elif auto_apply:
                theme.set_badge(self.badge, "on", u"● 自动汉化运行中")
            else:
                theme.set_badge(self.badge, "info", u"● 手动模式")
            self.chk_auto_start.setChecked(bool(cfg.get("auto_start", True)))
            self.chk_auto_apply.setChecked(bool(cfg.get("auto_apply", True)))
            self.chk_auto_capture.setChecked(bool(cfg.get("auto_capture", True)))
            self.chk_api.setChecked(bool(cfg.get("api_enabled", False)))
            counts = stats.get("dictionary", {})
            self.val_base.setText(str(counts.get("base", 0)))
            self.sub_base.setText(u"可翻译 %d · 保留原文 %d · v%s" % (
                counts.get("base_translatable", 0), counts.get("protected", 0), counts.get("version", "?")))
            self.val_user.setText(str(counts.get("user", 0)))
            self.sub_user.setText(u"AI 暂存 %d 条（审核后可采纳）" % counts.get("ai", 0))
            self.val_pending.setText(str(stats.get("pending", 0)))
            self.sub_pending.setText(u"未命中词条，可导出给外部 AI 翻译")
            self.val_applied.setText(str(stats.get("applied", 0)))
            self.sub_applied.setText(u"Qt %d · cmds %d（均支持还原）" % (
                stats.get("applied_qt", 0), stats.get("applied_cmds", 0)))
            # Persistence block
            try:
                from ..install import autostart_status
                hook = autostart_status()
            except Exception as exc:
                hook = {"ok": False, "error": str(exc)}
            if hook.get("ok"):
                self.lbl_hook.setText(u"✅ 自启动钩子已就绪\nuserSetup：%s\n引导脚本：%s\n插件目录：%s%s" % (
                    hook.get("user_setup", ""), hook.get("bootstrap", ""), hook.get("package_root", ""),
                    (u"\n⚠ 检测到旧版 MayaRuntimeTranslator 钩子，建议点「修复自启动」清理" if hook.get("legacy_found") else u"")))
                self.lbl_hook.setStyleSheet("color: #7dd3c7; font-size: 12px;")
            else:
                self.lbl_hook.setText(u"⚠ 自启动钩子未就绪：点击右上角「修复自启动」重新安装。\nuserSetup：%s" % hook.get("user_setup", ""))
                self.lbl_hook.setStyleSheet("color: #fbbf24; font-size: 12px;")
            run_lines = []
            if stats.get("started"):
                run_lines.append(u"本次会话：%s · 已运行 %s" % (
                    u"由 Maya 自启动拉起" if stats.get("started_by_autostart") else u"手动启动",
                    self._fmt_duration(stats.get("uptime_sec", 0))))
                run_lines.append(u"待翻译池 %d · 扫描队列 %d · 词典 v%s" % (
                    stats.get("pending", 0), stats.get("queue", 0), counts.get("version", "?")))
            else:
                run_lines.append(u"后台服务未启动。")
            self.lbl_run.setText(u"\n".join(run_lines))
            init = stats.get("initial_scan") or {}
            if stats.get("initial_scan_done") and init:
                self.lbl_scan.setText(u"初始自动汉化：翻译 %d 处（Qt %d + cmds %d），耗时 %.2fs，记录 %d 处。%s" % (
                    init.get("translated_qt", 0) + init.get("translated_cmds", 0),
                    init.get("translated_qt", 0), init.get("translated_cmds", 0),
                    init.get("elapsed_ms", 0) / 1000.0, init.get("applied", 0),
                    (u"（后台补扫中，剩余队列 %d）" % init.get("queue_remaining", 0) if init.get("queue_remaining") else u"（已完成）")))
            elif stats.get("initial_scan_done"):
                self.lbl_scan.setText(u"初始自动汉化已跳过（当前为暂停状态或自动应用已关闭）。")
            else:
                self.lbl_scan.setText(u"初始自动汉化：等待 Maya 界面初始化…")
            log_text = settings_mod.read_log_tail(60)
            if log_text != self._last_log:
                self._last_log = log_text
                self.log_box.setPlainText(log_text)
                sb = self.log_box.verticalScrollBar()
                if sb is not None:
                    sb.setValue(sb.maximum())
        finally:
            self._updating = False

    @staticmethod
    def _fmt_duration(sec):
        sec = int(sec or 0)
        if sec < 60:
            return u"%d 秒" % sec
        if sec < 3600:
            return u"%d 分 %d 秒" % (sec // 60, sec % 60)
        return u"%d 小时 %d 分" % (sec // 3600, (sec % 3600) // 60)