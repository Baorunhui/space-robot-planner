"""Isolated ROS 2 transport test. Optional synthetic RGB, never presented as RTX."""
import argparse
import json
import math
import os
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

from execution.arm import api as arm
from .api import ROOT, ARM, OBS, connect, check
from execution.camera import api as camera
from .runtime import Context


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--bindings", type=Path, required=True)
    parser.add_argument("--confirm", action="store_true", required=True)
    parser.add_argument("--test-pattern", action="store_true")
    opt = parser.parse_args()
    opt.out.mkdir(parents=True, exist_ok=False)
    root = Path(ROOT)
    sys.path.insert(0, str(root/"scripts"))
    import rclpy
    from geometry_msgs.msg import Twist
    from rtx_node import LiveNode
    from rclpy.executors import SingleThreadedExecutor

    seq = json.loads((root/"configs/sequence_clean.json").read_text())
    bindings = json.loads(opt.bindings.read_text(encoding="utf-8-sig"))
    trace = []

    def record(value):
        trace.append(value)

    def save(name, value):
        (opt.out/(name+".json")).write_text(json.dumps(value, indent=2, allow_nan=False))

    with connect(int(os.environ["ROS_DOMAIN_ID"])) as session:
        session.source = "ros_kinematics_no_rtx"
        time.sleep(2)  # Allow DDS discovery before creating any server.
        check(session.node.get_node_names() == [session.node.get_name()], "INTERLOCK", "domain busy")
        rclpy.init(args=[])
        server = LiveNode(root, SimpleNamespace(mounts=seq["camera_mount_body_from_cv"],
                                               K=seq["K"], baseline=seq["baseline_m"]),
                          SimpleNamespace(state=record))
        executor = SingleThreadedExecutor()
        executor.add_node(server)
        thread = threading.Thread(target=executor.spin, daemon=True)
        thread.start()
        receipts = []
        try:
            def wait(pred):
                after, end = -1, time.monotonic()+10
                while True:
                    row = session.next_sample(after, end, lambda: False)
                    if pred(row) and pred(session.snapshot()):
                        return session.snapshot()
                    after = row["stamp_ns"]

            def state():
                return dict(session.snapshot(), arm_permitted=True)

            def context(name):
                return Context(name, session, opt.out, state, lambda: False, receipts.append,
                               confirmed=True, fixture=False)

            init = wait(lambda row: row["stopped_ms"] >= 600)
            save("initial", init)
            session.unique()
            # Isolated test stimulus only; production driving belongs to execution.drive.
            pub = session.node.create_publisher(Twist, "/cmd_vel", 1)
            wait(lambda row: pub.get_subscription_count() == 1)
            check(set(session.node.get_node_names()) == {"curiosity_live", session.node.get_name()},
                  "INTERLOCK", "unexpected peer")
            msg = Twist()
            msg.linear.x = .05
            pub.publish(msg)
            try:
                moving = wait(lambda row: row["speed_mm_s"] > 10)
                rejected = arm.dispatch(dict(id="deny", handler="arm", event_id="E1", requires=[],
                    code=ARM[0], params=dict(goal_id="G1", target={"preset": "deployed"})), context("moving"))
            finally:
                pub.publish(Twist())
            check(rejected["status"] == "failed" and rejected["reason"]["code"] == "INTERLOCK",
                  "INTERLOCK", "missing refusal")
            stopped = wait(lambda row: row["stopped_ms"] >= 600)
            check(stopped["targets_rad"] == init["targets_rad"], "INTERLOCK", "unexpected change")
            save("interlock", dict(moving=moving, rejection=rejected, stopped=stopped))
            ctx = context("ROS_"+str(time.time_ns()))
            prev = []
            for eid, label, target in [("E1", "deployed", {"preset": "deployed"}),
                                       ("E2", "joint25", {"joints_rad": {"arm_04_joint": math.radians(25)}}),
                                       ("E3", "stowed", {"preset": "stowed"})]:
                plan = arm.prepare(dict(id=eid, type="ARM_MOVE", params=target), state(), session.scene)
                check(plan["ok"], "INTERLOCK", str(plan["issues"]))
                for i, code in enumerate(ARM):
                    cmd = dict(id=eid+"_"+str(i), code=code, event_id=eid, requires=prev, handler="arm",
                               params={k: plan["device_args"][k] for k in bindings[code]["required"]})
                    row = arm.dispatch(cmd, ctx)
                    print(label, code, row["status"], row["reason"], flush=True)
                    check(row["status"] == "succeeded", "INTERLOCK", str(row))
                    prev = [cmd["id"]]
                    if code == "ARM_VERIFY":
                        save(label, row)
            save("final", state())
            if opt.test_pattern:
                # Transport and storage only. Explicitly label synthetic RGB and separate files.
                import numpy as np
                session.source = "ros_synthetic_rgb"
                test_dir = opt.out/"synthetic_only"
                test_dir.mkdir()
                width, height = session.scene["stereo"]["resolution"]
                grid = np.arange(width*height*3, dtype=np.uint8).reshape(height, width, 3)

                def patterns():
                    if server.snapshot is not None:
                        stamp = server.snapshot[0]
                        server.publish_frames(stamp, {"left": grid+server.step % 64,
                                                      "right": grid+64+server.step % 64})

                timer = server.create_timer(.3, patterns)
                try:
                    session.ready()
                    def power():
                        return dict(state(), power={"stereo": "ON"}, free_mb=100)
                    cam = Context("synthetic", session, test_dir, power, lambda: False,
                                  receipts.append, confirmed=True, fixture=False)
                    event = dict(id="E9", type="ACQUIRE", params=dict(
                        device="stereo", mode="stereo_pair", count=1))
                    prepared = camera.prepare(event, power(), session.scene)
                    prev = []
                    for i, code in enumerate(OBS):
                        cmd = dict(id="test"+str(i), code=code, handler="camera", event_id="E9",
                                   requires=prev, params={k: prepared["device_args"][k]
                                                         for k in bindings[code]["required"]})
                        row = camera.dispatch(cmd, cam)
                        print("synthetic", code, row["status"], row["reason"], flush=True)
                        check(row["status"] == "succeeded", "DEVICE_LOST", str(row))
                        prev = [cmd["id"]]
                    save("synthetic_pair", row)
                finally:
                    server.destroy_timer(timer)
        finally:
            executor.shutdown()
            thread.join(3)
            server.destroy_node()
            rclpy.shutdown()
            save("receipts", receipts)
            save("kinematics", trace)


if __name__ == "__main__":
    main()
