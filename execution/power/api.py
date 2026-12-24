"""Logical power switch and parameter readback adapter (no energy formula duplication)."""

from __future__ import annotations

from typing import Any


def prepare(event: dict[str, Any], state: dict[str, Any], scene: dict[str, Any]) -> dict[str, Any]:
    """Prepare POWER_SET or DEVICE_CONFIG event without ROS side effects."""
    event_type = event.get("type")
    params = event.get("params") or {}

    if event_type == "POWER_SET":
        device = params.get("device")
        target = params.get("state")
        if not device or target not in ("ON", "OFF"):
            return {
                "ok": False,
                "device_args": {},
                "duration_s": 0,
                "active_s": 0,
                "extra_w": 0,
                "delta": {},
                "issues": [{"event_id": event.get("id"), "code": "PARAM_INVALID", "detail": "device and state (ON/OFF) are required"}],
            }
        power_table = (scene.get("power_w") or {})
        if device not in power_table:
            return {
                "ok": False,
                "device_args": {},
                "duration_s": 0,
                "active_s": 0,
                "extra_w": 0,
                "delta": {},
                "issues": [{"event_id": event.get("id"), "code": "UNSUPPORTED", "detail": f"unknown power device: {device}"}],
            }
        current = (state.get("power") or {}).get(device)
        delta: dict[str, Any] = {} if current == target else {"power": {device: target}}
        return {
            "ok": True,
            "device_args": {"device": device, "state": target, "timeout_s": int(params.get("timeout_s", 5))},
            "duration_s": 2,
            "active_s": 0,
            "extra_w": 0,
            "delta": delta,
            "issues": [],
        }

    return {
        "ok": False,
        "device_args": {},
        "duration_s": 0,
        "active_s": 0,
        "extra_w": 0,
        "delta": {},
        "issues": [{"event_id": event.get("id"), "code": "UNSUPPORTED", "detail": f"unsupported event type for power handler: {event_type}"}],
    }


def dispatch(command: dict[str, Any], context: Any) -> dict[str, Any]:
    """Execute PWR_SWITCH / PWR_VERIFY logically against context state."""
    code = command.get("code")
    params = command.get("params") or {}
    run_id = context.run_id
    command_id = command.get("id")
    state = context.get_state()
    sim_s = state.get("sim_s", 0)

    if code == "PWR_SWITCH":
        device = params.get("device")
        target = params.get("state")
        if not device or target not in ("ON", "OFF"):
            return {
                "run_id": run_id,
                "command_id": command_id,
                "status": "failed",
                "reason": {"code": "PARAM_INVALID", "detail": "invalid device or target state"},
                "sim_s": sim_s,
                "actual": None,
                "source": "model",
            }
        power = state.setdefault("power", {})
        power[device] = target
        return {
            "run_id": run_id,
            "command_id": command_id,
            "status": "succeeded",
            "reason": None,
            "sim_s": sim_s,
            "actual": {"device": device, "state": target},
            "source": "model",
        }

    if code == "PWR_VERIFY":
        device = params.get("device")
        expected = params.get("state")
        actual = (state.get("power") or {}).get(device)
        if actual == expected:
            return {
                "run_id": run_id,
                "command_id": command_id,
                "status": "succeeded",
                "reason": None,
                "sim_s": sim_s,
                "actual": {"device": device, "state": actual},
                "source": "model",
            }
        return {
            "run_id": run_id,
            "command_id": command_id,
            "status": "failed",
            "reason": {"code": "INTERLOCK", "detail": f"power readback mismatch: expected {expected}, got {actual}"},
            "sim_s": sim_s,
            "actual": {"device": device, "state": actual},
            "source": "model",
        }

    return {
        "run_id": run_id,
        "command_id": command_id,
        "status": "failed",
        "reason": {"code": "UNSUPPORTED", "detail": f"unsupported command code for power handler: {code}"},
        "sim_s": sim_s,
        "actual": None,
        "source": "model",
    }
