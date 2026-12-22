# -*- coding: utf-8 -*-
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

tmp = tempfile.mkdtemp(prefix="myl_test_")
try:
    from maya_ui_localizer import settings, workflow, protection
    settings.set_data_dir_override(tmp)
    from maya_ui_localizer.store import DictionaryStore, validate_translation
    from maya_ui_localizer.capture import UnknownPool, make_context
    from maya_ui_localizer.xlsx import write_xlsx, read_xlsx

    store = DictionaryStore(data_dir=tmp)
    assert len(store.base) == 1657, "unexpected base term count: %d" % len(store.base)

    cases = {
        "AI Add": "Arnold 加法",
        "Collapse": "折叠",
        "Photometric Light": "光度学灯光",
        "Light Portal": "灯光门户",
        "Redshift Shave": "Redshift Shave 毛发",
        "V-Ray Light Lister": "V-Ray 灯光列表",
        "Create V-Ray Proxy": "创建 V-Ray 代理",
        "Mask": "遮罩",
        "Keyframe": "关键帧",
        "Motion Blur:": "运动模糊:",
        "Bake...": "烘焙...",
    }
    for src, expected in cases.items():
        got = store.translate(src)
        assert got == expected, "%r -> %r != %r" % (src, got, expected)

    assert store.translate("V-Ray") == "V-Ray"
    assert store.is_protected_text("V-Ray")
    assert store.is_protected_text("aiStandardSurface")
    assert not store.is_protected_text("Create V-Ray Proxy")

    store.add_user("collapse", "塌陷测试")
    assert store.translate("Collapse") == "塌陷测试"
    store.remove_user("collapse")
    assert store.translate("Collapse") == "折叠"

    assert validate_translation("Load %s file", "加载 %s 文件")[0]
    assert not validate_translation("Load %s file", "加载文件")[0]
    assert not validate_translation("Denoise", "Denoise")[0]

    pool = UnknownPool(tmp)
    ctx = make_context("V-Ray", "V-Ray Frame Buffer", "QPushButton#btn", "button", "button")
    for good in ["Frame Buffer History", "Save Render To Disk", "Denoise"]:
        assert pool.record(good, ctx) is not None
        assert protection.looks_like_ui_text(good)
    for bad in ["modelPanelBarToggleButtonCallback", "aeAddOrEditNotesFlow", "X:", "1024 x 768", "Ctrl+Shift+LMB", "aiStandardSurface", "C:\\tmp\\a.png", "123", "a.b"]:
        assert not pool.record(bad, ctx), bad
    assert len(pool.pending(store)) == 2

    out_xlsx = os.path.join(tmp, "out", "pending.xlsx")
    summary = workflow.export_pending(pool, store, out_xlsx)
    assert os.path.isfile(summary["path"])
    assert os.path.isfile(summary["prompt_path"])
    assert summary["count"] == 2
    prompt_txt = open(summary["prompt_path"], encoding="utf-8").read()
    assert "行业术语规范" in prompt_txt and "translation" in prompt_txt
    matrix = read_xlsx(summary["path"])
    assert matrix[0] == workflow.WORKSHEET_COLUMNS
    assert any(r[1] == "Frame Buffer History" for r in matrix[1:])

    out_csv = os.path.join(tmp, "out", "pending.csv")
    summary2 = workflow.export_pending(pool, store, out_csv)
    assert os.path.isfile(summary2["path"])
    assert os.path.isfile(summary2["prompt_path"])

    returned_xlsx = os.path.join(tmp, "out", "ai_return.xlsx")
    write_xlsx(returned_xlsx, ["source", "translation"], [
        ["Frame Buffer History", "帧缓存历史"],
        ["Save Render To Disk", ""],
        ["Denoise", "降噪"],
    ])
    stats = workflow.import_pending_result(returned_xlsx, store, pool)
    assert stats["added"] == 2, stats
    assert stats["skipped_empty"] == 1, stats
    assert stats["remaining_pending"] == 1, stats
    assert store.translate("Frame Buffer History") == "帧缓存历史"
    assert pool.pending(store)[0][1]["source"] == "Save Render To Disk"

    returned_csv = os.path.join(tmp, "out", "ai_return.csv")
    with open(returned_csv, "w", encoding="utf-8-sig", newline="") as f:
        f.write("source,translation\nSave Render To Disk,渲染保存到磁盘\nDenoise,Denoise\n")
    stats2 = workflow.import_pending_result(returned_csv, store, pool)
    assert stats2["added"] == 1 and stats2["skipped_untranslated"] == 1, stats2
    assert stats2["remaining_pending"] == 0, stats2

    user_csv = os.path.join(tmp, "out", "user.csv")
    assert store.export_user_file(user_csv) >= 3
    assert store.import_user_file(user_csv)["unchanged"] >= 3

    print("ALL CORE TESTS PASSED")
finally:
    shutil.rmtree(tmp, ignore_errors=True)
