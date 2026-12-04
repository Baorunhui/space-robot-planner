"""Energy consumption, solar charging and reserve-floor constraints."""
from __future__ import annotations

from datetime import datetime, timedelta
from math import ceil
from typing import Any

from constraint_engine.common import Window
from constraint_engine.rules.illumination import sunlit_seconds


def energy_at(
    state: dict[str, Any], idle_from: datetime, at: datetime,
    light: list[Window], charge_rate: float,
) -> float:
    charged = sunlit_seconds(light, idle_from, at) * charge_rate / 60.0
    return min(state["energy_capacity"], state["energy"] + charged)


def energy_ready(
    state: dict[str, Any], idle_from: datetime, earliest: datetime,
    cost: float, light: list[Window], charge_rate: float,
) -> datetime | None:
    if state["energy_capacity"] - cost < state["energy_floor"] - 1e-9:
        return None
    if energy_at(state, idle_from, earliest, light, charge_rate) - cost >= state["energy_floor"] - 1e-9:
        return earliest
    if charge_rate <= 0:
        return None
    energy = energy_at(state, idle_from, earliest, light, charge_rate)
    cursor = earliest
    for window in light:
        left = max(window.start, cursor)
        if window.end <= left:
            continue
        needed_seconds = (state["energy_floor"] + cost - energy) * 60 / charge_rate
        if needed_seconds <= 0:
            return left
        if (window.end - left).total_seconds() >= needed_seconds:
            return left + timedelta(seconds=ceil(needed_seconds))
        energy = min(state["energy_capacity"], energy + (window.end - left).total_seconds() * charge_rate / 60)
        cursor = window.end
    return None
