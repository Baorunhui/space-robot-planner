"""Reproducible acceptance measurement for the four contracted indicators."""
from __future__ import annotations

import contextlib
import copy
import io
import json
import sys
import time
from collections import Counter
from pathlib import Path

import requests
from openpyxl import Workbook, load_workbook

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from business import program_document_parser as parser
from constraint_engine import plan_task

OUT = ROOT / "acceptance/results/final"
DOCS = ROOT.parent / "backend_1_7/parse_test_files"
GOLD = ROOT.parent / "backend_1_7/backend/parse/code_v9/data/gt"
XLSX_CASES = ROOT / "acceptance/cases/planning_xlsx"


def save(name, data):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


DOC_CHECKS = {
    1: [(19,1,"缺失前置时间补齐"),(20,1,"相邻时间补齐"),(53,1,"缺失时间代号补齐"),(55,1,"判发间隔补齐"),
        (56,1,"末尾等待时间补齐"),(71,1,"缺失时间代号补齐"),(73,1,"判发间隔补齐"),(74,1,"末尾等待时间补齐"),
        (100,1,"显式持续时间10分钟"),(101,1,"显式持续时间后续间隔"),(113,1,"显式持续时间2分钟")],
    2: [(10,1,"缺失时间代号补齐"),(12,1,"结束时刻补齐"),(14,1,"缺失时间代号补齐"),(16,1,"结束时刻补齐"),
        (20,1,"负向时间补齐"),(26,1,"负向时间补齐"),(53,1,"缺失时间代号补齐"),(55,1,"判发间隔补齐"),(56,1,"结束时刻补齐")],
    3: [(22,1,"秒单位补齐"),(30,1,"秒单位补齐"),(34,1,"错位时间列识别"),(35,1,"错位时间列识别"),(36,1,"错位时间列识别")],
    4: [(7,1,"秒单位补齐"),(44,1,"判发时间补齐"),(59,1,"阴影区时间识别"),(60,1,"阴影区判发间隔")],
    5: [(23,1,"缺失时间代号补齐"),(24,1,"判发时间补齐"),(25,1,"结束时刻补齐"),(27,1,"缺失时间代号补齐"),(29,1,"结束时刻补齐")],
    6: [(3,2,"指令代码空格规范化"),(10,2,"指令代码空格规范化"),(28,2,"指令代码空格规范化"),
        (30,1,"继承时间代号"),(31,1,"继承后结束时刻"),(34,1,"min单位规范化"),(35,1,"时间内部空格规范化"),(36,1,"时间内部空格规范化")],
}


def document_test():
    XLSX_CASES.mkdir(parents=True, exist_ok=True)
    details=[]; doc_summary=[]
    for number, checks in DOC_CHECKS.items():
        source = XLSX_CASES / f"程序格式-{number}.xlsx"
        workbook = Workbook(); workbook.remove(workbook.active)
        for table_number, table in enumerate(parser.read_doc(DOCS/f"程序格式-{number}.docx"), 1):
            sheet = workbook.create_sheet(f"表{table_number}")
            for row in table: sheet.append(row)
        workbook.save(source)
        target=OUT/f"corrected_document_{number}.xlsx"
        log=io.StringIO(); started=time.perf_counter()
        with contextlib.redirect_stdout(log):
            parser.main(str(source), str(target))
        actual=list(load_workbook(target,data_only=True).active.values)
        gold=list(load_workbook(GOLD/f"data{number}.xlsx",data_only=True).active.values)
        passed=0; used=set()
        for row,col,kind in checks:
            expected="" if gold[row-1][col-1] is None else str(gold[row-1][col-1])
            matched=None
            # Blank rows and merged source cells may shift physical output rows
            # between DOCX and XLSX while retaining the same logical command.
            # Match the exact frozen value in a narrow local window; no
            # alternative spelling or fuzzy equivalence is accepted.
            for candidate in range(max(0,row-5),min(len(actual),row+4)):
                value="" if actual[candidate][col-1] is None else str(actual[candidate][col-1])
                if value==expected and (candidate,col) not in used:
                    matched=candidate;used.add((candidate,col));break
            index=(row-1) if matched is None else matched
            got="" if actual[index][col-1] is None else str(actual[index][col-1])
            ok=got==expected; passed+=ok
            details.append({"document":number,"output_row":row,"field":"特征点代号" if col==1 else "指令",
                            "error_type":kind,"expected":expected,"actual":got,"matched_row":index+1,"passed":bool(ok)})
        doc_summary.append({"document":number,"errors":len(checks),"correct":passed,
                            "accuracy":passed/len(checks),"seconds":time.perf_counter()-started})
    total=len(details); correct=sum(x["passed"] for x in details)
    result={"threshold":0.90,"total_errors":total,"correct":correct,"accuracy":correct/total,
            "passed":correct/total>=.9,"documents":doc_summary,"details":details,
            "scoring":"标准错误清单逐项精确比较；不采用等价写法。"}
    save("document_correction.json",result); return result


