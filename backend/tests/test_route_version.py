"""巡检路线版本化与班次交接验收测试。

完整场景：
1. 点位文件导入只产生预览，未确认不改班组可查点位；
2. 预览列明新增 D / 撤下 B，点位号漏填标出上传表原始行号；
3. 第一班带 A、B、C 签到，A 点测温后路线改为 A、C、D；
4. 原班凭据仍锁旧版：B 可测、D 拒绝，已测 A 带原路线来源；
5. 新版本发布后下一班签到取新版；停用路线不能再发签到，旧凭据仍可用；
6. 提交前核对全部应查点位；交接视图能查 B/D 各归哪班。
"""
from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.seed import SEED_ROWS as _ORIGINAL_SEED
from app.store import store
from app.services import route_version, service_for


def _reset_store():
    store.reset()
    # 兜底断言：重置后与种子同源
    assert len(store.rows("patrol_route")) == len(_ORIGINAL_SEED["patrol_route"])


# ============================================================
# 解析与预览：行号、D/B 影响、未确认不生效
# ============================================================
class TestImportPreview:
    def test_parse_csv_with_header_and_missing_code_line(self):
        content = "顺序,点位号,备注\n1,A,首点\n2,,漏填\n3,B,\n"
        rows, errors = route_version.parse_point_file(content)
        assert [row["point_code"] for row in rows] == ["A", "B"]
        assert rows[0]["source_line"] == 2
        # 漏填点位号必须标出上传表原始行号（数据第 2 行 = 文件第 3 行）
        assert errors and errors[0]["source_line"] == 3
        assert "第3行" in errors[0]["message"]

    def test_parse_plain_text_one_point_per_line(self):
        rows, errors = route_version.parse_point_file("A\nB\n\nC\n")
        assert [row["point_code"] for row in rows] == ["A", "B", "C"]
        assert [row["source_line"] for row in rows] == [1, 2, 4]
        assert errors == []

    def test_preview_lists_added_d_and_removed_b_but_does_not_change_points(self):
        _reset_store()
        svc = service_for("patrol_route")
        route = store.find("patrol_route", 3)
        assert route_version.current_version(route)["points"] == ["A", "B", "C"]

        preview, message = svc.import_preview(3, "route-v2.csv", "点位号\nA\nC\nD\n")
        assert preview is not None
        assert preview["impact"]["added"] == ["D"]
        assert preview["impact"]["removed"] == ["B"]
        assert preview["impact"]["kept"] == ["A", "C"]
        # 未确认：班组可检查点位与 versions 都不能变
        assert route_version.current_version(route)["points"] == ["A", "B", "C"]
        assert route["巡检点位"] == "A→B→C"
        assert "未经确认" in message
        assert preview["candidate_version"] == 2

    def test_preview_with_missing_code_cannot_be_confirmed(self):
        _reset_store()
        svc = service_for("patrol_route")
        # 第 3 行有点位列但点位号漏填（同行带备注，证明不是真空行）
        preview, _ = svc.import_preview(3, "bad.csv", "点位号,备注\nA,首点\n,本行漏填\nC,尾点\n")
        assert preview["can_confirm"] is False
        assert preview["missing_code_lines"] == ["3"]
        version, message = svc.confirm_import(3)
        assert version is None
        assert "漏填" in message
        # 审批失败后可执行点位仍是旧版
        assert route_version.current_version(store.find("patrol_route", 3))["points"] == ["A", "B", "C"]

    def test_discard_preview_keeps_executable_points(self):
        _reset_store()
        svc = service_for("patrol_route")
        svc.import_preview(3, "x.csv", "点位号\nA\nC\nD\n")
        entry, message = svc.discard_import(3)
        assert entry is not None and "未发生变化" in message
        assert store.find("patrol_route", 3)["import_preview"] is None
        assert route_version.current_version(store.find("patrol_route", 3))["points"] == ["A", "B", "C"]

    def test_duplicate_code_reports_source_line(self):
        _reset_store()
        preview, _ = service_for("patrol_route").import_preview(
            3, "dup.csv", "点位号\nA\nA\nB\nC\n")
        assert preview["points"] == ["A", "B", "C"]
        assert any(err["source_line"] == 3 for err in preview["errors"])


