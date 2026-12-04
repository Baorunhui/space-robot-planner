"""Communication-window and event-time constraints."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from constraint_engine.common import Window, issue


def first_slot(windows: list[Window], earliest: datetime, duration: int) -> datetime | None:
    delta = timedelta(seconds=duration)
    for window in windows:
        candidate = max(window.start, earliest)
        if candidate + delta <= window.end:
            return candidate
    return None


def realtime_slot(
    uplink: list[Window], feedback: list[Window], send_floor: datetime,
    execute_floor: datetime, duration: int, uplink_seconds: int,
    propagation_seconds: int, max_lead_seconds: int,
) -> tuple[datetime, datetime] | None:
    candidates = []
    tx = timedelta(seconds=uplink_seconds)
    delay = timedelta(seconds=propagation_seconds)
    max_lead = timedelta(seconds=max_lead_seconds)
    length = timedelta(seconds=duration)
    for receive in feedback:
        for send_window in uplink:
            send_min = max(send_window.start, send_floor)
            send_max = send_window.end - tx
            if send_min > send_max:
                continue
            execute_min = max(receive.start, execute_floor, send_min + tx + delay)
            execute_max = min(receive.end - length, send_max + max_lead)
            if execute_min > execute_max:
                continue
            send = max(send_min, execute_min - max_lead)
            if send <= min(send_max, execute_min - tx - delay):
                candidates.append((send, execute_min))
    return min(candidates, key=lambda pair: (pair[1], pair[0])) if candidates else None


def inside(windows: list[Window], start: datetime, end: datetime) -> bool:
    return any(window.start <= start and end <= window.end for window in windows)


def timing_issues(
    rows: list[dict[str, Any]], uplink: list[Window], feedback: list[Window],
    uplink_seconds: int, propagation_seconds: int, max_lead_seconds: int,
) -> list[dict[str, str | None]]:
    problems = []
    previous_send = previous_end = None
    for row in rows:
        send, start, end = row["_send"], row["_start"], row["_end"]
        event_id = row["id"]
        if not inside(uplink, send, send + timedelta(seconds=uplink_seconds)) or (previous_send and send < previous_send):
            problems.append(issue("INVALID_UPLINK", event_id, "发送时刻不在可用上行窗口或与前项发送重叠"))
        if start < send + timedelta(seconds=uplink_seconds + propagation_seconds) or (previous_end and start < previous_end):
            problems.append(issue("TIME_CONFLICT", event_id, "执行早于上注到达或与前一事件重叠"))
        if row["mode"] == "R" and (not inside(feedback, start, end) or start - send > timedelta(seconds=max_lead_seconds)):
            problems.append(issue("INVALID_FEEDBACK", event_id, "实时检查未落入反馈窗口或发送过早"))
        previous_send = send + timedelta(seconds=uplink_seconds)
        previous_end = end
    return problems
