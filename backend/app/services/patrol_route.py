"""巡检路线领域服务：点位表批量导入、预览确认与路线版本管理。

路线的可执行点位只由已确认版本提供；导入预览在确认前不影响班组可检查点位。
"""
from __future__ import annotations

from typing import Any

from app.services import route_version
from app.services.base import BaseModuleService
from app.store import store


class PatrolRouteService(BaseModuleService):
    MODULE = "patrol_route"
    ENTITY = "路线"
    OPERATION_TERM = "确认路线"
    LIST_FIELDS = ["路线名称", "覆盖区域", "巡检点位", "顺序编号", "预计耗时", "危险提示", "最近更新", "备注说明"]
    REQUIRED_FIELDS = ["路线名称", "覆盖区域", "巡检点位"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已停用"]
    ACTION_RULES = {"确认路线": "已确认", "调整点位": "待确认", "停用路线": "已停用"}
    NEGATIVE_ACTIONS = ["停用路线"]

    # ------------------------------------------------------------------
    # 状态动作：确认路线/调整点位不允许丢失版本结构，停用后禁止再发签到
    # ------------------------------------------------------------------
    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        route = store.find(self.MODULE, entry_id)
        if route is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        target = self.ACTION_RULES.get(action)
        if target is None:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"

        if action == "停用路线":
            route["status"] = "已停用"
            route["pending"] = False
            route["abnormal"] = True
            # 停用不删除任何历史版本与导入预览，只是禁止新签到凭据签发
            return route, "路线已停用，已有签到凭据继续有效，不能再发起新的签到申请"

        if route.get("status") == "已停用":
            return None, "路线已停用，不能再调整或重新确认；如需恢复请登记新路线"

        if action == "确认路线":
            base = route_version.current_version(route)
            if base is None and route.get("versions"):
                # 草稿/待确认路线首次确认：把最新一个版本转为已确认
                base = route["versions"][-1]
            if base is not None:
                base["status"] = "已确认"
            route["status"] = "已确认"
            route["pending"] = False
            route["abnormal"] = False
            return route, f"路线已确认，当前可执行版本为 V{base['version'] if base else 1}"

        # 调整点位：进入待确认，不触碰已发布版本
        route["status"] = "待确认"
        route["pending"] = True
        route["abnormal"] = False
        return route, "路线已转入待确认，已发布版本继续供班组执行，新点位需导入并确认后生效"

    # ------------------------------------------------------------------
    # 点位文件导入：先预览、再确认，未确认不改可执行点位
    # ------------------------------------------------------------------
    def import_preview(self, entry_id: int, file_name: str, content: str) -> tuple[dict[str, Any] | None, str]:
        route = store.find(self.MODULE, entry_id)
        if route is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        if route.get("status") == "已停用":
            return None, "路线已停用，不能再导入点位表"
        preview = route_version.build_preview(route, file_name, content)
        # 明确提示：预览阶段 versions 未变，班组可检查点位仍是上一版
        return preview, (
            f"导入预览已生成（候选版本 V{preview['candidate_version']}），"
            "未经确认不会改变班组可检查的点位"
        )

    def get_import_preview(self, entry_id: int) -> dict[str, Any] | None:
        route = store.find(self.MODULE, entry_id)
        return route_version.pending_preview(route) if route else None

    def confirm_import(self, entry_id: int) -> tuple[dict[str, Any] | None, str]:
        route = store.find(self.MODULE, entry_id)
        if route is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        if route.get("status") == "已停用":
            return None, "路线已停用，导入审批不能通过"
        return route_version.confirm_preview(route)

    def discard_import(self, entry_id: int) -> tuple[dict[str, Any] | None, str]:
        route = store.find(self.MODULE, entry_id)
        if route is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        ok, message = route_version.discard_preview(route)
        return (route if ok else None), message

    def versions(self, entry_id: int) -> list[dict[str, Any]]:
        route = store.find(self.MODULE, entry_id)
        return list(route.get("versions", [])) if route else []

    def handoff(self, entry_id: int) -> dict[str, Any] | None:
        route = store.find(self.MODULE, entry_id)
        return route_version.handoff_view(route) if route else None
