"""Offline envelope. Never creates a Session or dispatches commands."""
import argparse
import json
from pathlib import Path

from execution.arm import api as arm
from execution.camera import api as camera
from .api import capabilities


def run(component="sim"):
    parser = argparse.ArgumentParser()
    parser.add_argument("--fixtures", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    def read(name):
        return json.loads((args.fixtures/name).read_text(encoding="utf-8-sig"))

    req, events = read("01_request.json"), read("02_events.json")
    state, scene = req["state"], req["scene"]
    expected = read("08_prepared.json")
    result = {}
    for event in events:
        eid, kind = event["id"], event["type"]
        if kind in ("ARM_MOVE", "SAMPLE", "STORE", "ACQUIRE"):
            device = "camera" if kind == "ACQUIRE" else "arm"
            prepared = (camera if device == "camera" else arm).prepare(event, state, scene)
            if component in ("sim", device):
                result[eid] = prepared
        else:
            # Only other owners' predicted state is injected, never our device output.
            prepared = expected[eid]
        for key, value in prepared.get("delta", {}).items():
            if key == "power":
                state[key].update(value)
            else:
                state[key] = value
    args.out.mkdir(parents=True, exist_ok=True)
    data = dict(fixture=True, source="fixture", prepared=result)
    if component == "sim":
        data.update(scene=scene, predicted=state, adapter_capabilities=capabilities())
    with (args.out/(component+".json")).open("x", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)
    print(component, "fixture", list(result), "match_08", all(expected.get(i) == v for i, v in result.items()))


if __name__ == "__main__":
    run()
