"""Synthetic inputs only. No ROS or workstation needed."""
import math
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as Msg

from execution.arm import api as arm
from execution.camera import api as camera
from .api import (ARM, OBS, JOINTS, PRESETS, UNSUPPORTED, Fault, Feedback, capabilities,
                  map_to_world, named, world_to_map)
from .runtime import Context


class Fake(Feedback):
    def __init__(self):
        scene = dict(scene_id="test", map_version="a", T_world_map=dict(x_m=0, y_m=0, yaw_rad=0),
                     bounds_mm=[0, 0, 12000, 12000], blocked_rects_mm=[], arm_extra_w=30,
                     body_radius_mm=1600, margin_mm=100, arm_zone_mm=[3000, 3000, 9000, 9000],
                     stereo=dict(baseline_m=.25, resolution=[2, 1]), capabilities=capabilities())
        self.t = 0.
        super().__init__(scene, "synthetic", lambda: self.t)
        self.sends, self.bad_stamp, self.freeze = 0, False, False
        self.goal = PRESETS["stowed"]
        for i in range(13):
            self.tick()

    def tick(self, v=0):
        self.t += .05
        self.update(round(self.t*1e9), (6., 6., 0., v, 0.), self.goal,
                    PRESETS["stowed"] if self.freeze else self.goal)

    def next_sample(self, *args):
        self.tick()
        return super().next_sample(*args)

    def send(self, target, q, cancelled):
        self.goal = q
        self.sends += 1

    def trigger(self):
        return dict(trigger_ns=10, after_seq=2)

    def pair(self, trigger, cancelled):
        header = Msg(stamp=Msg(sec=0, nanosec=10 if self.bad_stamp else 11))
        return 3, {k: (Msg(header=header, width=2, height=1, encoding="rgb8", step=6,
                            data=bytes([i, 1, 2, 3, 4, 5])),
                       Msg(header=header, width=2, height=1,
                           p=[4., 0., 0., -float(i), 0., 4., 0., 0., 0., 0., 1., 0.]))
                   for i, k in enumerate(("left", "right"))}


