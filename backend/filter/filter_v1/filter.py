# 精简版测控计划编排工具
import pandas as pd
from datetime import datetime, timedelta
from pytz import timezone
import sys


def load_data(tracking_file, program_path):
    """加载所有必要数据"""
    # 判断 program_path 是 xlsx 还是 csv
    if program_path.lower().endswith('.xlsx'):
        flight_prog = pd.read_excel(program_path)
    else:
        flight_prog = pd.read_csv(program_path, encoding='GB2312')

    track_plan = pd.read_excel(tracking_file, sheet_name='rptrk')
    light_plan = pd.read_excel(tracking_file, sheet_name='rlight')
    shade_plan = pd.read_excel(tracking_file, sheet_name='TH_Shade')

    return flight_prog, track_plan, light_plan, shade_plan


def preprocess_data(flight_prog, track_plan, light_plan, shade_plan):
    """数据预处理"""
    # 预报.xlsx中使用的列名
    column_mapping = {
        'track_time_in': 'cTimeIn',  # 测控计划中的进入时间
        'track_time_out': 'cTimeOut',  # 测控计划中的离开时间
        'track_status': 'cTraceStatus',  # 测控计划中的跟踪状态
        'track_station': 'cStaName',  # 测控计划中的站名
        'track_object': 'cObject',  # 测控计划中的跟踪目标
        'track_circle': 'iCircle',  # 测控计划中的圈号
        'light_in_shade': 'tInShade',  # 光照预报中的进入阴影时间
        'light_out_shade': 'tOutShade',  # 光照预报中的离开阴影时间
        'light_circle': 'nInShadeRev',  # 光照预报中的圈号
        'shade_start': 'cTimeIn',  # 遮挡预报中的开始时间
        'shade_end': 'cTimeOut',  # 遮挡预报中的结束时间
        'shade_relay': 'cStaName'  # 遮挡预报中的信号转发器
    }

    # 检查并修正列名
    for df_name, df, cols in [
        ("测控计划", track_plan,
         ['track_time_in', 'track_time_out', 'track_status', 'track_station', 'track_object', 'track_circle']),
        ("光照预报", light_plan, ['light_in_shade', 'light_out_shade', 'light_circle']),
        ("遮挡预报", shade_plan, ['shade_start', 'shade_end', 'shade_relay'])
    ]:
        for col in cols:
            if column_mapping[col] not in df.columns:
                # 尝试替代名称
                if col == 'track_circle' and 'iCircle' not in df.columns:
                    alt_names = ['circle', 'circleNum', 'Circle', 'CircleNum', 'rev', 'Rev']
                    for alt in alt_names:
                        if alt in df.columns:
                            column_mapping[col] = alt
                            break
                elif col == 'track_object' and 'cObject' not in df.columns:
                    alt_names = ['object', 'Object', 'target', 'Target', 'spacecraft', 'Spacecraft']
                    for alt in alt_names:
                        if alt in df.columns:
                            column_mapping[col] = alt
                            break

    # 转换时间格式
    track_plan[column_mapping['track_time_in']] = pd.to_datetime(track_plan[column_mapping['track_time_in']])
    track_plan[column_mapping['track_time_out']] = pd.to_datetime(track_plan[column_mapping['track_time_out']])
    light_plan[column_mapping['light_in_shade']] = pd.to_datetime(light_plan[column_mapping['light_in_shade']])
    light_plan[column_mapping['light_out_shade']] = pd.to_datetime(light_plan[column_mapping['light_out_shade']])

    if column_mapping['shade_start'] in shade_plan.columns:
        shade_plan[column_mapping['shade_start']] = pd.to_datetime(shade_plan[column_mapping['shade_start']])
    if column_mapping['shade_end'] in shade_plan.columns:
        shade_plan[column_mapping['shade_end']] = pd.to_datetime(shade_plan[column_mapping['shade_end']])

    # 确保圈号为整数
    if column_mapping['track_circle'] in track_plan.columns:
        track_plan[column_mapping['track_circle']] = pd.to_numeric(track_plan[column_mapping['track_circle']],
                                                                   errors='coerce')
        track_plan[column_mapping['track_circle']] = track_plan[column_mapping['track_circle']].fillna(0).astype(
            int)
    if column_mapping['light_circle'] in light_plan.columns:
        light_plan[column_mapping['light_circle']] = pd.to_numeric(light_plan[column_mapping['light_circle']],
                                                                   errors='coerce')
        light_plan[column_mapping['light_circle']] = light_plan[column_mapping['light_circle']].fillna(0).astype(
            int)

    return flight_prog, track_plan, light_plan, shade_plan, column_mapping


