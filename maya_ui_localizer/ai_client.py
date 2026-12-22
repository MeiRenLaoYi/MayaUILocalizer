# -*- coding: utf-8 -*-
"""OpenAI-compatible Chat Completions client and background workers."""
from __future__ import print_function

import json
import re
import socket
import threading
import time

try:
    from urllib.request import Request, urlopen
    from urllib.error import HTTPError, URLError
except ImportError:  # pragma: no cover
    from urllib2 import Request, urlopen, HTTPError, URLError  # type: ignore

from .prompt import API_SYSTEM_PROMPT, api_user_prompt
from .store import validate_translation


class APIError(Exception):
    pass


def _friendly_http_error(exc):
    code = getattr(exc, "code", None)
    detail = ""
    try:
        raw = exc.read().decode("utf-8", "replace")
        data = json.loads(raw)
        err = data.get("error") if isinstance(data, dict) else None
        if isinstance(err, dict):
            detail = err.get("message") or err.get("code") or ""
        elif isinstance(err, str):
            detail = err
        elif isinstance(data, dict) and data.get("message"):
            detail = data.get("message")
        if not detail:
            detail = raw[:300]
    except Exception:
        detail = protection_text(getattr(exc, "reason", ""))
    if code == 401:
        msg = u"API Key 无效或未授权（401）"
    elif code == 403:
        msg = u"接口拒绝访问（403），请检查模型权限或余额"
    elif code == 404:
        msg = u"接口地址或模型名称不存在（404），请检查 Base URL 与模型名"
    elif code == 429:
        msg = u"请求过于频繁或额度不足（429），请稍后重试"
    elif code and code >= 500:
        msg = u"翻译服务暂时不可用（%s）" % code
    else:
        msg = u"请求失败（%s）" % (code or u"未知错误")
    if detail:
        msg += u"：" + detail[:220]
    return msg


def protection_text(value):
    try:
        return str(value)
    except Exception:
        return u""


class OpenAICompatibleClient(object):
    """Small OpenAI Chat Completions compatible client. Call from a worker thread."""

    def __init__(self, base_url, api_key, model, timeout=45):
        self.base_url = (base_url or "").strip().rstrip("/")
        self.api_key = (api_key or "").strip()
        self.model = (model or "").strip()
        try:
            self.timeout = max(10, min(180, int(timeout or 45)))
        except Exception:
            self.timeout = 45

    def endpoint(self):
        url = self.base_url
        if not url:
            raise APIError(u"请先填写 API Base URL。")
        low = url.lower()
        if low.endswith("/chat/completions"):
            return url
        return url + "/chat/completions"

    def _post(self, payload):
        if not self.api_key:
            raise APIError(u"请先填写 API Key。")
        if not self.model:
            raise APIError(u"请先填写模型名称。")
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = Request(self.endpoint(), data=body, headers={
            "Authorization": "Bearer " + self.api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "MayaUILocalizer/5.0",
        })
        try:
            resp = urlopen(req, timeout=self.timeout)
            raw = resp.read().decode("utf-8", "replace")
        except HTTPError as exc:
            raise APIError(_friendly_http_error(exc))
        except (socket.timeout, TimeoutError):
            raise APIError(u"请求超时（%ss），请检查网络或换用更快的接口/模型。" % self.timeout)
        except URLError as exc:
            reason = getattr(exc, "reason", exc)
            raise APIError(u"无法连接翻译接口：%s" % protection_text(reason)[:220])
        except Exception as exc:
            raise APIError(u"请求异常：%s" % protection_text(exc)[:220])
        try:
            data = json.loads(raw)
        except Exception:
            raise APIError(u"接口返回的不是 JSON：%s" % raw[:160])
        if isinstance(data, dict) and data.get("error") and not data.get("choices"):
            err = data.get("error")
            raise APIError(u"接口返回错误：%s" % (err.get("message") if isinstance(err, dict) else err))
        try:
            content = data["choices"][0]["message"]["content"]
            if isinstance(content, list):
                # Some providers return content parts.
                content = "".join([p.get("text", "") if isinstance(p, dict) else str(p) for p in content])
            return protection_text(content)
        except Exception:
            raise APIError(u"接口响应缺少 choices[0].message.content。")

    def translate_batch(self, phrases, term_hints=None):
        phrases = [protection_text(p).strip() for p in phrases if protection_text(p).strip()]
        if not phrases:
            return {}
        payload = {
            "model": self.model,
            "temperature": 0.1,
            "messages": [
                {"role": "system", "content": API_SYSTEM_PROMPT},
                {"role": "user", "content": api_user_prompt(phrases, term_hints or {})},
            ],
        }
        content = self._post(payload)
        result = parse_json_object(content)
        by_norm = {}
        for k in phrases:
            by_norm[norm_lookup(k)] = k
        clean = {}
        seen = set()
        for raw_key, raw_val in result.items():
            k = protection_text(raw_key).strip()
            v = protection_text(raw_val).strip()
            if not k or not v:
                continue
            canonical = k if k in phrases else by_norm.get(norm_lookup(k))
            if canonical is None:
                continue
            if canonical in seen:
                continue
            ok, _reason = validate_translation(canonical, v)
            if not ok:
                continue
            clean[canonical] = v
            seen.add(canonical)
        return clean

    def test_connection(self):
        started = time.time()
        payload = {
            "model": self.model,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": u"你是一个连接测试助手，只回复用户要求的简短内容。"},
                {"role": "user", "content": u"只回复：OK"},
            ],
        }
        content = self._post(payload).strip().replace("\n", " ")
        elapsed = time.time() - started
        return True, u"连接成功：%s（耗时 %.2fs，返回：%s）" % (self.model, elapsed, content[:40] or u"空")


