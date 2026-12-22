# -*- coding: utf-8 -*-
from __future__ import print_function

import time

from .. import compat
from . import theme

QtWidgets = compat.QtWidgets
QtCore = compat.QtCore
QtGui = compat.QtGui


class AITab(object):
    def __init__(self, service, host):
        self.service = service
        self.host = host
        self._last_test_seen = 0.0
        self._busy = False
        self._build()
        self._load_fields(service.settings)
        self.tick(service.stats())

    def _build(self):
        W = QtWidgets
        root = W.QWidget()
        self.widget = root
        layout = W.QVBoxLayout(root)
        layout.setContentsMargins(0, 10, 0, 0)
        layout.setSpacing(10)

        card, clay = theme.card(margins=(20, 16, 20, 16), spacing=9)
        clay.addWidget(theme.label(u"AI 接口自动翻译（OpenAI Chat Completions 兼容）", "mylSectionTitle"))
        clay.addWidget(theme.label(
            u"支持 OpenAI、DeepSeek、通义千问、Kimi、硅基流动等任何兼容 /chat/completions 的服务。"
            u"填写 Base URL、API Key 和模型名称后，即可测试连接，并让新捕捉到的未翻译词条自动请求模型。",
            "mylMuted", wrap=True))

        form = W.QFormLayout()
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(9)
        form.setLabelAlignment(QtCore.Qt.AlignRight if hasattr(QtCore.Qt, "AlignRight") else QtCore.Qt.AlignmentFlag.AlignRight)
        self.base_url = W.QLineEdit()
        self.base_url.setPlaceholderText(u"https://api.openai.com/v1 或 https://api.deepseek.com/v1")
        self.api_key = W.QLineEdit()
        self.api_key.setEchoMode(compat.password_echo_mode())
        self.api_key.setPlaceholderText(u"sk-...（仅保存在本机用户目录，不写入日志/场景）")
        self.api_model = W.QLineEdit()
        self.api_model.setPlaceholderText(u"例如：gpt-4o-mini / deepseek-chat / Qwen2.5-7B-Instruct")
        form.addRow(u"API Base URL", self.base_url)
        key_row = W.QHBoxLayout()
        key_row.setSpacing(6)
        key_row.addWidget(self.api_key, 1)
        self.chk_show_key = W.QCheckBox(u"显示")
        self.chk_show_key.toggled.connect(self._toggle_key_visibility)
        key_row.addWidget(self.chk_show_key, 0)
        form.addRow(u"API Key", key_row)
        form.addRow(u"模型名称", self.api_model)

        opts = W.QHBoxLayout()
        opts.setSpacing(10)
        opts.addWidget(W.QLabel(u"每批词条数"))
        self.spin_batch = W.QSpinBox()
        self.spin_batch.setRange(1, 40)
        self.spin_batch.setSingleStep(1)
        opts.addWidget(self.spin_batch)
        opts.addSpacing(14)
        opts.addWidget(W.QLabel(u"超时（秒）"))
        self.spin_timeout = W.QSpinBox()
        self.spin_timeout.setRange(10, 180)
        self.spin_timeout.setSingleStep(5)
        opts.addWidget(self.spin_timeout)
        opts.addSpacing(18)
        self.chk_api_enabled = W.QCheckBox(u"启用 API 自动翻译（新捕捉词条自动请求模型）")
        opts.addWidget(self.chk_api_enabled)
        opts.addStretch(1)
        form.addRow(u"运行选项", opts)
        clay.addLayout(form)

        btns = W.QHBoxLayout()
        btns.setSpacing(10)
        self.btn_save = theme.button(u"保存设置", "mylPrimary", u"保存 API 配置到本机（Base URL / Key / 模型 / 批量大小）", self.on_save)
        self.btn_test = theme.button(u"测试连接", None, u"用当前填写的配置发送一次最小请求，验证地址、Key 与模型", self.on_test)
        self.btn_translate = theme.button(u"立即翻译待处理词条", "mylSuccess", u"强制对当前待翻译池调用 API（忽略重试冷却，最多 10 批）", self.on_translate)
        btns.addWidget(self.btn_save)
        btns.addWidget(self.btn_test)
        btns.addWidget(self.btn_translate)
        btns.addStretch(1)
        self.lbl_test = theme.label(u"", "mylHint")
        btns.addWidget(self.lbl_test)
        clay.addLayout(btns)
        layout.addWidget(card)

        # Progress card
        pcard, play = theme.card(margins=(18, 14, 18, 14), spacing=8)
        play.addWidget(theme.label(u"任务状态", "mylSectionTitle"))
        self.progress = W.QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setFormat(u"空闲")
        play.addWidget(self.progress)
        self.lbl_state = theme.label(u"尚未调用 API。", "mylMuted", wrap=True)
        self.lbl_detail = theme.label(u"", "mylHint", wrap=True)
        play.addWidget(self.lbl_state)
        play.addWidget(self.lbl_detail)
        layout.addWidget(pcard)

        # Notes / result card
        ncard, nlay = theme.card(margins=(18, 14, 18, 14), spacing=6)
        nlay.addWidget(theme.label(u"工作方式与安全说明", "mylSectionTitle"))
        for line in (
            u"· 优先级：我的词库 > 内置术语库 > AI 暂存。AI 译文只进入独立的 ai_words.json，不会覆盖人工词条或内置术语库。",
            u"· AI 译文会经过质量过滤：空值、原样英文、不含中文、过长、含换行、占位符不一致的结果都会被丢弃。",
            u"· 自动模式最多每次提交 2 批（按「每批词条数」），手动「立即翻译」最多 10 批；失败会指数退避，避免无意义刷请求。",
            u"· 审核并采纳：到「词典管理」切到「AI 暂存」，选中后点击「采纳为我的词条」即可永久生效。",
            u"· API Key 仅保存在本机 Documents/maya/MayaUILocalizer/config.json，不会写入日志、导出表或场景文件。",
        ):
            nlay.addWidget(theme.label(line, "mylMuted", wrap=True))
        layout.addWidget(ncard)
        layout.addStretch(1)

    def _load_fields(self, cfg):
        self.base_url.setText(cfg.get("api_base_url", ""))
        self.api_key.setText(cfg.get("api_key", ""))
        self.api_model.setText(cfg.get("api_model", ""))
        try:
            self.spin_batch.setValue(int(cfg.get("api_batch_size", 20)))
            self.spin_timeout.setValue(int(cfg.get("api_timeout", 45)))
        except Exception:
            pass
        self.chk_api_enabled.setChecked(bool(cfg.get("api_enabled", False)))

    def _toggle_key_visibility(self, checked):
        try:
            mode = (W_echo_normal() if checked else compat.password_echo_mode())
            self.api_key.setEchoMode(mode)
        except Exception:
            pass

    def _current_cfg(self):
        return {
            "api_base_url": self.base_url.text().strip(),
            "api_key": self.api_key.text().strip(),
            "api_model": self.api_model.text().strip(),
            "api_enabled": bool(self.chk_api_enabled.isChecked()),
            "api_batch_size": int(self.spin_batch.value()),
            "api_timeout": int(self.spin_timeout.value()),
        }

    def _validate_cfg(self, cfg, need_enabled=True):
        if not cfg["api_base_url"]:
            return False, u"请填写 API Base URL。"
        if not cfg["api_base_url"].lower().startswith(("http://", "https://")):
            return False, u"API Base URL 需要以 http:// 或 https:// 开头。"
        if not cfg["api_key"]:
            return False, u"请填写 API Key。"
        if not cfg["api_model"]:
            return False, u"请填写模型名称。"
        return True, u""

    def on_save(self):
        cfg = self._current_cfg()
        ok, msg = self._validate_cfg(cfg)
        if not ok:
            theme.warn_box(self.widget, u"配置不完整", msg)
            return
        saved = self.service.save_api_config(cfg)
        enable_ok, enable_msg = True, u""
        if cfg["api_enabled"]:
            enable_ok, enable_msg = self.service.set_api_enabled(True)
            if not enable_ok:
                theme.warn_box(self.widget, u"无法启用 API 自动翻译", enable_msg)
                return
        else:
            self.service.set_api_enabled(False)
        self.host.set_status(u"API 设置已保存：%s（已启用自动翻译：%s）" % (saved.get("api_model", ""), u"是" if saved.get("api_enabled") else u"否"))
        self.lbl_test.setText(u"设置已保存，建议先点「测试连接」。")
        self.host.refresh_all(light=True)

    def on_test(self):
        cfg = self._current_cfg()
        ok, msg = self._validate_cfg(cfg)
        if not ok:
            theme.warn_box(self.widget, u"配置不完整", msg)
            return
        if not self.service.test_api(cfg):
            self.lbl_test.setText(u"已有测试在进行中…")
            return
        self.lbl_test.setText(u"测试中…")
        self.lbl_test.setStyleSheet("color: #fbbf24; font-size: 12px;")
        self.btn_test.setEnabled(False)

    def on_translate(self):
        cfg = self._current_cfg()
        ok, msg = self._validate_cfg(cfg)
        if not ok:
            theme.warn_box(self.widget, u"配置不完整", msg)
            return
        # Persist current fields first (without changing auto toggle unless checked).
        self.service.save_api_config(cfg)
        if not self.service.settings.get("enabled", True):
            theme.warn_box(self.widget, u"汉化已暂停", u"当前界面汉化处于暂停状态。请先到「总览」点击「立即汉化」，或让本轮翻译完成后自动应用 AI 词条（仍需开启本地词库）。")
        res = self.service.translate_pending_with_ai(max_batches=10, force=True)
        if not res.get("started"):
            theme.info_box(self.widget, u"无法开始翻译", res.get("message", u""))
            return
        self.host.set_status(res.get("message", u"已开始 AI 翻译"))
        self.tick(self.service.stats())

    def tick(self, stats):
        # Connection test result
        test_result = self.service.get_test_result()
        if test_result and test_result.get("at", 0) > self._last_test_seen:
            self._last_test_seen = test_result.get("at", 0)
            self.btn_test.setEnabled(True)
            ok = bool(test_result.get("ok"))
            self.lbl_test.setText((u"✅ 连接正常" if ok else u"❌ 连接失败"))
            self.lbl_test.setToolTip(test_result.get("message", u""))
            if not ok:
                self.lbl_detail.setText(u"连接测试失败：%s" % test_result.get("message", u""))
            else:
                self.lbl_detail.setText(u"连接测试成功：%s" % test_result.get("message", u""))
        # Translation progress
        ai = stats.get("ai") or {}
        state = ai.get("state", "idle")
        msg = ai.get("message", u"")
        total = int(ai.get("total", 0) or 0)
        processed = int(ai.get("processed", 0) or 0)
        accepted = int(ai.get("accepted", 0) or 0)
        running = state == "running"
        self.btn_translate.setEnabled(not running)
        self.btn_save.setEnabled(not running)
        if state == "running":
            self.progress.setRange(0, max(total, 1))
            self.progress.setValue(min(processed, max(total, 1)))
            self.progress.setFormat(u"进行中 %d / %d" % (processed, total))
            self.lbl_state.setText(u"正在请求模型翻译 %d 条词条…（%s）" % (total, u"自动" if ai.get("trigger") == "auto" else u"手动"))
            self.lbl_state.setStyleSheet("color: #7cc4ff; font-size: 12px;")
        elif state == "done":
            self.progress.setRange(0, 100)
            self.progress.setValue(100)
            self.progress.setFormat(u"完成")
            self.lbl_state.setText(u"%s" % msg)
            self.lbl_state.setStyleSheet("color: #7dd3c7; font-size: 12px;")
        elif state == "partial":
            self.progress.setRange(0, 100)
            self.progress.setValue(100)
            self.progress.setFormat(u"部分完成")
            self.lbl_state.setText(msg)
            self.lbl_state.setStyleSheet("color: #fbbf24; font-size: 12px;")
        elif state == "error":
            self.progress.setRange(0, 100)
            self.progress.setValue(0)
            self.progress.setFormat(u"失败")
            self.lbl_state.setText(msg)
            self.lbl_state.setStyleSheet("color: #fca5a5; font-size: 12px;")
        else:
            if not test_result or test_result.get("ok") is None:
                self.progress.setRange(0, 100)
                self.progress.setValue(0)
                self.progress.setFormat(u"空闲")
                self.lbl_state.setText(u"尚未调用 API。配置并测试连接后，可开启自动翻译或点击「立即翻译待处理词条」。")
                self.lbl_state.setStyleSheet("color: #8ea4bb; font-size: 12px;")
        if ai.get("finished_at"):
            self.lbl_detail.setText(u"上次任务：提交 %d 条，已处理 %d 条，采纳 %d 条，丢弃 %d 条；触发方式：%s；完成时间：%s" % (
                total, processed, accepted, int(ai.get("rejected", 0) or 0),
                u"自动" if ai.get("trigger") == "auto" else u"手动",
                time.strftime("%H:%M:%S", time.localtime(ai.get("finished_at")))))


def W_echo_normal():
    from .. import compat as c
    try:
        return c.QtWidgets.QLineEdit.EchoMode.Normal
    except Exception:
        return c.QtWidgets.QLineEdit.Normal