def find_base_time_by_circle(track_plan, cols, circle_num, target_object):
    """根据圈号和跟踪目标查找基准时间"""
    matching_rows = track_plan[
        (track_plan[cols['track_circle']] == circle_num) &
        (track_plan[cols['track_object']] == target_object)
        ]

    if matching_rows.empty:
        print(f"错误: 找不到匹配圈号 {circle_num} 和跟踪目标 {target_object} 的测控计划")
        return None

    # 优先使用状态为'Z'的行
    z_status_rows = matching_rows[matching_rows[cols['track_status']] == 'Z']
    if not z_status_rows.empty:
        base_time = z_status_rows.iloc[0][cols['track_time_in']]
    else:
        base_time = matching_rows.iloc[0][cols['track_time_in']]

    #print(f"基准时间: {base_time}")
    return base_time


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


def check_light_condition(circle_start_time, circle_end_time, light_plan, circle_num, cols):
    """检查光照条件"""
    # 查找匹配圈号的光照预报
    matching_light = light_plan[light_plan[cols['light_circle']] == circle_num]

    if matching_light.empty:
        # 没有找到对应圈号的光照预报，默认全程有光照
        return True, [(circle_start_time, circle_end_time)]

    # 计算阴影时段
    shadow_periods = []
    for _, row in matching_light.iterrows():
        shadow_start = row[cols['light_in_shade']]
        shadow_end = row[cols['light_out_shade']]
        # 只考虑与圈时间范围有重叠的阴影时段
        if not (shadow_end <= circle_start_time or shadow_start >= circle_end_time):
            # 调整阴影时段边界，确保在圈时间范围内
            adjusted_shadow_start = max(shadow_start, circle_start_time)
            adjusted_shadow_end = min(shadow_end, circle_end_time)
            shadow_periods.append((adjusted_shadow_start, adjusted_shadow_end))

    if not shadow_periods:
        # 没有与圈时间重叠的阴影时段，全程有光照
        return True, [(circle_start_time, circle_end_time)]

    # 按开始时间排序阴影时段
    shadow_periods.sort(key=lambda x: x[0])

    # 计算光照时段（非阴影时段）
    sunlight_periods = []
    current_time = circle_start_time

    for shadow_start, shadow_end in shadow_periods:
        # 如果当前时间小于阴影开始时间，添加一个光照时段
        if current_time < shadow_start:
            sunlight_periods.append((current_time, shadow_start))
        # 更新当前时间为阴影结束时间
        current_time = max(current_time, shadow_end)

    # 如果当前时间小于圈结束时间，添加最后一个光照时段
    if current_time < circle_end_time:
        sunlight_periods.append((current_time, circle_end_time))

    return len(sunlight_periods) > 0, sunlight_periods