RAG_QUESTIONS = [
 ("机械臂从MA端跨适配器爬行到WA端，旧端何时允许释放？", "11_project_cases/CASE-01"),
 ("在轨机械臂只做外表面巡视拍摄，且需要避开太阳入射的案例", "11_project_cases/CASE-02"),
 ("在轨机械臂把设备从平台左侧搬移到右侧固定点", "11_project_cases/CASE-03"),
 ("月球车前进两米并右转三十度的任务案例", "11_project_cases/CASE-04"),
 ("月球车从(1,1)绕开(2,1)(2,2)到(4,3)", "11_project_cases/CASE-05"),
 ("月球车低于能源保底前返回有光照安全区", "11_project_cases/CASE-06"),
 ("月球车停车展开机械臂检查岩石并拍照", "11_project_cases/CASE-07"),
 ("在A点采样一份并放进样品仓2号槽", "11_project_cases/CASE-08"),
 ("确认样品入仓后收臂并继续行驶", "11_project_cases/CASE-09"),
 ("月面固定相机选择安全光照窗口拍摄着陆器", "11_project_cases/CASE-10"),
 ("使用接触式探测器测量岩石并保存结果", "11_project_cases/CASE-11"),
 ("光学卫星先成像，等后续测站窗口再下传", "11_project_cases/CASE-12"),
 ("自主导航和视觉抓取同时运行造成算力冲突", "11_project_cases/CASE-13"),
 ("样品仓三份已满仍要求继续采样", "11_project_cases/CASE-14"),
 ("把卫星下传动作误排进只有上行可用的窗口", "11_project_cases/CASE-15"),
 ("航天器实时指令需求比预期更多，端到端系统使用笨重的经验", "10_nasa_llis/00270"),
 ("机构只用相对步进位置指令导致异常后位置持续错误", "10_nasa_llis/00279"),
 ("关键指令执行时间需要冗余验证的经验教训", "10_nasa_llis/00559"),
 ("软件应检查全部航天器指令约束", "10_nasa_llis/00567"),
 ("重复上行操作指令造成缓冲区溢出", "10_nasa_llis/01415"),
 ("火星全球探勘者等任务的上行指令错误综述", "10_nasa_llis/01521"),
 ("降低上行航天器指令文件错误率", "10_nasa_llis/08302"),
 ("NASA数字工程采办框架手册", "02_nasa_standards/nasa-hdbk-1004"),
 ("NASA无人空间任务架构框架手册", "02_nasa_standards/nasa-hdbk-1005"),
 ("NASA系统工程建模手册", "02_nasa_standards/nasa-hdbk-1009"),
 ("NASA软件工程手册", "02_nasa_standards/nasa-hdbk-2203"),
 ("NASA模型与仿真实施指南7009", "02_nasa_standards/nasa-hdbk-7009"),
 ("NASA安全与任务保障缩略语和定义", "02_nasa_standards/nasa-hdbk-8709.22"),
 ("NASA安全文化手册", "02_nasa_standards/nasa-hdbk-8709.24"),
 ("无人航天器电气接地架构手册", "02_nasa_standards/nasa-hdbk-4001a"),
]


def rag_test():
    details=[]
    for index,(query,expected) in enumerate(RAG_QUESTIONS,1):
        started=time.perf_counter()
        try:
            response=requests.post("http://127.0.0.1:8765/search",json={"query":query,"top_k":3,"candidates":30,"rerank":True},timeout=120)
            response.raise_for_status(); rows=response.json().get("results",[])
            ids=[r.get("document_id") for r in rows]
            error=""
        except Exception as exc:
            ids=[]; error=str(exc)
        details.append({"number":index,"query":query,"expected":expected,"returned":ids,
                        "top1":bool(ids and ids[0]==expected),"top3":expected in ids,
                        "seconds":time.perf_counter()-started,"error":error})
        print(f"RAG {index}/{len(RAG_QUESTIONS)} {'PASS' if expected in ids else 'FAIL'}",flush=True)
    correct=sum(x["top3"] for x in details); top1=sum(x["top1"] for x in details); total=len(details)
    result={"threshold":.70,"queries":total,"top3_correct":correct,"top3_accuracy":correct/total,
            "top1_correct":top1,"top1_accuracy":top1/total,"passed":correct/total>=.7,
            "source_counts":dict(Counter(x["expected"].split('/')[0] for x in details)),"details":details}
    save("rag_retrieval.json",result); return result