def norm_lookup(text):
    text = protection_text(text).replace(u"\u2026", "...").replace(u"\u3000", " ")
    text = text.replace("\t", " ")
    text = re.sub(r"(?<!\s)&(?!\s)", "", text)
    text = re.sub(r"\s+", " ", text.strip())
    if len(text) > 2 and text.endswith(":") and "+" not in text and "/" not in text:
        text = text[:-1].rstrip()
    return text.lower()


def parse_json_object(content):
    text = (content or u"").strip()
    text = re.sub(r"^\s*```(?:json)?\s*", "", text, flags=re.I)
    text = re.sub(r"\s*```\s*$", "", text)
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
        raise APIError(u"模型返回的 JSON 不是对象。")
    except APIError:
        raise
    except Exception:
        pass
    # Try to locate the outermost JSON object (models sometimes add a short preamble).
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        try:
            data = json.loads(text[start:end + 1])
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    raise APIError(u"模型返回内容不是合法 JSON：%s" % text[:160].replace(u"\n", " "))


class TranslateBatchWorker(threading.Thread):
    """Translates a list of phrases in several API batches without touching Qt."""

    def __init__(self, phrases, cfg, term_hints=None, max_batches=10, model=None):
        threading.Thread.__init__(self, name="MayaUILocalizer-AI")
        self.daemon = True
        self.phrases = list(phrases)
        self.cfg = dict(cfg or {})
        self.term_hints = dict(term_hints or {})
        self.max_batches = max(1, int(max_batches))
        self.model = model or self.cfg.get("api_model") or ""
        self.results = {}
        self.errors = []
        self.status = "running"
        self.done = threading.Event()
        self.processed = 0
        self.total = len(self.phrases)
        self.started_at = time.time()
        self.finished_at = 0.0
        self.trigger = "manual"

    def run(self):
        try:
            client = OpenAICompatibleClient(
                self.cfg.get("api_base_url"), self.cfg.get("api_key"), self.model,
                timeout=self.cfg.get("api_timeout", 45),
            )
            batch_size = max(1, min(40, int(self.cfg.get("api_batch_size", 20) or 20)))
            batches = [self.phrases[i:i + batch_size] for i in range(0, len(self.phrases), batch_size)]
            batches = batches[:self.max_batches]
            fatal = False
            for bi, batch in enumerate(batches):
                hints = dict((p, self.term_hints.get(p, "")) for p in batch if self.term_hints.get(p))
                try:
                    clean = client.translate_batch(batch, hints)
                    self.results.update(clean)
                    self.processed += len(batch)
                except APIError as exc:
                    self.errors.append(protection_text(exc))
                    # Auth/config errors will fail every batch; stop early.
                    msg = protection_text(exc)
                    if any(code in msg for code in ("401", "403", "404", "API Key", "Base URL", "模型名称")):
                        fatal = True
                        break
                    if bi == 0 and len(batches) > 1:
                        # Keep trying the next batch once in case of a transient single-batch issue.
                        continue
                except Exception as exc:
                    self.errors.append(protection_text(exc)[:220])
            self.status = "error" if (not self.results and self.errors) else "done"
            if fatal and not self.results:
                self.status = "error"
        except Exception as exc:
            self.errors.append(protection_text(exc)[:220])
            self.status = "error"
        finally:
            self.finished_at = time.time()
            self.done.set()


class TestConnectionWorker(threading.Thread):
    def __init__(self, cfg, model=None):
        threading.Thread.__init__(self, name="MayaUILocalizer-APITest")
        self.daemon = True
        self.cfg = dict(cfg or {})
        self.model = model or self.cfg.get("api_model") or ""
        self.ok = False
        self.message = u""
        self.done = threading.Event()
        self.finished = False

    def run(self):
        try:
            client = OpenAICompatibleClient(
                self.cfg.get("api_base_url"), self.cfg.get("api_key"), self.model,
                timeout=self.cfg.get("api_timeout", 45),
            )
            self.ok, self.message = client.test_connection()
        except Exception as exc:
            self.ok = False
            self.message = protection_text(exc)[:260]
        finally:
            self.finished = True
            self.done.set()