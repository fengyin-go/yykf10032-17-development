"""巡检路线与巡检任务的专用接口：点位文件导入预览、版本确认、交接视图、签到核对。

这些接口承载资源通用路由放不下的业务动作；业务判断全部在领域服务内完成。
"""
from __future__ import annotations

from fastapi import APIRouter

from app.schemas import ActionResult, PointCheckPayload, RouteImportPayload
from app.services import service_for

router = APIRouter(prefix="/api", tags=["巡检路线版本"])


def _route_service():
    return service_for("patrol_route")


def _task_service():
    return service_for("patrol_task")


# ======== 巡检路线：导入预览与版本 ========

@router.post("/patrol_route/{route_id}/import-preview", response_model=ActionResult)
def create_import_preview(route_id: int, payload: RouteImportPayload) -> ActionResult:
    """上传点位文件生成导入预览；未经确认不改变班组可检查点位。"""
    preview, message = _route_service().import_preview(route_id, payload.file_name, payload.content)
    return ActionResult(ok=preview is not None, message=message, entry=preview)


@router.get("/patrol_route/{route_id}/import-preview", response_model=ActionResult)
def read_import_preview(route_id: int) -> ActionResult:
    preview = _route_service().get_import_preview(route_id)
    if preview is None:
        return ActionResult(ok=False, message="该路线当前没有待确认的导入预览")
    return ActionResult(ok=True, message="导入预览待确认，班组可检查点位仍为上一版", entry=preview)


@router.post("/patrol_route/{route_id}/confirm-import", response_model=ActionResult)
def confirm_import_preview(route_id: int) -> ActionResult:
    """确认预览：发布新的可执行路线版本；停用路线审批失败。"""
    version, message = _route_service().confirm_import(route_id)
    return ActionResult(ok=version is not None, message=message, entry=version)


@router.post("/patrol_route/{route_id}/discard-import", response_model=ActionResult)
def discard_import_preview(route_id: int) -> ActionResult:
    entry, message = _route_service().discard_import(route_id)
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.get("/patrol_route/{route_id}/versions", response_model=ActionResult)
def list_route_versions(route_id: int) -> ActionResult:
    versions = _route_service().versions(route_id)
    return ActionResult(ok=True, message=f"共 {len(versions)} 个路线版本", entry={"versions": versions})


@router.get("/patrol_route/{route_id}/handoff", response_model=ActionResult)
def route_handoff(route_id: int) -> ActionResult:
    """交接视图：确认后 B（撤下）和 D（新增）各归哪班检查。"""
    view = _route_service().handoff(route_id)
    if view is None:
        return ActionResult(ok=False, message=f"路线 {route_id} 不存在")
    return ActionResult(ok=True, message="班次交接影响已生成", entry=view)


# ======== 巡检任务：签到凭据、点位检查与详情 ========

@router.get("/patrol_task/{task_id}/detail", response_model=ActionResult)
def task_detail(task_id: int) -> ActionResult:
    detail = _task_service().detail(task_id)
    if detail is None:
        return ActionResult(ok=False, message=f"任务单 {task_id} 不存在")
    return ActionResult(ok=True, message="巡检任务详情", entry=detail)


@router.post("/patrol_task/{task_id}/points/check", response_model=ActionResult)
def check_task_point(task_id: int, payload: PointCheckPayload) -> ActionResult:
    """现场登记某个点位的检查结果，来源路线与点位随结果保留。"""
    entry, message = _task_service().check_point(
        task_id, payload.point_code.strip(), payload.result.strip(), (payload.remark or "").strip())
    return ActionResult(ok=entry is not None, message=message, entry=entry)