def check_obstruction_condition(circle_start_time, circle_end_time, shade_plan, circle_num, target_object, cols):
    """检查遮挡条件"""
    if cols['shade_start'] not in shade_plan.columns or cols['shade_end'] not in shade_plan.columns:
        # 缺少必要的列，默认全程无遮挡
        return True, [(circle_start_time, circle_end_time)]

    # 初始化遮挡时段列表
    shade_periods = []
    matching_shade = None

    # 检查遮挡预报中是否有圈号列
    circle_column_name = None
    for col in ['圈号', 'circle', 'Circle', 'circleNum', 'CircleNum', 'iCircle', 'rev', 'Rev']:
        if col in shade_plan.columns:
            circle_column_name = col
            break

    if circle_column_name:
        # 有圈号列，筛选匹配的圈号
        matching_shade = shade_plan[shade_plan[circle_column_name] == circle_num]
        if matching_shade.empty:
            # 没有找到对应圈号的遮挡记录，默认全程无遮挡
            return True, [(circle_start_time, circle_end_time)]
    else:
        # 没有圈号列，尝试根据目标筛选
        object_column_name = None
        for col in ['目标', 'Target', 'target', 'Object', 'object', 'cObject', 'spacecraft', 'Spacecraft']:
            if col in shade_plan.columns:
                object_column_name = col
                break

        if object_column_name:
            # 有目标列，筛选匹配的目标
            matching_shade = shade_plan[shade_plan[object_column_name] == target_object]
        else:
            # 没有目标列，使用所有记录
            matching_shade = shade_plan

    # 提取与圈时间范围重叠的遮挡时段
    for _, row in matching_shade.iterrows():
        shade_start = row[cols['shade_start']]
        shade_end = row[cols['shade_end']]
        # 只考虑与圈时间范围有重叠的遮挡时段
        if not (shade_end <= circle_start_time or shade_start >= circle_end_time):
            # 调整遮挡时段边界，确保在圈时间范围内
            adjusted_shade_start = max(shade_start, circle_start_time)
            adjusted_shade_end = min(shade_end, circle_end_time)
            shade_periods.append((adjusted_shade_start, adjusted_shade_end))

    if not shade_periods:
        # 没有与圈时间重叠的遮挡时段，全程无遮挡
        return True, [(circle_start_time, circle_end_time)]

    # 按开始时间排序遮挡时段
    shade_periods.sort(key=lambda x: x[0])

    # 计算非遮挡时段
    unobstructed_periods = []
    current_time = circle_start_time

    for shade_start, shade_end in shade_periods:
        # 如果当前时间小于遮挡开始时间，添加一个非遮挡时段
        if current_time < shade_start:
            unobstructed_periods.append((current_time, shade_start))
        # 更新当前时间为遮挡结束时间
        current_time = max(current_time, shade_end)

    # 如果当前时间小于圈结束时间，添加最后一个非遮挡时段
    if current_time < circle_end_time:
        unobstructed_periods.append((current_time, circle_end_time))

    return len(unobstructed_periods) > 0, unobstructed_periods


def find_valid_periods(sunlight_periods, unobstructed_periods):
    """找到既有光照又无遮挡的有效时段"""
    valid_periods = []

    for sun_start, sun_end in sunlight_periods:
        for unob_start, unob_end in unobstructed_periods:
            # 检查两个时段是否有重叠
            if not (sun_end <= unob_start or unob_end <= sun_start):
                # 计算重叠部分
                overlap_start = max(sun_start, unob_start)
                overlap_end = min(sun_end, unob_end)
                valid_periods.append((overlap_start, overlap_end))

    return valid_periods


def select_stations(valid_events, track_plan, cols, target_object, circle_num):
    """匹配测控资源"""
    # 筛选指定圈号和跟踪目标的测控计划
    matching_tracks = track_plan[
        (track_plan[cols['track_circle']] == circle_num) &
        (track_plan[cols['track_object']] == target_object)
        ]

    if matching_tracks.empty:
        print(f"错误: 找不到匹配圈号 {circle_num} 和跟踪目标 {target_object} 的测控计划")
        return []

    results = []

    for event in valid_events:
        available = []
        for _, station in matching_tracks.iterrows():
            # 优先使用状态为'Z'的测站，如果没有，也考虑其他状态
            if station[cols['track_time_in']] <= event['事件时间'] <= station[cols['track_time_out']]:
                available.append(station[cols['track_station']])

        if available:
            results.append({
                "event_name": event['事件名称'],
                "event_code": event['事件代码'],
                "event_time": event['事件时间'].strftime("%Y-%m-%dT%H:%M:%S"),
                "available_stations": ", ".join(list(set(available))),
                "event_type": event['事件类型'],
                "time_offset": event['时间偏移']
            })

    #print(f"匹配到 {len(results)} 个符合条件的事件")
    return results


