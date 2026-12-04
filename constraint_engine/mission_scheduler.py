"""Demo rule engine for rover and optical-payload event chains.

A10-A27 are simulation opcodes, not flight-qualified commands. The engine
accepts an ordered candidate chain, checks state/resources, and moves events
to feasible communication/lighting slots. It never sends commands.
"""
from __future__ import annotations

from collections import deque
from datetime import datetime, timedelta
from math import ceil
from typing import Any

from business.atomic_events import MISSION_EVENTS, ROVER_ONLY_EVENTS
from constraint_engine.common import (
    InputError,
    Window,
    format_time as _format,
    issue as _issue,
    parse_number as _number,
    parse_seconds as _seconds,
    parse_time as _time,
    parse_windows as _windows,
)
from constraint_engine.rules.capacity import data_fits, sample_fits
from constraint_engine.rules.compute import overlap_exceeds, within_capacity
from constraint_engine.rules.energy import energy_at as _energy_at, energy_ready as _energy_ready
from constraint_engine.rules.illumination import (
    approximate_daylight_windows,
    intersect_windows as _intersect,
    merge_windows as _merge_windows,
)
from constraint_engine.rules.motion import deploy_ready, drive_ready, stow_ready
from constraint_engine.rules.terrain import (
    parse_cell as _cell,
    parse_cells as _cells,
    passable as _passable,
    shortest_route as _route,
)
from constraint_engine.rules.time import first_slot as _first_slot, realtime_slot as _realtime_slot


SPECS = MISSION_EVENTS
ROVER_ONLY = ROVER_ONLY_EVENTS


