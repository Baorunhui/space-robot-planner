"""Explicit operator acceptance. No task examples or other users' sessions."""
import argparse
import json
import math
import os
import subprocess
import time
import urllib.request
from pathlib import Path

from execution.arm import api as arm
from execution.camera import api as camera
from .api import ARM, OBS, ROOT, check, connect
from .runtime import Context


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--session", type=Path, required=True)
    parser.add_argument("--bindings", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--confirm", action="store_true", required=True)
    parser.add_argument("--moving-test", action="store_true")
    args = parser.parse_args()
    run, out = args.session.resolve(strict=True), args.out
    port, domain = int(os.environ["CURIOSITY_PORT"]), int(os.environ["ROS_DOMAIN_ID"])
    pointer = Path("/run/user")/str(os.getuid())/f"martian-rtx-{port}"
    check(run.stat().st_uid == os.getuid() and pointer.read_text().strip() == str(run)
          and (run/"ready").is_file() and not (run/"stop").exists()
          and int((run/"domain").read_text()) == domain, "INTERLOCK", "session mismatch")
    bindings = json.loads(args.bindings.read_text(encoding="utf-8-sig"))
    for code in ARM + OBS:
        check(bindings[code]["handler"] == ("arm" if code in ARM else "camera"),
              "UNSUPPORTED", "binding mismatch")
    out.mkdir(exist_ok=False, parents=True)
    http = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def photo(label):
        with http.open(f"http://127.0.0.1:{port}/external.jpg", timeout=4) as res:
            data = res.read()
        check(data.startswith(b"\xff\xd8") and len(data) > 2000, "DEVICE_LOST", "no external view")
        (out/(label+".jpg")).write_bytes(data)

    def save(name, obj):
        with (out/(name+".json")).open("x") as file:
            json.dump(obj, file, indent=2, allow_nan=False)

    def emit(row):
        with (out/"receipts.jsonl").open("a") as file:
            print(json.dumps(row, allow_nan=False), file=file)
        if row["status"] != "accepted":
            print(row["command_id"], row["status"], row["sim_s"], row["reason"], flush=True)

    with connect(domain) as ros:
        before = ros.ready()
        check(before["arm"] == "stowed" and
              math.dist(before["pose_mm"], ros.scene["initial"]["pose_mm"]) <= 50,
              "INTERLOCK", "use a newly restarted session at origin")
        save("scene", ros.scene)
        save("initial", before)
        photo("initial")
        (run/"record").touch(exist_ok=False)

        def state():
            return dict(ros.snapshot(), arm_permitted=True, power={"stereo": "ON"},
                        free_mb=100, budget_source="model")

        def cancel():
            return (run/"stop").exists() or (out/"cancel").exists()

        def context(key):
            return Context(key, ros, out, state, cancel, emit, confirmed=True, fixture=False)

        if args.moving_test:
            # Use the installation's short-duration manual control only as an interlock stimulus.
            # No driving controller in this module. The existing tool sends zero in finally.
            ros.unique()
            proc = subprocess.Popen(["bash", str(Path(ROOT)/"run.sh"), "cmd", "drive", ".05", "0", "1"])
            try:
                after, end = before["stamp_ns"], time.monotonic()+15
                while True:
                    row = ros.next_sample(after, end, cancel)
                    after = row["stamp_ns"]
                    if abs(row["speed_mm_s"]) > 10:
                        break
                test = dict(id="reject_moving", event_id="test", code=ARM[0], handler="arm",
                            params=dict(goal_id="deny", target={"preset": "deployed"}), requires=[])
                rejected = arm.dispatch(test, context("interlock"))
                check(rejected["status"] == "failed" and rejected["reason"]["code"] == "INTERLOCK",
                      "INTERLOCK", "moving guard failed")
            finally:
                proc.wait(timeout=20)
            stopped = ros.ready()
            check(proc.returncode == 0 and stopped["arm"] == "stowed"
                  and stopped["targets_rad"] == before["targets_rad"], "INTERLOCK", "not stopped")
            save("interlock", dict(moving=row, rejection=rejected, stopped=stopped))
        ctx = context("RTX_"+str(time.time_ns()))
        previous, sequence = [], 0
        for eid, label, params in [
                ("E11", "deployed", {"preset": "deployed"}),
                ("E12", "observation", {"device": "stereo", "mode": "stereo_pair", "count": 1}),
                ("E13", "joint25", {"joints_rad": {"arm_04_joint": math.radians(25)}}),
                ("E14", "stowed", {"preset": "stowed"})]:
            is_arm = "device" not in params
            module = arm if is_arm else camera
            event = dict(id=eid, type="ARM_MOVE" if is_arm else "ACQUIRE", params=params)
            plan = module.prepare(event, state(), ros.scene)
            check(plan["ok"], "INTERLOCK", str(plan["issues"]))
            for code in (ARM if is_arm else OBS):
                spec = bindings[code]
                sequence += 1
                command = dict(id=f"live{sequence:02d}", event_id=eid, code=code, seq=sequence,
                               handler=spec["handler"], requires=previous, guard_ref=eid,
                               params={k: plan["device_args"][k] for k in spec["required"]})
                with (out/"commands.jsonl").open("a") as file:
                    print(json.dumps(command), file=file)
                receipt = module.dispatch(command, ctx)
                check(receipt["status"] == "succeeded", "INTERLOCK", str(receipt))
                previous = [command["id"]]
                if code in ("ARM_VERIFY", "OBS_VERIFY"):
                    save(label, receipt)
            # Require a newer camera time before recording the external view.
            ros.pair(ros.trigger(), cancel)
            ros.pair(ros.trigger(), cancel)
            photo(label)
        save("final", ros.snapshot())
        with (out/"feedback.jsonl").open("x") as file:
            for row in list(ros.samples):
                print(json.dumps(row), file=file)
        print("PASS ROS RTX", ctx.run_id, sequence)


if __name__ == "__main__":
    main()
