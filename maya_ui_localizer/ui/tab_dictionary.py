# -*- coding: utf-8 -*-
from __future__ import print_function

import os

from .. import compat, settings as settings_mod
from . import theme

QtWidgets = compat.QtWidgets
QtCore = compat.QtCore
QtGui = compat.QtGui


class DictionaryTab(object):
    MAX_ROWS = 900

    def __init__(self, service, host):
        self.service = service
        self.host = host
        self._rows = []
        self._selected = None
        self._build()
        self.refresh()

    def _build(self):
        W = QtWidgets
        root = W.QWidget()
        self.widget = root
        layout = W.QVBoxLayout(root)
        layout.setContentsMargins(0, 10, 0, 0)
        layout.setSpacing(10)

        # Toolbar
        bar = W.QHBoxLayout()
        bar.setSpacing(8)
        self.search = W.QLineEdit()
        self.search.setPlaceholderText(u"搜索英文原文或中文译文，例如：Render、置换、V-Ray…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.refresh)
        bar.addWidget(self.search, 3)
        self.layer_filter = W.QComboBox()
        self.layer_filter.addItem(u"全部词条（合并视图）", "all")
        self.layer_filter.addItem(u"我的词库", "user")
        self.layer_filter.addItem(u"内置术语库", "base")
        self.layer_filter.addItem(u"AI 暂存", "ai")
        self.layer_filter.currentIndexChanged.connect(self.refresh)
        bar.addWidget(self.layer_filter, 0)
        self.btn_import = theme.button(u"导入词库", None, u"导入 CSV / XLSX / JSON 到「我的词库」", self.on_import)
        self.btn_export = theme.button(u"导出我的词库", None, u"把「我的词库」备份为 CSV / XLSX / JSON", self.on_export)
        self.btn_clear_ai = theme.button(u"清空 AI 暂存", "mylGhost", u"删除尚未采纳的 AI 建议（不影响我的词库）", self.on_clear_ai)
        bar.addWidget(self.btn_import)
        bar.addWidget(self.btn_export)
        bar.addWidget(self.btn_clear_ai)
        layout.addLayout(bar)

        self.lbl_count = theme.label(u"", "mylMuted")
        layout.addWidget(self.lbl_count)

        # Table + editor
        split = W.QHBoxLayout()
        split.setSpacing(12)
        self.table = W.QTableWidget()
        self.table.setColumnCount(5)
        self.table.setHorizontalHeaderLabels([u"英文原文", u"中文译文", u"来源", u"领域 / 插件", u"状态"])
        self.table.setSelectionBehavior(W.QAbstractItemView.SelectRows if hasattr(W.QAbstractItemView, "SelectRows") else W.QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(W.QAbstractItemView.SingleSelection if hasattr(W.QAbstractItemView, "SingleSelection") else W.QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(W.QAbstractItemView.NoEditTriggers if hasattr(W.QAbstractItemView, "NoEditTriggers") else W.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(28)
        try:
            self.table.horizontalHeader().setStretchLastSection(True)
            self.table.horizontalHeader().setSectionResizeMode(0, W.QHeaderView.Interactive if hasattr(W.QHeaderView, "Interactive") else W.QHeaderView.ResizeMode.Interactive)
            self.table.setColumnWidth(0, 250)
            self.table.setColumnWidth(1, 220)
            self.table.setColumnWidth(2, 96)
            self.table.setColumnWidth(3, 120)
        except Exception:
            pass
        self.table.itemSelectionChanged.connect(self.on_select)
        split.addWidget(self.table, 1)

        editor, elay = theme.card(margins=(16, 16, 16, 16), spacing=9)
        editor.setMinimumWidth(290)
        editor.setMaximumWidth(340)
        elay.addWidget(theme.label(u"编辑 / 添加词条", "mylSectionTitle"))
        elay.addWidget(theme.label(u"英文原文", "mylMuted"))
        self.src_edit = W.QLineEdit()
        self.src_edit.setPlaceholderText(u"例如：Render Region")
        elay.addWidget(self.src_edit)
        elay.addWidget(theme.label(u"中文译文", "mylMuted"))
        self.zh_edit = W.QLineEdit()
        self.zh_edit.setPlaceholderText(u"例如：渲染区域")
        elay.addWidget(self.zh_edit)
        self.lbl_meta = theme.label(u"可以直接在左侧选择词条，也可以在空白框中输入新词条后保存。", "mylHint", wrap=True)
        elay.addWidget(self.lbl_meta)
        self.btn_save = theme.button(u"保存为我的词条", "mylPrimary", u"保存后立即优先应用于界面（优先级：我的词库 > 内置术语库 > AI 暂存）", self.on_save)
        self.btn_delete = theme.button(u"删除词条", "mylDanger", u"删除我的词库覆盖或 AI 暂存词条", self.on_delete)
        self.btn_delete.setEnabled(False)
        elay.addWidget(self.btn_save)
        elay.addWidget(self.btn_delete)
        elay.addStretch(1)
        tip = theme.label(
            u"优先级：我的词库 > 内置术语库 > AI 暂存。\n"
            u"· 未命中歧义时，建议保留英文原文。\n"
            u"· 清空译文不会删除内置词条；删除我的词条后回退到内置词条。\n"
            u"· 所有修改自动保存到 Documents/maya/MayaUILocalizer，重装插件不会丢失。",
            "mylHint", wrap=True)
        elay.addWidget(tip)
        split.addWidget(editor, 0)
        layout.addLayout(split, 1)

    # ------------------------------------------------------------------ refresh / selection
    def refresh(self):
        store = self.service.store
        layer = self.layer_filter.currentData() or "all"
        query = self.search.text().strip().lower()
        rows = store.list_entries(layer)
        if query:
            rows = [r for r in rows if query in r["source"].lower() or query in r["zh"].lower() or query in r["key"].lower() or query in r["domain"].lower() or query in r["plugin"].lower()]
        total = len(rows)
        rows = rows[:self.MAX_ROWS]
        self._rows = rows
        table = self.table
        table.blockSignals(True)
        table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            status = u"保留原文（不译）" if r["protected"] else (u"被我的词库覆盖" if r.get("overridden") else u"生效中")
            vals = [r["source"], r["zh"], r["layer_label"], u"%s / %s" % (r["domain"], r["plugin"]), status]
            for c, val in enumerate(vals):
                item = QtWidgets.QTableWidgetItem(val)
                item.setToolTip(r.get("note") or val)
                if r["protected"]:
                    item.setForeground(QtGui.QColor("#8ea4bb"))
                    f = item.font()
                    f.setItalic(True)
                    item.setFont(f)
                elif r["layer"] == "user":
                    if c == 1:
                        item.setForeground(QtGui.QColor("#7dd3c7"))
                elif r["layer"] == "ai":
                    if c == 1:
                        item.setForeground(QtGui.QColor("#fbbf24"))
                table.setItem(i, c, item)
        table.blockSignals(False)
        if total > len(rows):
            self.lbl_count.setText(u"共 %d 条，当前显示前 %d 条。请用搜索缩小范围；表内双击或选中一行即可在右侧编辑。" % (total, len(rows)))
        else:
            self.lbl_count.setText(u"共 %d 条。表内选中一行即可在右侧编辑；双击可聚焦。修改后立即生效并自动备份。" % total)

    def on_select(self):
        row = self.table.currentRow()
        if row < 0 or row >= len(self._rows):
            self._selected = None
            return
        r = self._rows[row]
        self._selected = r
        self.src_edit.setText(r["source"])
        if r["protected"]:
            self.zh_edit.clear()
            self.zh_edit.setPlaceholderText(u"默认保留原文；如确需翻译，请填写中文后保存为我的词条")
            self.lbl_meta.setText(u"内置保留词：%s\n%s\n%s" % (r["source"], r["note"] or u"产品名/技术缩写保持英文，避免误译。", u"保存后将作为「我的词条」覆盖内置规则。"))
            self.btn_save.setText(u"覆盖为我的词条")
            self.btn_delete.setText(u"删除我的词条")
            self.btn_delete.setEnabled(False)
        elif r["layer"] == "ai":
            self.zh_edit.setPlaceholderText(u"AI 建议译文，请审核后采纳")
            self.zh_edit.setText(r["zh"])
            self.lbl_meta.setText(u"来源：AI 暂存\n%s\n保存会把该译文正式采纳到「我的词库」并移除 AI 暂存。" % (r["note"] or u""))
            self.btn_save.setText(u"采纳为我的词条")
            self.btn_delete.setText(u"删除 AI 暂存")
            self.btn_delete.setEnabled(True)
        elif r["layer"] == "user":
            self.zh_edit.setPlaceholderText(u"中文译文")
            self.zh_edit.setText(r["zh"])
            self.lbl_meta.setText(u"来源：我的词库\n%s\n%s" % (r["domain"], r["note"] or u"优先级最高，保存后立即应用到当前界面。"))
            self.btn_save.setText(u"保存修改")
            self.btn_delete.setText(u"删除我的词条")
            self.btn_delete.setEnabled(True)
        else:
            self.zh_edit.setPlaceholderText(u"中文译文")
            self.zh_edit.setText(r["zh"])
            self.lbl_meta.setText(u"来源：内置术语库（%s / %s）\n%s\n保存后将作为「我的词条」覆盖内置译文。" % (r["domain"], r["plugin"], r["note"] or u""))
            self.btn_save.setText(u"覆盖为我的词条")
            self.btn_delete.setText(u"删除我的词条")
            self.btn_delete.setEnabled(bool(r.get("overridden")))

    # ------------------------------------------------------------------ actions
    def _validate_and_save(self, source, zh):
        store = self.service.store
        key = compat_text_key(source)
        try:
            if key in store.ai and key not in store.user and key not in store.base:
                store.promote_ai(key, zh, save=True)
                store.backup_user("user")
            else:
                store.add_user(source, zh, origin="manual", save=True, backup=True)
        except ValueError as exc:
            theme.warn_box(self.widget, u"无法保存词条", compat.ensure_text(exc))
            return False
        return True

    def on_save(self):
        source = self.src_edit.text().strip()
        zh = self.zh_edit.text().strip()
        if not source:
            theme.warn_box(self.widget, u"缺少英文原文", u"请先填写英文原文（例如 Render Region）。")
            return
        if not zh:
            theme.warn_box(self.widget, u"缺少中文译文", u"请填写中文译文。若想保留英文，请不要添加该词条。")
            return
        if not self._validate_and_save(source, zh):
            return
        self.host.set_status(u"已保存词条：%s → %s（我的词库优先，已立即应用）" % (source, zh))
        res = self.service.apply_now()
        self.host.set_status(u"已保存并应用词条：%s → %s（当前累计 %d 处）" % (source, zh, res.get("applied", 0)))
        self.refresh()
        self.host.refresh_all(light=True)

    def on_delete(self):
        r = self._selected
        if not r:
            return
        store = self.service.store
        if r["layer"] == "ai":
            if not theme.confirm_box(self.widget, u"删除 AI 暂存", u"确定删除 AI 暂存词条「%s」吗？" % r["source"]):
                return
            store.remove_ai(r["key"])
            self.host.set_status(u"已删除 AI 暂存：%s" % r["source"])
        elif r["layer"] == "user":
            if not theme.confirm_box(self.widget, u"删除我的词条", u"确定删除「%s」在我的词库中的译文吗？\n删除后会回退到内置术语库（如有）。" % r["source"]):
                return
            store.remove_user(r["key"])
            self.host.set_status(u"已删除我的词条：%s" % r["source"])
        else:
            if not r.get("overridden"):
                theme.info_box(self.widget, u"无法删除", u"这是内置术语库词条，不能直接删除。\n如确实不需要翻译，可保存为「我的词条」进行覆盖，或删除自己的覆盖后回退。")
                return
            store.remove_user(r["key"])
            self.host.set_status(u"已恢复内置译文：%s" % r["source"])
        self._selected = None
        self.src_edit.clear()
        self.zh_edit.clear()
        self.btn_delete.setEnabled(False)
        self.refresh()
        self.service.apply_now()
        self.host.refresh_all(light=True)

    def on_import(self):
        last_dir = os.path.join(self.service.settings.get("data_dir", settings_mod.user_data_dir()), "exports")
        path, _flt = compat.get_open_file_name(
            self.widget, u"导入词库到我的词库", last_dir,
            u"词库文件 (*.csv *.xlsx *.json *.txt);;CSV (*.csv);;Excel (*.xlsx);;JSON (*.json);;所有文件 (*.*)")
        if not path:
            return
        try:
            stats = self.service.store.import_user_file(path, overwrite=True)
        except Exception as exc:
            theme.warn_box(self.widget, u"导入失败", compat.ensure_text(exc))
            return
        msg = u"导入完成：新增 %d，更新 %d，未变 %d，跳过（无效/空译文）%d。" % (
            stats.get("added", 0), stats.get("updated", 0), stats.get("unchanged", 0),
            stats.get("skipped_invalid", 0) + stats.get("skipped_same", 0))
        if stats.get("errors"):
            msg += u"\n" + u"\n".join(compat.ensure_text(e) for e in stats["errors"][:5])
        self.host.set_status(msg.replace(u"\n", u" "))
        self.service.apply_now()
        self.refresh()
        self.host.refresh_all(light=True)
        theme.info_box(self.widget, u"导入词库", msg)

    def on_export(self):
        default = os.path.join(settings_mod.data_path("exports"), "maya_ui_user_dictionary.csv")
        path, _flt = compat.get_save_file_name(
            self.widget, u"导出我的词库", default,
            u"CSV (*.csv);;Excel (*.xlsx);;JSON (*.json);;所有文件 (*.*)")
        if not path:
            return
        if not os.path.splitext(path)[1]:
            path += ".csv"
        try:
            count = self.service.store.export_user_file(path)
        except Exception as exc:
            theme.warn_box(self.widget, u"导出失败", compat.ensure_text(exc))
            return
        self.host.set_status(u"我的词库已导出：%d 条 → %s" % (count, path))
        theme.info_box(self.widget, u"导出成功", u"已导出 %d 条到：\n%s" % (count, path))

    def on_clear_ai(self):
        n = len(self.service.store.ai)
        if not n:
            theme.info_box(self.widget, u"清空 AI 暂存", u"当前没有 AI 暂存词条。")
            return
        if not theme.confirm_box(self.widget, u"清空 AI 暂存", u"确定删除全部 %d 条 AI 暂存建议吗？\n我的词库和内置术语库不受影响。" % n):
            return
        removed = self.service.store.clear_ai()
        self.host.set_status(u"已清空 AI 暂存：%d 条" % removed)
        self.refresh()
        self.host.refresh_all(light=True)


def compat_text_key(source):
    from .. import protection
    return protection.normalize_key(source)