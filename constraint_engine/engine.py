"""Single public entry point integrating all scenario-specific constraints."""
from __future__ import annotations

from typing import Any

from constraint_engine.arm_scheduler import plan_task as plan_arm_task
from constraint_engine.common import InputError
from constraint_engine.mission_scheduler import plan_mission_task


def plan_task(request: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(request, dict):
        raise InputError("Request must be an object")
    scenario = request.get("scenario", "arm")
    if scenario == "arm":
        return plan_arm_task(request)
    if scenario in ("rover", "optical_satellite"):
        return plan_mission_task(request)
    raise InputError("scenario must be arm, rover or optical_satellite")


__all__ = ["InputError", "plan_task"]
