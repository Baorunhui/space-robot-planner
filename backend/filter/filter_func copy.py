# 有约束条件
import pandas as pd
from datetime import datetime, timedelta

from utils.json2mdtb import json2markdown



def load_data(file_name_list):
    """加载所有必要数据"""
    for f in file_name_list:
        file_name = f['file_name']
        if file_name == "w_flight_program.csv":
            w_flight_program_path = f['file_path']
        elif file_name == "w_tracking_plan.xlsx":
            w_tracking_plan_path = f['file_path']

    # 飞行程序
    flight_prog = pd.read_csv(w_flight_program_path, encoding='GB2312')
    # 测控计划
    track_plan = pd.read_excel(w_tracking_plan_path, sheet_name='rptrk')
    # 光照预报
    light_plan = pd.read_excel(w_tracking_plan_path, sheet_name='rlight')
    # 遮挡预报
    shade_plan = pd.read_excel(w_tracking_plan_path, sheet_name='TH_Shade')

    return flight_prog, track_plan, light_plan, shade_plan


def preprocess_data(flight_prog, track_plan, light_plan, shade_plan):
    """数据预处理"""
    # 转换时间格式
    track_plan['cTimeIn'] = pd.to_datetime(track_plan['cTimeIn'])
    track_plan['cTimeOut'] = pd.to_datetime(track_plan['cTimeOut'])

    light_plan['tInShade'] = pd.to_datetime(light_plan['tInShade'])
    light_plan['tOutShade'] = pd.to_datetime(light_plan['tOutShade'])

    shade_plan['开始时间'] = pd.to_datetime(shade_plan['开始时间'])
    shade_plan['结束时间'] = pd.to_datetime(shade_plan['结束时间'])

    return flight_prog, track_plan, light_plan, shade_plan


def calculate_time_windows(flight_prog, base_time):
    """计算所有事件的时间窗口"""
    events = []
    current_event = ""

    for _, row in flight_prog.iterrows():
        if pd.isna(row.iloc[1]) and pd.notna(row.iloc[0]):
            current_event = row.iloc[0]
            continue

        if pd.notna(row.iloc[0]) and pd.notna(row.iloc[1]):
            time_marker = row.iloc[0]
            if "+" in time_marker:
                offset = parse_offset(time_marker.split("+")[1])
                event_time = base_time + timedelta(seconds=offset)
            else:
                event_time = base_time

            events.append({
                "事件名称": current_event,
                "事件代码": row.iloc[1],
                "基准时间": base_time.strftime("%Y-%m-%dT%H:%M:%S"),
                "时间偏移": time_marker,
                "事件时间": event_time,
                "事件类型": row.iloc[4] if len(row) > 4 and pd.notna(row.iloc[4]) else ""
            })

    return events


def parse_offset(offset_str):
    """解析时间偏移"""
    seconds = 0
    if 'm' in offset_str:
        m_part = offset_str.split('m')
        seconds += int(m_part[0]) * 60
        if len(m_part) > 1 and 's' in m_part[1]:
            seconds += int(m_part[1].split('s')[0])
    elif 's' in offset_str:
        seconds += int(offset_str.split('s')[0])
    return seconds


def filter_by_light(events, light_plan):
    """筛选光照时段"""
    light_windows = []
    for _, row in light_plan.iterrows():
        light_windows.append((row['tOutShade'], row['tInShade']))

    valid_events = []
    for event in events:
        for light_start, light_end in light_windows:
            if light_end <= event['事件时间'] <= light_start:
                valid_events.append(event)
                break

    return valid_events


def filter_by_shade(events, shade_plan):
    """排除遮挡时段"""
    shade_periods = []
    for _, row in shade_plan.iterrows():
        shade_periods.append((row['开始时间'], row['结束时间'], row['信号转发器']))

    valid_events = []
    for event in events:
        is_shaded = False
        for shade_start, shade_end, station in shade_periods:
            if shade_start <= event['事件时间'] <= shade_end:
                is_shaded = True
                break
        if not is_shaded:
            valid_events.append(event)

    return valid_events


def select_stations(valid_events, track_plan):
    """匹配测控资源"""
    results = []

    for event in valid_events:
        available = []
        for _, station in track_plan.iterrows():
            if (station['cTimeIn'] <= event['事件时间'] <= station['cTimeOut'] and
                    station['cTraceStatus'] == 'Z'):
                available.append(station['cStaName'])

        if available:
            results.append({
                "event_name": event['事件名称'],
                "event_code": event['事件代码'],
                "event_time": event['事件时间'].strftime("%Y-%m-%dT%H:%M:%S"),
                "available_stations": ", ".join(list(set(available))),
                "event_type": event['事件类型'],
                #"基准时间": event['基准时间'],
                #"时间偏移": event['时间偏移']
            })

    return results

def filter_func(file_name_list, model):
    """
    筛选测站功能的整体封装
 
    参数:
    file_name_list (str): llm获取的文件名
    model (str): llm的名字
 
    返回:
    result (dict): 结果字典，包含markdown表格和下载链接
    error (str): 错误信息
    """
    error = None
    # 1. 加载数据
    flight_prog, track_plan, light_plan, shade_plan = load_data(file_name_list)
    # 2. 数据预处理
    flight_prog, track_plan, light_plan, shade_plan = preprocess_data(
        flight_prog, track_plan, light_plan, shade_plan)
    # 3. 确定基准时间（使用第一个主跟踪站时间）
    base_time = track_plan[track_plan['cTraceStatus'] == 'Z'].iloc[0]['cTimeIn']
    # 4. 计算所有事件时间
    events = calculate_time_windows(flight_prog, base_time)
    # 5. 应用约束条件筛选
    light_events = filter_by_light(events, light_plan)
    valid_events = filter_by_shade(light_events, shade_plan)
    # 6. 最终测站匹配
    results = select_stations(valid_events, track_plan)

    # 可视化输出
    headers = ["event_name", "event_code", "event_time", "available_stations", "event_type"]
    mdtb = json2markdown(results, headers)
    
    # 文件输出
    output = pd.DataFrame(results)
    output = output[headers]
    output_path = "/backend/downloads/" + datetime.now().strftime("%Y%m%d%H%M%S") + "_w_restrict.csv"
    output.to_csv(output_path, index=False, encoding='utf-8-sig')
    result = {
        'markdown_table': mdtb,
        'download_url': output_path,
    }

    return result, error