# -*- coding: utf-8 -*-
"""Heuristics that keep scanning/capture clean and safe."""
from __future__ import print_function

import re

try:
    from . import compat
except Exception:  # standalone import in tests
    import compat  # type: ignore

# Names / identifiers that must never be sent to a translator.
DYNAMIC_PROTECTED_PATTERNS = [
    r"^ai[A-Z][A-Za-z0-9_]*$",        # aiStandardSurface, aiAdd, aiAreaLight...
    r"^VRay[A-Za-z0-9_]*$",           # VRayMtl, VRayLightDome...
    r"^vray[A-Z][A-Za-z0-9_]*$",
    r"^Redshift[A-Z][A-Za-z0-9_]*$",  # RedshiftMaterial...
    r"^rs[A-Z][A-Za-z0-9_]*$",
    r"^XGen[A-Z][A-Za-z0-9_]*$",
    r"^Maya[A-Z][A-Za-z0-9_]*$",      # Maya internal widget / command names
    r"^Q[A-Z][A-Za-z0-9_]+$",
    r"^rig[A-Z][A-Za-z0-9_]*$",
    r"^mtoa[A-Za-z0-9_]*$",
    r"^vray[A-Za-z0-9_]+Mtl$",
]
_DYNAMIC_PROTECTED_RE = [re.compile(p) for p in DYNAMIC_PROTECTED_PATTERNS]

# Internal / non-UI phrases seen in Maya widget dumps.
NOISE_PATTERNS = [
    r"^hotbox (center|east|west|north|south) \d+$",
    r"^ufe (start|end)$",
    r"^modelpanel[a-z0-9]+$",
    r"^ae[a-z0-9]+(callback|layout|flow|scroll|button|btn|field|menu|panel|group|form|frame|dialog|item|tab|widget|window|option|parent|header|row|column|slider|check|radio|separator)$",
    r"^framelayout\d+ header$",
    r"^menuItem\d+$",
    r"^poly[a-z0-9]*(item|option|dialogitem)\d*$",
    r"^[a-z0-9]+(item|option|dialogitem|callback|btn|button|layout|field|icon|group|optionmenu|groupbox)$",
    r"^(lmb|mmb|rmb|shift\+lmb|shift\+mmb|shift\+rmb|ctrl\+lmb|ctrl\+mmb|ctrl\+rmb|ctrl\+shift\+lmb|ctrl\+shift\+mmb|ctrl\+shift\+rmb|tab\+lmb|tab\+mmb|tab\+rmb):?$",
    r"^(backspace/del|lmb / mmb):$",
    r"^\d+(\.\d+)?\s*(fps|df|mm|cm|m|px|%|s|ms)$",
    r"^\d+(\.\d+)?\s*x\s*\d+(\.\d+)?$",
    r"^[xyzwv]\s*[:=]?$",
    r"^-[xyz]$",
    r"^\(.*\)$",
    r"^(fps|df|frame|frames)$",
    r"^[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*$",  # attribute paths
    r"^[a-z][a-z0-9_]*_[a-z0-9_]+$",       # internal snake_case ids
    r"^(.*?)[_:]{2,}(.*?)$",
]
_NOISE_RE = [re.compile(p) for p in NOISE_PATTERNS]

CODE_RE = re.compile(r"(\{\}|[{};=<>|`]|==|!=|<=|>=|\+=|-=|\*=|/=|\b(lambda|def|return|import|eval|exec|cmds|maya\.cmds|mel\.eval)\b)")
PATH_RE = re.compile(r"(?:[A-Za-z]:[\\/]|\\\\|/[\w.-]+/[\w.-]+|~[\\/])")
FILE_RE = re.compile(r"^[\w .-]+\.(?:ma|mb|py|pyc|mel|json|txt|csv|xlsx|png|jpg|jpeg|exr|hdr|tif|tiff|tga|psd|ass|tx|abc|usd|usda|usdc|fbx|obj|vdb|mov|mp4|avi)$", re.I)
URL_RE = re.compile(r"^(https?|ftp|file)://", re.I)
HEX_RE = re.compile(r"^(0x[0-9a-fA-F]+|[0-9a-fA-F]{16,})$")
HOTKEY_RE = re.compile(r"^(ctrl|alt|shift|cmd|win)(\s*\+\s*(ctrl|alt|shift|cmd|win|[a-z0-9]))+$", re.I)
TECH_TOKEN_RE = re.compile(r"^(?:%[-+0-9.#]*[sdifgeExXo]|\{[A-Za-z0-9_!:.\[\]]+\}|\$\{[^}]+\})$")

