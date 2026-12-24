"""Offline demo: 03 -> 04 compilation, 05 status, and E02 failure blocking E03."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from execution.power import api as power_api
from rover_v1.ports import ContractError, load_json

from .api import Runner, compile_commands


def _make_stub_handler(fail_event: str | None = None, fail_code: str = "DRV_VERIFY"):
    def _dispatch(command: dict[str, Any], context: Any) -> dict[str, Any]:
        if fail_event and command["event_id"] == fail_event and command["code"] == fail_code:
            return {
                "run_id": context.run_id,
                "command_id": command["id"],
                "status": "failed",
                "reason": {"code": "TIMEOUT", "detail": f"simulated failure on {fail_event}/{fail_code}"},
                "sim_s": context.get_state().get("sim_s", 0),
                "actual": {"speed_mm_s": 120},
                "source": "fixture",
            }
        return {
            "run_id": context.run_id,
            "command_id": command["id"],
            "status": "succeeded",
            "reason": None,
            "sim_s": context.get_state().get("sim_s", 0),
            "actual": {"ok": True},
            "source": "fixture",
        }

    return _dispatch


def main() -> int:
    parser = argparse.ArgumentParser(description="Compile 03->04 and demonstrate E02 failure blocking E03.")
    parser.add_argument("--fixtures", type=Path, default=Path("rover_v1/examples"))
    parser.add_argument("--out", type=Path, default=Path("out/runner"))
    args = parser.parse_args()

    req = load_json(args.fixtures / "01_request.json")
    plan = load_json(args.fixtures / "03_plan.json")
    expected_cmds = load_json(args.fixtures / "04_commands.json")

    compiled = compile_commands(
        plan,
        send_start_utc="2027-01-05T10:00:00",
        send_interval_s=1,
        allow_fixture=True,
    )
    matches_example = compiled == expected_cmds

    # Verify real compiler rejects fixture plans by default.
    fixture_rejected = False
    try:
        compile_commands(plan, allow_fixture=False)
    except ContractError:
        fixture_rejected = True

    handlers = {
        "power": power_api.dispatch,
        "drive": _make_stub_handler(fail_event="E02", fail_code="DRV_VERIFY"),
        "arm": _make_stub_handler(),
        "camera": _make_stub_handler(),
    }
    runner = Runner(handlers=handlers, allow_fixture=True)
    runner.register_plan(plan, compiled)
    run_status = runner.start(plan["plan_id"], "R01-demo", initial_state=req["state"], scene=req["scene"])
    receipts = runner.receipts("R01-demo")
    executed_events = sorted({cmd["event_id"] for cmd in compiled["commands"] if cmd["id"] in {r["command_id"] for r in receipts}})
    e03_started = "E03" in executed_events

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "04_commands.compiled.json").write_text(
        json.dumps(compiled, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (args.out / "05_run.e02_fail.json").write_text(
        json.dumps(run_status, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(f"compile 03->04 commands: {len(compiled['commands'])} | exact_match_04: {matches_example}")
    print(f"real_compiler_rejects_fixture: {fixture_rejected}")
    print(f"run_status: {run_status['status']} | stopped_at: {run_status['event_id']}/{run_status['command_id']}")
    print(f"executed_events: {executed_events} | E03_started: {e03_started}")
    return 0 if (matches_example and fixture_rejected and not e03_started) else 1


if __name__ == "__main__":
    raise SystemExit(main())
