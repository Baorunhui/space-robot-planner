"""Arm event validation and six-command transaction."""
import math
from copy import deepcopy

from execution.sim.api import ARM, JOINTS, LIMITS, PRESETS, Fault, check, number
from execution.sim.runtime import enabled, ident, plan


def resolve(target, current, scene):
    check(isinstance(target, dict), "PARAM_INVALID", "target object required")
    check(len(current) == 5 and all(number(a) for a in current), "STALE_STATE", "five valid joints")
    if set(target) == {"preset"}:
        enabled(scene, "arm", "ARM_MOVE.preset", ARM)
        check(target["preset"] in PRESETS, "UNSUPPORTED", "unknown preset")
        return PRESETS[target["preset"]].copy()
    check(set(target) == {"joints_rad"}, "UNSUPPORTED", "one preset or named joints only; no IK")
    enabled(scene, "arm", "ARM_MOVE.joints_rad", ARM)
    group = target["joints_rad"]
    check(isinstance(group, dict) and group and set(group) <= set(JOINTS), "PARAM_INVALID", "joint names")
    goal = [group.get(k, q) for k, q in zip(JOINTS, current)]
    for k, q, limit, old in zip(JOINTS, goal, LIMITS, current):
        check(number(q) and (limit is None or abs(q) <= limit), "PARAM_INVALID", "angle: "+k)
        check(abs(q-old) <= 16, "UNSUPPORTED", "split large move: "+k)
    return goal


def guard(s, scene, live):
    v, w = s["speed_mm_s"], s.get("angular_rad_s", 0)
    check(number(v) and number(w) and abs(v) <= 10 and abs(w) <= .01, "INTERLOCK", "vehicle moving")
    if live:
        check(s["stopped_ms"] >= 500 and s.get("arm_permitted") is True, "INTERLOCK", "settling or no permit")
    check(s.get("arm_permitted", True) is True, "INTERLOCK", "permission denied")
    x, y = s["pose_mm"]
    a, b, c, d = scene["bounds_mm"]
    margin = scene["body_radius_mm"] + scene["margin_mm"]
    check(a+margin <= x <= c-margin and b+margin <= y <= d-margin, "TERRAIN_BLOCKED", "terrain margin")
    if scene.get("capability") != "offline_example" or "arm_zone_mm" in scene:
        a, b, c, d = scene["arm_zone_mm"]
        check(a <= x <= c and b <= y <= d, "TERRAIN_BLOCKED", "arm work zone")
    for a, b, c, d in scene["blocked_rects_mm"]:
        check(not (a-margin <= x <= c+margin and b-margin <= y <= d+margin),
              "TERRAIN_BLOCKED", "blocked rectangle")


@plan
def prepare(event, state, scene):
    check(event["type"] == "ARM_MOVE", "UNSUPPORTED", "TOOL/BIN and sampling unavailable")
    target = deepcopy(event["params"])
    goal = resolve(target, state["joints_rad"], scene)
    guard(state, scene, False)
    suffix = event["id"].removeprefix("E")
    args = dict(goal_id=ident("G"+suffix), motion_id=ident("M"+suffix), target=target,
                limits_id="arm_default", joint_tol_rad=.05, scene_id=state["scene_id"],
                stable_ms=500, timeout_s=20, hold=True)
    travel = max(abs(a-b) for a, b in zip(state["joints_rad"], goal))
    active = max(10, math.ceil(travel/1.6+.5))
    check(active <= 18, "UNSUPPORTED", "split movement to respect timeout")
    check(number(scene["arm_extra_w"]) and scene["arm_extra_w"] >= 0, "PARAM_INVALID", "power")
    return dict(device_args=args, duration_s=active+5, active_s=active, extra_w=scene["arm_extra_w"],
                delta=dict(arm=target.get("preset", "custom"), joints_rad=goal))


def compare(sample, goal):
    target, actual = sample["targets_rad"], sample["joints_rad"]
    check(len(actual) == len(target) == 5 and all(number(n) for n in actual+target),
          "DEVICE_LOST", "invalid arm sample")
    errors = [abs(a-b) for a, b in zip(target, actual)]
    return dict(names=list(JOINTS), requested_rad=goal, target_rad=target, actual_rad=actual,
                abs_error_rad=errors, max_error_rad=max(errors), stamp_ns=sample["stamp_ns"],
                confirmed_target=max(abs(a-b) for a, b in zip(target, goal)) <= 1e-6)


