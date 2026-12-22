# Maya UI 汉化中心 v5.0.0（MayaUILocalizer）

面向 **Maya 2027.3 及以上版本** 重写的持久化界面汉化工具：**一次汉化，重启 Maya 自动生效**；自动捕捉新窗口/菜单；内置专业术语库；离线 CSV / Excel 导出 + AI System Prompt；支持 OpenAI 兼容 API 自动翻译。

> 本插件基于原 `Maya_Runtime_Translator 3.1`（需求整理与测试：子不语；开发协助：TRAE）的思路**从源码层面重写**，修复了“关闭窗口即撤销、重启后还要手动刷新”的设计问题，并重建了词典与工作流。

> 界面截图随发布压缩包提供；GitHub 源码仓库只收录文本源码、词库与文档。

## 为什么旧版重启后不保留汉化？

原 3.1 的定位是“纯运行时临时翻译”：

- 翻译只存在于当前 Maya 进程的控件缓存里，关闭管理器窗口就会自动撤销所有汉化；
- 没有启动钩子，重新打开 Maya 后词典不会自动应用，必须再次打开窗口点“汉化/刷新”；
- 旧版本留下的启动块（3.2 / 4.x）若路径失效，会在启动时静默失败或报错。

v5.0 改成 **持久化词典 + userSetup 自启动 + 后台常驻服务**：

1. 词典与设置保存在 `Documents/maya/MayaUILocalizer`，**不在插件包内**，重装/升级插件不会丢；
2. 安装器写入 `Documents/maya/scripts/userSetup.py` 自启动块与引导脚本，Maya 启动即拉起后台服务；
3. 启动后自动应用本地词库；Maya 加载第三方插件时继续“补扫”；
4. 新窗口、新菜单出现时立即翻译；未翻译词条自动进入“待翻译池”；
5. 关闭管理器窗口 **不会** 撤销汉化，退出 Maya 也 **不会** 还原；只有点“还原英文”才会恢复。

## 核心特性

- **持久化自启动**：重启 Maya 自动汉化，无需打开管理器或手动刷新；日志与诊断页可直接核验“是否由自启动拉起”。
- **安全不越界**：不修改 Maya 安装目录、不写入场景文件；跳过脚本编辑器/控制台；不修改可编辑输入框与可编辑表格单元格；支持一键还原。
- **自动捕捉**：监听新窗口/菜单出现 + 轻量轮询队列；只读收集未翻译英文词条及其上下文（来源插件、窗口、控件、类型）。
- **专业术语库**：`1657` 条结构化词条（`1544` 条可翻译 + `113` 条产品名/节点内部名保护），带领域、插件、备注与优先级；详见 [词库评估与优化报告](docs/词库评估与优化报告.md)。
- **离线翻译工作流（零 Token）**：导出待翻译表为 **CSV / Excel (.xlsx)**，自动生成专属 **System Prompt**；上下文列齐全、术语精确命中预填、子术语命中高亮；导入时只更新有译文的条目，空译文/原样英文/占位符不一致的词条留在待翻译池。
- **AI 接口自动翻译**：支持任意 OpenAI Chat Completions 兼容接口（OpenAI、DeepSeek、通义千问、Kimi、硅基流动等）；后台线程请求、质量过滤、失败退避；AI 译文进入独立“AI 暂存”，审核后可“采纳为我的词条”。
- **词典管理**：搜索、分层筛选、编辑/新增/删除、覆盖内置/回退、导入/导出词库（CSV/XLSX/JSON）、自动备份。
- **Maya 2027.3 实测**：Python 3.13.9 + PySide6 6.8.3 + Qt 6.8.3；同时保留 PySide2 兼容分支。

## 安装（本机已安装）

本机已经完成安装，直接重启 Maya 即可自动生效；Shelf 会出现 **`MayaUILocalizer`** 标签页和 **`汉化中心`** 按钮。

如需在新机器/重装：

1. 解压整个文件夹到任意位置（保持目录完整）；
2. 打开 Maya，把根目录的 **`install_to_maya.py`** 拖进 Maya 视窗；或在脚本编辑器执行：
   ```python
   exec(open(r"<解压目录>/install_to_maya.py", encoding="utf-8").read())
   ```
