# -*- coding: utf-8 -*-
from __future__ import print_function

import io
import os
import time

from .. import compat, prompt as prompt_mod, workflow, settings as settings_mod
from . import theme

QtWidgets = compat.QtWidgets
QtCore = compat.QtCore
QtGui = compat.QtGui


class WorkflowTab(object):
    MAX_PREVIEW = 300

    def __init__(self, service, host):
        self.service = service
        self.host = host
        self._last_export = None
        self._last_prompt_text = u""
        self._build()
        self.refresh_preview()

    def _build(self):
        W = QtWidgets
        root = W.QWidget()
        self.widget = root
        layout = W.QVBoxLayout(root)
        layout.setContentsMargins(0, 10, 0, 0)
        layout.setSpacing(10)

        # Intro card
        card, clay = theme.card(margins=(18, 14, 18, 14), spacing=6)
        clay.addWidget(theme.label(u"离线翻译工作流（零 Token 消耗）", "mylSectionTitle"))
        steps = [
            u"① 扫描 / 捕捉：日常使用中自动捕捉未翻译词条；也可点击下方按钮立即只读扫描当前界面。",
            u"② 导出：生成 CSV 或 Excel（.xlsx）表格，自动附带上下文列、术语命中高亮，以及专属 System Prompt 文件。",
            u"③ 外部翻译：把表格和 Prompt 发给网页 AI / 本地模型；Prompt 要求只填 translation 列并原样保留 source。",
            u"④ 增量导入：导入返回的 CSV/XLSX，只更新有译文的词条；空译文、原样英文、占位符不一致的词条保留在待翻译池。",
        ]
        for s in steps:
            clay.addWidget(theme.label(s, "mylMuted", wrap=True))
        layout.addWidget(card)

        # Action bar 1
        row1 = W.QHBoxLayout()
        row1.setSpacing(8)
        self.btn_capture = theme.button(u"扫描并捕捉当前界面", "mylPrimary", u"只读扫描所有可见窗口（含菜单与工具架），把未翻译文本加入待翻译池", self.on_capture)
        self.btn_export_xlsx = theme.button(u"导出 Excel (.xlsx)", None, u"导出待翻译表（Excel）+ 自动生成 System Prompt 文件", self.on_export_xlsx)
        self.btn_export_csv = theme.button(u"导出 CSV", None, u"导出 UTF-8 BOM CSV，兼容 Excel 与大多数网页 AI", self.on_export_csv)
        self.btn_copy_prompt = theme.button(u"复制 System Prompt", "mylGhost", u"复制专属 AI 系统提示词到剪贴板", self.on_copy_prompt)
        self.btn_import = theme.button(u"导入翻译表 (CSV / XLSX)", "mylSuccess", u"增量导入外部 AI 返回的译文，只更新有译文的词条", self.on_import)
        row1.addWidget(self.btn_capture)
        row1.addWidget(self.btn_export_xlsx)
        row1.addWidget(self.btn_export_csv)
        row1.addWidget(self.btn_copy_prompt)
        row1.addStretch(1)
        row1.addWidget(self.btn_import)
        layout.addLayout(row1)

        # Info card
        info_card, ilay = theme.card(margins=(16, 10, 16, 10), spacing=4)
        self.lbl_pending = theme.label(u"待翻译池：0 条", "mylSectionTitle")
        self.lbl_export_info = theme.label(u"尚未导出。导出时会自动生成：待翻译表 + 同名 .system_prompt.txt（System Prompt）。", "mylMuted", wrap=True)
        ilay.addWidget(self.lbl_pending)
        ilay.addWidget(self.lbl_export_info)
        layout.addWidget(info_card)

        # Preview table
        head = W.QHBoxLayout()
        head.addWidget(theme.label(u"待翻译池预览（按出现频次排序）", "mylSectionTitle"))
        head.addStretch(1)
        self.btn_open_dir = theme.button(u"打开导出目录", "mylGhost", u"打开 Documents/maya/MayaUILocalizer/exports", self.on_open_dir)
        self.btn_refresh = theme.button(u"刷新预览", "mylGhost", None, self.refresh_preview)
        head.addWidget(self.btn_open_dir)
        head.addWidget(self.btn_refresh)
        layout.addLayout(head)

        self.table = W.QTableWidget()
        self.table.setColumnCount(7)
        self.table.setHorizontalHeaderLabels([u"英文原文", u"次数", u"插件", u"窗口", u"控件类型", u"领域", u"术语命中 / 预填"])
        self.table.setSelectionBehavior(W.QAbstractItemView.SelectRows if hasattr(W.QAbstractItemView, "SelectRows") else W.QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(W.QAbstractItemView.NoEditTriggers if hasattr(W.QAbstractItemView, "NoEditTriggers") else W.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(27)
        try:
            self.table.horizontalHeader().setStretchLastSection(True)
            self.table.setColumnWidth(0, 280)
            self.table.setColumnWidth(1, 52)
            self.table.setColumnWidth(2, 84)
            self.table.setColumnWidth(3, 180)
            self.table.setColumnWidth(4, 90)
            self.table.setColumnWidth(5, 84)
        except Exception:
            pass
        layout.addWidget(self.table, 1)
        self.lbl_preview_count = theme.label(u"", "mylHint", wrap=True)
        layout.addWidget(self.lbl_preview_count)

    # ------------------------------------------------------------------ actions
    def _status(self, text):
        self.host.set_status(text)

    def on_capture(self):
        res = self.service.scan_capture_now()
        self.refresh_preview()
        self._status(u"扫描捕捉完成：新增 %d 条，待翻译池共 %d 条（处理 %d 个控件）。" % (
            res.get("new_captured", 0), res.get("pending", 0), res.get("processed", 0)))
        self.host.refresh_all(light=True)

    def _do_export(self, ext):
        pending = self.service.pool.pending(self.service.store)
        if not pending:
            theme.info_box(self.widget, u"没有待翻译词条", u"待翻译池为空。\n\n可以先打开一些英文插件窗口并点击「扫描并捕捉当前界面」，或检查词典是否已覆盖当前界面。")
            self.refresh_preview()
            return
        default = os.path.join(workflow.export_dir(), workflow.default_export_basename(ext))
        flt = u"Excel 工作簿 (*.xlsx)" if ext == "xlsx" else u"CSV 文件 (*.csv)"
        path, _flt = compat.get_save_file_name(self.widget, u"导出待翻译表", default, flt + u";;所有文件 (*.*)")
        if not path:
            return
        if not path.lower().endswith("." + ext):
            path += "." + ext
        try:
            summary = workflow.export_pending(self.service.pool, self.service.store, path)
        except Exception as exc:
            theme.warn_box(self.widget, u"导出失败", compat.ensure_text(exc))
            return
        self._last_export = summary
        try:
            with io.open(summary["prompt_path"], "r", encoding="utf-8") as f:
                self._last_prompt_text = f.read()
        except Exception:
            self._last_prompt_text = u""
        self.lbl_export_info.setText(
            u"最近导出：%s\n待翻译 %d 条 · 术语精确预填 %d 条 · 命中术语提示 %d 条（共 %d 行高亮）\nSystem Prompt：%s" % (
                summary["path"], summary["count"], summary["prefilled"], summary["term_hits"], summary["highlighted"], summary["prompt_path"]))
        self._status(u"已导出 %d 条待翻译词条（术语预填 %d 条，命中原提示 %d 条），并生成 System Prompt。" % (
            summary["count"], summary["prefilled"], summary["term_hits"]))
        self.refresh_preview()
        theme.info_box(self.widget, u"导出完成",
                       u"已导出 %d 条待翻译词条：\n%s\n\n术语库精确预填：%d 条\n命中术语提示：%d 条（表格已高亮）\n\n已同步生成 System Prompt：\n%s\n\n下一步：把这两个文件一起发给外部 AI，再把返回的 CSV/XLSX 导入。" % (
                           summary["count"], summary["path"], summary["prefilled"], summary["term_hits"], summary["prompt_path"]))

    def on_export_xlsx(self):
        self._do_export("xlsx")

    def on_export_csv(self):
        self._do_export("csv")

    def on_copy_prompt(self):
        if not self._last_prompt_text:
            count = len(self.service.pool.pending(self.service.store))
            self._last_prompt_text = prompt_mod.build_export_prompt(u"maya_ui_untranslated.xlsx", count)
        ok = compat.clipboard_set_text(self._last_prompt_text)
        if ok:
            self._status(u"已复制 System Prompt 到剪贴板（%d 字），可直接粘贴给外部 AI。" % len(self._last_prompt_text))
        else:
            theme.warn_box(self.widget, u"复制失败", u"无法访问剪贴板，请从导出的 .system_prompt.txt 文件复制。")

    def on_import(self):
        default_dir = workflow.export_dir()
        path, _flt = compat.get_open_file_name(
            self.widget, u"导入翻译结果表", default_dir,
            u"翻译结果表 (*.csv *.xlsx);;CSV (*.csv);;Excel (*.xlsx);;所有文件 (*.*)")
        if not path:
            return
        try:
            stats = workflow.import_pending_result(path, self.service.store, self.service.pool, overwrite=True)
        except Exception as exc:
            theme.warn_box(self.widget, u"导入失败", compat.ensure_text(exc))
            return
        self._status(u"导入完成：新增 %d，更新 %d，空译文保留 %d，剩余待翻译 %d。" % (
            stats["added"], stats["updated"], stats["skipped_empty"], stats["remaining_pending"]))
        if stats["added"] or stats["updated"] or stats["unchanged"]:
            self.service.apply_now()
        self.refresh_preview()
        self.host.refresh_all()
        msg = (
            u"总行数：%d\n新增译文：%d\n更新译文：%d\n未变化：%d\n\n空译文（保留在待翻译池）：%d\n原样英文 / 无中文（保留在待翻译池）：%d\n无效译文（占位符不一致等）：%d\n\n本次从待翻译池移除：%d\n剩余待翻译：%d" % (
                stats["total_rows"], stats["added"], stats["updated"], stats["unchanged"],
                stats["skipped_empty"], stats["skipped_untranslated"], stats["skipped_invalid"],
                stats["removed_from_pool"], stats["remaining_pending"]))
        if stats.get("errors"):
            msg += u"\n\n部分无效行：\n" + u"\n".join(compat.ensure_text(e) for e in stats["errors"][:6])
        theme.info_box(self.widget, u"增量导入完成", msg)

    def on_open_dir(self):
        path = workflow.export_dir()
        compat.open_url(path)
        self._status(u"已打开导出目录：%s" % path)

    # ------------------------------------------------------------------ refresh
    def refresh_preview(self):
        store = self.service.store
        pool = self.service.pool
        try:
            pool.clean_against(store)
            rows = workflow.preview_pending(pool, store, limit=self.MAX_PREVIEW)
            total = len(pool.pending(store))
        except Exception:
            rows = []
            total = len(pool.items)
        self.lbl_pending.setText(u"待翻译池：%d 条（预览前 %d 条，按出现频次排序）" % (total, len(rows)))
        table = self.table
        table.setUpdatesEnabled(False)
        table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            vals = [r["source"], str(r["count"]), r["plugin"], r["window"], r["type"], r["domain"], r["term_hit"] or (r["translation"] and (u"预填：" + r["translation"])) or u"—"]
            for c, val in enumerate(vals):
                item = QtWidgets.QTableWidgetItem(compat.ensure_text(val))
                if c == 6 and r.get("term_hit"):
                    item.setForeground(QtGui.QColor("#fbbf24"))
                if c == 0:
                    item.setToolTip(r["source"])
                    if r.get("translation"):
                        item.setForeground(QtGui.QColor("#7dd3c7"))
                table.setItem(i, c, item)
        table.setUpdatesEnabled(True)
        self.lbl_preview_count.setText(
            u"导出列：id, source, translation, context_plugin, context_window, context_widget, context_type, domain, term_hit, notes。"
            u"精确命中内置术语的行会预填 translation 并高亮；仅命中子术语的行给出 term_hit 参考并高亮。")
        if self._last_export:
            self.lbl_export_info.setText(
                u"最近导出：%s\n待翻译 %d 条 · 术语精确预填 %d 条 · 命中术语提示 %d 条（共 %d 行高亮）\nSystem Prompt：%s" % (
                    self._last_export["path"], self._last_export["count"], self._last_export["prefilled"],
                    self._last_export["term_hits"], self._last_export["highlighted"], self._last_export["prompt_path"]))
        else:
            self.lbl_export_info.setText(
                u"尚未导出。导出时会自动生成：待翻译表（CSV 或 .xlsx）+ 同名 .system_prompt.txt（System Prompt）。"
                u"表格包含上下文列：来源插件、窗口、控件/属性、控件类型、领域。")