class Devices(unittest.TestCase):
    def setUp(self):
        self.ros = Fake()
        self.scene = self.ros.scene
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.flags = dict(arm_permitted=True, power={"stereo": "ON"}, free_mb=10)
        self.ctx = Context("R", self.ros, Path(self.folder.name),
                           lambda: {**self.ros.snapshot(), **self.flags}, lambda: False,
                           lambda row: None, confirmed=True, fixture=False)
        self.state = self.ctx.get_state()
        self.event = dict(id="E30", type="ARM_MOVE", params=dict(preset="deployed"))
        self.cam = dict(id="E31", type="ACQUIRE", params=dict(device="stereo", mode="stereo_pair", count=1))

    def apply(self, index, module=arm, **override):
        args = module.prepare(self.event if module is arm else self.cam, self.state, self.scene)["device_args"]
        cmd = dict(id=f"C{index}", event_id="E", requires=[], handler="arm" if module is arm else "camera",
                   code=(ARM if module is arm else OBS)[index], params={**args, **override})
        return module.dispatch(cmd, self.ctx)

    def test_ready_ignores_pre_drive_stop(self):
        from .ros import Session
        # The buffer already contains 600 ms of rest before the moving sample.
        self.ros.tick(.05)
        for _ in range(9):
            self.ros.tick()
        # Reading a buffered sample must not advance the synthetic clock.
        def receive(after, deadline, cancelled):
            if after >= self.ros.samples[-1]["stamp_ns"]:
                self.ros.tick()
            return Feedback.next_sample(self.ros, after, deadline, cancelled)

        self.ros.next_sample = receive
        self.ros.sequence = 1
        self.ros.services = {}
        self.ros.unique = lambda: None
        self.ros.camera = {"received_mono_s": self.ros.now()}
        before = self.ros.snapshot()
        self.assertLess(before["stopped_ms"], 500)
        ready = Session.ready(self.ros, timeout=2)
        self.assertGreater(ready["stamp_ns"], before["stamp_ns"])
        self.assertGreaterEqual(ready["stopped_ms"], 600)

    def test_coords(self):
        transform = dict(x_m=52, y_m=6, yaw_rad=math.pi/2)
        self.assertEqual(map_to_world([1000, 0], transform), [52, 7])
        self.assertEqual(world_to_map([52, 7], transform), [1000, 0])

    def test_name_order(self):
        self.assertEqual(named(JOINTS[::-1], [0, 1, 2, 3, 4]), [4, 3, 2, 1, 0])
        with self.assertRaises(Fault):
            named(JOINTS, [1, 2, 3])

    def test_moving(self):
        self.ros.tick(.03)
        self.assertEqual(self.apply(0)["reason"]["code"], "INTERLOCK")
        self.assertEqual(self.ros.sends, 0)

    def test_stale_reset(self):
        self.ros.t += 2
        self.assertEqual(self.apply(0)["reason"]["code"], "STALE_STATE")
        self.ros.t = 0
        self.ros.tick()
        self.assertIn("reset", self.ros.error)

    def test_limits(self):
        for val in [5.1, True, float("nan")]:
            self.event["params"] = {"joints_rad": {JOINTS[2]: val}}
            self.assertFalse(arm.prepare(self.event, self.state, self.scene)["ok"])
        self.event["params"] = {"joints_rad": {JOINTS[2]: .32}}
        result = arm.prepare(self.event, self.state, self.scene)
        self.assertEqual(result["delta"]["joints_rad"][2], .32)
        self.assertEqual(result["device_args"]["goal_id"], "G30")
        self.assertEqual(self.ros.sends, 0)

    def test_capabilities(self):
        for k in UNSUPPORTED:
            self.assertEqual(self.scene["capabilities"]["commands"][k], "unsupported")
        self.scene["capabilities"]["commands"].pop("ARM_EXEC")
        for kind in ["ARM_MOVE", "STORE", "SAMPLE"]:
            self.assertFalse(arm.prepare(dict(self.event, type=kind), self.state, self.scene)["ok"])

    def test_zone_permission(self):
        self.assertFalse(arm.prepare(self.event, dict(self.state, pose_mm=[1800, 2500]), self.scene)["ok"])
        self.flags["arm_permitted"] = False
        self.assertEqual(self.apply(0)["reason"]["code"], "INTERLOCK")

    def test_idempotent(self):
        for i in range(6):
            row = self.apply(i)
            self.assertEqual(row["status"], "succeeded", row)
            self.assertEqual(row, self.apply(i))
            if i == 4:
                self.assertGreaterEqual(row["actual"]["stable_ms"], 500)
        self.assertEqual(self.ros.sends, 1)
        self.assertEqual(self.apply(3, motion_id="other")["status"], "failed")

    def test_order(self):
        self.assertEqual(self.apply(3)["status"], "failed")
        self.assertEqual(self.ros.sends, 0)

    def test_fixture(self):
        self.ctx.fixture = True
        self.assertEqual(self.apply(0)["status"], "failed")

    def test_timeout_unknown(self):
        self.ros.freeze = True
        for i in range(4):
            self.assertEqual(self.apply(i)["status"], "succeeded")
        row = self.apply(4, timeout_s=.8)
        self.assertEqual((row["status"], row["reason"]["code"]), ("unknown", "TIMEOUT"))
        self.assertGreater(row["actual"]["max_error_rad"], 1)
        self.assertTrue(self.ctx.blocked)

    def test_cancel_after_execution(self):
        for i in range(4):
            self.apply(i)
        self.ctx.cancelled = lambda: True
        self.assertEqual(self.apply(4)["status"], "unknown")

    def test_pair(self):
        for i in range(4):
            row = self.apply(i, camera)
            self.assertEqual(row["status"], "succeeded", row)
        self.assertEqual(row["actual"]["count"], 1)
        self.assertEqual(row["actual"]["source"], "synthetic")

    def test_corruption(self):
        for i in range(3):
            self.apply(i, camera)
        next(self.ctx.output_dir.rglob("*.png")).write_bytes(b"bad")
        self.assertEqual(self.apply(3, camera)["status"], "failed")

    def test_power(self):
        self.flags["power"]["stereo"] = "OFF"
        self.assertFalse(camera.prepare(self.cam, self.state, self.scene)["ok"])
        with self.assertRaises(Fault):
            camera.capture_pair("OK", self.ctx)

    def test_storage(self):
        self.apply(0, camera)
        self.apply(1, camera)
        self.assertEqual(self.apply(2, camera, storage_id="../bad")["status"], "failed")
        with self.assertRaises(Fault):
            camera.capture_pair("../bad", self.ctx)

    def test_capacity_and_unknown_mode(self):
        for level in (0, float("nan"), -1):
            self.assertFalse(camera.prepare(self.cam, dict(self.state, free_mb=level), self.scene)["ok"])
        self.cam["params"]["count"] = 2
        self.assertFalse(camera.prepare(self.cam, self.state, self.scene)["ok"])

    def test_missing_dependency(self):
        cmd = dict(id="A", event_id="e", handler="arm", code=ARM[0],
                   params=dict(goal_id="G", target={"preset": "deployed"}), requires=["drive"])
        result = arm.dispatch(cmd, self.ctx)
        self.assertEqual(result["reason"]["code"], "INTERLOCK")

    def test_control_ownership(self):
        for i in range(3):
            self.apply(i)
        self.ros.tick(.08)
        self.assertEqual(self.apply(3)["status"], "failed")
        self.assertEqual(self.ros.sends, 0)

    def test_interruption(self):
        for i in range(4):
            self.apply(i)
        self.assertEqual(self.ctx.interrupt(), "unknown")
        self.assertEqual(self.apply(4)["status"], "unknown")

    def test_missing_or_invalid_pose(self):
        for pose in ([], None, {}, {"preset": "unknown"}, {"endpoint": [1, 2]},
                     {"preset": "stowed", "joints_rad": {}}, {"joints_rad": {"other": 1}}):
            result = arm.prepare(dict(self.event, params=pose), self.state, self.scene)
            self.assertNotIn("delta", result)
            self.assertTrue(result["issues"])

    def test_permission_expires(self):
        self.apply(0)
        self.apply(1)
        self.flags["fresh"] = False
        self.assertEqual(self.apply(2)["reason"]["code"], "STALE_STATE")

    def test_bound_capture_no_overwrite(self):
        token = camera.bind(self.ctx)
        try:
            meta = camera.capture_pair("O001")
            self.assertTrue(meta["valid"])
            self.assertEqual(meta["frame_seq"], 3)
            with self.assertRaises(FileExistsError):
                camera.capture_pair("O001")
        finally:
            camera.unbind(token)

    def test_old_frame(self):
        self.ros.bad_stamp = True
        with self.assertRaises(Fault):
            camera.capture_pair("old", self.ctx)