3. 安装器会复制插件到 `Documents/maya/scripts/MayaUILocalizer`、写入自启动钩子、清理旧版 `MayaRuntimeTranslator` 残留启动块/旧 Shelf、创建新 Shelf，并立即启动服务、打开管理器，无需重启即可看到效果。

## 使用指南

点击 Shelf 的“汉化中心”，或随时在 Maya 脚本编辑器运行：

```python
import maya_ui_localizer
maya_ui_localizer.show()
```

### 1）总览

- **立即汉化当前界面**：重新启用并立即用本地词库扫描当前界面；
- **还原英文（暂停）**：仅恢复本次会话中插件改过的控件文字，并暂停自动汉化（词典/设置不丢）；
- **扫描并捕捉新词条**：只读扫描当前界面，把未翻译词条加入待翻译池；
- **四个开关**：随 Maya 自动启动 / 自动应用本地词库 / 自动捕捉新词条 / 自动翻译新词条（API）；
- **持久化状态**：显示自启动钩子、userSetup、引导脚本、插件目录，以及本次是否由自启动拉起、初始自动汉化统计。

### 2）词典管理

- 合并视图 + 分层筛选（全部 / 我的词库 / 内置术语库 / AI 暂存）+ 搜索；
- 选中一行即可在右侧编辑；保存时写入“我的词库”（优先级最高），并立即应用到当前界面；
- 点“清空 AI 暂存”不会影响人工词库与内置词库；
- 支持导入/导出词库（CSV / XLSX / JSON），保存在 `Documents/maya/MayaUILocalizer/backups` 的自动备份会保留最近 12 份。

### 3）离线翻译（零 Token 工作流）

1. 打开一些英文插件界面，或点“扫描并捕捉当前界面”；
2. 点“导出 Excel (.xlsx)”或“导出 CSV”，自动生成：
   - 待翻译表 `maya_ui_untranslated_时间.xlsx/.csv`
   - 同名 `*.system_prompt.txt`（专属 System Prompt，可点“复制 System Prompt”直接粘贴）；
3. 把表格 + Prompt 发给网页 AI / 本地模型；
4. 点“导入翻译表 (CSV / XLSX)”导入 AI 返回的表格。

表格列（Schema）：

| 列 | 说明 |
|---|---|
| `id` | 稳定词条 ID（不用于匹配，仅便于人工核对） |
| `source` | 英文原文（只读，导入时按它匹配） |
| `translation` | 中文译文；精确命中内置术语时预填；未确定请留空 |
| `context_plugin` | 来源插件（V-Ray / Arnold / Bifrost / Chaos / Flow / Maya…） |
| `context_window` | 所在窗口/菜单 |
| `context_widget` | 控件路径 / 属性 / 动作 |
| `context_type` | label / button / menuTitle / tooltip / comboItem / action / cmds … |
| `domain` | 领域（材质 / 渲染 / 建模 / 绑定 / 动画 / UV / 毛发 / 动力学 / 界面…） |
| `term_hit` | 术语命中提示（如 `Motion Blur→运动模糊`），命中行在 Excel 中黄色高亮 |
| `notes` | 预填/参考说明 |

导入规则：只更新 `translation` 非空且合法的行；空译文、原样英文、不含中文、占位符不一致的词条**保留在待翻译池**；导入词条进入“我的词库”。

### 4）AI 接口

- 填写 OpenAI 兼容的 `Base URL`、`API Key`、`模型名称`（`/chat/completions` 兼容接口）；
- 点“测试连接”，成功后可按需勾选“启用 API 自动翻译”，或点“立即翻译待处理词条”；
- 自动模式每次最多 2 批，手动最多 10 批；失败指数退避；空文本/原样英文/占位符不一致的结果会被丢弃；
- AI 译文只进入独立的 `ai_words.json`（AI 暂存），不覆盖我的词库与内置词库；审核后到“词典管理 → AI 暂存”点“采纳为我的词条”。

### 5）诊断 / 关于

- 一键生成/复制/保存诊断报告，查看环境、自启动状态、词库统计、初始扫描与日志；
- “修复 / 重装自启动”：只重写 userSetup 钩子、引导脚本与 Shelf，不关闭管理器、不停服务、不覆盖词典；
- “卸载插件（保留词典）”：移除插件包、自启动块与 Shelf，保留 `Documents/maya/MayaUILocalizer` 数据。

