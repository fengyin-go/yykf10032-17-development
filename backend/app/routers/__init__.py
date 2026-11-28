"""业务路由汇总：专用路由先注册（固定路径优先），通用资源路由兜底。"""
from __future__ import annotations

from app.routers import patrol_route, resource

ROUTERS = [patrol_route, resource]