# ============================================================
# 完整交接场景：两版本并行，原班与下一班各查各的
# ============================================================
class TestShiftHandoffScenario:
    def test_full_handoff_flow(self):
        _reset_store()
        route_svc = service_for("patrol_route")
        task_svc = service_for("patrol_task")

        # ---- 第一班带 A、B、C 出发（任务 6 待签到，绑定路线 3 V1）----
        task, message = task_svc.sign_in(6)
        assert task is not None and "签到成功" in message
        credential = task["签到凭据"]
        assert credential["route_version"] == 1
        assert credential["points"] == ["A", "B", "C"]
        assert task["status"] == "巡检中"

        # A 点完成测温并上传
        result_a, msg_a = task_svc.check_point(6, "A", result="正常", remark="测温36.2℃")
        assert result_a is not None and result_a["来源点位"] == "A"
        assert result_a["来源路线"] == 3 and result_a["来源版本"] == 1

        # ---- 排班人员上传 A、C、D 点位表，此时只是预览 ----
        preview, _ = route_svc.import_preview(3, "route-v2.csv", "点位号\nA\nC\nD\n")
        assert preview["impact"]["added"] == ["D"]
        assert preview["impact"]["removed"] == ["B"]

        # 未经确认：原班打开待查点位仍是旧版，测 B 成功、测 D 被拒
        detail = task_svc.detail(6)
        assert detail["required_points"] == ["A", "B", "C"]
        result_b, _ = task_svc.check_point(6, "B", result="正常")
        assert result_b is not None and result_b["来源版本"] == 1
        rejected, reject_msg = task_svc.check_point(6, "D", result="正常")
        assert rejected is None and "不在本次签到凭据" in reject_msg

        # 已测过的 A 点仍带原路线（再次核对来源不变）
        assert result_a["来源路线"] == 3 and result_a["来源版本"] == 1

        # 交接视图：B 归原班撤下、D 归下一班新增
        handoff = route_svc.handoff(3)
        assert handoff["current_shift"]["removed"] == ["B"]
        assert handoff["next_shift"]["added"] == ["D"]
        assert handoff["current_shift"]["version"] == 1
        assert handoff["next_shift"]["version"] == 2

        # ---- 确认发布 V2 ----
        version, confirm_msg = route_svc.confirm_import(3)
        assert version is not None and version["version"] == 2
        assert version["points"] == ["A", "C", "D"]
        assert "新增 1" in confirm_msg and "撤下 1" in confirm_msg
        assert route_version.current_version(store.find("patrol_route", 3))["points"] == ["A", "C", "D"]

        # 原班凭据不变：B 仍可测，D 依旧拒绝
        assert task_svc.detail(6)["credential"]["points"] == ["A", "B", "C"]
        result_b2, _ = task_svc.check_point(6, "B", result="正常")
        assert result_b2 is not None
        again_d, _ = task_svc.check_point(6, "D", result="正常")
        assert again_d is None

        # 原班提交：A、B、C 全部测完才能提交
        ok_submit, submit_msg = task_svc.submit_results(6)
        assert ok_submit is None and "应查点位未检查" in submit_msg
        result_c, _ = task_svc.check_point(6, "C", result="正常")
        assert result_c is not None
        submitted, submit_ok_msg = task_svc.submit_results(6)
        assert submitted is not None and submitted["status"] == "已完成"
        assert "应查 3 个点位" in submit_ok_msg

        # 所有已登记结果保留来源路线与点位
        sources = {
            row["来源点位"]: (row["来源路线"], row["来源版本"])
            for row in store.rows("check_result") if row.get("任务单id") == 6
        }
        assert sources == {"A": (3, 1), "B": (3, 1), "C": (3, 1)}

        # ---- 新版本发布后，下一班用同一路线签到，拿到 V2 ----
        next_task, next_msg = task_svc.sign_in(2)  # 任务 2 待签到，同样绑定路线 3
        assert next_task is not None
        assert next_task["签到凭据"]["route_version"] == 2
        assert next_task["签到凭据"]["points"] == ["A", "C", "D"]
        d_result, _ = task_svc.check_point(2, "D", result="正常")
        assert d_result is not None and d_result["来源版本"] == 2
        b_for_next, _ = task_svc.check_point(2, "B", result="正常")
        assert b_for_next is None  # B 已撤下，下一班不再检查

    def test_deactivated_route_rejects_new_sign_in_but_keeps_credential(self):
        _reset_store()
        route_svc = service_for("patrol_route")
        task_svc = service_for("patrol_task")

        # 任务 7 已在巡检中（路线 7，凭据由种子规范化生成）
        ongoing = store.find("patrol_task", 7)
        assert ongoing["签到凭据"] is not None
        credential_id = ongoing["签到凭据"]["credential_id"]

        # 停用路线：新的签到申请审批失败
        route, _ = route_svc.run_action(7, "停用路线")
        assert route["status"] == "已停用"
        # 走通用登记入口建任务，路线绑定必须被保留，随后签到仍应被停用状态拦下
        created, missing = task_svc.create_entry({
            "关联计划": "PLAN-X", "巡检设备": "EQUI-STOP", "任务日期": "2026-11-28",
            "关联路线": 7,
        })
        assert missing == [] and created["关联路线"] == 7
        rejected, message = task_svc.sign_in(int(created["id"]))
        assert rejected is None and "路线已停用" in message
        # 找一个待签到且绑定路线 7 的任务；没有就临时构造
        target = next(
            (row for row in store.rows("patrol_task")
             if row.get("status") == "待签到" and row.get("关联路线") == 7),
            None,
        )
        if target is None:
            target = {
                "id": 901, "关联路线": 7, "巡检设备": "EQUI-TEST", "任务日期": "2026-11-28",
                "执行人员": "测试员", "status": "待签到", "任务状态": "待签到",
                "pending": True, "abnormal": False, "签到凭据": None,
            }
            store.rows("patrol_task").append(target)
        rejected, message = task_svc.sign_in(int(target["id"]))
        assert rejected is None and "路线已停用" in message

        # 停用路线的导入审批同样失败
        preview, _ = route_svc.import_preview(7, "x.csv", "点位号\nA\n")
        assert preview is None and "已停用" in message
        # 手工挂一个预览再确认，也必须被服务层拦下
        store.find("patrol_route", 7)["import_preview"] = {
            "candidate_version": 2, "points": ["A"], "can_confirm": True,
            "impact": {"added_count": 0, "removed_count": 0}, "created_at": "2026-11-28",
        }
        blocked, block_msg = route_svc.confirm_import(7)
        assert blocked is None and "停用" in block_msg

        # 原有签到凭据仍然可用，且没有多出新的签到任务
        assert store.find("patrol_task", 7)["签到凭据"]["credential_id"] == credential_id
        again, again_msg = task_svc.sign_in(7)
        assert again is not None and "沿用出发时的路线版本" in again_msg
        assert again["签到凭据"]["credential_id"] == credential_id
        # 旧凭据点位仍可登记检查
        point = ongoing["签到凭据"]["points"][0]
        result, _ = task_svc.check_point(7, point, result="正常")
        assert result is not None and result["来源版本"] == ongoing["签到凭据"]["route_version"]

    def test_task_detail_page_shows_handoff_and_progress(self):
        _reset_store()
        task_svc = service_for("patrol_task")
        task_svc.sign_in(6)
        task_svc.check_point(6, "A", result="正常")
        detail = task_svc.detail(6)
        assert detail["required_points"] == ["A", "B", "C"]
        assert detail["checked_points"] == ["A"]
        assert detail["missing_points"] == ["B", "C"]
        assert detail["handoff"]["route_id"] == 3
        assert detail["route"]["status"] == "已确认"


