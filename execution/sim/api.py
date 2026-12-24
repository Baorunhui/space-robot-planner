"""Flight v1. Scene and feedback without a ROS import or an implicit connection."""
import json
import math
import os
import threading
import time
from collections import deque
from contextvars import ContextVar
from copy import deepcopy
from pathlib import Path

ROOT = "/mnt/dataset/omnilrs/martian_isaacsim"
JOINTS = ("arm_01_joint", "arm_02_joint", "arm_03_joint", "arm_04_joint", "arm_tools_joint")
PRESETS = {"stowed": [-1.57, -.4, -1.1, -1.57, -1.57], "deployed": [0., -.5, 3., 1., 0.]}
LIMITS = (1.57, 1.57, 5., 1.57, None)
ARM = "ARM_GOAL_LOAD ARM_LIMIT_SET ARM_PREPARE ARM_EXEC ARM_VERIFY ARM_END".split()
OBS = "OBS_SETUP OBS_TRIGGER OBS_SAVE OBS_VERIFY".split()
UNSUPPORTED = "TOOL_PREPARE TOOL_RUN TOOL_VERIFY TOOL_SAFE BIN_SELECT TOOL_RELEASE BIN_VERIFY".split()
_current = ContextVar("flight_session", default=None)


def capabilities():
    return dict(devices=dict(arm="ros", stereo="ros", stereo_power="model", tool="unsupported",
                             bin="unsupported", light="model"),
                modes={"ARM_MOVE.preset": "ros", "ARM_MOVE.joints_rad": "ros",
                       "ARM_MOVE.endpoint": "unsupported", "ACQUIRE.stereo_pair": "ros",
                       "SAMPLE": "unsupported", "STORE": "unsupported"},
                commands={**dict.fromkeys(ARM + OBS, "ros"), **dict.fromkeys(UNSUPPORTED, "unsupported")})


def map_to_world(xy, transform):
    a = transform["yaw_rad"]
    x, y = (v / 1000 for v in xy)
    return [transform["x_m"] + x*math.cos(a) - y*math.sin(a),
            transform["y_m"] + x*math.sin(a) + y*math.cos(a)]


def world_to_map(xy, transform):
    a = transform["yaw_rad"]
    x, y = xy[0]-transform["x_m"], xy[1]-transform["y_m"]
    return [round(1000*(x*math.cos(a) + y*math.sin(a))),
            round(1000*(-x*math.sin(a) + y*math.cos(a)))]


def get_scene(root=None):
    """Device portion of scene. Schedules and bus power budgets are supplied by integration."""
    if root is None and _current.get() is not None:
        return deepcopy(_current.get().scene)
    base = Path(root or os.getenv("MARTIAN_ROOT", ROOT))
    seq = json.loads((base / "configs/sequence_clean.json").read_text())
    frame = seq["frames"][0]
    m = frame["body_world"]
    x, y, z = [row[3] for row in m[:3]]
    yaw = math.atan2(m[1][0], m[0][0])
    transform = dict(x_m=x-6, y_m=y-6, yaw_rad=0.)
    return dict(scene_id="mars-curiosity-rtx", map_version="local12-v1", frame="mars_local",
                source="configs/sequence_clean.json#frames/0", T_world_map=transform,
                bounds_mm=[0, 0, 12000, 12000], blocked_rects_mm=[], obstacles_surveyed=False,
                body_radius_mm=1600, margin_mm=100, arm_zone_mm=[3000, 3000, 9000, 9000],
                initial=dict(world_m=[x, y, z], pose_mm=world_to_map([x, y], transform),
                             heading_deg=math.degrees(yaw) % 360),
                light=dict(utc=frame["UTC_SCET"], to_sun_world=frame["sun_world"],
                           source="sequence_clean frame 0 / martian.usda /World/Lighting/Sun",
                           dynamic=False, source_sun_index=frame["source_sun_index"]),
                arm_extra_w=40, pair_mb=7, budget_source="model", spin_in_place=False,
                capability="curiosity_kinematics_rtx", capabilities=capabilities(),
                joint_names=list(JOINTS), limits_abs_rad=list(LIMITS), presets=deepcopy(PRESETS),
                stereo=dict(baseline_m=seq["baseline_m"], resolution=seq["resolution"]))