def monitor(ctx, job, stable_ms, deadline):
    session = ctx.session
    after = job["sent"]
    first, last = None, None
    try:
        while True:
            sample = session.next_sample(after, deadline, ctx.cancelled)
            guard(ctx.state(), ctx.scene, True)
            check(sample["stopped_ms"] >= 500, "INTERLOCK", "vehicle moved during operation")
            stamp = sample["stamp_ns"]
            if stamp-after > 150000000:
                first = None
            after = stamp
            last = compare(sample, job["q"])
            if not last["confirmed_target"]:
                check(not stable_ms or stamp < job["ack"], "INTERLOCK", "target changed")
                continue
            if not stable_ms:
                job["ack"] = stamp
                return last
            if last["max_error_rad"] > job["tol"]:
                first = None
                continue
            if first is None:
                first = stamp
            if (stamp-first)/1e6 >= stable_ms:
                current = compare(ctx.state(), job["q"])
                check(current["confirmed_target"] and current["max_error_rad"] <= job["tol"],
                      "INTERLOCK", "lost pose")
                return dict(last, stable_ms=(stamp-first)/1e6, reached=True)
    except Fault as exc:
        exc.actual = dict(last or {}, motion_id=job["motion_id"], reached=False)
        raise


def step(i, p, state, job, ctx):
    guard(state, ctx.scene, True)
    if i <= 3:
        current = compare(state, state["targets_rad"])
        check(current["max_error_rad"] <= .05, "INTERLOCK", "another arm motion in progress")
    if i == 0:
        job.update(goal_id=ident(p["goal_id"]), target=deepcopy(p["target"]),
                   q=resolve(p["target"], state["joints_rad"], ctx.scene))
        return dict(goal_id=job["goal_id"], requested_rad=job["q"], map_version=state["map_version"])
    if i <= 3:
        check(p["goal_id"] == job["goal_id"], "PARAM_INVALID", "goal ID")
    if i == 1:
        check(p["limits_id"] == "arm_default" and number(p["joint_tol_rad"]) and
              0 < p["joint_tol_rad"] <= .05, "PARAM_INVALID", "limits")
        job["tol"] = p["joint_tol_rad"]
        return dict(limits_id="arm_default", joint_tol_rad=job["tol"], limits_abs_rad=list(LIMITS))
    if i == 2:
        check(p["scene_id"] == state["scene_id"], "STALE_STATE", "scene changed")
        job["pose"] = state["pose_mm"]
        return dict(permitted=True, stopped_ms=state["stopped_ms"], pose_mm=job["pose"])
    if i == 3:
        check(sum((a-b)**2 for a, b in zip(job["pose"], state["pose_mm"])) <= 50**2,
              "INTERLOCK", "moved from permitted point")
        check(resolve(job["target"], state["joints_rad"], ctx.scene) == job["q"],
              "STALE_STATE", "partial goal changed")
        check(max(abs(q-a) for q, a in zip(job["q"], state["joints_rad"])) <= 28,
              "UNSUPPORTED", "split movement")
        job.update(motion_id=ident(p["motion_id"]), sent=state["stamp_ns"], start=ctx.session.now())
        ctx.moving = True
        ctx.session.send(job["target"], job["q"], ctx.cancelled)
        ack = monitor(ctx, job, 0, job["start"]+5)
        return dict(ack, motion_id=job["motion_id"], event_status="running")
    check(p["motion_id"] == job["motion_id"], "PARAM_INVALID", "motion ID")
    if i == 4:
        stable, timeout = p["stable_ms"], p["timeout_s"]
        check(number(stable) and stable >= 500 and number(timeout) and 0 < timeout <= 60
              and p["joint_tol_rad"] == job["tol"], "PARAM_INVALID", "verify parameters")
        result = monitor(ctx, job, stable, job["start"]+timeout)
        ctx.moving = False
        return dict(result, motion_id=job["motion_id"])
    check(p["hold"] is True, "UNSUPPORTED", "no release mode")
    current = compare(state, job["q"])
    check(current["confirmed_target"] and current["max_error_rad"] <= job["tol"], "INTERLOCK", "pose lost")
    return dict(current, motion_id=job["motion_id"], arm=state["arm"], hold=True)


def dispatch(command, context):
    return context.apply(command, "arm", ARM, step)
