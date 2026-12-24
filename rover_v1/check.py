"""只读核对离线接口样例。无需安装依赖。"""
from pathlib import Path
from datetime import datetime
import json, math
root=Path(__file__).resolve().parent
def read(path):
    return json.loads((root/path).read_text(encoding="utf-8-sig"))
def sample(i):
    return read(next((root/"examples").glob(f"{i:02d}_*.json")))
catalog=read("contracts/catalog.json")
bindings=read("contracts/bindings.json")
params=read("contracts/event_params.json")
mapping={e["code"]:[c["code"] for c in catalog["groups"][e["group"]]] for e in catalog["events"]}
assert len(mapping)==10 and set(mapping)==set(params)
assert len(bindings)==33 and set(bindings)=={c for row in mapping.values() for c in row}
req,events,plan,queue,run,conflict,receipts,prepared=map(sample,range(1,9))
assert plan["fixture"] and queue["fixture"] and run["fixture"]
assert plan["plan_id"]==queue["plan_id"]==run["plan_id"]
assert conflict["status"]=="conflict" and not conflict["commands"]
cmds=queue["commands"]
assert len(cmds)==26 and len(events)==len(plan["events"])==6
energy=req["state"]["energy_wh"]
scene=req["scene"]
on=False
n=0
stamp=datetime.fromisoformat
for raw,e in zip(events,plan["events"]):
    assert all(e[k]==v for k,v in raw.items())
    p=prepared[e["id"]]
    assert p["ok"] and p["device_args"]==e["device_args"]
    t0=stamp(e["start_utc"])
    duration=(stamp(e["end_utc"])-t0).total_seconds()
    assert duration==p["duration_s"]
    if e["type"]=="POWER_SET": on=e["params"]["state"]=="ON"
    energy-=((scene["base_w"]+scene["stereo_w"]*on)*duration+p["active_s"]*p["extra_w"])/3600
    assert math.isclose(energy,e["energy_after_wh"],abs_tol=1e-6)
    codes=mapping[e["type"]]
    assert len(codes)==len(e["command_offsets_s"])
    for code,offset in zip(codes,e["command_offsets_s"]):
        c=cmds[n]
        assert c["seq"]==n+1 and c["code"]==code and c["event_id"]==e["id"]
        assert c["handler"]==bindings[code]["handler"]
        assert c["params"]=={k:p["device_args"][k] for k in bindings[code]["required"]}
        assert c["requires"]==([] if not n else [cmds[n-1]["id"]])
        assert scene["uplink_utc"][0]<=c["send_utc"]<=scene["uplink_utc"][1]
        assert (stamp(c["execute_utc"])-stamp(c["send_utc"])).total_seconds()>=scene["propagation_s"]
        assert (stamp(c["execute_utc"])-t0).total_seconds()==offset<duration
        n+=1
assert n==len(cmds)
assert all(a["send_utc"]<b["send_utc"] and a["execute_utc"]<b["execute_utc"] for a,b in zip(cmds,cmds[1:]))
assert all(r["command_id"] in [c["id"] for c in cmds] for r in receipts)
assert math.isclose(energy,plan["energy_after_wh"],abs_tol=1e-6)
print(f"PASS | 10 events / 33 codes | example: 6 steps / {n} commands | {energy:.6f} Wh")
