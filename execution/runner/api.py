"""Command compiler (03 -> 04) and offline/injectable execution runner (05)."""

from __future__ import annotations

import copy
from datetime import datetime, timedelta
from typing import Any, Callable

from rover_v1.ports import (
    CONTRACT_VERSION,
    ContractError,
    load_bindings,
    load_catalog,
)


def _parse_utc(stamp: str) -> datetime:
    return datetime.fromisoformat(stamp.replace("Z", ""))


def _fmt_utc(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S")


def compile_commands(
    plan: dict[str, Any],
    *,
    send_start_utc: str | None = None,
    send_interval_s: int = 1,
    capabilities: dict[str, Any] | None = None,
    allow_fixture: bool = False,
) -> dict[str, Any]:
    """Compile a feasible 03 plan into a 04 command queue using catalog & bindings.

    Rejects non-feasible plans, missing required parameters, unsupported events/codes,
    invalid offsets, and (unless allow_fixture=True for offline compilation) fixture plans.
    """
    if plan.get("status") != "feasible":
        raise ContractError("PARAM_INVALID", f"plan status must be feasible, got {plan.get('status')!r}")

    is_fixture = bool(plan.get("fixture"))
    if is_fixture and not allow_fixture:
        raise ContractError("UNSUPPORTED", "fixture plan is rejected by real command compiler")

    catalog = load_catalog()
    bindings = load_bindings()
    event_to_group = {e["code"]: e["group"] for e in catalog["events"]}
    groups = catalog["groups"]

    events = plan.get("events") or []
    if not events:
        raise ContractError("PARAM_INVALID", "plan contains no events")

    first_start = _parse_utc(events[0]["start_utc"])
    if send_start_utc is not None:
        base_send = _parse_utc(send_start_utc)
    else:
        # Derive send window from total command count when caller does not override.
        total_cmds = 0
        for ev in events:
            grp = event_to_group.get(ev.get("type"))
            if grp is None:
                raise ContractError("UNSUPPORTED", f"unknown event type: {ev.get('type')}", ev.get("id"))
            total_cmds += len(groups[grp])
        base_send = first_start - timedelta(seconds=max(total_cmds * send_interval_s, 0))

    commands: list[dict[str, Any]] = []
    seq = 1
    prev_cmd_id: str | None = None

    for ev in events:
        ev_id = ev.get("id")
        ev_type = ev.get("type")
        group_name = event_to_group.get(ev_type)
        if group_name is None:
            raise ContractError("UNSUPPORTED", f"unknown event type: {ev_type}", ev_id)

        group_entries = groups[group_name]
        offsets = ev.get("command_offsets_s") or []
        if len(offsets) != len(group_entries):
            raise ContractError(
                "PARAM_INVALID",
                f"command_offsets_s length {len(offsets)} != group {group_name} length {len(group_entries)}",
                ev_id,
            )
        if any(offsets[i] >= offsets[i + 1] for i in range(len(offsets) - 1)):
            raise ContractError("PARAM_INVALID", "command_offsets_s must be strictly increasing", ev_id)

        ev_start = _parse_utc(ev["start_utc"])
        ev_end = _parse_utc(ev["end_utc"])
        device_args = ev.get("device_args") or {}

        for entry, offset in zip(group_entries, offsets):
            code = entry["code"]
            binding = bindings.get(code)
            if binding is None:
                raise ContractError("UNSUPPORTED", f"no binding found for command code: {code}", ev_id)

            handler = binding["handler"]
            if capabilities is not None:
                cap_modes = capabilities.get("commands") or {}
                if cap_modes.get(code) == "unsupported":
                    raise ContractError("UNSUPPORTED", f"command {code} is unsupported by session capabilities", ev_id)

            cmd_params: dict[str, Any] = {}
            for req_key in binding["required"]:
                if req_key not in device_args:
                    raise ContractError(
                        "NEED_INPUT",
                        f"missing required param {req_key!r} for {code}",
                        ev_id,
                    )
                cmd_params[req_key] = copy.deepcopy(device_args[req_key])

            exec_dt = ev_start + timedelta(seconds=offset)
            if exec_dt > ev_end:
                raise ContractError(
                    "NO_WINDOW",
                    f"command {code} execute time {_fmt_utc(exec_dt)} exceeds event end {_fmt_utc(ev_end)}",
                    ev_id,
                )

            send_dt = base_send + timedelta(seconds=(seq - 1) * send_interval_s)
            if send_dt > exec_dt:
                raise ContractError(
                    "NO_WINDOW",
                    f"command {code} send time {_fmt_utc(send_dt)} is after execute time {_fmt_utc(exec_dt)}",
                    ev_id,
                )

            cmd_id = f"C{seq:02d}"
            commands.append(
                {
                    "id": cmd_id,
                    "event_id": ev_id,
                    "seq": seq,
                    "code": code,
                    "handler": handler,
                    "params": cmd_params,
                    "send_utc": _fmt_utc(send_dt),
                    "execute_utc": _fmt_utc(exec_dt),
                    "mode": "Q",
                    "requires": [] if prev_cmd_id is None else [prev_cmd_id],
                    "guard_ref": ev_id,
                }
            )
            prev_cmd_id = cmd_id
            seq += 1

    return {
        "version": CONTRACT_VERSION,
        "task_id": plan["task_id"],
        "plan_id": plan["plan_id"],
        "scene_id": plan["scene_id"],
        "map_version": plan["map_version"],
        "revision": plan["revision"],
        "fixture": is_fixture,
        "commands": commands,
    }


class ExecutionContext:
    """Local context passed to device dispatch(command, context)."""

    def __init__(
        self,
        run_id: str,
        state: dict[str, Any],
        scene: dict[str, Any],
        emit_fn: Callable[[dict[str, Any]], None],
        cancelled_fn: Callable[[], bool],
    ) -> None:
        self.run_id = run_id
        self._state = state
        self.scene = scene
        self._emit = emit_fn
        self._cancelled = cancelled_fn

    def get_state(self) -> dict[str, Any]:
        return self._state

    def cancelled(self) -> bool:
        return self._cancelled()

    def emit(self, receipt: dict[str, Any]) -> None:
        self._emit(receipt)


class Runner:
    """In-memory execution runner enforcing idempotency, failure stop, and cancel."""

    def __init__(
        self,
        handlers: dict[str, Callable[[dict[str, Any], ExecutionContext], dict[str, Any]]] | None = None,
        *,
        allow_fixture: bool = False,
    ) -> None:
        self.handlers = dict(handlers or {})
        self.allow_fixture = allow_fixture
        self._plans: dict[str, dict[str, Any]] = {}
        self._queues: dict[str, dict[str, Any]] = {}
        self._runs: dict[str, dict[str, Any]] = {}
        self._receipts: dict[str, list[dict[str, Any]]] = {}
        self._cancelled: set[str] = set()

    def register_plan(self, plan: dict[str, Any], command_queue: dict[str, Any]) -> None:
        plan_id = plan["plan_id"]
        self._plans[plan_id] = copy.deepcopy(plan)
        self._queues[plan_id] = copy.deepcopy(command_queue)

    def start(
        self,
        plan_id: str,
        run_id: str,
        *,
        initial_state: dict[str, Any],
        scene: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Start a run for plan_id/run_id. Duplicate run_id returns existing result."""
        if run_id in self._runs:
            return copy.deepcopy(self._runs[run_id])

        if plan_id not in self._plans or plan_id not in self._queues:
            raise ContractError("PARAM_INVALID", f"unknown plan_id: {plan_id}")

        plan = self._plans[plan_id]
        queue = self._queues[plan_id]

        if (plan.get("fixture") or queue.get("fixture")) and not self.allow_fixture:
            raise ContractError("UNSUPPORTED", "fixture plan/queue cannot enter real execution runner")

        state = copy.deepcopy(initial_state)
        scene_data = copy.deepcopy(scene or {})
        receipts: list[dict[str, Any]] = []
        self._receipts[run_id] = receipts

        def emit(receipt: dict[str, Any]) -> None:
            receipts.append(copy.deepcopy(receipt))

        ctx = ExecutionContext(
            run_id=run_id,
            state=state,
            scene=scene_data,
            emit_fn=emit,
            cancelled_fn=lambda: run_id in self._cancelled,
        )

        run_record: dict[str, Any] = {
            "version": CONTRACT_VERSION,
            "task_id": plan["task_id"],
            "plan_id": plan["plan_id"],
            "scene_id": plan["scene_id"],
            "map_version": plan["map_version"],
            "revision": plan["revision"],
            "fixture": bool(plan.get("fixture")),
            "run_id": run_id,
            "status": "running",
            "event_id": None,
            "command_id": None,
            "stamp_utc": None,
            "state": state,
            "feedback": {"source": "fixture" if plan.get("fixture") else "runner"},
            "reason": None,
        }
        self._runs[run_id] = run_record

        completed_cmds: set[str] = set()
        for cmd in queue["commands"]:
            if run_id in self._cancelled:
                run_record["status"] = "cancelled"
                run_record["reason"] = {"code": "INTERLOCK", "detail": "run cancelled before command dispatch"}
                return copy.deepcopy(run_record)

            # Enforce predecessor requirements.
            missing = [req for req in (cmd.get("requires") or []) if req not in completed_cmds]
            if missing:
                run_record["status"] = "failed"
                run_record["event_id"] = cmd["event_id"]
                run_record["command_id"] = cmd["id"]
                run_record["stamp_utc"] = cmd["execute_utc"]
                run_record["reason"] = {
                    "code": "INTERLOCK",
                    "detail": f"command {cmd['id']} blocked by unfinished requires: {missing}",
                }
                return copy.deepcopy(run_record)

            handler = self.handlers.get(cmd["handler"])
            if handler is None:
                run_record["status"] = "failed"
                run_record["event_id"] = cmd["event_id"]
                run_record["command_id"] = cmd["id"]
                run_record["stamp_utc"] = cmd["execute_utc"]
                run_record["reason"] = {
                    "code": "UNSUPPORTED",
                    "detail": f"no handler registered for {cmd['handler']}",
                }
                return copy.deepcopy(run_record)

            run_record["event_id"] = cmd["event_id"]
            run_record["command_id"] = cmd["id"]
            run_record["stamp_utc"] = cmd["execute_utc"]

            receipt = handler(cmd, ctx)
            emit(receipt)
            status = receipt.get("status")
            if status == "succeeded":
                completed_cmds.add(cmd["id"])
                continue

            if status == "cancelled":
                run_record["status"] = "cancelled"
            elif status == "unknown":
                run_record["status"] = "unknown"
            else:
                run_record["status"] = "failed"

            run_record["reason"] = receipt.get("reason") or {
                "code": "INTERLOCK",
                "detail": f"command {cmd['id']} ended with status {status}",
            }
            return copy.deepcopy(run_record)

        run_record["status"] = "succeeded"
        run_record["reason"] = None
        return copy.deepcopy(run_record)

    def status(self, run_id: str) -> dict[str, Any]:
        if run_id not in self._runs:
            raise ContractError("PARAM_INVALID", f"unknown run_id: {run_id}")
        return copy.deepcopy(self._runs[run_id])

    def receipts(self, run_id: str) -> list[dict[str, Any]]:
        if run_id not in self._receipts:
            raise ContractError("PARAM_INVALID", f"unknown run_id: {run_id}")
        return copy.deepcopy(self._receipts[run_id])

    def cancel(self, run_id: str) -> dict[str, Any]:
        self._cancelled.add(run_id)
        if run_id not in self._runs:
            raise ContractError("PARAM_INVALID", f"unknown run_id: {run_id}")
        run_record = self._runs[run_id]
        if run_record["status"] in ("queued", "running"):
            run_record["status"] = "cancelled"
            run_record["reason"] = {"code": "INTERLOCK", "detail": "cancelled by operator"}
        return copy.deepcopy(run_record)
