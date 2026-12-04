"""Shared validation primitives for deterministic constraint models."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from math import isfinite
from typing import Any


class InputError(ValueError):
    """Malformed request, distinct from a valid but infeasible plan."""


@dataclass(frozen=True)
class Window:
    start: datetime
    end: datetime


def parse_time(value: Any, field: str) -> datetime:
    if not isinstance(value, str):
        raise InputError(f"{field} must be an ISO timestamp")
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise InputError(f"{field} must be an ISO timestamp") from exc


def format_time(value: datetime) -> str:
    return value.isoformat()


def parse_seconds(value: Any, field: str, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise InputError(f"{field} must be an integer >= {minimum}")
    return value


def parse_number(value: Any, field: str, minimum: float | None = None) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
        raise InputError(f"{field} must be a finite number")
    if minimum is not None and value < minimum:
        raise InputError(f"{field} must be >= {minimum}")
    return float(value)


def parse_windows(value: Any, field: str) -> list[Window]:
    if not isinstance(value, list) or len(value) > 100:
        raise InputError(f"{field} must be a list of at most 100 windows")
    windows = []
    for index, item in enumerate(value):
        if not isinstance(item, dict):
            raise InputError(f"{field}[{index}] must be an object")
        start = parse_time(item.get("start"), f"{field}[{index}].start")
        end = parse_time(item.get("end"), f"{field}[{index}].end")
        try:
            if end <= start:
                raise InputError(f"{field}[{index}] must have end > start")
        except TypeError as exc:
            raise InputError("All timestamps must use the same timezone convention") from exc
        windows.append(Window(start, end))
    try:
        return sorted(windows, key=lambda item: item.start)
    except TypeError as exc:
        raise InputError("All timestamps must use the same timezone convention") from exc


def issue(code: str, event_id: str | None, message: str) -> dict[str, str | None]:
    return {"code": code, "event_id": event_id, "message": message}