## 数据与自启动文件

| 路径 | 作用 |
|---|---|
| `Documents/maya/scripts/MayaUILocalizer/` | 插件包（升级/重装可整体覆盖） |
| `Documents/maya/scripts/maya_ui_localizer_bootstrap.py` | 安装器生成的启动引导 |
| `Documents/maya/scripts/userSetup.py` | 自启动入口（`# >>> MayaUILocalizer auto-start >>>` 标记块） |
| `Documents/maya/MayaUILocalizer/config.json` | 设置（API Key 只保存在本机此文件，不写日志/场景/导出表） |
| `Documents/maya/MayaUILocalizer/user_words.json` | 我的词库（结构化，带来源与时间） |
| `Documents/maya/MayaUILocalizer/ai_words.json` | AI 暂存（待审核） |
| `Documents/maya/MayaUILocalizer/unknown_pool.json` | 待翻译池（带上下文与频次） |
| `Documents/maya/MayaUILocalizer/exports/` | 离线导出表与 System Prompt |
| `Documents/maya/MayaUILocalizer/backups/` | 安装前/导入前备份 |
| `Documents/maya/MayaUILocalizer/logs/runtime.log` | 运行日志 |

## 兼容性与限制

- **实测环境**：Maya 2027.3（Python 3.13.9 / PySide6 6.8.3 / Qt 6.8.3，Windows，界面语言 zh_CN）。
- **目标范围**：Maya 2027.3 及以上；Maya 2027+ 使用 PySide6/Qt6 的 API 路径；旧版 PySide2 仅保留兼容分支，未做重点测试。
- 不修改 Maya 安装文件；官方已汉化的 Maya 原生界面本来即为中文，本工具主要补全 V-Ray、Arnold、Bifrost、Chaos、Flow 等第三方插件/工具架的英文界面。
- 第三方插件若使用自绘控件（非标准 Qt 控件/非 cmds 标签），可能无法被扫描到；需要针对控件类型扩展扫描器。
- AI 译文属于“待审核建议”，专业项目请人工复核后再采纳。
- 若 Maya 从“主页（Home）”启动，后台服务会在启动时即运行；进入工作区后由启动补扫和周期扫描自动完成汉化。

## 卸载

把根目录的 `uninstall_from_maya.py` 拖进 Maya 视窗，或在脚本编辑器执行 `exec(open(r"<目录>/uninstall_from_maya.py", encoding="utf-8").read())`。卸载会移除自启动钩子、引导脚本、Shelf 与插件包；`Documents/maya/MayaUILocalizer` 下的词典、设置与备份会保留（如需彻底清理可手动删除该目录）。卸载后重启 Maya。

## 文档

- [词库评估与优化报告](docs/词库评估与优化报告.md)
- [架构与持久化设计（含 Schema、Prompt）](docs/架构与持久化说明.md)
- [Maya 2027.3 测试报告](docs/测试报告.md)
- [更新日志](docs/更新日志.md)
- 界面截图：随发布压缩包提供（仓库不收录二进制图片）

## 目录结构

```text
MayaUILocalizer/
├─ install_to_maya.py / uninstall_from_maya.py / launcher.py
├─ README.md / 快速开始.txt
├─ docs/
│  ├─ 词库评估与优化报告.md
│  ├─ 架构与持久化说明.md
│  ├─ 测试报告.md
│  └─ 更新日志.md
└─ maya_ui_localizer/
   ├─ __init__.py / app.py / compat.py / settings.py
   ├─ install.py / protection.py / service.py
   ├─ store.py / capture.py / workflow.py / prompt.py / ai_client.py
   ├─ qt_scanner.py / cmds_scanner.py / xlsx.py
   ├─ ui/  (main_window.py, tab_overview.py, tab_dictionary.py, tab_workflow.py, tab_ai.py, tab_diagnostics.py, theme.py)
   ├─ icons/（安装时由 icon_data.py 自动生成）
   └─ data/ (base_terms.json, terms.csv)
```

## 致谢

- 原始 3.1 插件：需求整理与测试 **子不语**，开发协助 **TRAE**。
- 术语参考：Autodesk Maya 简体中文界面、Arnold / V-Ray / Redshift / Bifrost / XGen 官方术语与常见 CG 行业译法。