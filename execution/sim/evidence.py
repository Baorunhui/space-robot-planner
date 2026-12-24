"""Post-run integrity check. --transport never certifies an RTX run."""
import argparse
import hashlib
import json
import math
import struct
from pathlib import Path

from .api import JOINTS, PRESETS, check
from .runtime import ident


def require(ok, detail):
    check(ok, "INVALID_EVIDENCE", detail)


def inspect(root, *, transport, moving):
    def load(name):
        return json.loads((root/name).read_text(encoding="utf-8"))

    if transport:
        rows = load("receipts.json")
        source, image_source = "ros_kinematics_no_rtx", "ros_synthetic_rgb"
        cam = load("synthetic_pair.json")
        folder = root/"synthetic_only"
    else:
        rows = [json.loads(line) for line in (root/"receipts.jsonl").read_text().splitlines()]
        source = image_source = "ros"
        cam = load("observation.json")
        folder = root
        files = list(root.parent.glob("mars-rtx-*/summary.json"))
        require(len(files) == 1, "unique guard summary missing")
        summary = json.loads(files[0].read_text())
        require(summary["reason"] == "normal" and summary["exit"] == 0
                and summary["min_free_MiB"] >= 6144 and (files[0].parent/"ready").exists(),
                "RTX session did not finish normally")

    if moving:
        inter = load("interlock.json")
        reject = inter["rejection"]
        require(reject in rows and reject["status"] == "failed" and
                reject["reason"]["code"] == "INTERLOCK" and abs(inter["moving"]["speed_mm_s"]) > 10
                and inter["stopped"]["stopped_ms"] >= 500
                and inter["stopped"]["targets_rad"] == inter["moving"]["targets_rad"],
                "vehicle interlock not established")

    successes = [r for r in rows if r["status"] == "succeeded"]
    require(len(successes) == len({(r["run_id"], r["command_id"]) for r in successes}) == 22,
            "expected 18 arm and four camera command completions")
    require(all(r["status"] in ("accepted", "succeeded") or
                (r["status"] == "failed" and r["reason"]["code"] == "INTERLOCK"
                 and r["run_id"] in ("moving", "interlock")) for r in rows), "unexpected failure")
    run = load("deployed.json")["run_id"]
    if not transport:
        require(all(r["run_id"] == run and r["source"] == "ros" for r in successes),
                "different run or non-ROS source")
    last = load("initial.json")["stamp_ns"]
    errors = {}
    for label in ("deployed", "joint25", "stowed"):
        r = load(label+".json")
        a = r["actual"]
        require(r in successes and r["source"] == source and r["run_id"] == run, "arm receipt")
        require(a["names"] == list(JOINTS) and a["stable_ms"] >= 500 and a["reached"]
                and a["stamp_ns"] > last, "arm timing or names")
        expected = PRESETS["stowed" if label == "stowed" else "deployed"].copy()
        if label == "joint25":
            expected[3] = math.radians(25)
        require(len(a["actual_rad"]) == len(a["target_rad"]) == 5, "incomplete joint vector")
        err = [abs(x-y) for x, y in zip(a["actual_rad"], a["target_rad"])]
        require(err == a["abs_error_rad"] and all(e <= .05 for e in err)
                and all(abs(x-y) <= 1e-6 for x, y in zip(expected, a["target_rad"])), "arm error")
        errors[label] = max(err)
        last = a["stamp_ns"]

    meta = cam["actual"]
    require(cam in successes and meta["valid"] and cam["source"] == meta["source"] == image_source,
            "image source")
    left, right = meta["files"]
    require([left["eye"], right["eye"]] == ["left", "right"] and left["sha256"] != right["sha256"],
            "stereo identities")
    require(meta["frame_seq"] > meta["after_seq"] and
            min(left["stamp_ns"], right["stamp_ns"]) > meta["trigger_ns"] and
            abs(left["stamp_ns"]-right["stamp_ns"])/1e6 == meta["skew_ms"] <= 10, "stale pair")
    baseline = left["projection"][3]/left["projection"][0] - right["projection"][3]/right["projection"][0]
    require(abs(baseline-.25) < 1e-4 and baseline == meta["baseline_m"], "baseline")
    obs = ident(meta["obs_id"])
    for item in (left, right):
        name = obs+"_"+item["eye"]+".png"
        path = folder/obs/name
        require(item["file_id"] == name and not path.is_symlink() and not path.parent.is_symlink()
                and path.stat().st_size == item["bytes"] < 8*2**20, "file path or size")
        data = path.read_bytes()
        require(data.startswith(b"\x89PNG\r\n\x1a\n") and
                struct.unpack(">II", data[16:24]) == (item["width"], item["height"]) == (1024, 1024)
                and hashlib.sha256(data).hexdigest() == item["sha256"], "PNG integrity")
    require(left["bytes"]+right["bytes"] == meta["bytes"], "byte accounting")
    return dict(run_id=run, check="transport_only" if transport else "rtx", interlock_checked=moving,
                max_errors_rad=errors, image_source=image_source, obs_id=obs,
                stamp_ns=left["stamp_ns"], skew_ms=meta["skew_ms"], baseline_m=baseline, bytes=meta["bytes"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("result", type=Path)
    parser.add_argument("--transport", action="store_true", help="synthetic pattern transport self-test only")
    parser.add_argument("--moving", action="store_true", help="require the moving interlock test")
    options = parser.parse_args()
    print(json.dumps(inspect(options.result, transport=options.transport, moving=options.moving), indent=2))