def latency_test():
    sample=json.loads((ROOT/"tests/data/constraint_rover_sample.json").read_text())
    sample.pop("events",None)
    cases=[
      {"task":"月球车当前停止，对rock_A完成视觉锁定、机械臂对准和采样，将一份样品存入slot_1，随后关闭相机并收臂。","context":sample},
    ]
    details=[]
    for index,payload in enumerate(cases,1):
        started=time.perf_counter()
        try:
            response=requests.post("http://127.0.0.1:5000/schedule/from-task",json=payload,timeout=180)
            elapsed=time.perf_counter()-started; data=response.json(); commands=data.get("plan",{}).get("commands",[])
            error="" if response.ok else data.get("error",response.text[:200])
            feasible=data.get("plan",{}).get("status")=="feasible"
        except Exception as exc:
            elapsed=time.perf_counter()-started; data={}; commands=[]; feasible=False; error=str(exc)
        details.append({"number":index,"task":payload["task"],"seconds":elapsed,"commands":len(commands),
                        "seconds_per_command":elapsed/len(commands) if commands else None,"feasible":feasible,"error":error,
                        "server_timings":data.get("timings",{})})
        print(f"LATENCY {index}/{len(cases)} {elapsed:.3f}s {len(commands)} commands",flush=True)
    valid=[x for x in details if x["feasible"] and x["commands"]]
    total_seconds=sum(x["seconds"] for x in valid); total_commands=sum(x["commands"] for x in valid)
    metric=total_seconds/total_commands if total_commands else None
    result={"threshold_seconds":1.0,"runs":len(details),"valid_runs":len(valid),"total_seconds":total_seconds,
            "total_commands":total_commands,"seconds_per_command":metric,"passed":metric is not None and metric<1,"details":details}
    save("instruction_latency.json",result); return result


