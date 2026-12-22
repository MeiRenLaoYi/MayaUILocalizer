# Maya UI 汉化中心 v5.0.0（MayaUILocalizer）

[简体中文](README.md) | [English](README_EN.md)

![Maya 2027.3+](https://img.shields.io/badge/Maya-2027.3%2B-37a779?style=flat-square)
![Python 3.13](https://img.shields.io/badge/Python-3.13-3776AB?style=flat-square&logo=python&logoColor=white)
![PySide6](https://img.shields.io/badge/PySide6-6.8-41CD52?style=flat-square&logo=qt&logoColor=white)
![License MIT](https://img.shields.io/badge/License-MIT-yellow?style=flat-square)
[![Release](https://img.shields.io/github/v/release/MeiRenLaoYi/MayaUILocalizer?style=flat-square&color=blue)](https://github.com/MeiRenLaoYi/MayaUILocalizer/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/MeiRenLaoYi/MayaUILocalizer/total?style=flat-square&color=brightgreen)](https://github.com/MeiRenLaoYi/MayaUILocalizer/releases)
[![CI](https://github.com/MeiRenLaoYi/MayaUILocalizer/actions/workflows/ci.yml/badge.svg)](https://github.com/MeiRenLaoYi/MayaUILocalizer/actions/workflows/ci.yml)

> [⬇ 下载 v5.0.0 发布包](https://github.com/MeiRenLaoYi/MayaUILocalizer/releases/latest) · 解压后把 `install_to_maya.py` 拖进 Maya 即可安装

一款面向 **Maya 2027.3 及以上版本** 的持久化界面汉化工具：安装一次，之后每次启动 Maya 自动生效。自动捕捉新窗口与菜单、内置专业影视后期术语库、支持离线 CSV / Excel 翻译工作流与 OpenAI 兼容 API 辅助翻译。

![总览](docs/screenshots/01_总览_自启动生效.png)

---

## 图文导览

### 1. 总览：安装即生效，重启自动汉化

打开 Shelf 的 **MayaUILocalizer → 汉化中心**，总览页集中展示当前状态：

- **立即汉化当前界面** / **还原英文（暂停）** / **扫描并捕捉新词条**
- 四个自动运行开关：随 Maya 自动启动、自动应用本地词库、自动捕捉新词条、自动翻译新词条（API）
- 词库数量、待翻译池、已汉化控件数量
- 持久化状态：`userSetup.py` 自启动钩子、引导脚本、插件目录，以及“本次会话是否由 Maya 自启动拉起”
- 实时运行日志

> 管理器窗口只是后台服务的前端：关闭窗口不会撤销汉化；点击“还原英文”才会恢复并暂停。

### 2. 词典管理：可查、可改、可扩展

![词典管理](docs/screenshots/02_词典管理.png)

- 合并展示 **我的词库 / 内置术语库 / AI 暂存** 三层词条
- 支持按来源、领域、插件筛选和关键词搜索
- 选中词条即可编辑译文、领域、备注；保存写入“我的词库”并立即应用到当前界面
- 支持导入 / 导出词库（CSV / XLSX / JSON），自动保留最近 12 份备份
- AI 译文先进入“AI 暂存”，在这里审核后“采纳为我的词条”

### 3. 离线翻译：零 Token 的表格化工作流

![离线翻译工作流](docs/screenshots/03_离线翻译工作流.png)

1. 扫描并捕捉当前界面中未翻译的英文词条；
2. 导出 **Excel (.xlsx)** 或 **CSV**，同目录自动生成专属 `*.system_prompt.txt`；
3. 把表格和 System Prompt 交给任意外部 AI 翻译；
4. 导入 AI 返回的表格：只更新有译文且合法的词条，空译文 / 原样英文 / 占位符不一致的条目留在“待翻译池”，供下一次继续导出。

导出表固定 10 列：`id, source, translation, context_plugin, context_window, context_widget, context_type, domain, term_hit, notes`。命中内置术语的行会预填译文，`term_hit` 给出提示，Excel 中黄色高亮。

### 4. AI 接口：接入任意 OpenAI 兼容模型

![AI 接口](docs/screenshots/04_AI接口.png)

- 填写 Base URL、API Key、模型名称，一键测试连接
- 可开启“启用 API 自动翻译”，或点击“立即翻译待处理词条”
- 后台线程请求，不阻塞 Maya；自动模式每次最多 2 批，手动最多 10 批，失败指数退避
- 译文经过占位符、非空、含中文、非原样英文等质量校验，只进入独立的“AI 暂存”
- API Key 仅保存在本机 `Documents/maya/MayaUILocalizer/config.json`，不写入日志、导出表或场景

### 5. 诊断与维护：自启动修复、报告、卸载

![诊断与维护](docs/screenshots/05_诊断与维护.png)

- 一键生成 / 复制 / 保存诊断报告（运行环境、自启动状态、词库统计、初始扫描、最近日志）
- “修复 / 重装自启动”：重写 `userSetup.py` 钩子、引导脚本与 Shelf，不关闭管理器、不停服务、不覆盖词典
- “卸载插件（保留词典）”：移除插件包、自启动块与 Shelf，保留 `Documents/maya/MayaUILocalizer` 数据

---

## 核心能力

- **一次汉化，重启保留**：持久化词典 + `userSetup.py` 自启动 + 后台常驻服务 + 启动补扫
- **自动捕捉**：监听 `Show` / `WindowTitleChange` 事件，配合低预算周期扫描队列；Maya 延迟加载的 V-Ray、Arnold、Bifrost、Chaos、Flow 等界面也会自动补全
- **专业术语库**：1657 条结构化词条（1544 条可翻译 + 113 条保护），带领域、插件、备注、优先级与来源标记
- **安全不越界**：不修改 Maya 安装目录、不写入场景；跳过脚本编辑器 / 控制台与插件自身窗口；不修改可编辑输入框与可编辑表格单元格
- **一键还原**：仅恢复本次会话被插件改过的控件文字，并暂停自动汉化，词典与设置不丢
- **零第三方依赖**：不依赖 requests、openpyxl、Pillow；XLSX 由内置最小 OOXML 模块读写

## 工作原理

```text
安装 install_to_maya.py
  ├─ 复制插件到 Documents/maya/scripts/MayaUILocalizer
  ├─ 写入引导脚本 maya_ui_localizer_bootstrap.py
  ├─ 在 Documents/maya/scripts/userSetup.py 写入自启动标记块
  └─ 创建 Shelf「MayaUILocalizer / 汉化中心」

每次启动 Maya
  userSetup.py → bootstrap → executeDeferred(schedule_autostart)
    → LocalizerService.start(autostart=True)
    → 读取持久化词典与设置
    → 立即全量扫描；3 / 6 / 10 / 16 / 25 秒补扫延迟加载界面
    → 常驻事件过滤器 + 周期队列：新窗口出现即自动汉化、自动捕捉
```

词典分层优先级：**我的词库 > 内置术语库 > AI 暂存**。未命中的英文不会乱翻，而是进入待翻译池；整个流程只替换界面控件文本，不触碰对象名、节点名或场景数据。

## 安装

1. 下载或克隆本仓库（保持目录结构完整）；
2. 打开 Maya，把仓库根目录的 **`install_to_maya.py`** 拖进 Maya 视窗；或在 Maya 脚本编辑器执行：

```python
exec(open(r"<仓库或解压目录>/install_to_maya.py", encoding="utf-8").read())
```

3. 安装器会复制插件、写入自启动钩子、创建 Shelf，并立即启动服务与打开管理器。之后每次启动 Maya 自动生效。

也可以在 Maya 脚本编辑器中随时打开管理器：

```python
import maya_ui_localizer
maya_ui_localizer.show()
```

## 使用速览

| 场景 | 操作 |
|---|---|
| 日常使用 | 无需操作；重启 Maya 后自动汉化，新窗口/新菜单自动捕捉与翻译 |
| 强制刷新当前界面 | 总览 → 立即汉化当前界面 |
| 暂时恢复英文 | 总览 → 还原英文（暂停） |
| 补词 / 纠错 | 词典管理 → 搜索或新增词条 → 保存（进入我的词库并立即生效） |
| 零 Token 翻译新词条 | 离线翻译 → 扫描并捕捉 → 导出 Excel/CSV + System Prompt → 外部 AI 翻译 → 导入翻译表 |
| 接入模型自动翻译 | AI 接口 → 填 Base URL / API Key / 模型 → 保存 → 测试连接 → 启用自动翻译或立即翻译 |
| 排查问题 | 诊断 / 关于 → 生成诊断报告；必要时“修复 / 重装自启动” |

### 离线表格列说明

| 列 | 说明 |
|---|---|
| `id` | 稳定词条 ID（人工核对用） |
| `source` | 英文原文（只读，导入时按它匹配） |
| `translation` | 中文译文；精确命中术语时预填，未确定请留空 |
| `context_plugin` | 来源插件（V-Ray / Arnold / Bifrost / Chaos / Flow / Maya…） |
| `context_window` | 所在窗口 / 菜单 |
| `context_widget` | 控件路径 / 属性 / 动作 |
| `context_type` | label / button / menuTitle / tooltip / comboItem / action / cmds … |
| `domain` | 领域（材质 / 渲染 / 建模 / 绑定 / 动画 / UV / 毛发 / 动力学 / 界面…） |
| `term_hit` | 术语命中提示（如 `Motion Blur→运动模糊`） |
| `notes` | 备注 / 歧义提醒 |

导入规则：只更新 `translation` 非空且合法（含中文、非原样英文、占位符一致）的行；其余词条保留在待翻译池，等待下次导出。

## 数据目录

所有个人数据位于 `Documents/maya/MayaUILocalizer`，升级或重装插件包不会丢失：

| 路径 | 作用 |
|---|---|
| `Documents/maya/scripts/MayaUILocalizer/` | 插件包 |
| `Documents/maya/scripts/maya_ui_localizer_bootstrap.py` | 启动引导 |
| `Documents/maya/scripts/userSetup.py` | 自启动入口（`# >>> MayaUILocalizer auto-start >>>` 标记块） |
| `Documents/maya/MayaUILocalizer/config.json` | 设置（含本机 API 配置） |
| `Documents/maya/MayaUILocalizer/user_words.json` | 我的词库 |
| `Documents/maya/MayaUILocalizer/ai_words.json` | AI 暂存（待审核） |
| `Documents/maya/MayaUILocalizer/unknown_pool.json` | 待翻译池（带上下文与频次） |
| `Documents/maya/MayaUILocalizer/exports/` | 离线导出表与 System Prompt |
| `Documents/maya/MayaUILocalizer/backups/` | 安装前 / 导入前备份 |
| `Documents/maya/MayaUILocalizer/logs/runtime.log` | 运行日志 |

## 兼容性与注意事项

- **实测环境**：Maya 2027.3（Windows，Python 3.13.9，PySide6 6.8.3 / Qt 6.8.3，界面语言 zh_CN）
- **目标范围**：Maya 2027.3 及以上；Maya 2027+ 使用 PySide6 / Qt6 路径，代码同时保留 PySide2 兼容入口
- 第三方插件若使用自绘控件（非标准 Qt 文本控件 / 非 cmds 标签），可能无法被扫描替换，需要针对控件类型扩展扫描器
- AI 译文属于待审核建议，专业项目请人工复核后再采纳
- 若 Maya 从主页（Home）启动，后台服务会先行启动；进入工作区后由补扫与周期扫描自动完成汉化

## 卸载

把 `uninstall_from_maya.py` 拖进 Maya 视窗，或在脚本编辑器执行：

```python
exec(open(r"<仓库或解压目录>/uninstall_from_maya.py", encoding="utf-8").read())
```

卸载会移除自启动钩子、引导脚本、Shelf 与插件包；`Documents/maya/MayaUILocalizer` 下的词典、设置与备份会保留，卸载后重启 Maya。

## 目录结构

```text
MayaUILocalizer/
├─ install_to_maya.py / uninstall_from_maya.py / launcher.py
├─ README.md / README_EN.md / LICENSE / 快速开始.txt
├─ .github/  (ISSUE_TEMPLATE, pull_request_template.md, workflows/ci.yml)
├─ tests/    (tests/test_core.py)
├─ docs/
│  ├─ 术语库设计与质量评估报告.md
│  ├─ 架构与持久化说明.md
│  ├─ 测试报告.md
│  ├─ 更新日志.md
│  └─ screenshots/
└─ maya_ui_localizer/
   ├─ __init__.py / app.py / compat.py / settings.py / icon_data.py
   ├─ install.py / protection.py / service.py
   ├─ store.py / capture.py / workflow.py / prompt.py / ai_client.py / xlsx.py
   ├─ qt_scanner.py / cmds_scanner.py
   ├─ ui/  (main_window.py, tab_overview.py, tab_dictionary.py, tab_workflow.py, tab_ai.py, tab_diagnostics.py, theme.py)
   ├─ icons/
   └─ data/ (base_terms.json, terms.csv)
```

## 文档

- [术语库设计与质量评估报告](docs/术语库设计与质量评估报告.md)
- [架构与持久化说明（含 Schema、Prompt）](docs/架构与持久化说明.md)
- [Maya 2027.3 测试报告](docs/测试报告.md)
- [更新日志](docs/更新日志.md)

## 反馈与交流

欢迎通过 GitHub Issues 提交使用问题、术语建议或插件适配需求。提交术语建议时请尽量附上：英文原文、出现位置（插件 / 窗口 / 控件）、建议译法与参考依据。

如果这个项目对你有帮助，欢迎点一个 **⭐ Star**，或把它分享给同样使用 Maya / Arnold / V-Ray 的同事与朋友。你的 Star 和反馈会帮助项目持续更新。