def generate_nominal_plan(filtered_events, target_object, circle_num):
    """生成标称计划"""
    # 初始化事件ID计数器
    event_id_counter = 1001

    nominal_plan = []

    # 从第一个事件中获取可用测站
    if filtered_events and 'available_stations' in filtered_events[0]:
        all_stations = filtered_events[0]['available_stations'].split(', ')
        primary_station = all_stations[0] if all_stations else ""
    else:
        primary_station = ""

    for event in filtered_events:
        # 提取所需信息
        event_name = event['event_name']
        event_code = event['event_code']
        time_offset = event['time_offset']
        available_stations = event['available_stations'].split(', ')
        event_type = event['event_type']

        # 为每个主要事件（非空事件名称）添加控制事件
        if event_name and event_name.strip() != "":
            # 添加K类型事件（控制）
            k_event = {
                "事件ID": f"JXB{event_id_counter}",
                "事件名称": event_name,
                "事件代码": f"V{event_id_counter % 100}C{int(event_id_counter / 100)}",
                "事件类型": "K",
                "目标标识": target_object,
                "发令次数": 1,
                "发令间隔": 0,
                "持续时间": 0,
                "代传标识": "",
                "执行方向": "",
                "发令方式": "",
                "开始时刻约束": f"RPH,{target_object},{circle_num},{circle_num},ALL,{primary_station}",
                "偏移量": "3m00s" if "+" not in time_offset else time_offset.split("+")[1],
                "主备标识": "",
                "修正标识": "",
                "会签标识": "",
                "消息ID": "",
                "备注": ""
            }
            nominal_plan.append(k_event)
            event_id_counter += 1

            # 添加E类型事件（执行）
            e_event = {
                "事件ID": f"JXB{event_id_counter}",
                "事件名称": event_name,
                "事件代码": f"E{event_id_counter % 100}C{int(event_id_counter / 100)}",
                "事件类型": "E",
                "目标标识": target_object,
                "发令次数": 1,
                "发令间隔": 0,
                "持续时间": 10,
                "代传标识": "",
                "执行方向": "",
                "发令方式": "",
                "开始时刻约束": f"CHR,{target_object},V{(event_id_counter - 1) % 100}C{int((event_id_counter - 1) / 100)}",
                "偏移量": "-1s",
                "主备标识": "",
                "修正标识": "",
                "会签标识": "",
                "消息ID": "",
                "备注": ""
            }
            nominal_plan.append(e_event)
            event_id_counter += 1

            # 如果事件类型为R指令，添加Z类型事件
            if event_type == "R指令序列":
                z_event = {
                    "事件ID": f"JXB{event_id_counter}",
                    "事件名称": event_name,
                    "事件代码": f"XMTC{int(event_id_counter / 100)}",
                    "事件类型": "Z",
                    "目标标识": target_object,
                    "发令次数": 1,
                    "发令间隔": 0,
                    "持续时间": 10,
                    "代传标识": "",
                    "执行方向": "YYY0001",
                    "发令方式": "R",
                    "开始时刻约束": f"CHR,{target_object},V{(event_id_counter - 2) % 100}C{int((event_id_counter - 2) / 100)}",
                    "偏移量": "-9s",
                    "主备标识": "",
                    "修正标识": "",
                    "会签标识": "",
                    "消息ID": "",
                    "备注": ""
                }
                nominal_plan.append(z_event)
                event_id_counter += 1

            # 如果事件代码非空，添加IG类型事件
            if event_code and event_code.strip() != "":
                # 处理各种指令类型
                if "+" in time_offset:
                    base_code = None
                    for item in nominal_plan:
                        if item["事件类型"] == "K" and item["事件名称"] == event_name:
                            base_code = item["事件代码"]
                            break

                    relative_time = "0s"
                    if "+" in time_offset:
                        relative_time = time_offset.split("+")[1]

                    # 默认执行方向
                    direction = "R" if event_type == "R指令序列" or event_type == "R指令" else "P" if event_type == "判发" else ""

                    ig_event = {
                        "事件ID": f"JXB{event_id_counter}",
                        "事件名称": "",
                        "事件代码": event_code,
                        "事件类型": "IG",
                        "目标标识": target_object,  # 使用相同的目标标识，不再添加后缀
                        "发令次数": 1,
                        "发令间隔": 0,
                        "持续时间": 10,
                        "代传标识": f"ZJ_{target_object}",
                        "执行方向": "",
                        "发令方式": direction,
                        "开始时刻约束": f"CHR,{target_object},{base_code}",
                        "偏移量": relative_time,
                        "主备标识": "Z",
                        "修正标识": f"TC{int(event_id_counter / 100)}" if direction == "R" else "",
                        "会签标识": "",
                        "消息ID": "",
                        "备注": ""
                    }
                    nominal_plan.append(ig_event)
                    event_id_counter += 1

        # 如果是非主要事件（可能只有指令代码）
        elif event_code and event_code.strip() != "":
            # 查找最近的前置K类型事件
            last_k_event = None
            for item in reversed(nominal_plan):
                if item["事件类型"] == "K":
                    last_k_event = item
                    break

            if last_k_event:
                # 默认执行方向
                direction = "R" if event_type == "R指令序列" or event_type == "R指令" else "P" if event_type == "判发" else ""

                # 获取相对时间偏移
                relative_time = "0s"
                if "+" in time_offset:
                    relative_time = time_offset.split("+")[1]

                ig_event = {
                    "事件ID": f"JXB{event_id_counter}",
                    "事件名称": "",
                    "事件代码": event_code,
                    "事件类型": "IG",
                    "目标标识": target_object,  # 使用相同的目标标识，不再添加后缀
                    "发令次数": 1,
                    "发令间隔": 0,
                    "持续时间": 10,
                    "代传标识": f"ZJ_{target_object}",
                    "执行方向": "",
                    "发令方式": direction,
                    "开始时刻约束": f"CHR,{target_object},{last_k_event['事件代码']}",
                    "偏移量": relative_time,
                    "主备标识": "Z",
                    "修正标识": f"TC{int(event_id_counter / 100)}" if direction == "R" else "",
                    "会签标识": "",
                    "消息ID": "",
                    "备注": ""
                }
                nominal_plan.append(ig_event)
                event_id_counter += 1

    return nominal_plan


