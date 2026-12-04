"""Canonical atomic-event catalog shared by planning and rule evaluation.

This file defines domain vocabulary only. Scheduling and safety decisions live
in :mod:`constraint_engine`; model calls live in :mod:`model_layer`.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass


@dataclass(frozen=True)
class ArmEventSpec:
    duration: int
    mode: str
    required_params: tuple[str, ...]
    codes: tuple[tuple[int, str], ...]


@dataclass(frozen=True)
class MissionEventSpec:
    duration: int
    energy: int
    compute: int
    mode: str
    required_params: tuple[str, ...]
    codes: tuple[tuple[int, str], ...]
    light: str = ""


ARM_CONFIGURATION_GRAPH = {
    "HB停泊构型": ["(HB组合调整构型I)"],
    "(HB组合调整构型I)": ["MA常态构型", "WA常态构型", "HB停泊构型"],
    "MA常态构型": ["(MA中间构型)", "(HB组合调整构型I)"],
    "(MA中间构型)": ["MB常态构型"],
    "MB常态构型": ["(MB中间构型)"],
    "(MB中间构型)": ["MA常态构型"],
    "WA常态构型": ["(WA中间构型)", "(HB组合调整构型I)"],
    "(WA中间构型)": ["WB常态构型"],
    "WB常态构型": ["(WB中间构型)"],
    "(WB中间构型)": ["WA常态构型"],
}


ARM_EVENTS: dict[str, ArmEventSpec] = {
    "move_to_capture_pose_linear": ArmEventSpec(40, "Q", ("adapter",), tuple((i * 8, f"mtcpl_{i + 1}") for i in range(5))),
    "init_visual_servo_state": ArmEventSpec(2, "Q", (), ((0, "ivss"),)),
    "move_to_capture_pose_visual_servo": ArmEventSpec(60, "Q", ("adapter",), tuple((i * 12, f"mtcpvs_{i + 1}") for i in range(5))),
    "capture": ArmEventSpec(10, "Q", ("end", "adapter"), ((0, "cp_1"), (2, "cp_2"), (5, "cp_3"), (7, "cp_4"))),
    "switch": ArmEventSpec(20, "Q", ("old_adapter", "new_adapter"), ((0, "sw_1"), (7, "sw_2"), (14, "sw_3"))),
    "switch_check": ArmEventSpec(1, "R", ("old_adapter", "new_adapter"), ((0, "swck"),)),
    "release_and_move_to_capture_pose": ArmEventSpec(45, "Q", ("end", "adapter"), ((0, "ramtcp_1"), (10, "ramtcp_2"), (20, "ramtcp_3"), (30, "ramtcp_4"))),
    "transform": ArmEventSpec(30, "Q", ("configuration",), ((0, "tsfm_1"), (8, "tsfm_2"), (16, "tsfm_3"), (24, "tsfm_4"))),
    "set_power_off": ArmEventSpec(5, "Q", ("adapter",), ((0, "spoff"),)),
}


MISSION_EVENTS: dict[str, MissionEventSpec] = {
    "rv_localize": MissionEventSpec(10, 2, 45, "Q", ("frame",), ((0, "NAV_SENSOR_SNAPSHOT"), (4, "NAV_POSE_SOLVE"), (8, "NAV_POSE_COMMIT"))),
    "rv_turn": MissionEventSpec(10, 3, 25, "Q", ("angle_deg",), ((0, "DRV_STEER_SET"), (2, "DRV_TURN_START"), (8, "DRV_TURN_BRAKE"))),
    "rv_drive": MissionEventSpec(20, 8, 35, "Q", ("path",), ((0, "DRV_PATH_LOAD"), (2, "DRV_MOTION_ENABLE"), (18, "DRV_WAYPOINT_VERIFY"))),
    "rv_nav_to": MissionEventSpec(60, 15, 75, "L", ("target_cell",), ((0, "NAV_GOAL_LOAD"), (3, "NAV_PLANNER_START"), (8, "NAV_TRAJECTORY_EXEC"), (55, "NAV_GOAL_VERIFY"))),
    "rv_stop": MissionEventSpec(2, 1, 5, "Q", (), ((0, "DRV_DECELERATE"), (1, "DRV_BRAKE_HOLD"))),
    "rv_arm_deploy": MissionEventSpec(20, 5, 20, "Q", (), ((0, "ARM_LATCH_RELEASE"), (3, "ARM_DEPLOY_EXEC"), (18, "ARM_DEPLOY_VERIFY"))),
    "rv_target_lock": MissionEventSpec(15, 3, 65, "Q", ("target",), ((0, "VIS_PREVIEW_CAPTURE"), (4, "VIS_TARGET_DETECT"), (12, "VIS_TARGET_LOCK")), "sun"),
    "rv_arm_align": MissionEventSpec(25, 7, 70, "Q", ("target",), ((0, "ARM_ALIGN_PLAN"), (5, "ARM_ALIGN_EXEC"), (22, "ARM_ALIGN_VERIFY"))),
    "rv_sample": MissionEventSpec(30, 10, 35, "Q", ("amount",), ((0, "SAMPLER_CONTACT"), (8, "SAMPLER_COLLECT"), (25, "SAMPLER_RETRACT"))),
    "rv_store_sample": MissionEventSpec(15, 3, 15, "Q", ("slot", "amount"), ((0, "SAMPLE_SLOT_SELECT"), (4, "SAMPLE_TRANSFER"), (12, "SAMPLE_SLOT_LATCH"))),
    "rv_arm_stow": MissionEventSpec(20, 5, 20, "Q", (), ((0, "ARM_STOW_EXEC"), (16, "ARM_LATCH_ENGAGE"), (19, "ARM_STOW_VERIFY"))),
    "payload_power_on": MissionEventSpec(10, 2, 10, "Q", ("id",), ((0, "PWR_CHANNEL_ON"), (7, "PAYLOAD_BOOT_VERIFY"))),
    "payload_point": MissionEventSpec(12, 3, 25, "Q", ("az_deg", "el_deg"), ((0, "ATT_TARGET_LOAD"), (2, "ATT_SLEW_START"), (10, "ATT_POINT_VERIFY")), "observe"),
    "cam_expose": MissionEventSpec(5, 2, 40, "Q", ("exposure_s",), ((0, "CAM_CONFIG_EXPOSURE"), (1, "CAM_SHUTTER_TRIGGER"), (4, "CAM_FRAME_VERIFY")), "observe"),
    "probe_measure": MissionEventSpec(20, 5, 50, "Q", ("mode",), ((0, "PROBE_MODE_SET"), (2, "PROBE_ACQUIRE"), (18, "PROBE_RESULT_VERIFY"))),
    "data_save": MissionEventSpec(3, 1, 15, "Q", ("product",), ((0, "DATA_PRODUCT_TAG"), (1, "DATA_STORE_WRITE"), (2, "DATA_STORE_VERIFY"))),
    "data_downlink": MissionEventSpec(30, 4, 20, "D", ("batch",), ((0, "TM_BATCH_SELECT"), (2, "TM_DOWNLINK_START"), (28, "TM_DOWNLINK_CLOSE"))),
    "payload_power_off": MissionEventSpec(3, 1, 5, "Q", ("id",), ((0, "PAYLOAD_SHUTDOWN"), (2, "PWR_CHANNEL_OFF"))),
}


ROVER_ONLY_EVENTS = {
    "rv_localize", "rv_turn", "rv_drive", "rv_nav_to", "rv_stop",
    "rv_arm_deploy", "rv_target_lock", "rv_arm_align", "rv_sample",
    "rv_store_sample", "rv_arm_stow", "probe_measure",
}


# Immutable-at-runtime reference copies.  The web configuration page changes
# only the effective dictionaries above; reset always returns to these values.
DEFAULT_ARM_EVENTS = deepcopy(ARM_EVENTS)
DEFAULT_MISSION_EVENTS = deepcopy(MISSION_EVENTS)


def event_catalog() -> dict[str, dict[str, dict]]:
    """Return a JSON-friendly snapshot of the effective event catalog."""
    def row(spec: ArmEventSpec | MissionEventSpec) -> dict:
        value = {
            "duration": spec.duration,
            "mode": spec.mode,
            "required_params": list(spec.required_params),
            "codes": [list(item) for item in spec.codes],
        }
        if isinstance(spec, MissionEventSpec):
            value.update({"energy": spec.energy, "compute": spec.compute, "light": spec.light})
        return value

    return {
        "arm": {name: row(spec) for name, spec in ARM_EVENTS.items()},
        "mission": {name: row(spec) for name, spec in MISSION_EVENTS.items()},
    }


def set_event_override(family: str, name: str, values: dict) -> dict:
    """Validate and apply an editable event override in place."""
    catalog = ARM_EVENTS if family == "arm" else MISSION_EVENTS if family == "mission" else None
    defaults = DEFAULT_ARM_EVENTS if family == "arm" else DEFAULT_MISSION_EVENTS if family == "mission" else None
    if catalog is None or name not in catalog:
        raise ValueError("未知的原子事件")
    allowed = {"duration", "mode", "codes"}
    if family == "mission":
        allowed |= {"energy", "compute"}
    if not isinstance(values, dict) or not values or set(values) - allowed:
        raise ValueError("配置中包含不可编辑字段")

    current = catalog[name]
    merged = {
        "duration": current.duration,
        "mode": current.mode,
        "required_params": current.required_params,
        "codes": current.codes,
    }
    if family == "mission":
        merged.update({"energy": current.energy, "compute": current.compute, "light": current.light})
    merged.update(values)

    if isinstance(merged["duration"], bool) or not isinstance(merged["duration"], int) or not 1 <= merged["duration"] <= 3600:
        raise ValueError("持续时间必须是 1～3600 秒的整数")
    if merged["mode"] not in {"Q", "R", "L", "D"}:
        raise ValueError("发报方式必须是 Q、R、L 或 D")
    codes = merged["codes"]
    if not isinstance(codes, (list, tuple)) or not 1 <= len(codes) <= 20:
        raise ValueError("实际指令必须包含 1～20 项")
    normalized_codes = []
    for item in codes:
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            raise ValueError("每条实际指令必须包含相对时间和指令码")
        offset, code = item
        if isinstance(offset, bool) or not isinstance(offset, int) or not 0 <= offset <= merged["duration"]:
            raise ValueError("实际指令相对时间必须位于事件持续时间内")
        if not isinstance(code, str) or not code.strip() or len(code) > 80:
            raise ValueError("实际指令码不能为空且不能超过 80 个字符")
        normalized_codes.append((offset, code.strip()))
    if len({offset for offset, _ in normalized_codes}) != len(normalized_codes):
        raise ValueError("同一原子事件的实际指令相对时间不能重复")
    normalized_codes.sort(key=lambda item: item[0])
    merged["codes"] = tuple(normalized_codes)

    if family == "mission":
        for key in ("energy", "compute"):
            if isinstance(merged[key], bool) or not isinstance(merged[key], int) or not 0 <= merged[key] <= 1000:
                raise ValueError(f"{key} 必须是 0～1000 的整数")
        catalog[name] = MissionEventSpec(**merged)
    else:
        catalog[name] = ArmEventSpec(**merged)
    return event_catalog()[family][name]


def reset_event(family: str, name: str) -> dict:
    catalog = ARM_EVENTS if family == "arm" else MISSION_EVENTS if family == "mission" else None
    defaults = DEFAULT_ARM_EVENTS if family == "arm" else DEFAULT_MISSION_EVENTS if family == "mission" else None
    if catalog is None or name not in defaults:
        raise ValueError("未知的原子事件")
    catalog[name] = defaults[name]
    return event_catalog()[family][name]