def constraint_test():
    rover=json.loads((ROOT/"tests/data/constraint_rover_sample.json").read_text())
    sat=json.loads((ROOT/"tests/data/constraint_satellite_imaging.json").read_text())
    cases=[]
    def add(name,category,request,expect,check): cases.append((name,category,request,expect,check))
    add("标准采样链","运动部件/容量",rover,"feasible",lambda x: x["expected_final_state"]["sample_used"]==1 and len(x["commands"])==24)
    r=copy.deepcopy(rover);r["initial_state"]["sample_used"]=3
    add("样品仓满阻断","容量",r,"conflict",lambda x:x["issues"][0]["code"]=="SAMPLE_CAPACITY" and not x["commands"])
    r=copy.deepcopy(rover);r.pop("goal_state");r["events"]=[{"id":"drive","type":"rv_drive","params":{"path":[[1,1],[2,1]]}}]
    add("禁行格阻断","位置/地形",r,"conflict",lambda x:x["issues"][0]["code"]=="TERRAIN_BLOCKED")
    r=copy.deepcopy(rover);r.pop("goal_state");r["initial_state"]["arm"]="deployed";r["events"]=[{"id":"drive","type":"rv_drive","params":{"path":[[1,1],[1,2]]}}]
    add("行驶前自动收臂","安全/运动部件",r,"feasible",lambda x:x["events"][0]["type"]=="rv_arm_stow")
    r=copy.deepcopy(rover);r.pop("goal_state");r["initial_state"]["drive"]="moving";r["events"]=[{"id":"deploy","type":"rv_arm_deploy"}]
    add("展臂前自动停车","安全/运动部件",r,"feasible",lambda x:[e["type"] for e in x["events"]]==["rv_stop","rv_arm_deploy"])
    r=copy.deepcopy(rover);r.pop("goal_state");r["events"]=[{"id":"stop","type":"rv_stop","mode":"R"}]
    add("实时指令缺反馈窗","时间/通信",r,"conflict",lambda x:x["issues"][0]["code"]=="NO_REALTIME_SLOT")
    r=copy.deepcopy(rover);r.pop("goal_state");r["initial_state"]["energy"]=90;r["initial_state"]["payloads_on"]=["camera"];r["events"]=[{"id":"loc","type":"rv_localize","params":{"frame":"map"}},{"id":"nav","type":"rv_nav_to","params":{"target_cell":[4,3]},"preferred_start":"2026-09-20T10:00:11+08:00"},{"id":"vision","type":"rv_target_lock","params":{"target":"rock"},"preferred_start":"2026-09-20T10:00:11+08:00"}]
    add("导航视觉算力串行化","计算",r,"feasible",lambda x:any("75+65>100" in a.get("reason","") for a in x["adjustments"]))
    add("卫星成像与下传分窗","光照/时间",sat,"feasible",lambda x:x["expected_final_state"]["downlinked_data"]==1)
    r=copy.deepcopy(sat);r["observation_windows"]=[]
    add("缺少观测光照窗","光照",r,"conflict",lambda x:x["issues"][0]["code"]=="NO_LIGHT_WINDOW")
    r=copy.deepcopy(sat);r["downlink_windows"]=[]
    add("缺少下行窗口","时间/通信",r,"conflict",lambda x:x["issues"][0]["code"]=="NO_DOWNLINK_SLOT")
    r=copy.deepcopy(sat);r["events"][1]["params"]["az_deg"]=90
    add("非法指向阻断","位置/安全",r,"conflict",lambda x:x["issues"][0]["code"]=="POINTING_MISMATCH")
    details=[]
    for name,category,request,expected,check in cases:
        started=time.perf_counter()
        try:
            result=plan_task(request); ok=result["status"]==expected and bool(check(result)); error=""
        except Exception as exc: result={};ok=False;error=str(exc)
        details.append({"name":name,"category":category,"expected":expected,"actual":result.get("status"),
                        "passed":ok,"seconds":time.perf_counter()-started,"issues":result.get("issues",[]),"error":error})
    categories=sorted({part for x in details for part in x["category"].split('/')})
    result={"required_types":3,"verified_types":categories,"case_count":len(details),"passed_cases":sum(x["passed"] for x in details),
            "passed":len(categories)>=3 and all(x["passed"] for x in details),"details":details}
    save("constraints.json",result); return result


def workbook(summary):
    wb=Workbook(); wb.remove(wb.active)
    for title,key in [("汇总","summary"),("纠错明细","document"),("检索题库","rag"),("时延明细","latency"),("约束明细","constraints")]:
        ws=wb.create_sheet(title)
        if key=="summary":
            ws.append(["指标","门槛","实测","结论"])
            ws.append(["规划文档纠错","≥90%",summary["document"]["accuracy"],"通过" if summary["document"]["passed"] else "未通过"])
            ws.append(["知识库Top-3检索","≥70%",summary["rag"]["top3_accuracy"],"通过" if summary["rag"]["passed"] else "未通过"])
            ws.append(["相邻指令生成时延","<1秒/条",summary["latency"]["seconds_per_command"],"通过" if summary["latency"]["passed"] else "未通过"])
            ws.append(["约束类型","≥3类",len(summary["constraints"]["verified_types"]),"通过" if summary["constraints"]["passed"] else "未通过"])
        else:
            rows=summary[key]["details"]
            headers=list(rows[0]) if rows else [] ; ws.append(headers)
            for row in rows: ws.append([json.dumps(row[h],ensure_ascii=False) if isinstance(row[h],(list,dict)) else row[h] for h in headers])
        ws.freeze_panes="A2"; ws.auto_filter.ref=ws.dimensions
        for column in ws.columns:
            ws.column_dimensions[column[0].column_letter].width=min(60,max(12,max(len(str(c.value or "")) for c in column)+2))
    wb.save(OUT/"验收测试明细.xlsx")


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    summary={"document":document_test(),"rag":rag_test(),"latency":latency_test(),"constraints":constraint_test()}
    summary["all_passed"]=all(x["passed"] for x in summary.values() if isinstance(x,dict) and "passed" in x)
    save("summary.json",summary);workbook(summary)
    print(json.dumps({k:({x:y for x,y in v.items() if x not in {"details","documents"}} if isinstance(v,dict) else v) for k,v in summary.items()},ensure_ascii=False,indent=2))

if __name__=="__main__": main()
