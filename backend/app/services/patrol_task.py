"""巡检任务领域服务：签到前核对可执行路线版本，凭据锁定点位，提交时核对全部应查点位。"""
from __future__ import annotations

from datetime import date
from typing import Any

from app.services import route_version
from app.services.base import BaseModuleService
from app.store import store


class PatrolTaskService(BaseModuleService):
    MODULE = "patrol_task"
    ENTITY = "任务单"
    OPERATION_TERM = "签到巡检"
    LIST_FIELDS = ["关联计划", "巡检设备", "任务日期", "执行人员", "开始时间", "结束时间", "任务状态", "备注说明"]
    REQUIRED_FIELDS = ["关联计划", "巡检设备", "任务日期"]
    STATUS_ORDER = ["草稿", "待签到", "巡检中", "已完成"]
    ACTION_RULES = {"签到巡检": "巡检中", "申请延期": "待签到", "提交结果": "已完成"}
    NEGATIVE_ACTIONS = []

    # ------------------------------------------------------------------
    # 动作分派：签到需要路线版本核对，提交需要应查点位核对
    # ------------------------------------------------------------------
    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        entry, missing = super().create_entry(values)
        if entry is None:
            return None, missing
        # 路线绑定不属于列表字段，但签到审批必须依赖它，登记时显式保留
        if values.get("关联路线") not in (None, ""):
            entry["关联路线"] = int(values["关联路线"])
        entry.setdefault("路线版本", None)
        entry.setdefault("签到凭据", None)
        return entry, []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        if action == "签到巡检":
            return self.sign_in(entry_id)
        if action == "提交结果":
            return self.submit_results(entry_id)
        return super().run_action(entry_id, action)

    def _load_route(self, task: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        route_id = task.get("关联路线")
        if route_id in (None, ""):
            return None, "任务未关联巡检路线，不能签到"
        route = store.find("patrol_route", int(route_id))
        if route is None:
            return None, f"关联路线 {route_id} 不存在，签到审批不通过"
        return route, ""

    def sign_in(self, entry_id: int) -> tuple[dict[str, Any] | None, str]:
        """签到申请：核对当前可执行路线版本，停用路线拒绝签发新凭据。"""
        task = store.find(self.MODULE, entry_id)
        if task is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        if task.get("status") == "已完成":
            return None, "任务已完成，不能重复签到"
        if task.get("签到凭据") is not None:
            # 原有签到凭据仍然可用，且不能因此多出新的签到任务/凭据
            return task, "已有签到凭据，沿用出发时的路线版本，未签发新凭据"

        route, error = self._load_route(task)
        if error:
            return None, f"签到审批失败：{error}"
        assert route is not None
        if route.get("status") == "已停用":
            return None, "签到审批失败：路线已停用，不能再发起新的签到申请"

        version = route_version.current_version(route)
        if version is None:
            return None, "签到审批失败：路线还没有已确认的可执行版本"

        task["关联路线"] = int(route["id"])
        task["路线版本"] = version["version"]
        task["签到凭据"] = {
            "credential_id": f"CRED-{entry_id:04d}-V{version['version']}",
            "route_id": int(route["id"]),
            "route_version": version["version"],
            "points": list(version["points"]),
            "signed_at": date.today().isoformat(),
        }
        task["status"] = "巡检中"
        task["任务状态"] = "执行中"
        task["pending"] = False
        return task, (
            f"签到成功，凭据 {task['签到凭据']['credential_id']} 锁定路线"
            f"「{route['路线名称']}」V{version['version']}，应查点位："
            f"{route_version.join_points(version['points'])}"
        )

    def _credential(self, task: dict[str, Any]) -> dict[str, Any] | None:
        credential = task.get("签到凭据")
        return credential if isinstance(credential, dict) else None

    def check_point(self, entry_id: int, point_code: str, result: str = "正常",
                    remark: str = "") -> tuple[dict[str, Any] | None, str]:
        """现场测某个点位：必须在凭据锁定的版本点位内，并保留来源路线与点位。"""
        task = store.find(self.MODULE, entry_id)
        if task is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        credential = self._credential(task)
        if credential is None:
            return None, "任务尚未签到，没有可执行的路线版本，不能登记点位检查"
        if point_code not in credential["points"]:
            return None, (
                f"点位「{point_code}」不在本次签到凭据（路线 V{credential['route_version']}）"
                f"的应查点位内，不能检查；当前凭据点位："
                f"{route_version.join_points(credential['points'])}"
            )

        check_rows = store.rows("check_result")
        new_id = max((int(row.get("id", 0)) for row in check_rows), default=0) + 1
        entry = {
            "id": new_id,
            "关联任务": str(task.get("巡检设备", f"TASK-{entry_id}")),
            "任务单id": entry_id,
            "巡检项目": f"点位{point_code}巡检",
            "检查结果": result,
            "异常描述": remark if result != "正常" else "",
            "检查时间": date.today().isoformat(),
            "检查人员": str(task.get("执行人员", "")),
            "现场照片": "",
            "备注说明": remark or "现场巡检登记",
            # 来源可追溯：已测点位永远带着原路线与原版本
            "来源路线": credential["route_id"],
            "来源版本": credential["route_version"],
            "来源点位": point_code,
            "status": "待审核",
            "pending": True,
            "abnormal": "异常" in result,
        }
        check_rows.append(entry)
        return entry, (
            f"点位 {point_code} 已登记检查结果，来源路线 V{credential['route_version']} 已保留"
        )

    def registered_points(self, task: dict[str, Any]) -> list[str]:
        task_id = int(task.get("id", 0))
        points: list[str] = []
        for row in store.rows("check_result"):
            if int(row.get("任务单id", -1)) == task_id and row.get("来源点位"):
                points.append(str(row["来源点位"]))
        return points

    def submit_results(self, entry_id: int) -> tuple[dict[str, Any] | None, str]:
        """原班提交前核对：凭据内所有应查点位都要查完，缺一个都不能提交。"""
        task = store.find(self.MODULE, entry_id)
        if task is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        credential = self._credential(task)
        if credential is None:
            return None, "任务尚未签到，不能提交巡检结果"
        required = list(credential["points"])
        done = self.registered_points(task)
        missing = [point for point in required if point not in done]
        if missing:
            return None, (
                "提交核对不通过，凭据 V"
                f"{credential['route_version']} 仍有应查点位未检查："
                f"{route_version.join_points(missing)}"
            )
        task["status"] = "已完成"
        task["任务状态"] = "已完成"
        task["pending"] = False
        task["结束时间"] = task.get("结束时间") or date.today().isoformat()
        return task, (
            f"提交核对通过：应查 {len(required)} 个点位全部完成，"
            f"结果均保留来源路线 V{credential['route_version']}"
        )

    def detail(self, entry_id: int) -> dict[str, Any] | None:
        """巡检任务详情页：凭据、应查/已查点位、来源路线与交接归属一屏可查。"""
        task = store.find(self.MODULE, entry_id)
        if task is None:
            return None
        credential = self._credential(task)
        route_id = task.get("关联路线")
        route = store.find("patrol_route", int(route_id)) if route_id not in (None, "") else None
        done = self.registered_points(task)
        required = list(credential["points"]) if credential else []
        results = [
            dict(row) for row in store.rows("check_result")
            if int(row.get("任务单id", -1)) == entry_id
        ]
        handoff = route_version.handoff_view(route) if route is not None else None
        return {
            "task": dict(task),
            "route": {
                "id": route.get("id"),
                "路线名称": route.get("路线名称"),
                "status": route.get("status"),
            } if route else None,
            "credential": credential,
            "required_points": required,
            "checked_points": done,
            "missing_points": [point for point in required if point not in done],
            "results": results,
            "handoff": handoff,
        }