SINGLE_WORD_LOWER_SUFFIXES = (
    "callback", "btn", "button", "layout", "field", "icon", "group", "optionmenu", "groupbox",
    "menu", "panel", "item", "tab", "bar", "slider", "radio", "checkbox", "separator",
    "widget", "frame", "dialog", "window", "option", "value", "attr", "attribute", "node",
)

SINGLE_WORD_ALLOWLIST = set("""
about abort add advanced arc average bake baking bifrost border cancel check clear close collapse
connect continue continuous copy create cut debug delete detailed disable disabled display edit
enable enabled errors even export file filter flow flush freeze grab import info insert inflate
ipr keep length lights licensing log loop manager material mesh mid mirror mute noise normalize
off opacity options paint parameters patches physical point preferences preset proxy redo refresh
remove rename render replace reset restore ring round samples scale search select selection
settings shader shaders show smooth sort spread standin support symmetry tabs tension texture
textures tools trace transform tutorials undo unset update utilities version view visibility
volume warning warnings width wireframe xgen
""".split())


def normalize_text(value):
    if value is None:
        return u""
    if isinstance(value, str):
        return value
    try:
        return str(value)
    except Exception:
        return u""


def has_cjk(text):
    return bool(text and re.search(u"[\u3400-\u9fff]", text))


def has_english(text):
    return bool(text and re.search(r"[A-Za-z]", text))


def normalize_key(text):
    text = normalize_text(text).replace(u"\u2026", "...").replace(u"\u3000", " ")
    text = text.split("\t", 1)[0]
    text = re.sub(r"(?<!\s)&(?!\s)", "", text)
    text = re.sub(r"\s+", " ", text.strip())
    if len(text) > 2 and text.endswith(":") and "+" not in text and "/" not in text:
        text = text[:-1].rstrip()
    return text.lower()


def is_dynamic_protected(raw):
    s = normalize_text(raw).strip()
    for rx in _DYNAMIC_PROTECTED_RE:
        if rx.match(s):
            return True
    return False


def looks_like_ui_text(raw, key=None):
    raw = normalize_text(raw).strip()
    if not raw or len(raw) < 2 or len(raw) > 80:
        return False
    if u"\n" in raw or u"\r" in raw:
        return False
    if not has_english(raw) or has_cjk(raw):
        return False
    if len(raw.split()) > 8:
        return False
    if CODE_RE.search(raw) or PATH_RE.search(raw) or URL_RE.match(raw) or FILE_RE.match(raw) or HEX_RE.match(raw):
        return False
    if HOTKEY_RE.match(raw):
        return False
    if raw.startswith("<") and raw.endswith(">"):
        return False
    if is_dynamic_protected(raw):
        return False
    key = normalize_key(raw) if key is None else key
    if not key or len(key) < 2 or key in ("ok",):
        return False
    if re.fullmatch(r"[\d\s.,;:/\\\-_+*#%()\[\]{}]+", key):
        return False
    for rx in _NOISE_RE:
        if rx.match(key) or rx.match(raw):
            return False
    words = re.findall(r"[A-Za-z0-9_']+", raw)
    if not words:
        return False
    # Single token: strict rules to keep internal identifiers out of the pool.
    if len(words) == 1:
        token = words[0]
        if len(token) < 2 or len(token) > 24:
            return False
        if "_" in token:
            return False
        if token.islower():
            if token in SINGLE_WORD_ALLOWLIST:
                return len(token) >= 3
            # Internal camelCase must be rejected before the lowercase test.
            if re.search(r"[a-z][A-Z]", token):
                return False
            if any(token.endswith(suf) for suf in SINGLE_WORD_LOWER_SUFFIXES):
                return False
            if len(token) > 11:
                return False
            # Most UI single words are capitalised; lowercase ones are usually ids.
            return raw[:1].isupper()
        # Token with uppercase: reject camelCase internal ids (e.g. aeAddOrEditNotesFlow, ikHandle)
        if re.search(r"[a-z][A-Z]", token):
            # Allow common title-style single tokens? Real UI camelCase words are rare.
            return False
        if not raw[0].isupper() and not raw.isupper():
            return False
        # Short all-caps tokens (XY, YZ, ZX, AO, ...) are axis/internals or abbreviations; skip capture.
        if token.isupper() and len(token) <= 3:
            return False
        if any(token.lower().endswith(suf) for suf in ("callback", "btn", "layout")):
            return False
        return True
    # Multi-word phrases: reject if they look like identifiers or code-ish.
    if re.match(r"^[a-z0-9]+(?:[A-Z][a-z0-9]+){1,}$", raw.replace(" ", "")) and " " not in raw:
        return False
    # Require at least one real word of >=2 letters (ignores "X:" labels).
    if not any(len(w) >= 2 and re.search(r"[A-Za-z]", w) for w in words):
        return False
    # Phrases containing long internal tokens (>=18 chars mixed lower/upper) are noise.
    if any(len(w) >= 18 and re.search(r"[a-z]", w) and re.search(r"[A-Z]", w) for w in words):
        return False
    return True


