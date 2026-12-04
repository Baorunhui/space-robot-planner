"""
title: 飞控约束规划
author: ustc
version: 0.2.0
required_open_webui_version: 0.5.9
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any, Awaitable, Callable, Optional
from urllib.parse import quote

import aiohttp
from pydantic import BaseModel, Field


UTC8 = timezone(timedelta(hours=8))


def _iso(value: datetime) -> str:
    return value.isoformat(timespec="seconds")


def _window(start: datetime, end: datetime) -> dict[str, str]:
    return {"start": _iso(start), "end": _iso(end)}


def _last_user_text(messages: list[dict[str, Any]]) -> str:
    for message in reversed(messages):
        if message.get("role") != "user":
            continue
        content = message.get("content", "")
        if isinstance(content, str):
            return content.strip()
        if isinstance(content, list):
            return "\n".join(
                str(item.get("text", ""))
                for item in content
                if isinstance(item, dict) and item.get("type") == "text"
            ).strip()
    return ""


def _scenario(task: str) -> str | None:
    if any(word in task for word in ("卫星", "轨道器", "对地成像", "下传", "测站窗口")):
        return "satellite_imaging"
    if any(word in task for word in ("采样", "样品", "岩石", "入仓", "探测器", "接触测量")):
        return "rover_sample"
    if any(word in task for word in ("导航", "绕障", "行驶", "开到", "移动到", "目标格")):
        return "rover_navigation"
    if any(word in task for word in ("停车", "停止移动", "制动")):
        return "rover_stop"
    return None


def _fallback_context(kind: str, now: datetime) -> tuple[str, dict[str, Any]]:
    uplink = [_window(now, now + timedelta(minutes=10))]
    base_state = {
        "position": [1, 1], "energy": 90, "energy_floor": 20,
        "energy_capacity": 100, "compute_capacity": 100,
        "sample_capacity": 3, "sample_used": 0,
        "data_capacity": 10, "stored_data": 0,
        "arm": "stowed", "drive": "stopped",
    }
    rover_environment = {
        "width": 5, "height": 5,
        "blocked": [[2, 1], [2, 2]],
        "arm_forbidden_cells": [[3, 3]],
        "arm_sweeps": {"rock_A": [[1, 1], [1, 2]]},
    }
    if kind == "rover_stop":
        state = {**base_state, "drive": "moving"}
        return "月球车停车", {
            "scenario": "rover", "task_id": "web-rover-stop",
            "start_at": _iso(now), "initial_state": state,
            "environment": rover_environment, "uplink_windows": uplink,
            "goal_state": {"drive": "stopped", "position": [1, 1]},
        }
    if kind == "rover_navigation":
        return "月球车绕障导航", {
            "scenario": "rover", "task_id": "web-rover-navigation",
            "start_at": _iso(now), "initial_state": base_state,
            "environment": rover_environment, "uplink_windows": uplink,
            "illumination_windows": [_window(now, now + timedelta(hours=1))],
            "goal_state": {"position": [4, 3], "arm": "stowed"},
        }
    if kind == "rover_sample":
        return "月球车采样入仓", {
            "scenario": "rover", "task_id": "web-rover-sample",
            "start_at": _iso(now), "initial_state": base_state,
            "environment": rover_environment, "uplink_windows": uplink,
            "illumination_windows": [_window(now, now + timedelta(hours=1))],
            "observation_windows": [_window(now, now + timedelta(hours=1))],
            "goal_state": {
                "sample_used": 1, "held_sample": 0,
                "arm": "stowed", "position": [1, 1],
            },
        }
    if kind == "satellite_imaging":
        return "光学卫星成像下传", {
            "scenario": "optical_satellite", "task_id": "web-satellite-image",
            "start_at": _iso(now),
            "initial_state": {
                "energy": 80, "energy_floor": 20,
                "energy_capacity": 100, "compute_capacity": 100,
                "data_capacity": 10, "stored_data": 0,
            },
            "environment": {"allowed_pointing": {"az_deg": 35, "el_deg": 20}},
            "uplink_windows": uplink,
            "observation_windows": [_window(now + timedelta(minutes=10), now + timedelta(minutes=15))],
            "downlink_windows": [_window(now + timedelta(minutes=20), now + timedelta(minutes=30))],
            "goal_state": {"downlinked_data": 1, "stored_data": 0, "payloads_on": []},
        }
    raise ValueError(f"Unknown scenario: {kind}")


def _cell(value: Any) -> str:
    text = "" if value is None else str(value)
    return text.replace("|", "\\|").replace("\n", " ")


def _json_inline(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _render(task: str, scenario_label: str, result: dict[str, Any], download_url: str | None) -> str:
    plan = result.get("plan", {})
    status = plan.get("status", "unknown")
    icon = "✅" if status in ("feasible", "conditional") else "⛔"
    refs = result.get("references", [])
    candidates = result.get("candidate_events", [])
    lines = [
        "# 飞控辅助规划执行记录",
        "",
        f"> 用户任务：{_cell(task)}",
        "",
        "## 处理链追踪",
        "",
        "| 阶段 | 状态 | 可验证结果 |",
        "|---|---|---|",
        f"| 场景上下文 | 已加载 | {_cell(scenario_label)}；使用后端配置的状态、窗口和几何 |",
        f"| 知识库 RAG | {_cell(result.get('rag_status', 'unknown'))} | BGE-M3 召回 + BGE reranker；命中 {len(refs)} 条项目案例 |",
        f"| 候选事件生成 | 完成 | qwen-chat 生成 {len(candidates)} 个候选原子事件 |",
        f"| 确定性规则引擎 | {icon} {_cell(status)} | 冲突 {len(plan.get('issues', []))} 个；自动调整 {len(plan.get('adjustments', []))} 个；输出指令 {len(plan.get('commands', []))} 条 |",
    ]
    if refs:
        lines += ["", f"> 已附加 {len(refs)} 条知识库来源，请点击回答下方的“来源”按钮展开查看完整命中片段。"]
    else:
        lines += ["", "> 本次未注入知识库案例。"]

    lines += ["", "## 规则引擎校核", ""]
    audit = plan.get("audit", [])
    if audit:
        lines += ["| 约束 | 结果 | 数值计算 / 校核依据 | 结论 |", "|---|---|---|---|"]
        for row in audit:
            mark = "✅" if row.get("status") == "通过" else "⛔"
            lines.append(
                f"| {_cell(row.get('constraint'))} | {mark} {_cell(row.get('status'))} | "
                f"{_cell(row.get('calculation'))} | {_cell(row.get('conclusion'))} |"
            )
    else:
        lines.append(f"- 结论：**{icon} {_cell(status)}**。")
    for issue in plan.get("issues", []):
        lines.append(f"- ⛔ `{_cell(issue.get('code'))}` / `{_cell(issue.get('event_id'))}`：{_cell(issue.get('message'))}")
    for adjustment in plan.get("adjustments", []):
        lines.append(f"- 🔧 自动调整 `{_cell(adjustment.get('event_id'))}`：{_cell(adjustment.get('reason'))}")

    events = plan.get("events", [])
    if events:
        lines += ["", "## 校核后的原子事件计划", "", "| ID | 原子事件 | 参数 | 首条发报 | 执行开始 | 执行结束 | 能量变化 | 算力 |", "|---|---|---|---|---|---|---:|---:|"]
        for event in events:
            before, after = event.get("energy_before"), event.get("energy_after")
            energy = f"{before} → {after}" if before is not None else "—"
            compute = event.get("compute") if event.get("compute") is not None else "—"
            lines.append(
                f"| {_cell(event.get('id'))} | `{_cell(event.get('type'))}` | "
                f"`{_cell(_json_inline(event.get('params', {})))}` | {_cell(event.get('send_time'))} | "
                f"{_cell(event.get('execute_start'))} | {_cell(event.get('execute_end'))} | {_cell(energy)} | {_cell(compute)} |"
            )

    commands = plan.get("commands", [])
    if commands:
        lines += ["", "## 实际指令文件", ""]
        if download_url:
            lines.append(f"已将 {len(events)} 个原子事件展开为 **{len(commands)} 条分时实际指令**：**[下载 Excel 指令表]({download_url})**")
        else:
            lines.append(f"已将 {len(events)} 个原子事件展开为 **{len(commands)} 条分时实际指令**，但文件导出未成功。")
        lines.append("Excel 同时包含“实际指令、原子事件、规则校核、任务说明”四个工作表。")
    else:
        lines += ["", "> 规则冲突时不输出任何可发送指令（`commands=[]`）。"]
    lines += ["", "---", "", "本结果为规划与校核输出，实际执行前应由操作人员确认任务状态与发报窗口。"]
    return "\n".join(lines)


class Pipe:
    class Valves(BaseModel):
        backend_url: str = Field(default="http://127.0.0.1:5000", description="飞控 Flask 后端地址")
        public_backend_url: str = Field(default="", description="浏览器可访问的后端地址；留空时按当前网页主机和 5000 端口生成")
        timeout_seconds: int = Field(default=120, ge=10, le=300)

    def __init__(self):
        self.valves = self.Valves()

    async def pipe(
        self,
        body: dict,
        __event_emitter__: Optional[Callable[[Any], Awaitable[None]]] = None,
        __task__: Optional[str] = None,
        __request__: Optional[Any] = None,
    ) -> str:
        if __task__:
            return "飞控约束规划"

        async def status(description: str, done: bool = False, error: bool = False) -> None:
            if __event_emitter__:
                await __event_emitter__({
                    "type": "status",
                    "data": {"description": description, "done": done, "error": error},
                })

        task = _last_user_text(body.get("messages", []))
        if not task:
            return "没有读取到用户任务描述。"
        kind = _scenario(task)
        if kind is None:
            return (
                "当前系统支持四类输入：月球车停车、月球车绕障到目标格、月球车采样入仓、"
                "光学卫星成像并下传。请在任务中明确写出场景和目标。"
            )

        now = datetime.now(UTC8).replace(microsecond=0)
        scenario_label, context = _fallback_context(kind, now)
        defaults_url = self.valves.backend_url.rstrip("/") + f"/internal/scenario-defaults/{kind}"
        try:
            timeout = aiohttp.ClientTimeout(total=10)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.get(defaults_url) as response:
                    configured = await response.json(content_type=None)
                    if response.status == 200:
                        scenario_label = configured["label"]
                        context = configured["context"]
        except Exception:
            pass
        await status(f"① 已加载任务场景：{scenario_label}")
        await status("② 正在激活项目任务记忆库（BGE-M3 + reranker）")
        await status("③ 正在调用 qwen-chat 生成候选原子事件")

        url = self.valves.backend_url.rstrip("/") + "/schedule/from-task"
        try:
            timeout = aiohttp.ClientTimeout(total=self.valves.timeout_seconds)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(url, json={"task": task, "context": context}) as response:
                    result = await response.json(content_type=None)
                    if response.status != 200:
                        raise RuntimeError(result.get("error") or f"后端 HTTP {response.status}")
        except Exception as exc:
            await status(f"规划失败：{exc}", done=True, error=True)
            return f"# 飞控辅助规划失败\n\n后端调用失败：`{_cell(exc)}`"

        plan_status = result.get("plan", {}).get("status", "unknown")
        for ref in result.get("references", []):
            if __event_emitter__:
                title = str(ref.get("title") or ref.get("document_id") or "项目任务记忆")
                await __event_emitter__({
                    "type": "citation",
                    "data": {
                        "document": [str(ref.get("excerpt") or "")],
                        "metadata": [{
                            "source": ref.get("document_id"),
                            "section": ref.get("section"),
                            "rerank_score": ref.get("rerank_score"),
                        }],
                        "source": {"name": title},
                    },
                })

        download_url = None
        workbook = result.get("command_workbook")
        if workbook:
            base = self.valves.public_backend_url.rstrip("/")
            if not base and __request__ is not None:
                try:
                    base = f"{__request__.url.scheme}://{__request__.url.hostname}:5000"
                except Exception:
                    base = ""
            if not base:
                base = self.valves.backend_url.rstrip("/")
            download_url = f"{base}/backend/downloads/{quote(workbook['filename'])}"
        await status(f"④ 确定性规则引擎校核完成：{plan_status}", done=True, error=plan_status == "conflict")
        return _render(task, scenario_label, result, download_url)
