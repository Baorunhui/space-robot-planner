"""Phase 1: arm state transitions, uplink/feedback windows, and safe command expansion.

The output is a proposed plan, not evidence that any hardware or telemetry succeeded.
Times in one request must use a consistent timezone convention. Intervals are [start, end).
"""
from __future__ import annotations

from datetime import timedelta
from typing import Any

from business.atomic_events import ARM_CONFIGURATION_GRAPH, ARM_EVENTS
from constraint_engine.common import (
    InputError,
    format_time as _format,
    issue as _issue,
    parse_seconds as _seconds,
    parse_time as _time,
    parse_windows as _windows,
)
from constraint_engine.rules.time import (
    first_slot as _first_slot,
    realtime_slot as _realtime_slot,
    timing_issues as _timing_issues,
)


SPECS = ARM_EVENTS
adjacency_list = ARM_CONFIGURATION_GRAPH


def _initial_state(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("initial_state must be an object")
    base = value.get("base_adapter")
    configuration = value.get("configuration")
    grips = value.get("grips")
    powered = value.get("powered_adapters")
    if not isinstance(base, str) or not base:
        raise InputError("initial_state.base_adapter is required")
    if configuration not in adjacency_list:
        raise InputError("initial_state.configuration is not in the arm graph")
    if not isinstance(grips, dict) or not grips or not all(isinstance(k, str) and isinstance(v, str) and k and v for k, v in grips.items()):
        raise InputError("initial_state.grips must map arm ends to adapters")
    if not isinstance(powered, list) or not all(isinstance(item, str) for item in powered):
        raise InputError("initial_state.powered_adapters must be a list")
    if base not in grips.values() or base not in powered:
        raise InputError("The base adapter must be gripped and powered")
    visual_initialized = value.get("visual_initialized", False)
    at_capture_adapter = value.get("at_capture_adapter")
    if not isinstance(visual_initialized, bool) or (at_capture_adapter is not None and not isinstance(at_capture_adapter, str)):
        raise InputError("Initial visual/capture state has invalid types")
    return {
        "base_adapter": base,
        "configuration": configuration,
        "grips": dict(grips),
        "powered_adapters": set(powered),
        "visual_initialized": visual_initialized,
        "at_capture_adapter": at_capture_adapter,
        "pending_switch": None,
        "active_guards": [],
    }


def _public_state(state: dict[str, Any]) -> dict[str, Any]:
    return {
        "base_adapter": state["base_adapter"],
        "configuration": state["configuration"],
        "grips": dict(state["grips"]),
        "powered_adapters": sorted(state["powered_adapters"]),
        "visual_initialized": state["visual_initialized"],
        "at_capture_adapter": state["at_capture_adapter"],
        "pending_switch": dict(state["pending_switch"]) if state["pending_switch"] else None,
    }


def _goal_issues(value: Any, state: dict[str, Any]) -> list[dict[str, str | None]]:
    if value is None:
        return []
    if not isinstance(value, dict) or not value:
        raise InputError("goal_state must be a nonempty object")
    actual = _public_state(state)
    allowed = {"base_adapter", "configuration", "grips", "powered_adapters"}
    if set(value) - allowed:
        raise InputError("goal_state contains unsupported fields")
    issues = []
    for field, expected in value.items():
        if field == "powered_adapters":
            if not isinstance(expected, list) or not all(isinstance(item, str) for item in expected):
                raise InputError("goal_state.powered_adapters must be a list of strings")
            matched = set(expected) == set(actual[field])
        else:
            if field == "grips" and not isinstance(expected, dict):
                raise InputError("goal_state.grips must be an object")
            if field != "grips" and not isinstance(expected, str):
                raise InputError(f"goal_state.{field} must be a string")
            matched = expected == actual[field]
        if not matched:
            issues.append(_issue("GOAL_NOT_REACHED", None, f"终态 {field} 不符合任务目标：期望 {expected!r}，规划结果 {actual[field]!r}"))
    return issues


def _parse_events(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list) or not value or len(value) > 100:
        raise InputError("events must contain 1..100 objects")
    events = []
    seen = set()
    for index, raw in enumerate(value):
        if not isinstance(raw, dict):
            raise InputError(f"events[{index}] must be an object")
        event_id, kind, params = raw.get("id"), raw.get("type"), raw.get("params", {})
        if not isinstance(event_id, str) or not event_id or event_id in seen:
            raise InputError(f"events[{index}].id must be unique and nonempty")
        seen.add(event_id)
        if kind not in SPECS:
            raise InputError(f"events[{index}].type is not an allowed atom event")
        spec = SPECS[kind]
        if not isinstance(params, dict) or set(params) != set(spec.required_params) or not all(isinstance(v, str) and v for v in params.values()):
            raise InputError(f"events[{index}].params must contain exactly: {', '.join(spec.required_params)}")
        events.append({
            "id": event_id,
            "type": kind,
            "params": dict(params),
            "spec": spec,
            "preferred_send": _time(raw["preferred_send"], f"events[{index}].preferred_send") if "preferred_send" in raw else None,
            "preferred_start": _time(raw["preferred_start"], f"events[{index}].preferred_start") if "preferred_start" in raw else None,
        })
    return events


def _apply_event(state: dict[str, Any], event: dict[str, Any]) -> tuple[dict[str, str | None] | None, str | None]:
    kind, p = event["type"], event["params"]
    guard = " && ".join(state["active_guards"]) or None
    pending = state["pending_switch"]
    if pending and not pending["check_event"] and kind != "switch_check":
        return _issue("SWITCH_CHECK_REQUIRED", event["id"], "切换后必须先安排反馈检查，不能继续其他动作"), None
    if kind == "init_visual_servo_state":
        state["visual_initialized"] = True
    elif kind in ("move_to_capture_pose_linear", "move_to_capture_pose_visual_servo"):
        if kind.endswith("visual_servo") and not state["visual_initialized"]:
            return _issue("VISUAL_NOT_INITIALIZED", event["id"], "视觉伺服接近前必须先初始化"), None
        state["at_capture_adapter"] = p["adapter"]
    elif kind == "capture":
        if p["end"] in state["grips"]:
            return _issue("END_OCCUPIED", event["id"], "捕获末端已连接适配器"), None
        if state["at_capture_adapter"] != p["adapter"]:
            return _issue("CAPTURE_POSE_MISMATCH", event["id"], "未先到达目标适配器捕获位"), None
        if p["adapter"] in state["grips"].values():
            return _issue("ALREADY_CAPTURED", event["id"], "适配器已被捕获"), None
        state["grips"][p["end"]] = p["adapter"]
    elif kind == "switch":
        old, new = p["old_adapter"], p["new_adapter"]
        if pending or old == new or state["base_adapter"] != old or old not in state["grips"].values() or new not in state["grips"].values() or old not in state["powered_adapters"]:
            return _issue("INVALID_SWITCH", event["id"], "切换前须由旧基座供电，且新旧适配器均已捕获"), None
        state["base_adapter"] = new
        state["powered_adapters"].add(new)
        state["pending_switch"] = {"old": old, "new": new, "check_event": None}
    elif kind == "switch_check":
        if not pending or pending["old"] != p["old_adapter"] or pending["new"] != p["new_adapter"] or pending["check_event"]:
            return _issue("INVALID_SWITCH_CHECK", event["id"], "必须先切换同一对适配器，再检查一次"), None
        pending["check_event"] = event["id"]
        state["active_guards"].append(f"telemetry:{event['id']}=success")
    elif kind == "release_and_move_to_capture_pose":
        if not pending or not pending["check_event"] or p["adapter"] != pending["old"] or state["grips"].get(p["end"]) != p["adapter"]:
            return _issue("UNSAFE_RELEASE", event["id"], "须先捕获新端、切换并安排成功反馈，才能释放旧端"), None
        del state["grips"][p["end"]]
        state["powered_adapters"].discard(p["adapter"])
        state["pending_switch"] = None
        state["at_capture_adapter"] = None
    elif kind == "transform":
        target = p["configuration"]
        if target not in adjacency_list.get(state["configuration"], []):
            return _issue("INVALID_CONFIGURATION_EDGE", event["id"], "机械臂构型必须沿现有图的相邻边转移"), None
        state["configuration"] = target
    elif kind == "set_power_off":
        adapter = p["adapter"]
        if adapter == state["base_adapter"] or adapter in state["grips"].values():
            return _issue("UNSAFE_POWER_OFF", event["id"], "不能关闭当前基座或仍被捕获的适配器电源"), None
        state["powered_adapters"].discard(adapter)
    return None, guard


def _plan_task(request: dict[str, Any]) -> dict[str, Any]:
    """Validate an arm event chain and place commands; never execute model-provided code."""
    if not isinstance(request, dict):
        raise InputError("Request must be an object")
    state = _initial_state(request.get("initial_state"))
    events = _parse_events(request.get("events"))
    uplink = _windows(request.get("uplink_windows"), "uplink_windows")
    feedback = _windows(request.get("feedback_windows", []), "feedback_windows")
    if not uplink:
        raise InputError("At least one uplink window is required")
    start_at = _time(request["start_at"], "start_at") if "start_at" in request else uplink[0].start
    uplink_seconds = _seconds(request.get("uplink_seconds", 1), "uplink_seconds", 1)
    propagation_seconds = _seconds(request.get("propagation_seconds", 0), "propagation_seconds")
    max_lead_seconds = _seconds(request.get("realtime_max_lead_seconds", 30), "realtime_max_lead_seconds", 1)
    if max_lead_seconds < uplink_seconds + propagation_seconds:
        raise InputError("realtime_max_lead_seconds must cover uplink and propagation")
    all_times = [start_at] + [w.start for w in uplink + feedback] + [w.end for w in uplink + feedback]
    all_times += [e[key] for e in events for key in ("preferred_send", "preferred_start") if e[key] is not None]
    if len({time.tzinfo is None for time in all_times}) != 1:
        raise InputError("All timestamps must use the same timezone convention")
    try:
        min(all_times)
    except TypeError as exc:
        raise InputError("All timestamps must use compatible timezone offsets") from exc

    guards = {}
    for event in events:
        issue, guard = _apply_event(state, event)
        if issue:
            return {"status": "conflict", "issues": [issue], "events": [], "commands": [], "adjustments": []}
        guards[event["id"]] = guard
    if state["pending_switch"] and not state["pending_switch"]["check_event"]:
        return {"status": "conflict", "issues": [_issue("SWITCH_CHECK_REQUIRED", None, "计划结束前须安排基座切换反馈检查")], "events": [], "commands": [], "adjustments": []}
    goal_issues = _goal_issues(request.get("goal_state"), state)
    if goal_issues:
        return {"status": "conflict", "issues": goal_issues, "events": [], "commands": [], "adjustments": []}

    rows = []
    adjustments = []
    send_cursor = uplink[0].start
    execute_cursor = start_at
    guard_ready_time = None
    for event in events:
        spec = event["spec"]
        if guards[event["id"]] and guard_ready_time is not None:
            # A guarded command must not even be uplinked before the planned
            # feedback time; the actual telemetry result still has to be checked.
            send_cursor = max(send_cursor, guard_ready_time)
        if spec.mode == "Q":
            wanted_send = max(send_cursor, event["preferred_send"]) if event["preferred_send"] else send_cursor
            send = _first_slot(uplink, wanted_send, uplink_seconds)
            if send is None and event["preferred_send"]:
                send = _first_slot(uplink, send_cursor, uplink_seconds)
            if send is None:
                return {"status": "conflict", "issues": [_issue("NO_UPLINK_SLOT", event["id"], "没有可用的上行发送时隙")], "events": [], "commands": [], "adjustments": adjustments}
            start = max(execute_cursor, start_at, send + timedelta(seconds=uplink_seconds + propagation_seconds))
            if event["preferred_start"]:
                start = max(start, event["preferred_start"])
        else:
            preferred_send = max(send_cursor, event["preferred_send"]) if event["preferred_send"] else send_cursor
            preferred_exec = max(execute_cursor, start_at, event["preferred_start"]) if event["preferred_start"] else max(execute_cursor, start_at)
            pair = _realtime_slot(uplink, feedback, preferred_send, preferred_exec, spec.duration,
                                  uplink_seconds, propagation_seconds, max_lead_seconds)
            if pair is None and (event["preferred_send"] or event["preferred_start"]):
                pair = _realtime_slot(uplink, feedback, send_cursor, max(execute_cursor, start_at), spec.duration,
                                      uplink_seconds, propagation_seconds, max_lead_seconds)
            if pair is None:
                return {"status": "conflict", "issues": [_issue("NO_REALTIME_SLOT", event["id"], "缺少相互匹配的上行和反馈窗口")], "events": [], "commands": [], "adjustments": adjustments}
            send, start = pair
        end = start + timedelta(seconds=spec.duration)
        row = {"id": event["id"], "type": event["type"], "params": event["params"],
               "mode": spec.mode, "send_time": _format(send), "execute_start": _format(start),
               "execute_end": _format(end), "guard": guards[event["id"]],
               "_send": send, "_start": start, "_end": end}
        rows.append(row)
        if event["preferred_send"] and send != event["preferred_send"]:
            adjustments.append({"event_id": event["id"], "field": "send_time", "from": _format(event["preferred_send"]), "to": _format(send), "reason": "移至可用上行时隙"})
        if event["preferred_start"] and start != event["preferred_start"]:
            adjustments.append({"event_id": event["id"], "field": "execute_start", "from": _format(event["preferred_start"]), "to": _format(start), "reason": "满足先后关系及通信/反馈窗口"})
        send_cursor = send + timedelta(seconds=uplink_seconds)
        execute_cursor = end
        if event["type"] == "switch_check":
            guard_ready_time = end

    issues = _timing_issues(rows, uplink, feedback, uplink_seconds, propagation_seconds, max_lead_seconds)
    if issues:
        return {"status": "conflict", "issues": issues, "events": [], "commands": [], "adjustments": adjustments}
    commands = []
    for row, event in zip(rows, events):
        codes = event["spec"].codes
        for command_index, (offset, code) in enumerate(codes):
            command_send = row["_send"] + timedelta(
                seconds=uplink_seconds * command_index / len(codes)
            )
            commands.append({"sequence": len(commands) + 1,
                             "event_id": row["id"], "atomic_event": row["type"],
                             "send_time": _format(command_send),
                             "execute_time": _format(row["_start"] + timedelta(seconds=offset)),
                             "instr_code": code, "params": row["params"],
                             "mode": row["mode"], "guard": row["guard"],
                             "simulated": True})
    for row in rows:
        del row["_send"], row["_start"], row["_end"]
    guarded = bool(state["active_guards"])
    return {"status": "conditional" if guarded else "feasible", "issues": [],
            "events": rows, "commands": commands, "adjustments": adjustments,
            "expected_final_state": _public_state(state),
            "note": "规划结果不是遥测确认；guard 非空的后续动作仅可在反馈成功后执行。"}


def plan_task(request: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(request, dict):
        raise InputError("Request must be an object")
    task_id = request.get("task_id")
    if task_id is not None and (not isinstance(task_id, str) or not task_id):
        raise InputError("task_id must be a nonempty string")
    result = _plan_task(request)
    return {"task_id": task_id, **result}