class Fault(Exception):
    def __init__(self, code, detail):
        self.code, self.detail = code, detail
        super().__init__(f"{code}: {detail}")


def check(condition, code, detail):
    if not condition:
        raise Fault(code, detail)


def number(n):
    return type(n) in (int, float) and math.isfinite(n)


def named(names, values):
    check(len(names) == len(values) == len(set(names)), "DEVICE_LOST", "invalid joint array")
    pairs = dict(zip(names, values))
    check(all(number(pairs.get(k)) for k in JOINTS), "DEVICE_LOST", "missing or nonfinite joint")
    return [pairs[k] for k in JOINTS]


class Feedback:
    """One complete sample per /clock stamp. Wall time and simulation time are distinct."""
    def __init__(self, scene, source, now=time.monotonic):
        self.scene, self.source, self.now = scene, source, now
        self.cv = threading.Condition()
        self.samples = deque(maxlen=256)
        self.error = self.origin = self.stop_from = self.last_clock = None
        self.node = None

    def fail(self, detail):
        with self.cv:
            self.error = detail
            self.cv.notify_all()

    def update(self, stamp, odom, target, actual, received=None):
        with self.cv:
            prev = self.samples[-1] if self.samples else None
            if prev and stamp <= prev["stamp_ns"]:
                if stamp < prev["stamp_ns"]:
                    self.fail("clock reset, renew session and plan")
                return
            now = self.now()
            if self.origin is None:
                self.origin = stamp
            x, y, yaw, v, w = odom
            check(all(number(n) for n in odom), "DEVICE_LOST", "bad odometry")
            if not prev or stamp-prev["stamp_ns"] > 150000000 or now-prev["received_mono_s"] > .6:
                self.stop_from = None
            if abs(v) > .010 or abs(w) > .01:
                self.stop_from = None
            elif self.stop_from is None:
                self.stop_from = stamp
            label = next((k for k, q in PRESETS.items()
                          if max(abs(u-v) for u, v in zip(q, actual)) <= .05), "custom")
            tr = self.scene["T_world_map"]
            self.samples.append(dict(scene_id=self.scene["scene_id"], map_version=self.scene["map_version"],
                sim_s=(stamp-self.origin)/1e9, stamp_ns=stamp, received_mono_s=now if received is None else received,
                source=self.source, arm=label, joints_rad=list(actual), targets_rad=list(target),
                frame_id="world", child_frame_id="rover", world_xy_m=[x, y],
                pose_mm=world_to_map([x, y], tr), heading_deg=math.degrees(yaw-tr["yaw_rad"]) % 360,
                speed_mm_s=v*1000, angular_rad_s=w,
                stopped_ms=0 if self.stop_from is None else (stamp-self.stop_from)/1e6))
            self.cv.notify_all()

    def snapshot(self):
        with self.cv:
            result = deepcopy(self.samples[-1]) if self.samples else dict(
                source=self.source, sim_s=None, stamp_ns=None, received_mono_s=None)
            result["fresh"] = bool(self.samples and not self.error and
                                   self.now()-result["received_mono_s"] <= 1.)
            result["error"] = self.error
            result["camera"] = deepcopy(getattr(self, "camera", None))
            if result["camera"]:
                result["camera"]["fresh"] = self.now()-result["camera"]["received_mono_s"] <= 2
            return result

    def next_sample(self, after, deadline, cancelled):
        with self.cv:
            while True:
                check(not cancelled(), "CANCELLED", "operation cancelled")
                check(not self.error, "DEVICE_LOST", self.error)
                remaining = deadline-self.now()
                check(remaining > 0, "TIMEOUT", "feedback deadline")
                check(not self.samples or self.snapshot()["fresh"], "STALE_STATE", "feedback stale")
                for row in self.samples:
                    if row["stamp_ns"] > after:
                        return deepcopy(row)
                self.cv.wait(min(.08, remaining))


def snapshot(session=None):
    active = session or _current.get()
    check(active is not None, "DEVICE_LOST", "open a session first")
    return active.snapshot()


def connect(domain, root=None):
    from .ros import Session
    return Session(domain, get_scene(root or os.getenv("MARTIAN_ROOT", ROOT)))
