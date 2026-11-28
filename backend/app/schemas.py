"""通用接口契约；模块字段由领域服务持有，不再为每个模块复制一份模型类。"""
from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class PageResult(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int = 1
    size: int = 20


class ActionResult(BaseModel):
    ok: bool
    message: str
    entry: dict[str, Any] | None = None


class EntryPayload(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)
    remark: str | None = None


class ActionPayload(BaseModel):
    action: str
    remark: str | None = None


class RouteImportPayload(BaseModel):
    """点位文件导入：前端读取文件文本后随 JSON 上传，无需 multipart 依赖。"""
    file_name: str
    content: str


class PointCheckPayload(BaseModel):
    """现场点位检查登记：点位号必须落在签到凭据锁定的版本内。"""
    point_code: str
    result: str = "正常"
    remark: str | None = None