def main(circle_num, target_object, program_path,
         consider_conditions=True,
         tracking_file="/backend/backend/filter/filter_v1/tracking_file.xlsx"):
    
    output_data = None
    error = None

    # 1. 加载数据
    flight_prog, track_plan, light_plan, shade_plan = load_data(
        tracking_file=tracking_file, program_path=program_path)

    # 2. 数据预处理
    flight_prog, track_plan, light_plan, shade_plan, cols = preprocess_data(
        flight_prog, track_plan, light_plan, shade_plan)

    # 确认测控计划中有对应的记录
    matching_rows = track_plan[
        (track_plan[cols['track_circle']] == circle_num) &
        (track_plan[cols['track_object']] == target_object)
    ]

    if matching_rows.empty:
        error = f"错误: 找不到匹配圈号 {circle_num} 和跟踪目标 {target_object} 的测控计划"
        print(error)
        return output_data, error

    # 获取可用的测站列表
    available_stations = matching_rows[cols['track_station']].unique().tolist()
    print(f"圈号 {circle_num} 和跟踪目标 {target_object} 的可用测站: {available_stations}")

    # 确定基准时间和圈时间范围
    base_time = find_base_time_by_circle(track_plan, cols, circle_num, target_object)
    if base_time is None:
        error = f"错误: 根据圈号和跟踪目标查找基准时间失败"
        print(error)
        return output_data, error

    circle_start_time = base_time
    matching_track = matching_rows.iloc[0]
    circle_end_time = matching_track[cols['track_time_out']]

    # 计算所有事件时间
    events = calculate_time_windows(flight_prog, base_time)

    # 应用约束条件筛选
    valid_periods = []
    conditions_failed = []
    sunlight_periods = [(circle_start_time, circle_end_time)]
    unobstructed_periods = [(circle_start_time, circle_end_time)]
    has_sunlight = True
    has_unobstructed = True

    if consider_conditions:
        # 检查光照条件
        has_sunlight, sunlight_periods = check_light_condition(
            circle_start_time, circle_end_time, light_plan, circle_num, cols)

        # 检查遮挡条件
        has_unobstructed, unobstructed_periods = check_obstruction_condition(
            circle_start_time, circle_end_time, shade_plan, circle_num, target_object, cols)

        # 检查是否有既满足光照又满足无遮挡的时段
        if has_sunlight and has_unobstructed:
            valid_periods = find_valid_periods(sunlight_periods, unobstructed_periods)

        if not has_sunlight:
            conditions_failed.append("全程无光照")
        if not has_unobstructed:
            conditions_failed.append("全程有遮挡")
        if not conditions_failed and not valid_periods:
            conditions_failed.append("没有同时满足光照和无遮挡的时段")

        if conditions_failed:
            warning_msg = "警告: 该圈内" + "且".join(conditions_failed)
            error = f"错误: {warning_msg}，请检查测控计划和光照/遮挡预报"
            print(error)
            return output_data, error

    # 使用所有事件继续处理
    valid_events = events

    # 测站匹配
    filtered_events = select_stations(valid_events, track_plan, cols, target_object, circle_num)

    if not filtered_events:
        error = f"错误: 没有找到符合条件的事件和测站"
        print(error)
        return output_data, error

    # 生成标称计划
    nominal_plan = generate_nominal_plan(filtered_events, target_object, circle_num)
    unique_stations = set()
    for event in filtered_events:
        station = event.get('available_stations') or event.get('available_stations', '')
        if station:
            unique_stations.add(station)
    print(f"圈号 {circle_num} 和跟踪目标 {target_object} 的最终使用测站: ", ", ".join(unique_stations))

    # 一步输出所有关键信息
    tz = timezone('Asia/Shanghai')
    output_path = "/backend/downloads/" + datetime.now(tz).strftime("%Y%m%d%H%M%S") + f"_nominal_plan_{target_object}_{circle_num}.xlsx"
    output_df = pd.DataFrame(nominal_plan)
    output_df.to_excel(output_path, index=False)

    if consider_conditions:
        condition_info = "已考虑光照和遮挡条件\n"
    else:
        condition_info = "未考虑光照和遮挡条件\n"
    output_info = condition_info + f"""圈号 {circle_num} 和跟踪目标 {target_object} 的可用测站: {available_stations}
                圈号 {circle_num} 和跟踪目标 {target_object} 的最终使用测站: {', '.join(unique_stations)}\n"""
    output_data = {
        'nominal_plan': nominal_plan,
        'output_path': output_path,
        'output_info': output_info
    }
    print(nominal_plan)
    return output_data, error


if __name__ == "__main__":
    main(
        circle_num=31,
        target_object="WT01",
        program_path="../../../filter_test_files/w_flight_program.csv",
        consider_conditions=True,
        tracking_file="./tracking_file.xlsx"
    )