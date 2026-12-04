"""Excel export for reviewed Demo plans."""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from business.paths import EXPORT_DIR


HEAD_FILL = PatternFill("solid", fgColor="1F4E78")
HEAD_FONT = Font(color="FFFFFF", bold=True)


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _sheet(book: Workbook, title: str, headers: list[str], rows: list[list[Any]]) -> None:
    sheet = book.create_sheet(title)
    sheet.append(headers)
    for cell in sheet[1]:
        cell.fill = HEAD_FILL
        cell.font = HEAD_FONT
        cell.alignment = Alignment(horizontal="center")
    for row in rows:
        sheet.append(row)
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    for column in sheet.columns:
        values = [str(cell.value or "") for cell in column[:100]]
        width = min(max(max((len(value) for value in values), default=8) + 2, 10), 48)
        sheet.column_dimensions[column[0].column_letter].width = width
        for cell in column:
            cell.alignment = Alignment(vertical="top", wrap_text=True)


def export_plan_workbook(
    result: dict[str, Any],
    directory: str | None = None,
) -> str | None:
    plan = result.get("plan", {})
    commands = plan.get("commands", [])
    if not commands:
        return None
    task_id = str(plan.get("task_id") or "flight-plan")
    safe_id = re.sub(r"[^0-9A-Za-z_-]+", "-", task_id).strip("-") or "flight-plan"
    filename = f"{safe_id}_actual_commands_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}.xlsx"
    output = Path(directory) if directory else EXPORT_DIR
    output.mkdir(parents=True, exist_ok=True)

    book = Workbook()
    book.remove(book.active)
    _sheet(book, "实际指令", [
        "序号", "原子事件ID", "原子事件", "发报时间", "计划执行时间",
        "实际指令码", "参数", "方式", "条件/保护", "说明",
    ], [[
        row.get("sequence", index), row.get("event_id"), row.get("atomic_event"),
        row.get("send_time"), row.get("execute_time"), row.get("instr_code"),
        _json(row.get("params", {})), row.get("mode"), _json(row.get("guard")) if row.get("guard") else "",
        "规划指令输出，实际执行前须经操作人员确认",
    ] for index, row in enumerate(commands, 1)])

    _sheet(book, "原子事件", [
        "ID", "原子事件", "参数", "方式", "首条发报时间", "执行开始", "执行结束",
        "能源前", "能源后", "算力", "路径",
    ], [[
        row.get("id"), row.get("type"), _json(row.get("params", {})), row.get("mode"),
        row.get("send_time"), row.get("execute_start"), row.get("execute_end"),
        row.get("energy_before"), row.get("energy_after"), row.get("compute"),
        _json(row.get("path")) if row.get("path") else "",
    ] for row in plan.get("events", [])])

    _sheet(book, "规则校核", ["约束", "结果", "计算/依据", "结论"], [[
        row.get("constraint"), row.get("status"), row.get("calculation"), row.get("conclusion"),
    ] for row in plan.get("audit", [])])

    info = book.create_sheet("任务说明")
    info.append(["任务描述", result.get("task", "")])
    info.append(["规划状态", plan.get("status", "")])
    info.append(["实际指令数", len(commands)])
    info.append(["声明", "本工作簿为规划与校核结果，实际执行前须确认任务状态与发报窗口。"])
    info.column_dimensions["A"].width = 18
    info.column_dimensions["B"].width = 90
    for row in info.iter_rows():
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)

    book.save(output / filename)
    return filename
