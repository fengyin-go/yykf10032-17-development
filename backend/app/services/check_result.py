"""巡检记录领域服务：审核通过后触发跨模块数据流，异常时自动创建故障上报。

所有已登记的点位检查结果都必须保留来源路线、来源版本与来源点位。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.data_flow import run_all_flows_for_module

SOURCE_FIELDS = ["任务单id", "来源路线", "来源版本", "来源点位"]


class CheckResultService(BaseModuleService):
    MODULE = "check_result"
    ENTITY = "巡检记录"
    OPERATION_TERM = "审核结果"
    LIST_FIELDS = ["关联任务", "巡检项目", "检查结果", "异常描述", "检查时间", "检查人员", "现场照片", "备注说明"]
    REQUIRED_FIELDS = ["关联任务", "巡检项目", "检查结果"]
    STATUS_ORDER = ["草稿", "待审核", "审核通过", "已整改"]
    ACTION_RULES = {"审核结果": "审核通过", "退回重检": "草稿", "发起整修": "已整改"}
    NEGATIVE_ACTIONS = ["发起整修"]

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        entry, missing = super().create_entry(values)
        if entry is None:
            return None, missing
        # 通用登记入口也要保留来源信息，便于结果回溯到具体路线版本与点位
        for field in SOURCE_FIELDS:
            if values.get(field) not in (None, ""):
                entry[field] = values[field]
        return entry, []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry, message = super().run_action(entry_id, action)
        if entry is not None and action == "审核结果":
            downstream = run_all_flows_for_module(self.MODULE, entry)
            if downstream:
                message += f"，已联动触发{len(downstream)}条跨模块数据流"
        return entry, message
