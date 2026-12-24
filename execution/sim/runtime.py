"""One serial equipment context per run; the integrator owns scheduling and cancellation."""
import json
import re
import threading
from copy import deepcopy
from pathlib import Path

from .api import Fault, check


def ident(value):
    check(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", value),
          "PARAM_INVALID", "invalid logical ID")
    return value


def enabled(scene, device, mode, codes):
    if scene.get("capability") == "offline_example" and "capabilities" not in scene:
        return
    caps = scene.get("capabilities", {})
    check(caps.get("devices", {}).get(device) == "ros" and
          caps.get("modes", {}).get(mode) == "ros" and
          all(caps.get("commands", {}).get(code) == "ros" for code in codes),
          "UNSUPPORTED", mode)


def plan(fn):
    def prepare(event, state, scene):
        try:
            ident(event["id"])
            check(state.get("fresh") is True, "STALE_STATE", "state not fresh")
            check(state["scene_id"] == scene.get("scene_id", state["scene_id"]) and
                  state["map_version"] == scene.get("map_version", state["map_version"]),
                  "STALE_STATE", "map mismatch")
            result = fn(event, state, scene)
            if scene.get("capability") != "offline_example":
                result.update(source="ros", estimate_source="model")
            return dict(ok=True, issues=[], **result)
        except (KeyError, TypeError, AttributeError, ValueError, OverflowError, IndexError, Fault) as exc:
            code = exc.code if isinstance(exc, Fault) else (
                "NEED_INPUT" if isinstance(exc, KeyError) else "PARAM_INVALID")
            return dict(ok=False, issues=[dict(event_id=event.get("id") if isinstance(event, dict) else None,
                                              code=code, detail=str(exc))])
    return prepare


class Context:
    def __init__(self, run_id, session, output_dir, get_state, cancelled, emit, *,
                 confirmed, fixture, succeeded=lambda command_id: False):
        self.run_id, self.session = ident(run_id), session
        self.scene, self.node, self.output_dir = session.scene, session.node, Path(output_dir)
        self.get_state, self.emit = get_state, emit
        self.cancelled = lambda: self.interrupted.is_set() or cancelled()
        self.confirmed, self.fixture, self.succeeded = confirmed, fixture, succeeded
        self.cache, self.jobs, self.lock = {}, {}, threading.RLock()
        self.blocked = self.moving = False
        self.start_ns = session.snapshot()["stamp_ns"]
        self.interrupted = threading.Event()

    def sim_s(self, row):
        if row["stamp_ns"] is None or self.start_ns is None:
            return None
        return (row["stamp_ns"]-self.start_ns)/1e9

    def interrupt(self):
        """Out of band: revoke permission immediately; never claim the arm stopped."""
        self.interrupted.set()
        return "unknown" if self.moving else "cancelled"

    def state(self):
        check(self.confirmed is True and self.fixture is False and
              self.scene.get("capability") != "offline_example", "INTERLOCK", "unconfirmed or fixture")
        check(not self.blocked, "INTERLOCK", "new snapshot and replan required")
        check(not self.cancelled(), "CANCELLED", "cancel requested")
        aggregate, live = self.get_state(), self.session.snapshot()
        check(aggregate.get("fresh") is True and live["fresh"], "STALE_STATE", "feedback stale")
        check(not aggregate.get("fixture") and aggregate.get("source") != "fixture" and
              aggregate["scene_id"] == self.scene["scene_id"] == live["scene_id"] and
              aggregate["map_version"] == self.scene["map_version"] == live["map_version"],
              "STALE_STATE", "fixture or map mismatch")
        check(self.start_ns is not None and live["stamp_ns"] >= self.start_ns,
              "STALE_STATE", "run needs a valid clock at confirmation")
        return {**aggregate, **live, "sim_s": self.sim_s(live)}

    def apply(self, cmd, handler, order, step):
        cid = cmd.get("id") if isinstance(cmd, dict) else None

        def receipt(status, actual=None, reason=None):
            return dict(run_id=self.run_id, command_id=cid, sim_s=self.sim_s(self.session.snapshot()),
                        status=status, actual=actual or {}, reason=reason, source=self.session.source)

        with self.lock:
            key = None
            try:
                ident(cid)
                raw = json.dumps(cmd, sort_keys=True, allow_nan=False)
                if cid in self.cache:
                    prior, row = self.cache[cid]
                    if prior != raw:
                        return receipt("failed", reason=dict(code="PARAM_INVALID", detail="command ID reused"))
                    return deepcopy(row)
                key = cid
                check(not cmd.get("fixture") and cmd.get("source") != "fixture", "INTERLOCK", "fixture")
                check(isinstance(cmd.get("params"), dict) and isinstance(cmd.get("requires"), list),
                      "PARAM_INVALID", "params or requires")
                check(cmd["handler"] == handler and cmd["code"] in order, "UNSUPPORTED", "handler or code")
                check(self.scene["capabilities"]["commands"].get(cmd["code"]) == "ros",
                      "UNSUPPORTED", cmd["code"])
                event_id = ident(cmd["event_id"])
                for dep in cmd["requires"]:
                    ident(dep)
                    check((self.cache[dep][1]["status"] == "succeeded" if dep in self.cache
                           else self.succeeded(dep)), "INTERLOCK", "dependency "+dep)
                state = self.state()
                index = order.index(cmd["code"])
                job = self.jobs.get(handler, {})
                check(index == job.get("next", 0) and job.get("event_id", event_id) == event_id,
                      "INTERLOCK", "out-of-order command")
                check(not self.jobs or handler in self.jobs, "INTERLOCK", "device transaction active")
                self.cache[cid] = raw, receipt("accepted")
                self.emit(deepcopy(self.cache[cid][1]))
                actual = step(index, cmd["params"], state, job, self)
                check(not self.cancelled(), "CANCELLED", "cancelled during device operation")
                if index+1 == len(order):
                    self.jobs.pop(handler, None)
                else:
                    job.update(event_id=event_id, next=index+1)
                    self.jobs[handler] = job
                row = receipt("succeeded", actual)
            except Exception as exc:
                code = exc.code if isinstance(exc, Fault) else (
                    "PARAM_INVALID" if isinstance(exc, (KeyError, ValueError, TypeError, IndexError,
                                                         OverflowError, AttributeError)) else "DEVICE_LOST")
                status = "unknown" if self.moving else "cancelled" if code == "CANCELLED" else "failed"
                self.blocked = True
                row = receipt(status, getattr(exc, "actual", {}), dict(code=code, detail=str(exc)))
            if key:
                self.cache[key] = raw, deepcopy(row)
            try:
                self.emit(deepcopy(row))
            except Exception:
                self.blocked = True
                raise
            return row