def _state(value: Any, scenario: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("initial_state must be an object")
    energy = _number(value.get("energy"), "initial_state.energy", 0)
    capacity = _number(value.get("energy_capacity", 100), "initial_state.energy_capacity", 1)
    floor = _number(value.get("energy_floor", 20), "initial_state.energy_floor", 0)
    if not floor <= energy <= capacity:
        raise InputError("Initial energy must lie between floor and capacity")
    compute_capacity = _seconds(value.get("compute_capacity", 100), "initial_state.compute_capacity", 1)
    sample_capacity = _seconds(value.get("sample_capacity", 3), "initial_state.sample_capacity")
    sample_used = _seconds(value.get("sample_used", 0), "initial_state.sample_used")
    held_sample = _seconds(value.get("held_sample", 0), "initial_state.held_sample")
    data_capacity = _seconds(value.get("data_capacity", 10), "initial_state.data_capacity")
    buffered = _seconds(value.get("buffered_data", 0), "initial_state.buffered_data")
    stored = _seconds(value.get("stored_data", 0), "initial_state.stored_data")
    if sample_used + held_sample > sample_capacity or stored > data_capacity:
        raise InputError("Initial sample/data capacity is exceeded")
    payloads = value.get("payloads_on", [])
    if not isinstance(payloads, list) or not all(isinstance(p, str) and p for p in payloads):
        raise InputError("initial_state.payloads_on must be a list of IDs")
    arm = value.get("arm", "stowed")
    if arm not in ("stowed", "deployed"):
        raise InputError("initial_state.arm must be stowed or deployed")
    drive = value.get("drive", "stopped")
    if drive not in ("stopped", "moving"):
        raise InputError("initial_state.drive must be stopped or moving")
    localized = value.get("localized", True)
    if not isinstance(localized, bool):
        raise InputError("initial_state.localized must be a boolean")
    pointed = value.get("payload_pointed", False)
    if not isinstance(pointed, bool):
        raise InputError("initial_state.payload_pointed must be a boolean")
    for key in ("target_locked", "aligned_target"):
        if value.get(key) is not None and not isinstance(value[key], str):
            raise InputError(f"initial_state.{key} must be a string or null")
    position = _cell(value.get("position", [0, 0]), "initial_state.position") if scenario == "rover" else None
    if scenario != "rover" and (arm != "stowed" or drive != "stopped" or held_sample):
        raise InputError("Optical satellite cannot use rover arm/drive/sample state")
    return {
        "energy": energy, "energy_capacity": capacity, "energy_floor": floor,
        "compute_capacity": compute_capacity,
        "sample_capacity": sample_capacity, "sample_used": sample_used,
        "held_sample": held_sample, "data_capacity": data_capacity,
        "buffered_data": buffered, "stored_data": stored,
        "downlinked_data": _seconds(value.get("downlinked_data", 0), "initial_state.downlinked_data"),
        "payloads_on": set(payloads), "arm": arm, "drive": drive,
        "localized": localized, "position": position,
        "heading_deg": _number(value.get("heading_deg", 0), "initial_state.heading_deg"),
        "target_locked": value.get("target_locked"),
        "aligned_target": value.get("aligned_target"),
        "payload_pointed": pointed,
    }


def _public_state(state: dict[str, Any]) -> dict[str, Any]:
    result = dict(state)
    result["payloads_on"] = sorted(state["payloads_on"])
    result["position"] = list(state["position"]) if state["position"] is not None else None
    result["energy"] = round(state["energy"], 3)
    return result


def _environment(value: Any, scenario: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("environment must be an object")
    pointing = value.get("allowed_pointing")
    if pointing is not None:
        if not isinstance(pointing, dict) or set(pointing) != {"az_deg", "el_deg"}:
            raise InputError("environment.allowed_pointing must contain az_deg and el_deg")
        pointing = {key: _number(val, f"environment.allowed_pointing.{key}") for key, val in pointing.items()}
    if scenario == "optical_satellite":
        return {"width": None, "height": None, "blocked": set(), "arm_forbidden_cells": set(), "arm_sweeps": {}, "allowed_pointing": pointing}
    width = _seconds(value.get("width"), "environment.width", 1)
    height = _seconds(value.get("height"), "environment.height", 1)
    if width * height > 10000:
        raise InputError("Demo terrain grid is limited to 10000 cells")
    sweeps = value.get("arm_sweeps", {})
    if not isinstance(sweeps, dict) or not all(isinstance(key, str) and key for key in sweeps):
        raise InputError("environment.arm_sweeps must map target IDs to paths")
    parsed_sweeps = {key: _cells(path, f"environment.arm_sweeps.{key}") for key, path in sweeps.items()}
    if any(not path for path in parsed_sweeps.values()):
        raise InputError("environment.arm_sweeps paths must be nonempty")
    return {
        "width": width, "height": height,
        "blocked": set(_cells(value.get("blocked", []), "environment.blocked")),
        "arm_forbidden_cells": set(_cells(value.get("arm_forbidden_cells", []), "environment.arm_forbidden_cells")),
        "arm_sweeps": parsed_sweeps,
        "allowed_pointing": pointing,
    }


def _events(value: Any, scenario: str) -> list[dict[str, Any]]:
    if not isinstance(value, list) or not value or len(value) > 100:
        raise InputError("events must contain 1..100 objects")
    events = []
    ids = set()
    for index, raw in enumerate(value):
        if not isinstance(raw, dict):
            raise InputError(f"events[{index}] must be an object")
        event_id, kind, params = raw.get("id"), raw.get("type"), raw.get("params", {})
        if not isinstance(event_id, str) or not event_id or event_id in ids:
            raise InputError(f"events[{index}].id must be unique and nonempty")
        ids.add(event_id)
        if kind not in SPECS or (scenario != "rover" and kind in ROVER_ONLY):
            raise InputError(f"events[{index}].type is not allowed in {scenario}")
        spec = SPECS[kind]
        mode = raw.get("mode", spec.mode)
        if kind == "rv_stop":
            if mode not in ("Q", "R", "L"):
                raise InputError("rv_stop mode must be Q, R or L")
        elif mode != spec.mode:
            raise InputError(f"events[{index}].mode cannot override {kind}")
        if not isinstance(params, dict) or set(params) != set(spec.required_params):
            raise InputError(f"events[{index}].params must contain exactly: {', '.join(spec.required_params)}")
        for key, val in params.items():
            field = f"events[{index}].params.{key}"
            if key == "path":
                _cells(val, field)
            elif key == "target_cell":
                _cell(val, field)
            elif key in ("angle_deg", "az_deg", "el_deg", "exposure_s"):
                _number(val, field, 0 if key == "exposure_s" else None)
            elif key == "amount":
                _seconds(val, field, 1)
            elif not isinstance(val, str) or not val:
                raise InputError(f"{field} must be a nonempty string")
        events.append({"id": event_id, "type": kind, "params": params, "mode": mode,
                       "preferred_send": _time(raw["preferred_send"], f"events[{index}].preferred_send") if "preferred_send" in raw else None,
                       "preferred_start": _time(raw["preferred_start"], f"events[{index}].preferred_start") if "preferred_start" in raw else None})
    return events


def _prepare(event: dict[str, Any], state: dict[str, Any], env: dict[str, Any], scenario: str
             ) -> tuple[dict[str, Any] | None, dict[str, str | None] | None]:
    kind, p = event["type"], event["params"]
    spec = SPECS[kind]
    duration, energy = spec.duration, spec.energy
    path = None
    def fail(code: str, message: str):
        return None, _issue(code, event["id"], message)
    if kind in ("rv_turn", "rv_drive", "rv_nav_to"):
        if not drive_ready(state) and not state["localized"]:
            return fail("NOT_LOCALIZED", "车体移动前须确认位姿")
        if not drive_ready(state) and state["arm"] != "stowed":
            return fail("ARM_NOT_STOWED", "车体移动前须收拢机械臂")
        if not drive_ready(state) and state["drive"] != "stopped":
            return fail("ROVER_MOVING", "不能在未停车状态启动另一段行驶")
    if kind == "rv_turn":
        units = ceil(abs(p["angle_deg"]) / 30)
        if units == 0 or units > 12:
            return fail("INVALID_TURN", "转向角需在 0°–360° 内且不能为零")
        duration, energy = 10 * units, 3 * units
    elif kind == "rv_drive":
        path = _cells(p["path"], "path")
        if len(path) < 2 or path[0] != state["position"]:
            return fail("PATH_START", "显式路径必须从当前位置开始且至少走一格")
        if any(not _passable(cell, env) for cell in path):
            return fail("TERRAIN_BLOCKED", "路径穿越禁行格或地图边界")
        if any(abs(a[0]-b[0]) + abs(a[1]-b[1]) != 1 for a, b in zip(path, path[1:])):
            return fail("PATH_DISCONNECTED", "路径相邻格必须四连通")
        units = ceil((len(path) - 1) / 2)
        duration, energy = 20 * units, 8 * units
    elif kind == "rv_nav_to":
        goal = _cell(p["target_cell"], "target_cell")
        path = _route(state["position"], goal, env)
        if path is None:
            return fail("TERRAIN_UNREACHABLE", "目标格不可达，不能穿越禁行格")
        if len(path) < 2:
            return fail("ALREADY_AT_TARGET", "当前位置已经是目标格")
        units = ceil((len(path) - 1) / 4)
        duration, energy = 60 * units, 15 * units
    elif kind == "rv_localize":
        if state["drive"] != "stopped":
            return fail("ROVER_MOVING", "停车后才能重新定位")
    elif kind == "rv_arm_deploy":
        if not deploy_ready(state):
            return fail("ARM_DEPLOY_STATE", "停车且机械臂收拢时才能展开")
        if state["position"] in env["arm_forbidden_cells"]:
            return fail("ARM_KEEP_OUT", "当前位置的机械臂作业空间禁入")
    elif kind == "rv_target_lock":
        if not state["payloads_on"] or state["drive"] != "stopped":
            return fail("TARGET_LOCK_STATE", "停车并开启视觉载荷后才能锁定目标")
    elif kind == "rv_arm_align":
        if state["arm"] != "deployed" or state["target_locked"] != p["target"]:
            return fail("ARM_ALIGN_STATE", "须先展臂并锁定同一目标")
        swept = env["arm_sweeps"].get(p["target"])
        if not swept:
            return fail("MISSING_SWEEP_GEOMETRY", "场景缺少该目标的可信机械臂扫掠路径")
        if any(cell in env["arm_forbidden_cells"] or not _passable(cell, env) for cell in swept):
            return fail("ARM_KEEP_OUT", "机械臂扫掠路径进入禁入区")
    elif kind == "rv_sample":
        if p["amount"] != 1:
            return fail("SAMPLE_AMOUNT", "Demo 每次只能采一份样品")
        if state["arm"] != "deployed" or not state["aligned_target"] or state["held_sample"]:
            return fail("SAMPLE_STATE", "须先对准目标且末端空闲")
        if not sample_fits(state["sample_used"], state["held_sample"], 1, state["sample_capacity"]):
            return fail("SAMPLE_CAPACITY", "样品仓已满，采样前即须阻断")
    elif kind == "rv_store_sample":
        if p["amount"] != 1 or state["held_sample"] != 1:
            return fail("NO_HELD_SAMPLE", "末端没有一份待入仓的样品")
        if not sample_fits(state["sample_used"], 0, 1, state["sample_capacity"]):
            return fail("SAMPLE_CAPACITY", "样品仓没有空位")
    elif kind == "rv_arm_stow":
        if not stow_ready(state):
            return fail("ARM_STOW_STATE", "末端清空、载荷关闭后才能收臂")
    elif kind == "payload_power_on":
        if p["id"] in state["payloads_on"]:
            return fail("PAYLOAD_ALREADY_ON", "载荷已上电")
    elif kind == "payload_point":
        if not state["payloads_on"]:
            return fail("PAYLOAD_OFF", "须先给载荷上电")
        approved = env["allowed_pointing"]
        if approved is None:
            return fail("MISSING_POINTING_GEOMETRY", "场景缺少与安全观测窗口配套的可信指向角")
        if abs(p["az_deg"] - approved["az_deg"]) > 1e-6 or abs(p["el_deg"] - approved["el_deg"]) > 1e-6:
            return fail("POINTING_MISMATCH", "候选指向与已校核的观测窗口/目标不一致")
    elif kind == "cam_expose":
        if not state["payloads_on"] or not state["payload_pointed"]:
            return fail("CAMERA_NOT_READY", "载荷须上电并完成安全指向")
        if not 0 < p["exposure_s"] <= 5:
            return fail("EXPOSURE_LIMIT", "Demo 曝光参数必须在 0–5 秒内")
    elif kind == "probe_measure":
        if not state["payloads_on"] or not state["aligned_target"] or state["drive"] != "stopped":
            return fail("PROBE_NOT_READY", "探测器须上电、对准目标且车体静止")
    elif kind == "data_save":
        if state["buffered_data"] < 1:
            return fail("NO_BUFFERED_DATA", "缓冲区没有待保存数据")
        if not data_fits(state["stored_data"], 1, state["data_capacity"]):
            return fail("DATA_CAPACITY", "数据存储已满")
    elif kind == "data_downlink":
        if state["stored_data"] < 1:
            return fail("NO_STORED_DATA", "尚无可下传的数据批次")
    elif kind == "payload_power_off":
        if p["id"] not in state["payloads_on"] or state["buffered_data"]:
            return fail("PAYLOAD_SHUTDOWN_STATE", "须先保存缓冲数据，再关闭已开启的载荷")
    return {"duration": duration, "energy": energy, "compute": spec.compute,
            "mode": event.get("mode", spec.mode), "light": spec.light, "path": path}, None


def _apply(event: dict[str, Any], state: dict[str, Any], path: list[tuple[int, int]] | None) -> None:
    kind, p = event["type"], event["params"]
    if kind == "rv_localize":
        state["localized"] = True
    elif kind == "rv_turn":
        state["heading_deg"] = (state["heading_deg"] + p["angle_deg"]) % 360
    elif kind in ("rv_drive", "rv_nav_to"):
        state["position"] = path[-1]
    elif kind == "rv_stop":
        state["drive"] = "stopped"
    elif kind == "rv_arm_deploy":
        state["arm"] = "deployed"
    elif kind == "rv_target_lock":
        state["target_locked"] = p["target"]
    elif kind == "rv_arm_align":
        state["aligned_target"] = p["target"]
    elif kind == "rv_sample":
        state["held_sample"] = 1
    elif kind == "rv_store_sample":
        state["held_sample"] = 0
        state["sample_used"] += 1
    elif kind == "rv_arm_stow":
        state["arm"] = "stowed"
        state["aligned_target"] = None
    elif kind == "payload_power_on":
        state["payloads_on"].add(p["id"])
    elif kind == "payload_point":
        state["payload_pointed"] = True
    elif kind in ("cam_expose", "probe_measure"):
        state["buffered_data"] += 1
    elif kind == "data_save":
        state["buffered_data"] -= 1
        state["stored_data"] += 1
    elif kind == "data_downlink":
        state["stored_data"] -= 1
        state["downlinked_data"] += 1
    elif kind == "payload_power_off":
        state["payloads_on"].remove(p["id"])
        state["payload_pointed"] = False


def _goal_issues(goal: Any, state: dict[str, Any]) -> list[dict[str, str | None]]:
    if goal is None:
        return []
    if not isinstance(goal, dict) or not goal:
        raise InputError("goal_state must be a nonempty object")
    actual = _public_state(state)
    allowed = {"position", "heading_deg", "arm", "drive", "sample_used", "held_sample",
               "buffered_data", "stored_data", "downlinked_data", "payloads_on"}
    if set(goal) - allowed:
        raise InputError("goal_state contains unsupported fields")
    issues = []
    for field, expected in goal.items():
        if field == "position":
            expected = list(_cell(expected, "goal_state.position"))
        if field == "payloads_on":
            if not isinstance(expected, list):
                raise InputError("goal_state.payloads_on must be a list")
            matched = set(expected) == set(actual[field])
        else:
            matched = expected == actual[field]
        if not matched:
            issues.append(_issue("GOAL_NOT_REACHED", None, f"终态 {field} 不符合任务目标：期望 {expected!r}，规划结果 {actual[field]!r}"))
    return issues


def _result(task_id: str | None, status: str, issues: list[dict[str, str | None]],
            rows: list[dict[str, Any]], commands: list[dict[str, Any]],
            adjustments: list[dict[str, Any]], state: dict[str, Any]) -> dict[str, Any]:
    result = {"task_id": task_id, "status": status, "issues": issues,
              "events": rows, "commands": commands if status == "feasible" else [],
              "adjustments": adjustments,
              "note": "规划校核结果；资源点与指令名由当前系统配置定义。"}
    result["expected_final_state" if status == "feasible" else "state_at_conflict"] = _public_state(state)
    return result


def plan_mission_task(request: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(request, dict):
        raise InputError("Request must be an object")
    scenario = request.get("scenario")
    if scenario not in ("rover", "optical_satellite"):
        raise InputError("scenario must be rover or optical_satellite")
    task_id = request.get("task_id")
    if task_id is not None and (not isinstance(task_id, str) or not task_id):
        raise InputError("task_id must be a nonempty string")
    state = _state(request.get("initial_state"), scenario)
    env = _environment(request.get("environment", {}), scenario)
    if scenario == "rover" and not _passable(state["position"], env):
        raise InputError("Initial position is outside passable terrain")
    events = _events(request.get("events"), scenario)
    uplink = _windows(request.get("uplink_windows"), "uplink_windows")
    feedback = _windows(request.get("feedback_windows", []), "feedback_windows")
    downlink = _merge_windows(_windows(request.get("downlink_windows", []), "downlink_windows"))
    light = _merge_windows(_windows(request.get("illumination_windows", []), "illumination_windows"))
    observe = _merge_windows(_windows(request.get("observation_windows", []), "observation_windows"))
    if not uplink:
        raise InputError("At least one uplink window is required")
    start_at = _time(request["start_at"], "start_at") if "start_at" in request else uplink[0].start
    lunar_model = request.get("lunar_light")
    if lunar_model is not None:
        if scenario != "rover" or light or not isinstance(lunar_model, dict):
            raise InputError("lunar_light is rover-only and cannot be combined with illumination_windows")
        try:
            latitude = _number(lunar_model.get("latitude_deg"), "lunar_light.latitude_deg")
            longitude = _number(lunar_model.get("longitude_deg"), "lunar_light.longitude_deg")
            threshold = _number(lunar_model.get("min_sun_altitude_deg", 10), "lunar_light.min_sun_altitude_deg")
            model_start = _time(lunar_model.get("start"), "lunar_light.start")
            model_end = _time(lunar_model.get("end"), "lunar_light.end")
            step = _seconds(lunar_model.get("step_seconds", 600), "lunar_light.step_seconds", 60)
            light = [Window(left, right) for left, right in approximate_daylight_windows(
                model_start, model_end, latitude, longitude, threshold, step)]
        except (ValueError, TypeError) as exc:
            raise InputError(str(exc)) from exc
    uplink_seconds = _seconds(request.get("uplink_seconds", 1), "uplink_seconds", 1)
    propagation_seconds = _seconds(request.get("propagation_seconds", 0), "propagation_seconds")
    realtime_max_lead = _seconds(request.get("realtime_max_lead_seconds", 30), "realtime_max_lead_seconds", 1)
    if realtime_max_lead < uplink_seconds + propagation_seconds:
        raise InputError("realtime_max_lead_seconds must cover uplink and propagation")
    charge_rate = _number(request.get("solar_charge_e_per_min", 2 if scenario == "rover" else 0), "solar_charge_e_per_min", 0)
    timestamps = [start_at] + [w.start for w in uplink + feedback + downlink + light + observe] + [w.end for w in uplink + feedback + downlink + light + observe]
    timestamps += [event[field] for event in events for field in ("preferred_send", "preferred_start") if event[field] is not None]
    if len({time.tzinfo is None for time in timestamps}) != 1:
        raise InputError("All timestamps must use the same timezone convention")
    try:
        min(timestamps)
    except TypeError as exc:
        raise InputError("All timestamps must use compatible timezone offsets") from exc

    rows: list[dict[str, Any]] = []
    commands: list[dict[str, Any]] = []
    adjustments: list[dict[str, Any]] = []
    send_cursor, execute_cursor = uplink[0].start, start_at
    previous_compute = 0
    pending = deque(events)
    added = 0
    while pending:
        event = pending.popleft()
        kind = event["type"]
        if kind == "payload_power_off" and event["params"]["id"] not in state["payloads_on"]:
            adjustments.append({
                "event_id": event["id"], "action": "skip",
                "reason": f"{event['params']['id']} 载荷已关闭，跳过重复关机动作",
            })
            continue
        # Safe, bounded repair of common, unambiguous missing prerequisites.
        if kind in ("rv_target_lock", "probe_measure") and not state["payloads_on"]:
            if added >= 10:
                return _result(task_id, "conflict", [_issue("REPAIR_LIMIT", event["id"], "自动补前置动作次数已达上限")], rows, commands, adjustments, state)
            pending.appendleft(event)
            payload_id = "camera" if kind == "rv_target_lock" else "probe"
            event = {"id": f"auto_power_on_{added}", "type": "payload_power_on",
                     "params": {"id": payload_id}, "preferred_send": None, "preferred_start": None}
            adjustments.append({"event_id": event["id"], "action": "insert", "reason": f"{kind} 前自动开启 {payload_id} 载荷"})
            added += 1
        elif kind == "rv_arm_stow" and state["payloads_on"] and not state["buffered_data"]:
            if added >= 10:
                return _result(task_id, "conflict", [_issue("REPAIR_LIMIT", event["id"], "自动补前置动作次数已达上限")], rows, commands, adjustments, state)
            pending.appendleft(event)
            payload_id = sorted(state["payloads_on"])[0]
            event = {"id": f"auto_power_off_{added}", "type": "payload_power_off",
                     "params": {"id": payload_id}, "preferred_send": None, "preferred_start": None}
            adjustments.append({"event_id": event["id"], "action": "insert", "reason": f"收臂前自动关闭 {payload_id} 载荷"})
            added += 1
        elif kind in ("rv_turn", "rv_drive", "rv_nav_to") and state["arm"] == "deployed" and not state["held_sample"] and not state["payloads_on"]:
            if added >= 10:
                return _result(task_id, "conflict", [_issue("REPAIR_LIMIT", event["id"], "自动补前置动作次数已达上限")], rows, commands, adjustments, state)
            pending.appendleft(event)
            event = {"id": f"auto_stow_{added}", "type": "rv_arm_stow", "params": {}, "preferred_send": None, "preferred_start": None}
            adjustments.append({"event_id": event["id"], "action": "insert", "reason": "行驶前自动收拢空机械臂"})
            added += 1
        elif kind == "rv_arm_deploy" and state["drive"] == "moving":
            if added >= 10:
                return _result(task_id, "conflict", [_issue("REPAIR_LIMIT", event["id"], "自动补前置动作次数已达上限")], rows, commands, adjustments, state)
            pending.appendleft(event)
            event = {"id": f"auto_stop_{added}", "type": "rv_stop", "params": {}, "preferred_send": None, "preferred_start": None}
            adjustments.append({"event_id": event["id"], "action": "insert", "reason": "展臂前自动停车"})
            added += 1
        kind = event["type"]
        spec = SPECS[kind]
        prepared, issue = _prepare(event, state, env, scenario)
        if issue:
            return _result(task_id, "conflict", [issue], rows, commands, adjustments, state)
        if not within_capacity(prepared["compute"], state["compute_capacity"]):
            return _result(task_id, "conflict", [_issue("COMPUTE_EXCEEDED", event["id"], "单事件算力需求超过设备上限")], rows, commands, adjustments, state)
        preferred_send = max(send_cursor, event["preferred_send"]) if event["preferred_send"] else send_cursor
        send = _first_slot(uplink, preferred_send, uplink_seconds)
        if send is None and event["preferred_send"]:
            send = _first_slot(uplink, send_cursor, uplink_seconds)
        if send is None:
            return _result(task_id, "conflict", [_issue("NO_UPLINK_SLOT", event["id"], "没有可用的上行发送时隙")], rows, commands, adjustments, state)
        ready = max(execute_cursor, start_at, send + timedelta(seconds=uplink_seconds + propagation_seconds))
        preferred_start = event["preferred_start"]
        if preferred_start:
            ready = max(ready, preferred_start)
        energy_ready = _energy_ready(state, execute_cursor, ready, prepared["energy"], light, charge_rate)
        if energy_ready is None:
            return _result(task_id, "conflict", [_issue("INSUFFICIENT_ENERGY", event["id"], "事件会低于保底电量，且没有足够的光照空闲时间回充")], rows, commands, adjustments, state)
        ready = max(ready, energy_ready)
        allowed = None
        if prepared["light"] == "sun":
            allowed = light
        elif prepared["light"] == "observe":
            allowed = observe if scenario == "optical_satellite" else _intersect(observe, light)
        if prepared["mode"] == "D":
            allowed = downlink
        if allowed is not None:
            start = _first_slot(allowed, ready, prepared["duration"])
            if start is None and preferred_start:
                retry_ready = max(execute_cursor, start_at, send + timedelta(seconds=uplink_seconds + propagation_seconds))
                retry_energy = _energy_ready(state, execute_cursor, retry_ready, prepared["energy"], light, charge_rate)
                start = _first_slot(allowed, retry_energy, prepared["duration"]) if retry_energy else None
            if start is None:
                code = "NO_DOWNLINK_SLOT" if prepared["mode"] == "D" else "NO_LIGHT_WINDOW"
                return _result(task_id, "conflict", [_issue(code, event["id"], "没有足够长的下行或安全光照/观测窗口")], rows, commands, adjustments, state)
        else:
            start = ready
        if prepared["mode"] == "R":
            pair = _realtime_slot(uplink, feedback, send_cursor, start, prepared["duration"], uplink_seconds, propagation_seconds, realtime_max_lead)
            if pair is None:
                return _result(task_id, "conflict", [_issue("NO_REALTIME_SLOT", event["id"], "缺少相互匹配的上行和反馈窗口")], rows, commands, adjustments, state)
            send, start = pair
        before = _energy_at(state, execute_cursor, start, light, charge_rate)
        after = before - prepared["energy"]
        if after < state["energy_floor"] - 1e-9:
            return _result(task_id, "conflict", [_issue("INSUFFICIENT_ENERGY", event["id"], "执行时电量低于保底值")], rows, commands, adjustments, state)
        end = start + timedelta(seconds=prepared["duration"])
        if preferred_start and start != preferred_start:
            reason = "同设备事件顺序化或移至可用窗口"
            if preferred_start < execute_cursor and overlap_exceeds(previous_compute, prepared["compute"], state["compute_capacity"]):
                reason = f"并发算力 {previous_compute}+{prepared['compute']}>{state['compute_capacity']}，自动顺序化"
            adjustments.append({"event_id": event["id"], "field": "execute_start", "from": _format(preferred_start), "to": _format(start), "reason": reason})
        if event["preferred_send"] and send != event["preferred_send"]:
            adjustments.append({"event_id": event["id"], "field": "send_time", "from": _format(event["preferred_send"]), "to": _format(send), "reason": "移至可用上行窗口"})
        state["energy"] = after
        _apply(event, state, prepared["path"])
        row = {"id": event["id"], "type": kind, "params": event["params"],
               "mode": prepared["mode"],
               "send_time": _format(send), "execute_start": _format(start),
               "execute_end": _format(end), "energy_before": round(before, 3),
               "energy_after": round(after, 3), "compute": prepared["compute"],
               "path": [list(cell) for cell in prepared["path"]] if prepared["path"] else None}
        rows.append(row)
        for command_index, (offset, code) in enumerate(spec.codes):
            # The event reserves one uplink slot. Individual command frames are
            # transmitted at distinct instants inside that slot.
            command_send = send + timedelta(
                seconds=uplink_seconds * command_index / len(spec.codes)
            )
            commands.append({"sequence": len(commands) + 1,
                             "event_id": event["id"], "atomic_event": kind,
                             "send_time": _format(command_send),
                             "execute_time": _format(start + timedelta(seconds=offset)),
                             "instr_code": code, "params": event["params"],
                             "mode": prepared["mode"], "simulated": True})
        execute_cursor, send_cursor, previous_compute = end, send + timedelta(seconds=uplink_seconds), prepared["compute"]
    goal_issues = _goal_issues(request.get("goal_state"), state)
    if goal_issues:
        return _result(task_id, "conflict", goal_issues, rows, commands, adjustments, state)
    return _result(task_id, "feasible", [], rows, commands, adjustments, state)
