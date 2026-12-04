"""Export constraint, atomic-event and command-template catalogs to Excel."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from business.atomic_events import ARM_EVENTS, MISSION_EVENTS

OUT = ROOT / "docs/deliverables/项目配置清单"
OUT.mkdir(parents=True, exist_ok=True)

EVENT_INFO = {
    "move_to_capture_pose_linear": ("直线运动至捕获位", "空间站机械臂", "沿直线增量运动到指定适配器捕获位置，适用于光照条件不佳的情况。"),
    "init_visual_servo_state": ("初始化视觉伺服状态", "空间站机械臂", "初始化视觉伺服状态，为后续视觉伺服运动建立前置条件。"),
    "move_to_capture_pose_visual_servo": ("视觉伺服运动至捕获位", "空间站机械臂", "利用视觉伺服运动到指定适配器捕获位置。"),
    "capture": ("捕获适配器", "空间站机械臂", "使用指定机械臂末端捕获目标适配器。"),
    "switch": ("适配器切换", "空间站机械臂", "从旧适配器切换至新适配器，完成固定端和供电关系转换。"),
    "switch_check": ("适配器切换检查", "空间站机械臂", "检查适配器切换是否正常完成，并为异常恢复提供确认。"),
    "release_and_move_to_capture_pose": ("释放并撤离至捕获位", "空间站机械臂", "释放适配器、执行相关断电，并控制机械臂撤离至捕获位置。"),
    "transform": ("机械臂构型转换", "空间站机械臂", "控制机械臂关节从当前构型运动至目标构型。"),
    "set_power_off": ("适配器断电", "空间站机械臂", "关闭指定适配器相关电源。"),
    "rv_localize": ("巡视器定位", "巡视器移动底盘", "采集导航传感器数据并解算、提交当前位置。"),
    "rv_turn": ("巡视器转向", "巡视器移动底盘", "设置转向角并完成原地转向和制动。"),
    "rv_drive": ("巡视器路径行驶", "巡视器移动底盘", "加载给定路径并沿路径行驶至终点。"),
    "rv_nav_to": ("自主导航至目标格", "巡视器移动底盘", "根据目标格自主规划路径并执行导航。"),
    "rv_stop": ("巡视器停车", "巡视器移动底盘", "执行减速并保持制动。"),
    "rv_arm_deploy": ("展开车载机械臂", "巡视器机械臂与采样器", "释放锁止机构并展开车载机械臂。"),
    "rv_target_lock": ("视觉锁定目标", "巡视器机械臂与采样器", "采集预览图像、检测目标并完成视觉锁定。"),
    "rv_arm_align": ("机械臂对准目标", "巡视器机械臂与采样器", "规划并执行机械臂末端对准。"),
    "rv_sample": ("样品采集", "巡视器机械臂与采样器", "接触目标、采集指定数量样品并回收采样器。"),
    "rv_store_sample": ("样品入仓", "巡视器机械臂与采样器", "选择样品仓槽位、转移样品并锁止。"),
    "rv_arm_stow": ("收拢车载机械臂", "巡视器机械臂与采样器", "收拢机械臂并完成锁止确认。"),
    "payload_power_on": ("载荷上电", "科学载荷与观测设备", "接通指定载荷电源并检查启动状态。"),
    "payload_point": ("载荷指向", "科学载荷与观测设备", "装订目标方位和俯仰角，执行姿态调整并确认。"),
    "cam_expose": ("相机曝光", "科学载荷与观测设备", "设置曝光参数、触发快门并确认图像帧。"),
    "probe_measure": ("探测器测量", "科学载荷与观测设备", "设置探测模式、采集数据并确认结果。"),
    "data_save": ("数据产品保存", "数据存储与下传设备", "标记数据产品、写入本地存储并完成校验。"),
    "data_downlink": ("数据下传", "数据存储与下传设备", "选择数据批次，在下行窗口内启动并结束传输。"),
    "payload_power_off": ("载荷关机", "科学载荷与观测设备", "关闭指定载荷并切断电源通道。"),
}

MODE = {"Q": "Q", "R": "R", "L": "L", "D": "D"}


def load_config(name, fallback):
    path = ROOT / "data/openwebui_data/flight_config" / name
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return fallback


def constraint_rows():
    cfg = load_config("constraints.json", {})
    terrain = load_config("terrain.json", {"width": 10, "height": 10})
    return [
        [1, "时间与通信约束", "发报时间窗、实时反馈窗、观测窗、下行窗、事件互斥", "任务开始时间；上行/反馈/观测/下行窗口；事件方式与持续时间", "所有发报时刻必须位于上行窗口；R类指令同时需要反馈窗口；成像和下传执行区间必须完整位于对应窗口；同设备事件不得重叠。", "将事件移动至下一个可用窗口；能够顺序化时自动顺序化。", "无可用窗口、窗口长度不足或实时指令无反馈窗时阻断输出。", f"默认上行窗口{cfg.get('uplink_window_minutes', 10)} min", "constraint_engine/rules/time.py"],
        [2, "能源约束", "初始能量、容量上限、最低保底、事件耗能、光照充能", "初始能量E₀；容量Emax；保底Emin；事件耗能Ci；光照充能Qi", "E(i+1)=min(Emax, E(i)+Qi−Ci)，任一事件结束后的能量不得低于Emin。", "存在后续光照窗口时插入等待充能；重新计算后续事件能量。", "无可用光照且能量将低于保底时阻断任务。", f"E₀={cfg.get('initial_energy', 88)}，Emax={cfg.get('energy_capacity', 100)}，Emin={cfg.get('energy_floor', 20)}，充能={cfg.get('solar_charge_per_min', 2)} E/min", "constraint_engine/rules/energy.py"],
        [3, "计算资源约束", "单事件算力、并发算力总和、设备算力上限", "事件compute值；事件执行区间；计算资源上限Cmax", "单事件Ci≤Cmax；时间重叠事件满足ΣCi≤Cmax。", "将可调整事件顺序化，消除高算力事件重叠。", "单事件超过上限或无法顺序化时阻断任务。", f"Cmax={cfg.get('compute_capacity', 100)}", "constraint_engine/rules/compute.py"],
        [4, "光照与观测约束", "月面光照、最低太阳高度角、相机安全观测窗口、可信指向几何", "任务位置和时间；光照/观测窗口；最低太阳高度角；允许指向", "光学敏感事件必须落入观测窗口；月面任务太阳高度角不得低于阈值；载荷指向必须与可信几何一致。", "移动事件至安全观测窗口；使用简化日照窗口进行等待和充能。", "缺少观测窗口、太阳高度不足或指向不匹配时阻断任务。", f"最低太阳高度角={cfg.get('min_sun_altitude_deg', 10)}°", "constraint_engine/rules/illumination.py"],
        [5, "位置与地形约束", "地图边界、不可通行格、机械臂禁入格、起点与目标、显式路径", "二维网格地图；blocked；arm_forbidden；当前位置；目标格；机械臂扫掠区域", "巡视器位置和路径必须位于地图内且不得穿越blocked；机械臂展开和扫掠不得进入禁入区。", "未显式给出路径时在可通行网格上自动绕障规划。", "显式路径穿越禁行格、目标不可达或机械臂进入禁入区时阻断任务。", f"默认地图={terrain.get('width', 10)}×{terrain.get('height', 10)}", "constraint_engine/rules/terrain.py"],
        [6, "容量约束", "样品仓容量、末端持样、数据存储容量", "sample_capacity；sample_used；held_sample；data_capacity；stored_data", "sample_used+held_sample≤sample_capacity；stored_data≤data_capacity。", "样品正确入仓后更新占用；数据下传后释放相应存储容量。", "样品仓已满仍采样或存储空间不足时，在实际指令展开前阻断。", f"样品容量={cfg.get('sample_capacity', 3)}份，数据容量={cfg.get('data_capacity', 10)}单元", "constraint_engine/rules/capacity.py"],
        [7, "运动部件与安全约束", "机械臂构型转移、车体/机械臂互斥、锁止状态、载荷供电、持样状态", "车体drive状态；机械臂arm状态；构型图；载荷上电状态；末端持样状态", "仅允许构型图中的相邻转移；行驶前机械臂必须收拢；展臂前车体必须停车；持样未入仓不得收臂或行驶。", "可确定处理时自动补入停车、收臂、载荷上电/关机及状态确认事件。", "非法构型转移、持样状态冲突或安全前置条件无法满足时阻断。", "状态转移与互斥规则", "constraint_engine/rules/motion.py"],
    ]


def atomic_rows():
    rows=[]
    catalogs=[("arm", ARM_EVENTS), ("mission", MISSION_EVENTS)]
    index=0
    for family,catalog in catalogs:
        for name,spec in catalog.items():
            index += 1
            cn,device,desc=EVENT_INFO[name]
            rows.append([
                index, name, cn, "空间站机械臂事件" if family=="arm" else "任务场景事件", device,
                desc, "、".join(spec.required_params) if spec.required_params else "无",
                spec.duration, getattr(spec,"energy", "—"), getattr(spec,"compute", "—"), MODE[spec.mode],
                ({"sun":"需日照/安全成像条件", "observe":"需可信观测窗口"}.get(getattr(spec,"light", ""), "无特别要求")),
                len(spec.codes), "；".join(f"+{offset}s {code}" for offset,code in spec.codes),
            ])
    return rows


def instruction_rows():
    rows=[];index=0
    for family,catalog in [("arm",ARM_EVENTS),("mission",MISSION_EVENTS)]:
        for event,spec in catalog.items():
            cn,device,_=EVENT_INFO[event]
            for order,(offset,code) in enumerate(spec.codes,1):
                index += 1
                rows.append([
                    index, code, event, cn, device, order, len(spec.codes), offset, spec.duration,
                    MODE[spec.mode], "、".join(spec.required_params) if spec.required_params else "无",
                    f"所属原子事件第{order}步；相对事件开始+{offset}s发出",
                ])
    return rows


SHEETS = {
    "约束类型": {
        "title": "多类型约束清单（7类）",
        "description": "约束由统一调度器综合校核；能够确定处理的冲突自动移时、顺序化或补入安全动作，无法安全处理时阻断实际指令输出。",
        "headers": ["序号","约束类型","约束对象/子项","主要输入","校核逻辑/公式","自动处理方式","冲突处理","当前默认配置","代码模块"],
        "rows": constraint_rows(),
        "widths": [7,18,33,38,48,34,37,28,34],
    },
    "原子事件": {
        "title": "原子事件清单（27个）",
        "description": "9个空间站机械臂事件与18个任务场景事件。原子事件作为高层任务和实际指令之间的可解释中间层。",
        "headers": ["序号","事件标识","中文名称","事件族","设备类别","功能说明","必需参数","持续时间/s","耗能/E","算力/C","发报方式","光照/观测要求","指令模板数","实际指令序列"],
        "rows": atomic_rows(),
        "widths": [7,31,24,18,26,48,24,14,12,12,12,23,14,64],
    },
    "实际指令模板": {
        "title": "实际指令模板清单（80条）",
        "description": "每条模板归属于一个原子事件，并给出相对事件开始时刻。任务规划时再根据事件执行时间计算实际发报时间和计划执行时间。",
        "headers": ["序号","指令模板标识","所属原子事件","原子事件中文名称","设备类别","事件内序号","事件模板总数","相对时间/s","事件持续时间/s","发报方式","参数绑定来源","模板说明"],
        "rows": instruction_rows(),
        "widths": [7,30,31,25,27,13,16,14,17,12,24,42],
    },
}


def style_sheet(ws, spec):
    count=len(spec["headers"])
    for c,h in enumerate(spec["headers"],1): ws.cell(1,c,h)
    for row in spec["rows"]: ws.append(row)
    thin=Side(style="thin",color="BFBFBF")
    for row in ws.iter_rows(min_row=1,max_row=ws.max_row,min_col=1,max_col=count):
        for cell in row:
            cell.font=Font(name="宋体",size=10,bold=cell.row==1,color="000000")
            cell.fill=PatternFill(fill_type=None)
            cell.alignment=Alignment(horizontal="center" if cell.column in {1,8,9,10,11,13} else "left",vertical="center",wrap_text=True)
            cell.border=Border(left=thin,right=thin,top=thin,bottom=thin)
        ws.row_dimensions[row[0].row].height=24 if row[0].row==1 else (42 if ws.title!="实际指令模板" else 30)
    for i,width in enumerate(spec["widths"],1): ws.column_dimensions[get_column_letter(i)].width=width
    ws.freeze_panes="A2"
    ws.sheet_view.showGridLines=True


def write_workbook(path, names):
    wb=Workbook();wb.remove(wb.active)
    for name in names:
        ws=wb.create_sheet(name);spec=SHEETS[name]
        style_sheet(ws,spec)
    wb.properties.title="项目约束、原子事件与实际指令模板清单";wb.properties.creator="项目组"
    wb.save(path)


def main():
    assert len(atomic_rows())==27
    assert len(instruction_rows())==80
    combined=OUT/"约束类型-原子事件-实际指令模板清单.xlsx"
    write_workbook(combined,list(SHEETS))
    for name in SHEETS: write_workbook(OUT/f"{name}清单.xlsx",[name])
    print(combined)
    print(f"constraints={len(constraint_rows())}, events={len(atomic_rows())}, commands={len(instruction_rows())}")


if __name__=="__main__": main()
