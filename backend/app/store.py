"""内存数据仓库：给每个业务模块准备一份可筛选、可流转的示例数据。

真实项目里这里会换成数据库访问层；当前实现只依赖标准库，保证克隆下来就能起。
"""
from __future__ import annotations

from typing import Any

from app.seed import SEED_ROWS


def _split_points(text: Any) -> list[str]:
    """把巡检点位字段里的「A→B→C」拆成有序点位号列表。"""
    return [part.strip() for part in str(text or "").replace("，", "→").replace("->", "→").split("→") if part.strip()]


def _normalize_patrol_route(row: dict[str, Any]) -> dict[str, Any]:
    """路线种子数据补齐版本结构：班组可检查的点位只来自已发布版本。"""
    points = _split_points(row.get("巡检点位"))
    version_no = int(row.get("路线版本") or 1)
    row["路线编号"] = row.get("路线编号") or row.get("顺序编号") or f"PATR-{int(row.get('id', 0)):04d}"
    row["路线版本"] = version_no
    row["versions"] = [
        {
            "version": version_no,
            "status": row.get("status", "草稿"),
            "points": points,
            "published_at": row.get("最近更新", ""),
            "source": "初始登记",
            "source_file": "",
        }
    ]
    # 导入预览未经确认前只挂在预览字段，绝不写进 versions，班组可查点位保持不变。
    row["import_preview"] = None
    return row


def _normalize_patrol_task(row: dict[str, Any]) -> dict[str, Any]:
    """巡检中的任务补齐签到凭据快照，凭据锁定出发时的路线版本与点位。"""
    row.setdefault("关联路线", None)
    row.setdefault("路线版本", None)
    row.setdefault("签到凭据", None)
    if row.get("status") == "巡检中" and row.get("关联路线") and row.get("签到凭据") is None:
        route_id = int(row["关联路线"])
        for route in SEED_ROWS.get("patrol_route", []):
            if int(route.get("id", 0)) == route_id:
                row["路线版本"] = int(route.get("路线版本") or 1)
                row["签到凭据"] = {
                    "credential_id": f"CRED-{int(row['id']):04d}-V{row['路线版本']}",
                    "route_id": route_id,
                    "route_version": row["路线版本"],
                    "points": _split_points(route.get("巡检点位")),
                    "signed_at": row.get("开始时间", ""),
                }
                break
    return row


def _normalize_check_result(row: dict[str, Any]) -> dict[str, Any]:
    """巡检结果必须能回溯来源路线与来源点位，历史数据缺省留空。"""
    row.setdefault("来源路线", "")
    row.setdefault("来源版本", "")
    row.setdefault("来源点位", "")
    return row


_NORMALIZERS = {
    "patrol_route": _normalize_patrol_route,
    "patrol_task": _normalize_patrol_task,
    "check_result": _normalize_check_result,
}


class Store:
    def __init__(self) -> None:
        self._tables: dict[str, list[dict[str, Any]]] = {}
        self.reset()

    def reset(self) -> None:
        """恢复到种子数据；就地清空各表，保证已持有 rows() 引用的服务看到同一仓库。"""
        for name in self._tables:
            self._tables[name].clear()
        for name, seed_rows in SEED_ROWS.items():
            normalizer = _NORMALIZERS.get(name)
            table = self._tables.setdefault(name, [])
            for seed in seed_rows:
                row = dict(seed)
                table.append(normalizer(row) if normalizer else row)

    def module_names(self) -> list[str]:
        return sorted(self._tables)

    def rows(self, module: str) -> list[dict[str, Any]]:
        return self._tables.setdefault(module, [])

    def find(self, module: str, entry_id: int) -> dict[str, Any] | None:
        for row in self.rows(module):
            if int(row.get("id", 0)) == entry_id:
                return row
        return None

    def overview(self) -> dict[str, object]:
        modules: list[dict[str, object]] = []
        for name in self.module_names():
            rows = self.rows(name)
            modules.append({
                "name": name,
                "created": len(rows),
                "pending": sum(1 for row in rows if row.get("pending")),
                "abnormal": sum(1 for row in rows if row.get("abnormal")),
            })
        cards = [
            {"label": "业务模块", "value": len(modules)},
            {"label": "今日新增", "value": sum(int(item["created"]) for item in modules)},
            {"label": "待处理", "value": sum(int(item["pending"]) for item in modules)},
            {"label": "异常量", "value": sum(int(item["abnormal"]) for item in modules)},
        ]
        return {"cards": cards, "modules": modules}


store = Store()