# ============================================================
# 边界与回归
# ============================================================
class TestEdgeCases:
    def test_seed_route_has_version_snapshot(self):
        _reset_store()
        route = store.find("patrol_route", 3)
        assert route["路线版本"] == 1
        versions = service_for("patrol_route").versions(3)
        assert versions[0]["points"] == ["A", "B", "C"]
        assert versions[0]["status"] == "已确认"

    def test_ongoing_seed_task_has_credential(self):
        _reset_store()
        task = store.find("patrol_task", 3)
        assert task["签到凭据"]["points"] == ["A", "B", "C"]
        assert task["签到凭据"]["route_version"] == 1

    def test_check_without_sign_in_rejected(self):
        _reset_store()
        entry, message = service_for("patrol_task").check_point(1, "A")
        assert entry is None and "尚未签到" in message

    def test_confirm_preview_creates_new_version_without_losing_history(self):
        _reset_store()
        svc = service_for("patrol_route")
        svc.import_preview(3, "v2.csv", "点位号\nA\nC\nD\n")
        svc.confirm_import(3)
        versions = svc.versions(3)
        assert [v["version"] for v in versions] == [1, 2]
        assert versions[0]["points"] == ["A", "B", "C"]
        assert versions[1]["points"] == ["A", "C", "D"]
        route = store.find("patrol_route", 3)
        assert route["import_preview"] is None
        assert route["巡检点位"] == "A→C→D"

    def test_confirm_route_action_keeps_version_structure(self):
        _reset_store()
        svc = service_for("patrol_route")
        entry, message = svc.run_action(2, "确认路线")
        assert entry["status"] == "已确认"
        assert route_version.current_version(entry) is not None

    def test_adjust_action_does_not_touch_published_version(self):
        _reset_store()
        svc = service_for("patrol_route")
        entry, _ = svc.run_action(3, "调整点位")
        assert entry["status"] == "待确认"
        assert route_version.current_version(entry)["points"] == ["A", "B", "C"]

    def test_reactivated_action_on_deactivated_route_rejected(self):
        _reset_store()
        svc = service_for("patrol_route")
        svc.run_action(4, "停用路线")
        entry, message = svc.run_action(4, "确认路线")
        assert entry is None and "已停用" in message

    def test_check_result_create_keeps_source_fields(self):
        _reset_store()
        svc = service_for("check_result")
        entry, missing = svc.create_entry({
            "关联任务": "EQUI-0003", "巡检项目": "点位B巡检", "检查结果": "正常",
            "来源路线": 3, "来源版本": 1, "来源点位": "B", "任务单id": 6,
        })
        assert missing == []
        assert entry["来源点位"] == "B" and entry["来源版本"] == 1
