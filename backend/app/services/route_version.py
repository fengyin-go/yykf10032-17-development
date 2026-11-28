"""巡检路线版本领域逻辑：点位表导入预览、版本发布与班次交接影响分析。

关键不变量：
- 班组可检查的点位只来自路线 versions 中最近一次已确认的版本；
- 导入预览（import_preview）未经确认绝不写入 versions；
- 已签到的巡检任务凭据锁定出发版本，后续发布新版本不影响原班。
"""
from __future__ import annotations

import csv
import io
from datetime import date
from typing import Any

POINT_CODE_COLUMNS = ("点位号", "点位编号", "点位", "点号", "point")
SEQUENCE_COLUMNS = ("顺序", "顺序编号", "序号", "seq")


def split_points(text: Any) -> list[str]:
    """把「A→B→C」一类的展示字段拆成有序点位号。"""
    return [
        part.strip()
        for part in str(text or "").replace("，", "→").replace("->", "→").split("→")
        if part.strip()
    ]


def join_points(points: list[str]) -> str:
    return "→".join(points)


def parse_point_file(content: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """解析上传的点位表。

    支持两种形态：
    1. 带表头的 CSV/TSV：识别「点位号/点位编号/点位/点号」列，可选「顺序」列；
    2. 纯文本：每行一个点位号。

    返回 (行记录, 错误)。行记录含 source_line（上传表原始行号，表头记为第 1 行）；
    点位号漏填时错误信息直接给出原始行号，便于排班人员回到表里定位。
    """
    rows: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    if not content or not content.strip():
        return rows, [{"source_line": 0, "message": "上传文件内容为空"}]

    stripped = content.lstrip("﻿").strip()
    sample = stripped.splitlines()[0]
    delimiter = "\t" if sample.count("\t") >= sample.count(",") else ","
    reader = csv.reader(io.StringIO(stripped), delimiter=delimiter)
    raw_lines = list(reader)
    if not raw_lines:
        return rows, [{"source_line": 0, "message": "上传文件内容为空"}]

    header = [cell.strip() for cell in raw_lines[0]]
    point_index = next(
        (idx for idx, name in enumerate(header) if name in POINT_CODE_COLUMNS), None)
    seq_index = next(
        (idx for idx, name in enumerate(header) if name in SEQUENCE_COLUMNS), None)
    has_header = point_index is not None

    data_lines = raw_lines[1:] if has_header else raw_lines
    for offset, cells in enumerate(data_lines):
        source_line = offset + 2 if has_header else offset + 1
        cells = [cell.strip() for cell in cells]
        # 用原始行文本判断是否真空行：裸分隔符行（如「,」）不是真空，按漏填处理
        raw_line = delimiter.join(cells).replace(delimiter, "").strip()
        if has_header:
            code = cells[point_index].strip() if point_index < len(cells) else ""
            sequence = cells[seq_index].strip() if seq_index is not None and seq_index < len(cells) else ""
        else:
            code = cells[0].strip() if cells else ""
            sequence = cells[1].strip() if len(cells) > 1 else ""
        # 裸分隔符（只有逗号/制表符的空行）归一化为空串，按点位号漏填处理
        code = code.replace(delimiter, "").strip()
        sequence = sequence.replace(delimiter, "").strip()
        if not code:
            if not raw_line:
                # 完全空白的行直接跳过；有点位列但漏填号的行必须报出原始行号
                continue
            errors.append({
                "source_line": source_line,
                "message": f"第{source_line}行点位号漏填，请补齐后重新上传",
            })
            continue
        if has_header and len(header) == 1 and point_index == 0 and len(cells) > 1 and any(cells[1:]):
            # 单列表头里出现带内容的多余单元格，点位号实际被挤空，按漏填处理
            errors.append({
                "source_line": source_line,
                "message": f"第{source_line}行点位号漏填，请补齐后重新上传",
            })
            continue
        rows.append({
            "source_line": source_line,
            "point_code": code,
            "sequence": sequence,
            "raw": delimiter.join(cells),
        })

    if has_header and not rows and not errors:
        errors.append({"source_line": 1, "message": "点位号列下没有可导入的数据行"})
    return rows, errors


def diff_points(old_points: list[str], new_points: list[str]) -> dict[str, list[str]]:
    """对比两个版本的点位清单，返回保留 K、撤下 B、新增 D。"""
    old_set, new_set = set(old_points), set(new_points)
    return {
        "kept": [point for point in new_points if point in old_set],
        "removed": [point for point in old_points if point not in new_set],
        "added": [point for point in new_points if point not in old_set],
    }


def current_version(route: dict[str, Any]) -> dict[str, Any] | None:
    """最近一次已确认（发布）的版本，即当前可执行版本。"""
    confirmed = [version for version in route.get("versions", []) if version.get("status") == "已确认"]
    return confirmed[-1] if confirmed else None


def pending_preview(route: dict[str, Any]) -> dict[str, Any] | None:
    return route.get("import_preview")


def build_preview(route: dict[str, Any], file_name: str, content: str) -> dict[str, Any]:
    """根据上传文件生成导入预览；不改动任何已发布版本的点位。"""
    parsed_rows, parse_errors = parse_point_file(content)
    new_points: list[str] = []
    duplicate_lines: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in parsed_rows:
        code = item["point_code"]
        if code in seen:
            duplicate_lines.append({
                "source_line": item["source_line"],
                "message": f"第{item['source_line']}行点位号「{code}」重复，已按首次出现保留",
            })
            continue
        seen.add(code)
        new_points.append(code)

    base = current_version(route)
    old_points = list(base["points"]) if base else []
    impact = diff_points(old_points, new_points)
    missing_codes = [str(err["source_line"]) for err in parse_errors]

    preview = {
        "preview_id": f"PV-{route.get('id')}-{date.today().isoformat()}",
        "file_name": file_name,
        "created_at": date.today().isoformat(),
        "status": "待确认",
        "base_version": base["version"] if base else None,
        "candidate_version": (base["version"] if base else 0) + 1,
        "points": new_points,
        "point_rows": parsed_rows,
        "impact": {
            "added": impact["added"],
            "removed": impact["removed"],
            "kept": impact["kept"],
            "added_count": len(impact["added"]),
            "removed_count": len(impact["removed"]),
            "kept_count": len(impact["kept"]),
        },
        "errors": parse_errors + duplicate_lines,
        "missing_code_lines": missing_codes,
        "can_confirm": not parse_errors and bool(new_points),
    }
    # 仅覆盖预览槽位；versions 不动，班组可检查点位保持上一版。
    route["import_preview"] = preview
    return preview


def confirm_preview(route: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
    """确认导入预览：生成新的可执行路线版本。"""
    preview = route.get("import_preview")
    if preview is None:
        return None, "没有待确认的导入预览，请先上传点位文件"
    if not preview.get("can_confirm"):
        return None, "导入预览存在点位号漏填等错误，不能发布，请修正后重新上传"

    new_version = {
        "version": preview["candidate_version"],
        "status": "已确认",
        "points": list(preview["points"]),
        "published_at": preview["created_at"],
        "source": f"点位文件导入：{preview['file_name']}",
        "source_file": preview["file_name"],
    }
    route.setdefault("versions", []).append(new_version)
    route["import_preview"] = None
    route["巡检点位"] = join_points(new_version["points"])
    route["路线版本"] = new_version["version"]
    route["最近更新"] = new_version["published_at"]
    route["status"] = "已确认"
    route["pending"] = False
    return new_version, (
        f"路线版本 V{new_version['version']} 已发布："
        f"新增 {preview['impact']['added_count']} 个点位（D），"
        f"撤下 {preview['impact']['removed_count']} 个点位（B）"
    )


def discard_preview(route: dict[str, Any]) -> tuple[bool, str]:
    if route.get("import_preview") is None:
        return False, "当前没有待确认的导入预览"
    route["import_preview"] = None
    return True, "导入预览已作废，班组可检查点位未发生变化"


def handoff_view(route: dict[str, Any]) -> dict[str, Any]:
    """交接视图：本次确认后 B/D 各归哪班检查。

    - 原班（已带打印路线出发）：凭据锁定旧版，只查旧版点位；
    - 下一班：签到时取最新已确认版本，按新版点位检查。
    """
    preview = route.get("import_preview")
    base = current_version(route)
    old_points = list(base["points"]) if base else []
    new_points = list(preview["points"]) if preview else old_points
    impact = diff_points(old_points, new_points)
    return {
        "route_id": route.get("id"),
        "route_name": route.get("路线名称"),
        "current_version": base["version"] if base else None,
        "preview_status": preview["status"] if preview else "无待确认预览",
        "candidate_version": preview["candidate_version"] if preview else None,
        "current_shift": {
            "version": base["version"] if base else None,
            "points": old_points,
            "kept": [point for point in old_points if point in set(new_points)],
            "removed": impact["removed"],
            "note": "原班按出发时确认的版本检查，撤下点位（B）仍归原班",
        },
        "next_shift": {
            "version": preview["candidate_version"] if preview else (base["version"] if base else None),
            "points": new_points,
            "added": impact["added"],
            "kept": impact["kept"],
            "note": "下一班签到时取新版本，新增点位（D）归下一班",
        },
        "impact": {
            "added": impact["added"],
            "removed": impact["removed"],
            "kept": impact["kept"],
        },
    }
