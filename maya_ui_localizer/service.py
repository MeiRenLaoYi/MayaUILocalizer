# -*- coding: utf-8 -*-
"""Persistent background localization service.

Starts automatically with Maya through userSetup.py, keeps translating new UI
windows/menus as they appear, and deliberately does NOT undo translations on
exit or when the manager window is closed.
"""
from __future__ import print_function

import time

from . import compat, protection, settings as settings_mod
from .ai_client import APIError, TestConnectionWorker, TranslateBatchWorker
from .capture import UnknownPool
from .cmds_scanner import CmdsScanner
from .qt_scanner import QtScanner
from .store import DictionaryStore

if compat.has_qt():
    QtWidgets = compat.QtWidgets
    QtCore = compat.QtCore
else:  # pragma: no cover
    QtWidgets = QtCore = None


class _EventFilter(QtCore.QObject if compat.has_qt() else object):
    def __init__(self, service):
        if compat.has_qt():
            QtCore.QObject.__init__(self)
        self.service = service

    def eventFilter(self, watched, event):
        try:
            self.service._on_qt_event(watched, event)
        except Exception:
            pass
        return False


class LocalizerService(object):
    VERSION = "5.0.0"

    def __init__(self):
        settings_mod.migrate_legacy()
        self.settings = settings_mod.load_settings()
        self.store = DictionaryStore()
        self.pool = UnknownPool()
        self.qt = QtScanner(self.store, self.pool, lambda: self.settings)
        self.cmds = CmdsScanner(self.store, self.pool, lambda: self.settings)
        self.app = None
        try:
            if compat.has_qt():
                self.app = QtWidgets.QApplication.instance()
        except Exception:
            self.app = None
        self.started = False
        self.start_time = 0.0
        self.started_by_autostart = False
        self.initial_scan_done = False
        self.initial_scan_summary = {}
        self._tick_timer = None
        self._poll_timer = None
        self._flush_timer = None
        self._initial_timer = None
        self._event_filter = None
        self._watch_types = set()
        self._show_type = compat.qevent_type("Show")
        self._title_type = compat.qevent_type("WindowTitleChange")
        for t in (self._show_type, self._title_type):
            if t >= 0:
                self._watch_types.add(t)
        self._ticks = 0
        self._last_sweep_enqueue = 0.0
        self._last_tick_translated = 0
        self._last_tick_processed = 0
        self._last_tick_at = 0.0
        self._startup_restore_guard = False
        self._quitting = False
        self._catchup_timers = []
        self._startup_translated_qt = 0
        self._startup_translated_cmds = 0
        # AI worker state
        self._ai_worker = None
        self._ai_worker_consumed = True
        self._ai_status = {"state": "idle", "message": u"尚未调用 API", "accepted": 0, "processed": 0, "total": 0}
        self._ai_last_started = 0.0
        self._ai_cooldown_until = 0.0
        self._ai_consecutive_failures = 0
        self._test_worker = None
        self._test_worker_consumed = True
        self._test_result = None

    # ------------------------------------------------------------------ lifecycle
    def start(self, started_by_autostart=False):
        if self.started:
            return True
        if self.app is None:
            try:
                if compat.has_qt():
                    self.app = QtWidgets.QApplication.instance()
            except Exception:
                self.app = None
        if self.app is None:
            settings_mod.log_event("service not started: QApplication not available")
            return False
        self.settings = settings_mod.load_settings(force=True)
        self.started = True
        self._quitting = False
        self._startup_translated_qt = 0
        self._startup_translated_cmds = 0
        self.initial_scan_done = False
        self.initial_scan_summary = {}
        self.started_by_autostart = bool(started_by_autostart)
        self.start_time = time.time()
        interval = int(self.settings.get("scan_interval_ms", 2000))
        self._tick_timer = QtCore.QTimer(self.app)
        self._tick_timer.setInterval(interval)
        self._tick_timer.timeout.connect(self._on_tick)
        self._tick_timer.start()
        self._poll_timer = QtCore.QTimer(self.app)
        self._poll_timer.setInterval(250)
        self._poll_timer.timeout.connect(self._poll_workers)
        self._poll_timer.start()
        self._flush_timer = QtCore.QTimer(self.app)
        self._flush_timer.setInterval(4000)
        self._flush_timer.timeout.connect(self._on_flush_timer)
        self._flush_timer.start()
        self._initial_timer = QtCore.QTimer(self.app)
        self._initial_timer.setSingleShot(True)
        self._initial_timer.setInterval(700)
        self._initial_timer.timeout.connect(self._initial_scan)
        self._initial_timer.start()
        self._schedule_catchups()
        try:
            self._event_filter = _EventFilter(self)
            self.app.installEventFilter(self._event_filter)
        except Exception as exc:
            self._event_filter = None
            settings_mod.log_event("event filter unavailable: %s" % exc)
        try:
            self.app.aboutToQuit.connect(self._on_about_to_quit)
        except Exception:
            pass
        import sys
        settings_mod.log_event(
            "service started (autostart=%s, version=%s, python=%s, qt=%s/%s, ui_lang=%s)" % (
                self.started_by_autostart, self.VERSION, sys.version.split()[0],
                compat.QT_BINDING, compat.qt_version(), self._maya_ui_language(),
            )
        )
        return True

    def stop(self):
        """Stop timers/event filter (used before uninstall/upgrade). Does not restore UI unless asked."""
        if not self.started:
            return
        for timer in [self._tick_timer, self._poll_timer, self._flush_timer, self._initial_timer] + list(self._catchup_timers):
            try:
                if timer is not None:
                    timer.stop()
            except Exception:
                pass
        self._catchup_timers = []
        try:
            if self.app is not None and self._event_filter is not None:
                self.app.removeEventFilter(self._event_filter)
        except Exception:
            pass
        try:
            if self.app is not None:
                self.app.aboutToQuit.disconnect(self._on_about_to_quit)
        except Exception:
            pass
        self._event_filter = None
        self.pool.flush(force=True)
        self.started = False

    def _maya_ui_language(self):
        try:
            import maya.cmds as cmds
            return "%s/%s" % (cmds.about(uiLanguage=True), cmds.about(uiLanguageForStartup=True))
        except Exception:
            return "?"

    def _on_about_to_quit(self):
        # Important: never restore translations here. The persistent dictionary
        # plus the startup hook re-applies everything on the next launch.
        if self._quitting:
            return
        self._quitting = True
        try:
            self.pool.flush(force=True)
        except Exception:
            pass
        settings_mod.log_event("Maya exiting; translations will be re-applied automatically on next launch")

    # ------------------------------------------------------------------ timers
    def _initial_scan(self):
        if not self.started:
            return
        if not self.settings.get("enabled", True) or not self.settings.get("auto_apply", True):
            self.initial_scan_done = True
            settings_mod.log_event("initial scan skipped (enabled=%s, auto_apply=%s)" % (
                self.settings.get("enabled"), self.settings.get("auto_apply")))
            return
        started = time.time()
        self.qt.enqueue_roots(None, front=True)
        self._last_sweep_enqueue = time.time()
        translated = 0
        processed = 0
        deadline = started + 1.0
        while self.qt.queue and time.time() < deadline:
            res = self.qt.process_queue(max_widgets=1600, budget_s=0.12, capture=self.settings.get("auto_capture", True), apply=True)
            translated += res["translated"]
            processed += res["processed"]
            if not res["processed"] and not res["partial"]:
                break
        try:
            c_res = self.cmds.scan_now(capture=self.settings.get("auto_capture", True), apply=True, budget_s=0.45)
        except Exception:
            c_res = {"translated": 0, "processed": 0}
        self.pool.flush(force=True)
        self.initial_scan_done = True
        self._startup_translated_qt = int(translated or 0)
        self._startup_translated_cmds = int(c_res.get("translated", 0) or 0)
        self.initial_scan_summary = {
            "elapsed_ms": int((time.time() - started) * 1000),
            "translated_qt": self._startup_translated_qt,
            "translated_cmds": self._startup_translated_cmds,
            "processed": processed + c_res.get("processed", 0),
            "queue_remaining": self.qt.queue_size(),
            "applied": self.qt.active_count() + self.cmds.active_count(),
            "pending_pool": len(self.pool.pending(self.store)),
            "catchup_stage": "initial",
            "at": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        settings_mod.log_event("initial scan finished: %s" % self.initial_scan_summary)
        self._schedule_ai_if_needed()

    def _schedule_catchups(self):
        """Maya keeps building plugin shelves/menus after userSetup runs; sweep again as it settles."""
        for timer in self._catchup_timers:
            try:
                timer.stop()
            except Exception:
                pass
        self._catchup_timers = []
        if self.app is None:
            return
        for ms in (3000, 6000, 10000, 16000, 25000):
            try:
                timer = QtCore.QTimer(self.app)
                timer.setSingleShot(True)
                timer.setInterval(ms)
                timer.timeout.connect(lambda ms=ms: self._catchup_scan(ms))
                timer.start()
                self._catchup_timers.append(timer)
            except Exception:
                pass

    def _catchup_scan(self, stage_ms):
        if not self.started or not self.settings.get("enabled", True) or not self.settings.get("auto_apply", True):
            return
        if not self.initial_scan_done:
            return
        started = time.time()
        self.qt.enqueue_roots(None, front=True)
        self._last_sweep_enqueue = started
        translated = 0
        processed = 0
        deadline = started + 0.45
        while self.qt.queue and time.time() < deadline:
            res = self.qt.process_queue(max_widgets=1600, budget_s=0.1,
                                        capture=self.settings.get("auto_capture", True), apply=True)
            translated += res.get("translated", 0)
            processed += res.get("processed", 0)
            if not res.get("processed") and not res.get("partial"):
                break
        try:
            c_res = self.cmds.scan_now(capture=self.settings.get("auto_capture", True), apply=True, budget_s=0.28)
        except Exception:
            c_res = {"translated": 0, "processed": 0}
        self.pool.flush(force=True)
        self._startup_translated_qt += int(translated or 0)
        self._startup_translated_cmds += int(c_res.get("translated", 0) or 0)
        summary = dict(self.initial_scan_summary or {})
        summary.update({
            "translated_qt": self._startup_translated_qt,
            "translated_cmds": self._startup_translated_cmds,
            "applied": self.qt.active_count() + self.cmds.active_count(),
            "queue_remaining": self.qt.queue_size(),
            "pending_pool": len(self.pool.pending(self.store)),
            "catchup_stage": "%ds" % int(stage_ms / 1000),
            "catchup_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        })
        self.initial_scan_summary = summary
        settings_mod.log_event(
            "startup catch-up scan (%ss): cumulative_translated=%d (qt=%d, cmds=%d), applied=%d, queue=%d, pending=%d" % (
                int(stage_ms / 1000), self._startup_translated_qt + self._startup_translated_cmds,
                self._startup_translated_qt, self._startup_translated_cmds,
                summary["applied"], summary["queue_remaining"], summary["pending_pool"]))
        self._schedule_ai_if_needed()

    def _on_tick(self):
        if not self.started or not self.settings.get("enabled", True) or not self.settings.get("auto_apply", True):
            return
        now = time.time()
        self._ticks += 1
        try:
            if not self.qt.queue and (now - self._last_sweep_enqueue >= 3.0):
                self.qt.enqueue_roots(None, front=False)
                self._last_sweep_enqueue = now
            res = self.qt.process_queue(max_widgets=1200, budget_s=0.055,
                                        capture=self.settings.get("auto_capture", True), apply=True)
            self._last_tick_translated = res.get("translated", 0)
            self._last_tick_processed = res.get("processed", 0)
            self._last_tick_at = now
            # cmds UI scan is comparatively expensive: run every ~6 seconds.
            cmds_every = max(3, int(6000 / max(800, int(self.settings.get("scan_interval_ms", 2000)))))
            if self._ticks % cmds_every == 0:
                self.cmds.scan_now(capture=self.settings.get("auto_capture", True), apply=True, budget_s=0.3)
            self.pool.flush()
            self._schedule_ai_if_needed()
        except Exception as exc:
            settings_mod.log_event("tick error: %s" % exc)

    def _on_flush_timer(self):
        try:
            self.pool.flush()
        except Exception:
            pass

    # ------------------------------------------------------------------ event filter
    def _on_qt_event(self, watched, event):
        if not self.started or not self.settings.get("enabled", True) or not self.settings.get("auto_apply", True):
            return
        if not self._watch_types:
            return
        et = compat.event_int(event)
        if et not in self._watch_types:
            return
        if not isinstance(watched, QtWidgets.QWidget):
            return
        if protection.is_own_widget(watched):
            return
        if et == self._show_type:
            try:
                if not watched.isWindow():
                    return
            except Exception:
                return
            if protection.is_blocked_window(watched):
                return
            # Menus should translate synchronously before being painted.
            if isinstance(watched, QtWidgets.QMenu) or watched.__class__.__name__ == "QMenu":
                self.qt.scan_immediate(watched, budget_s=0.02,
                                       capture=self.settings.get("auto_capture", True), apply=True)
                self._schedule_ai_if_needed()
                return
            self.qt.enqueue_roots([watched], front=True)
            self.qt.scan_immediate(watched, budget_s=0.025,
                                   capture=self.settings.get("auto_capture", True), apply=True)
            self._schedule_ai_if_needed()
        elif et == self._title_type:
            try:
                if watched.isWindow():
                    self.qt.enqueue_roots([watched], front=True)
            except Exception:
                pass

    # ------------------------------------------------------------------ user actions
    def apply_now(self, max_seconds=2.0):
        """Translate everything currently visible right now (also re-enables a paused localizer)."""
        if not self.started:
            self.start(started_by_autostart=False)
        if not self.settings.get("enabled", True):
            self.settings["enabled"] = True
            settings_mod.save_settings(self.settings)
        started = time.time()
        translated = 0
        processed = 0
        if self.app is not None:
            self.qt.enqueue_roots(None, front=True)
            self._last_sweep_enqueue = time.time()
            deadline = started + max_seconds
            while self.qt.queue and time.time() < deadline:
                res = self.qt.process_queue(max_widgets=1800, budget_s=0.12,
                                            capture=self.settings.get("auto_capture", True), apply=True)
                translated += res["translated"]
                processed += res["processed"]
                if not res["processed"] and not res["partial"]:
                    break
        try:
            c_res = self.cmds.scan_now(capture=self.settings.get("auto_capture", True), apply=True, budget_s=0.5)
        except Exception:
            c_res = {"translated": 0, "processed": 0}
        translated += c_res.get("translated", 0)
        processed += c_res.get("processed", 0)
        self.pool.flush(force=True)
        result = {
            "translated": translated, "processed": processed,
            "applied": self.qt.active_count() + self.cmds.active_count(),
            "elapsed_ms": int((time.time() - started) * 1000),
        }
        settings_mod.log_event("manual apply: %s" % result)
        return result

    def restore_now(self):
        """Explicit '还原英文': restore tracked UI texts and pause the localizer."""
        self.settings["enabled"] = False
        settings_mod.save_settings(self.settings)
        self.qt.clear_queue()
        qt_res = self.qt.restore_all(force=True)
        cmds_res = self.cmds.restore_all(force=True)
        result = {
            "restored": qt_res.get("restored", 0) + cmds_res.get("restored", 0),
            "skipped": qt_res.get("skipped", 0) + cmds_res.get("skipped", 0),
            "errors": qt_res.get("errors", 0) + cmds_res.get("errors", 0),
        }
        settings_mod.log_event("manual restore (paused): %s" % result)
        return result

    def scan_capture_now(self):
        """Traverse current windows read-only to enrich the pending translation pool."""
        if self.app is None:
            return {"new_captured": 0, "pending": len(self.pool.pending(self.store)), "processed": 0}
        res = self.qt.scan_roots_now(None, capture=True, apply=False, budget_s=1.2)
        try:
            c_res = self.cmds.scan_now(capture=True, apply=False, budget_s=0.45)
        except Exception:
            c_res = {"processed": 0}
        self.pool.flush(force=True)
        return {
            "new_captured": res.get("new_captured", 0),
            "pending": len(self.pool.pending(self.store)),
            "processed": res.get("processed", 0) + c_res.get("processed", 0),
        }

    def set_enabled(self, enabled):
        if enabled:
            self.settings["enabled"] = True
            settings_mod.save_settings(self.settings)
            return self.apply_now()
        return self.restore_now()

    def set_auto_start(self, value):
        self.settings["auto_start"] = bool(value)
        settings_mod.save_settings(self.settings)
        settings_mod.log_event("auto_start set to %s" % bool(value))
        return self.settings["auto_start"]

    def set_auto_apply(self, value):
        self.settings["auto_apply"] = bool(value)
        settings_mod.save_settings(self.settings)
        if value and self.settings.get("enabled", True):
            self.apply_now()
        settings_mod.log_event("auto_apply set to %s" % bool(value))
        return self.settings["auto_apply"]

    def set_auto_capture(self, value):
        self.settings["auto_capture"] = bool(value)
        settings_mod.save_settings(self.settings)
        settings_mod.log_event("auto_capture set to %s" % bool(value))
        return self.settings["auto_capture"]

    def set_api_enabled(self, value):
        if value:
            if not (self.settings.get("api_base_url") and self.settings.get("api_key") and self.settings.get("api_model")):
                return False, u"请先填写并保存 API Base URL、API Key 与模型名称。"
        self.settings["api_enabled"] = bool(value)
        settings_mod.save_settings(self.settings)
        settings_mod.log_event("api_enabled set to %s" % bool(value))
        if value:
            self._schedule_ai_if_needed(ignore_cooldown=True)
        return True, u""

    def save_api_config(self, cfg):
        for key in ("api_base_url", "api_key", "api_model", "api_enabled", "api_batch_size", "api_timeout"):
            if key in cfg:
                self.settings[key] = cfg[key]
        self.settings = settings_mod.save_settings(self.settings)
        settings_mod.log_event("API settings saved (model=%s, base_url=%s, api_enabled=%s)" % (
            self.settings.get("api_model"), self.settings.get("api_base_url"), self.settings.get("api_enabled")))
        return self.settings

    def test_api(self, cfg=None):
        if self._test_worker is not None and self._test_worker.is_alive():
            return False
        merged = dict(self.settings)
        merged.update(cfg or {})
        self._test_result = None
        self._test_worker_consumed = False
        self._test_worker = TestConnectionWorker(merged, model=merged.get("api_model"))
        self._test_worker.start()
        return True

    def get_test_result(self):
        if self._test_result is None:
            return None
        return dict(self._test_result)

    def translate_pending_with_ai(self, max_batches=10, force=True):
        if self._ai_worker is not None and self._ai_worker.is_alive():
            return {"started": False, "message": u"已有 AI 翻译任务在运行，请稍候。"}
        if not (self.settings.get("api_key") and self.settings.get("api_base_url") and self.settings.get("api_model")):
            return {"started": False, "message": u"请先在 AI 接口页填写 Base URL、API Key 和模型名称并保存。"}
        batch_size = max(1, int(self.settings.get("api_batch_size", 20)))
        eligible = self.pool.eligible_for_ai(self.store, batch_size * max_batches, retry_seconds=6 * 3600, force=force)
        if not eligible:
            return {"started": False, "message": u"待翻译池中没有可提交的词条。"}
        phrases = [item.get("source") or key for key, item in eligible]
        hints = self._hints_for(phrases)
        self._launch_ai_worker(phrases, hints, trigger="manual", max_batches=max_batches)
        return {"started": True, "message": u"已开始翻译 %d 条待处理词条。" % len(phrases), "count": len(phrases)}

    # ------------------------------------------------------------------ AI workers
    def _hints_for(self, phrases):
        hints = {}
        for p in phrases:
            sugg = self.store.term_suggest(p)
            if sugg.get("exact"):
                hints[p] = sugg.get("translation", "")
            elif sugg.get("hit_text"):
                hints[p] = sugg.get("hit_text", "")
        return hints

    def _launch_ai_worker(self, phrases, hints, trigger="auto", max_batches=2):
        self._ai_worker_consumed = False
        self._ai_last_started = time.time()
        self._ai_worker = TranslateBatchWorker(phrases, dict(self.settings), hints, max_batches=max_batches)
        self._ai_worker.trigger = trigger
        self._ai_status = {
            "state": "running", "message": u"请求中…（%d 条）" % len(phrases),
            "accepted": 0, "processed": 0, "total": len(phrases), "trigger": trigger, "started_at": time.time(),
        }
        self._ai_worker.start()
        settings_mod.log_event("AI worker started (%s, %d phrases)" % (trigger, len(phrases)))

    def _schedule_ai_if_needed(self, ignore_cooldown=False):
        if not self.started or not self.settings.get("enabled", True) or not self.settings.get("auto_apply", True):
            return
        if not self.settings.get("api_enabled", False):
            return
        if not (self.settings.get("api_key") and self.settings.get("api_base_url") and self.settings.get("api_model")):
            return
        if self._ai_worker is not None and self._ai_worker.is_alive():
            return
        now = time.time()
        if not ignore_cooldown and now < self._ai_cooldown_until:
            return
        if not ignore_cooldown and now - self._ai_last_started < 8:
            return
        batch_size = max(1, int(self.settings.get("api_batch_size", 20)))
        eligible = self.pool.eligible_for_ai(self.store, batch_size * 2, retry_seconds=6 * 3600, force=False)
        if not eligible:
            return
        phrases = [item.get("source") or key for key, item in eligible]
        hints = self._hints_for(phrases)
        self._launch_ai_worker(phrases, hints, trigger="auto", max_batches=2)

    def _poll_workers(self):
        # API connection test
        if self._test_worker is not None and self._test_worker.done.is_set() and not self._test_worker_consumed:
            self._test_worker_consumed = True
            self._test_result = {"ok": bool(self._test_worker.ok), "message": self._test_worker.message, "at": time.time()}
            settings_mod.log_event("API connection test: ok=%s, message=%s" % (self._test_result["ok"], self._test_result["message"]))
        # Translation worker
        worker = self._ai_worker
        if worker is None or not worker.done.is_set() or self._ai_worker_consumed:
            return
        self._ai_worker_consumed = True
        model = worker.model
        results = dict(worker.results or {})
        errors = list(worker.errors or [])
        accepted = 0
        rejected = []
        if results:
            accepted, rejected = self.store.add_ai_batch(results, model=model)
            # Remove translated phrases from the pending pool; rejected ones stay.
            for source in results.keys():
                key = protection.normalize_key(source)
                if key in self.store.ai:
                    self.pool.items.pop(key, None)
                    self.pool._dirty = True
            self.pool.flush(force=True)
        # Mark attempts for phrases that were sent but not translated.
        result_keys = set(protection.normalize_key(k) for k in results.keys())
        sent_keys = [protection.normalize_key(p) for p in worker.phrases[:worker.processed or len(worker.phrases)]]
        for p, key in zip(worker.phrases, sent_keys):
            if key not in result_keys:
                self.pool.mark_ai_attempt(p, error=(errors[0][:120] if errors else u"模型未返回有效译文"))
        if errors:
            self._ai_consecutive_failures += 1
            backoff = min(600, 30 * (2 ** min(self._ai_consecutive_failures - 1, 4)))
            self._ai_cooldown_until = time.time() + backoff
        elif accepted:
            self._ai_consecutive_failures = 0
            self._ai_cooldown_until = time.time() + 6
        if accepted:
            state = "done" if not errors else "partial"
            msg = u"完成：采纳 %d 条 AI 建议，已自动应用到当前界面。" % accepted
            if errors:
                msg += u"（部分批次失败：%s）" % errors[0][:100]
            # Apply newly cached AI translations immediately for current UI.
            self.qt.enqueue_roots(None, front=True)
            self._last_sweep_enqueue = time.time()
            try:
                self.qt.process_queue(max_widgets=1800, budget_s=0.1, capture=False, apply=True)
                self.cmds.scan_now(capture=False, apply=True, budget_s=0.3)
            except Exception:
                pass
        else:
            state = "error"
            msg = errors[0] if errors else u"模型没有返回可用译文（空译文/原样返回/占位符不一致均会被丢弃）。"
        self._ai_status = {
            "state": state, "message": msg, "accepted": accepted, "rejected": len(rejected),
            "processed": worker.processed, "total": worker.total, "trigger": worker.trigger,
            "finished_at": time.time(), "errors": errors[:3],
        }
        settings_mod.log_event("AI worker finished: state=%s accepted=%d rejected=%d errors=%s" % (state, accepted, len(rejected), errors[:1]))
        # Leave _ai_worker reference for status? Set to None so new tasks can start.
        self._ai_worker = None

    def ai_status(self):
        st = dict(self._ai_status)
        w = self._ai_worker
        if w is not None and w.is_alive():
            st.update({"state": "running", "processed": w.processed, "total": w.total, "trigger": w.trigger})
            st["message"] = u"请求中…（已处理 %d / %d 条）" % (w.processed, w.total)
        return st

    def ai_running(self):
        return bool(self._ai_worker is not None and self._ai_worker.is_alive())

    # ------------------------------------------------------------------ stats / diagnostics
    def stats(self):
        counts = self.store.counts()
        pending = len(self.pool.pending(self.store))
        applied = self.qt.active_count() + self.cmds.active_count()
        st = {
            "version": self.VERSION,
            "started": self.started,
            "started_by_autostart": self.started_by_autostart,
            "start_time": self.start_time,
            "uptime_sec": int(time.time() - self.start_time) if self.start_time else 0,
            "enabled": bool(self.settings.get("enabled", True)),
            "auto_start": bool(self.settings.get("auto_start", True)),
            "auto_apply": bool(self.settings.get("auto_apply", True)),
            "auto_capture": bool(self.settings.get("auto_capture", True)),
            "api_enabled": bool(self.settings.get("api_enabled", False)),
            "applied": applied,
            "applied_qt": self.qt.active_count(),
            "applied_cmds": self.cmds.active_count(),
            "queue": self.qt.queue_size(),
            "dictionary": counts,
            "pending": pending,
            "initial_scan_done": self.initial_scan_done,
            "initial_scan": dict(self.initial_scan_summary or {}),
            "last_scan_at": self.qt.last_scan_at,
            "last_tick_translated": self._last_tick_translated,
            "last_tick_processed": self._last_tick_processed,
            "ai": self.ai_status(),
            "api_model": self.settings.get("api_model", ""),
            "api_base_url": self.settings.get("api_base_url", ""),
            "has_api_key": bool(self.settings.get("api_key")),
            "data_dir": settings_mod.user_data_dir(),
        }
        return st

    def build_diagnostics_text(self):
        import sys
        st = self.stats()
        try:
            from .install import autostart_status
            hook = autostart_status()
        except Exception as exc:
            hook = {"ok": False, "error": str(exc)}
        counts = st["dictionary"]
        lines = [
            u"========================================",
            u"Maya UI 汉化中心 %s · 诊断报告" % st["version"],
            u"========================================",
            u"生成时间：%s" % time.strftime("%Y-%m-%d %H:%M:%S"),
            u"",
            u"[运行环境]",
            u"Maya：%s" % self._maya_version(),
            u"Python：%s" % sys.version.split()[0],
            u"Qt 绑定：%s / Qt %s" % (compat.QT_BINDING, compat.qt_version()),
            u"Maya 界面语言：%s" % self._maya_ui_language(),
            u"数据目录：%s" % st["data_dir"],
            u"",
            u"[持久化 / 自启动]",
            u"自启动设置 auto_start：%s" % st["auto_start"],
            u"自启动钩子状态：%s" % (u"已就绪" if hook.get("ok") else u"未就绪"),
            u"userSetup 路径：%s" % hook.get("user_setup", u"?"),
            u"引导脚本路径：%s" % hook.get("bootstrap", u"?"),
            u"插件目录：%s" % hook.get("package_root", u"?"),
            u"遗留旧版钩子：%s" % (u"有（建议运行安装器修复）" if hook.get("legacy_found") else u"无"),
            u"本次是否由自启动拉起：%s" % st["started_by_autostart"],
            u"服务启动时间：%s" % (time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st["start_time"])) if st["start_time"] else u"未启动"),
            u"",
            u"[翻译状态]",
            u"本地汉化启用：%s / 自动应用：%s / 自动捕捉：%s" % (st["enabled"], st["auto_apply"], st["auto_capture"]),
            u"当前已汉化控件（可还原记录）：%d（Qt %d + cmds %d）" % (st["applied"], st["applied_qt"], st["applied_cmds"]),
            u"初始全量扫描完成：%s" % st["initial_scan_done"],
            u"启动自动汉化累计：翻译 %d 处（Qt %d + cmds %d），当前记录 %d 处；补扫阶段 %s；队列剩余 %d；待翻译池 %d" % (
                int((st.get("initial_scan") or {}).get("translated_qt", 0)) + int((st.get("initial_scan") or {}).get("translated_cmds", 0)),
                int((st.get("initial_scan") or {}).get("translated_qt", 0)), int((st.get("initial_scan") or {}).get("translated_cmds", 0)),
                int((st.get("initial_scan") or {}).get("applied", 0)), (st.get("initial_scan") or {}).get("catchup_stage", u"-"),
                int((st.get("initial_scan") or {}).get("queue_remaining", 0)), int((st.get("initial_scan") or {}).get("pending_pool", 0))),
            u"扫描队列剩余：%d；上次扫描：%s" % (st["queue"], time.strftime("%H:%M:%S", time.localtime(st["last_scan_at"])) if st["last_scan_at"] else u"-"),
            u"",
            u"[词库统计]",
            u"内置术语库：%d 条（可翻译 %d，保留原文 %d）" % (counts["base"], counts["base_translatable"], counts["protected"]),
            u"我的词库：%d 条；AI 暂存：%d 条；待翻译池：%d 条" % (counts["user"], counts["ai"], st["pending"]),
            u"词库版本：%s" % counts["version"],
            u"",
            u"[AI 接口]",
            u"已启用：%s；模型：%s；Base URL：%s；API Key：%s" % (
                st["api_enabled"], st["api_model"], st["api_base_url"], u"已填写" if st["has_api_key"] else u"未填写"),
            u"最近状态：%s" % st["ai"].get("message", u""),
            u"",
            u"[最近日志]",
        ]
        lines.append(settings_mod.read_log_tail(40) or u"（暂无日志）")
        return u"\n".join(lines)

    def _maya_version(self):
        try:
            import maya.cmds as cmds
            return "%s (API %s)" % (cmds.about(v=True), cmds.about(apiVersion=True))
        except Exception:
            return "?"