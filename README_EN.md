# Maya UI Localizer v5.0.0（MayaUILocalizer）

[English](README_EN.md) | [简体中文](README.md)

![Maya 2027.3+](https://img.shields.io/badge/Maya-2027.3%2B-37a779?style=flat-square)
![Python 3.13](https://img.shields.io/badge/Python-3.13-3776AB?style=flat-square&logo=python&logoColor=white)
![PySide6](https://img.shields.io/badge/PySide6-6.8-41CD52?style=flat-square&logo=qt&logoColor=white)
![License MIT](https://img.shields.io/badge/License-MIT-yellow?style=flat-square)
[![Release](https://img.shields.io/github/v/release/MeiRenLaoYi/MayaUILocalizer?style=flat-square&color=blue)](https://github.com/MeiRenLaoYi/MayaUILocalizer/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/MeiRenLaoYi/MayaUILocalizer/total?style=flat-square&color=brightgreen)](https://github.com/MeiRenLaoYi/MayaUILocalizer/releases)
[![CI](https://github.com/MeiRenLaoYi/MayaUILocalizer/actions/workflows/ci.yml/badge.svg)](https://github.com/MeiRenLaoYi/MayaUILocalizer/actions/workflows/ci.yml)

> [⬇ Download v5.0.0 release](https://github.com/MeiRenLaoYi/MayaUILocalizer/releases/latest) · Unzip and drag `install_to_maya.py` into Maya to install.

A persistent UI localization toolkit for **Maya 2027.3 and above**. Install once and Maya automatically applies Chinese UI translations on every launch. It captures new windows and menus on the fly, ships with a curated VFX/animation terminology database, supports an offline CSV / Excel translation workflow with generated System Prompts, and integrates with any OpenAI-compatible API.

![Overview](docs/screenshots/01_总览_自启动生效.png)

> The full illustrated guide and design documents are currently in Simplified Chinese. This English README covers installation, core concepts and daily usage.

## Highlights

- **Install once, keep translations after restart**: persistent dictionary + `userSetup.py` auto-start hook + background service + startup catch-up scans.
- **Automatic capture & translation**: listens to `Show` / `WindowTitleChange` events with a lightweight periodic scan queue; catches late-loaded UIs from Arnold, V-Ray, Redshift, Bifrost, Chaos, Flow and more.
- **Curated terminology database**: 1,657 structured entries (1,544 translatable + 113 protected terms) with domain, plugin, notes, priority and protection flags.
- **Safe by design**: never touches Maya's installation files or scene data; skips Script Editor / console and its own window; never modifies editable text fields or editable table cells.
- **One-click restore**: restores only the widgets changed in the current session and pauses auto-localization; dictionary and settings remain intact.
- **Offline translation workflow**: exports 10-column CSV / Excel worksheets with context columns, pre-fills exact term hits and generates a tailored `*.system_prompt.txt`; importing only updates valid translations while empty rows stay in the pending pool.
- **OpenAI-compatible API**: works with any `/chat/completions` compatible endpoint; responses are quality-checked and stored in a separate "AI staging" layer for manual review.
- **Zero third-party dependencies**: no requests / openpyxl / Pillow required; XLSX is handled by a built-in minimal OOXML module.

## Screenshots

| Overview | Dictionary Manager |
|---|---|
| ![](docs/screenshots/01_总览_自启动生效.png) | ![](docs/screenshots/02_词典管理.png) |

| Offline Workflow | AI Endpoint |
|---|---|
| ![](docs/screenshots/03_离线翻译工作流.png) | ![](docs/screenshots/04_AI接口.png) |

![Diagnostics](docs/screenshots/05_诊断与维护.png)

## How it works

```text
Install install_to_maya.py
  ├─ Copy plugin to Documents/maya/scripts/MayaUILocalizer
  ├─ Write bootstrap maya_ui_localizer_bootstrap.py
  ├─ Add auto-start block to Documents/maya/scripts/userSetup.py
  └─ Create the "MayaUILocalizer / 汉化中心" shelf

Every Maya launch
  userSetup.py → bootstrap → executeDeferred(schedule_autostart)
    → LocalizerService.start(autostart=True)
    → Load persistent dictionary & settings
    → Immediate full scan + catch-up scans at 3 / 6 / 10 / 16 / 25 s
    → Event filter + periodic queue: translate new windows and capture new terms
```

Dictionary priority: **My Dictionary > Built-in Glossary > AI Staging**. Unknown strings are never guessed; they are collected into the pending pool. Only UI widget text is replaced — object names, node names and scene data are untouched.

## Installation

1. Download or clone this repository (keep the folder structure intact).
2. Open Maya and drag **`install_to_maya.py`** from the repository root into the Maya viewport, or run it in Maya's Script Editor (Python):

```python
exec(open(r"<repo-or-unzipped-path>/install_to_maya.py", encoding="utf-8").read())
```

3. The installer copies the plugin, writes the auto-start hook, creates the shelf and immediately starts the service and opens the manager. Future Maya launches apply translations automatically.

You can open the manager at any time from Maya's Script Editor:

```python
import maya_ui_localizer
maya_ui_localizer.show()
```

## Quick usage

| Task | Action |
|---|---|
| Daily use | Do nothing — launching Maya localizes the UI automatically and keeps capturing new windows |
| Refresh current UI | Overview → Localize current UI now |
| Temporarily restore English | Overview → Restore English (pause) |
| Fix / add a term | Dictionary Manager → search or add an entry → Save (goes to My Dictionary and applies immediately) |
| Zero-token new term translation | Offline Workflow → scan & capture → export Excel/CSV + System Prompt → translate with external AI → import the returned table |
| Connect an AI model | AI Endpoint → enter Base URL / API Key / model → Save → Test connection → enable auto translation or translate pending items |
| Troubleshooting | Diagnostics / About → generate report; use Repair / reinstall auto-start if needed |

### Offline worksheet columns

`id, source, translation, context_plugin, context_window, context_widget, context_type, domain, term_hit, notes`

Only rows with a non-empty, valid `translation` (contains Chinese, not identical to the source, placeholders preserved) are imported; all other rows remain in the pending pool for the next export.

## Data directory

User data lives in `Documents/maya/MayaUILocalizer` and survives plugin upgrades/reinstalls:

| Path | Purpose |
|---|---|
| `Documents/maya/scripts/MayaUILocalizer/` | Installed plugin |
| `Documents/maya/scripts/maya_ui_localizer_bootstrap.py` | Startup bootstrap |
| `Documents/maya/scripts/userSetup.py` | Auto-start entry (marked block) |
| `Documents/maya/MayaUILocalizer/config.json` | Settings (includes local API config) |
| `Documents/maya/MayaUILocalizer/user_words.json` | My Dictionary |
| `Documents/maya/MayaUILocalizer/ai_words.json` | AI Staging (pending review) |
| `Documents/maya/MayaUILocalizer/unknown_pool.json` | Pending pool (with context & frequency) |
| `Documents/maya/MayaUILocalizer/exports/` | Offline worksheets & System Prompts |
| `Documents/maya/MayaUILocalizer/backups/` | Pre-install / pre-import backups |
| `Documents/maya/MayaUILocalizer/logs/runtime.log` | Runtime log |

## Compatibility & notes

- **Tested on**: Maya 2027.3 (Windows, Python 3.13.9, PySide6 6.8.3 / Qt 6.8.3, UI language zh_CN).
- **Target**: Maya 2027.3 and above (PySide6 / Qt6 path; a PySide2 compatibility branch is kept in `compat.py`).
- Third-party plugins using fully custom-painted widgets (not standard Qt text widgets / cmds labels) may not be captured and need a dedicated adapter.
- AI translations are review candidates; please verify domain-critical terms before adopting them into My Dictionary.
- If Maya starts on the Home screen, the background service starts immediately and finishes localization through catch-up / periodic scans once the workspace is shown.

## Uninstall

Drag `uninstall_from_maya.py` into the Maya viewport or run:

```python
exec(open(r"<repo-or-unzipped-path>/uninstall_from_maya.py", encoding="utf-8").read())
```

This removes the auto-start hook, bootstrap, shelf and plugin package while keeping `Documents/maya/MayaUILocalizer` data. Restart Maya after uninstalling.

## Documentation

- [术语库设计与质量评估报告（中文）](docs/术语库设计与质量评估报告.md)
- [架构与持久化说明（中文，含 Schema、Prompt）](docs/架构与持久化说明.md)
- [Maya 2027.3 测试报告（中文）](docs/测试报告.md)
- [更新日志（中文）](docs/更新日志.md)

## Feedback & contributing

Please use GitHub Issues for bug reports, term suggestions and plugin adapter requests. For term suggestions, include the English source, where it appears (plugin / window / widget), the suggested translation and any reference.

If this project helps you, please consider giving it a **⭐ Star** or sharing it with Maya / Arnold / V-Ray users.

## License

[MIT](LICENSE) © 2026 MeiRenLaoYi