PLUGIN_GUESS_RULES = [
    ("V-Ray", ("v-ray", "vray", "vfb", "v_ray")),
    ("Redshift", ("redshift",)),
    ("Arnold", ("arnold", "renderview", "tx manager", "ai visual", "mtoa")),
    ("Bifrost", ("bifrost",)),
    ("XGen", ("xgen", "groom")),
    ("Flow", ("flow render", "job monitor", "texture baking", "turntable job")),
    ("Chaos", ("chaos", "vantage", "cosmos", "veras")),
    ("Substance", ("substance",)),
    ("MASH", ("mash",)),
    ("USD", ("usd",)),
    ("Maya", ("maya",)),
]


def guess_plugin(*parts):
    hay = " ".join([normalize_text(p) for p in parts if p]).lower()
    for name, needles in PLUGIN_GUESS_RULES:
        for needle in needles:
            if needle in hay:
                return name
    return "Maya"


def domain_for_plugin(plugin, key=""):
    k = normalize_text(key).lower()
    if plugin in ("V-Ray", "Arnold", "Redshift", "Chaos"):
        if any(w in k for w in ("light", "shadow", "sun", "sky", "dome", "portal", "ies", "vfb", "render", "bake", "camera", "aov")):
            return u"灯光渲染"
        return u"材质"
    if plugin == "XGen":
        return u"毛发"
    if plugin == "Bifrost":
        return u"动力学"
    if plugin == "Flow":
        return u"流程"
    if any(w in k for w in ("light", "render", "camera", "shadow", "aov")):
        return u"灯光渲染"
    if any(w in k for w in ("shader", "material", "texture", "roughness", "metalness", "albedo", "color")):
        return u"材质"
    if any(w in k for w in ("rig", "joint", "skin", "ik ", "fk ", "constraint", "deformer")):
        return u"绑定"
    if any(w in k for w in ("key", "anim", "tangent", "frame", "timeline", "playblast")):
        return u"动画"
    if any(w in k for w in ("uv", "texture coordinate", "texel")):
        return u"UV"
    if any(w in k for w in ("poly", "mesh", "vertex", "edge", "face", "extrude", "bevel", "bridge")):
        return u"建模"
    return u"界面"


def is_own_widget(widget):
    """Our manager UI and its dialogs must never be scanned."""
    try:
        cur = widget
        for _ in range(10):
            if cur is None:
                break
            name = cur.objectName() if hasattr(cur, "objectName") else ""
            if name and (name.startswith("MayaUILocalizer") or name.startswith("myl")):
                return True
            try:
                if cur.property("mylOwn"):
                    return True
            except Exception:
                pass
            title = cur.windowTitle() if hasattr(cur, "windowTitle") else ""
            if title and (u"Maya UI 汉化中心" in title or u"Maya UI Localizer" in title):
                return True
            cur = cur.parent() if hasattr(cur, "parent") else None
    except Exception:
        pass
    return False


def is_blocked_window(widget):
    """Script editor / console windows are read-only for the localizer."""
    try:
        top = widget.window() if hasattr(widget, "window") else widget
    except Exception:
        top = widget
    if top is None:
        return False
    pieces = []
    try:
        pieces.append(top.objectName() or "")
        pieces.append(top.windowTitle() or "")
        pieces.append(top.__class__.__name__ or "")
    except Exception:
        pass
    joined = " ".join(pieces).lower()
    for needle in ("scripteditor", "script editor", u"脚本编辑器", "python console", "mel console", "listener"):
        if needle in joined:
            return True
    return False


def is_editable_model_index(model, index, QtCore_module=None):
    try:
        flags = model.flags(index)
        editable = getattr(QtCore_module.Qt, "ItemIsEditable", None)
        if editable is None:
            editable = getattr(QtCore_module.Qt.ItemFlag, "ItemIsEditable", None)
        if editable is not None and (flags & editable):
            return True
    except Exception:
        pass
    return False