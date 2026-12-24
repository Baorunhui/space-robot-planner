"""One fresh, calibrated stereo exposure per observation. No ROS dependency at import."""
import hashlib
import shutil
import struct
import zlib
from contextvars import ContextVar

from execution.sim.api import OBS, check, number
from execution.sim.ros import nanos
from execution.sim.runtime import enabled, ident, plan

_bound = ContextVar("camera_context", default=None)


def settings(p, s, scene):
    enabled(scene, "stereo", "ACQUIRE.stereo_pair", OBS)
    check(p["device"] == "stereo" and p["mode"] == "stereo_pair" and type(p["count"]) is int
          and p["count"] == 1, "UNSUPPORTED", "one stereo pair required")
    check(s["power"]["stereo"] == "ON", "INTERLOCK", "logical stereo power off")
    mb = scene.get("pair_mb", 4)
    check(number(mb) and mb > 0 and number(s["free_mb"]) and s["free_mb"] >= mb,
          "LOW_CAPACITY", "storage budget")
    return mb


@plan
def prepare(event, state, scene):
    check(event["type"] == "ACQUIRE", "UNSUPPORTED", "not ACQUIRE")
    p = event["params"]
    check(set(p) == {"device", "mode", "count"}, "PARAM_INVALID", "acquisition parameters")
    mb = settings(p, state, scene)
    args = dict(p, obs_id=ident("O"+event["id"].removeprefix("E")), interval_s=0,
                storage_id="mission", max_skew_ms=10)
    return dict(device_args=args, duration_s=4, active_s=0, extra_w=0,
                delta=dict(free_mb=state["free_mb"]-mb))


def png(img):
    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data +
                struct.pack(">I", zlib.crc32(kind+data)))
    w, h = img.width, img.height
    check(img.encoding == "rgb8" and 0 < w <= 4096 and 0 < h <= 4096 and
          img.step == 3*w and len(img.data) == h*img.step, "DEVICE_LOST", "invalid RGB buffer")
    raw = bytes(img.data)
    check(raw.count(raw[:1]) != len(raw), "DEVICE_LOST", "constant image")
    rows = b"".join(b"\0"+raw[i:i+img.step] for i in range(0, len(raw), img.step))
    header = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR", header)+chunk(b"IDAT", zlib.compress(rows, 2))+
            chunk(b"IEND", b""))


def acquire(ctx, obs, trigger):
    seq, frames = ctx.session.pair(trigger, ctx.cancelled)
    files, payloads, offsets = [], {}, []
    for eye in ("left", "right"):
        img, info = frames[eye]
        stamp = nanos(img.header.stamp)
        check(stamp == nanos(info.header.stamp) and stamp > trigger["trigger_ns"] and
              seq > trigger["after_seq"], "STALE_STATE", "stale image or calibration")
        projection = [float(n) for n in info.p]  # ROS fixed arrays may be numpy scalars.
        check((img.width, img.height) == (info.width, info.height) and
              len(projection) == 12 and all(number(v) for v in projection) and projection[0] > 0 and
              projection[5] > 0, "DEVICE_LOST", "invalid calibration")
        offsets.append(-projection[3]/projection[0])
        data = png(img)
        fid = obs+"_"+eye+".png"
        payloads[fid] = data
        files.append(dict(eye=eye, file_id=fid, bytes=len(data), stamp_ns=stamp,
                          width=img.width, height=img.height, projection=projection,
                          sha256=hashlib.sha256(data).hexdigest()))
    skew = abs(files[0]["stamp_ns"]-files[1]["stamp_ns"])/1e6
    baseline = offsets[1]-offsets[0]
    check(skew <= 10 and abs(baseline-ctx.scene["stereo"]["baseline_m"]) < .0001
          and all([f["width"], f["height"]] == ctx.scene["stereo"]["resolution"] for f in files),
          "DEVICE_LOST", "stereo geometry or timing")
    check(files[0]["sha256"] != files[1]["sha256"], "DEVICE_LOST", "identical eyes")
    return dict(trigger, obs_id=obs, frame_seq=seq, skew_ms=skew, baseline_m=baseline,
                files=files, bytes=sum(f["bytes"] for f in files), source=ctx.session.source), payloads


def save(ctx, meta, payloads):
    state = ctx.state()
    check(state["power"]["stereo"] == "ON", "INTERLOCK", "power off")
    check(state["free_mb"]*1e6 >= meta["bytes"], "LOW_CAPACITY", "actual pair exceeds budget")
    root = ctx.output_dir.resolve(strict=True)
    check(shutil.disk_usage(root).free >= meta["bytes"]+64*2**20, "LOW_CAPACITY", "disk reserve")
    directory = root / meta["obs_id"]
    directory.mkdir(exist_ok=False)
    for name, data in payloads.items():
        check(not ctx.cancelled(), "CANCELLED", "write cancelled")
        with (directory/name).open("xb") as f:
            f.write(data)
    return meta


def verify(ctx, meta, skew):
    check(number(skew) and 0 <= skew <= 10 and meta["skew_ms"] <= skew, "PARAM_INVALID", "skew")
    directory = ctx.output_dir.resolve(strict=True)/meta["obs_id"]
    for item in meta["files"]:
        path = directory/item["file_id"]
        check(not directory.is_symlink() and not path.is_symlink() and path.is_file() and
              path.stat().st_size == item["bytes"] and
              hashlib.sha256(path.read_bytes()).hexdigest() == item["sha256"],
              "DEVICE_LOST", "image missing or corrupted")
    return dict(meta, count=1, valid=True)


def bind(context):
    """Bind capture_pair(obs_id) for this task; reset with unbind(token)."""
    return _bound.set(context)


def unbind(token):
    _bound.reset(token)


def capture_pair(obs_id, context=None):
    ctx = context or _bound.get()
    check(ctx is not None, "DEVICE_LOST", "bind a confirmed context")
    obs = ident(obs_id)
    with ctx.lock:
        check(not ctx.jobs, "INTERLOCK", "device busy")
        settings(dict(device="stereo", mode="stereo_pair", count=1), ctx.state(), ctx.scene)
        meta, data = acquire(ctx, obs, ctx.session.trigger())
        return verify(ctx, save(ctx, meta, data), 10)


def step(i, p, state, job, ctx):
    obs = ident(p["obs_id"])
    check(state["power"]["stereo"] == "ON", "INTERLOCK", "power off")
    if i == 0:
        settings(p, state, ctx.scene)
        check(not (ctx.output_dir/obs).exists(), "INTERLOCK", "observation already exists")
        job["obs"] = obs
        return dict(obs_id=obs, power_source="model")
    check(job["obs"] == obs, "PARAM_INVALID", "obs ID")
    if i == 1:
        check(number(p["interval_s"]) and p["interval_s"] == 0, "UNSUPPORTED", "one exposure only")
        trigger = ctx.session.trigger()
        job["meta"], job["data"] = acquire(ctx, obs, trigger)
        return dict(trigger, obs_id=obs, frame_seq=job["meta"]["frame_seq"])
    if i == 2:
        check(p["storage_id"] == "mission", "PARAM_INVALID", "logical storage only")
        return save(ctx, job["meta"], job.pop("data"))
    check(type(p["count"]) is int and p["count"] == 1, "PARAM_INVALID", "count")
    return verify(ctx, job["meta"], p["max_skew_ms"])


def dispatch(command, context):
    return context.apply(command, "camera", OBS, step)
