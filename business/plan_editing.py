import re
import copy
from business.table_format import json2markdown, mdtb2json

def extract_mdtb(original_content, model):
    """
    提取markdown表格形式的内容
 
    参数:
    original_content (str): llm上一次回答的内容
    model (str): llm的名字

    返回:
    str: 提取的markdown表格内容，没有为None
    """
    pattern = r"(\|.+\|\n\|[-\s|]+\|\n(?:\|.*\|\n?)+)"
    match = re.search(pattern, original_content)
    if match:
        return match.group(1)
    else:
        return None
    
def adjust_time(time_str, time_shift):
    """
    调整时间字符串
 
    参数:
    time_str (str): 原始字符串，包含时间格式为"YYYY-MM-DDTHH:MM:SS"的时间
    time_shift (str): 时间偏移量，格式为"±HH:MM:SS"
 
    返回:
    str: 调整后的字符串
    """
    from datetime import datetime, timedelta
    time_format = "%Y-%m-%dT%H:%M:%S"

    def shift_single_time(tstr, tshift):
        sign = 1 if tshift[0] != '-' else -1
        hours, minutes, seconds = map(int, tshift[1:].split(':'))
        delta = timedelta(hours=hours, minutes=minutes, seconds=seconds) * sign
        original_time = datetime.strptime(tstr, time_format)
        new_time = original_time + delta
        return new_time.strftime(time_format)

    # 如果是标准时间字符串
    if re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$", time_str):
        return shift_single_time(time_str, time_shift)
    # 如果是函数调用字符串，尝试替换其中的时间部分
    match = re.search(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})", time_str)
    if match:
        old_time = match.group(1)
        new_time = shift_single_time(old_time, time_shift)
        return time_str.replace(old_time, new_time)
    # 其他情况原样返回
    return time_str

def modify_func(original_content, model):
    """
    修改指令
 
    参数:
    original_content (dict): { 
            "original_content": (str): llm上一次回答的内容
            "para": (dict): 大模型生成的参数
            {
                "start_time": (str): 开始修改的时间点，格式为"YYYY-MM-DDTHH:MM:SS"
                "time_shift": (str): 时间偏移量，格式为"±HH:MM:SS"
            }
    }
    model (str): llm的名字
 
    返回:
    list: 修改后的markdown表格内容，没有为None
    str: 报错信息
    """
    print('----------------modify_func-------------------')
    mdtb_content = extract_mdtb(original_content["original_content"], model)
    headers = [h.strip() for h in mdtb_content.split('\n')[0].strip().split('|')[1:-1]]
    if not mdtb_content:
        return None, "未找到markdown表格内容"
    print("提取的markdown表格内容:\n", mdtb_content)
    try:
        json_data = mdtb2json(mdtb_content)
        # print("转换的json数据:\n", json_data)
    except Exception as e:
        e = str(e)
        print('----------------error-----------------')
        print(e)
        return None, f"转换为json失败: {e}"
    
    # 处理时间修改
    if 'start_time' not in original_content['para'] or 'time_shift' not in original_content['para']:
        return None, "缺少start_time或time_shift参数"
    
    # 在json_data里查找开始修改的时间点，如果没有则报错
    start_time = original_content['para']['start_time']
    time_shift = original_content['para']['time_shift']

    # 检查格式"start_time": (str): 开始修改的时间点，格式为"YYYY-MM-DDTHH:MM:SS"
    if not re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$", start_time):
        return None, f"start_time格式不正确: {start_time}"
    if not re.match(r"^[+-]?\d{2}:\d{2}:\d{2}$", time_shift):
        return None, f"time_shift格式不正确: {time_shift}"

    found = False
    for i, entry in enumerate(json_data):
        if 'time' in entry and entry['time'] == start_time:
            found = True
            start_index = i
            break
    if not found:
        return None, f"未找到匹配的start_time: {start_time}"
    # 应用时间修改
    print(f"从索引{start_index}开始修改时间，偏移量为{time_shift}")
    for i in range(start_index, len(json_data)):
        if 'time' in json_data[i]:
            json_data[i]['time'] = adjust_time(json_data[i]['time'], time_shift)
            json_data[i]['instr_func'] = adjust_time(json_data[i]['instr_func'], time_shift)

    # print("修改后的json数据:\n", json_data)
    mdtb_content = json2markdown(json_data, headers)
    print("修改后的markdown表格内容:\n", mdtb_content)
    return mdtb_content, None

if __name__ == "__main__":
    # 示例数据
    original_content = """
    **机械臂状态转移规划**
根据规划工具提示，从适配器MA常态构型到适配器WA常态构型的路径是：MA常态构型 -> (HB组合调整构型I) -> WA常态构型。我们需要严格遵循此路径进行规划，同时保持光照条件应用于正确的捕捉方法。

**控制代码**
```python
available_time = [["2025-03-06T10:30:00", "2025-03-06T10:31:40"], ["2025-03-07T23:59:00", "2025-03-08T00:02:40"]]
timer = ComputeTime(available_time)  # 实例化一个内置的时间计算方法

## 步骤一：从适应器MA常态构型到HB组合调整构型I
# 1. 检查当前光照条件良好，则使用视觉伺服算法
init_visual_servo_state(timer.get_start_time("2s"))  # 必须先初始化视觉伺服
move_to_capture_pose_visual_servo('HB', timer.get_start_time("60s"))
capture('end1', 'HB', timer.get_start_time("10s"))  # 使用end2连接的适配器MA

```
| time | instr_func | instr_code | explain |
| ------ | ------ | ------ | ------ |
| 2025-03-06T10:30:00 | init_visual_servo_state(('2025-03-06T10:30:00',),{}) | ivss | 原子事件开始 |
| 2025-03-06T10:30:02 | move_to_capture_pose_visual_servo(('HB', '2025-03-06T10:30:02'),{}) | mtcpvs_1 | 原子事件开始 |
| 2025-03-06T10:30:14 | move_to_capture_pose_visual_servo(('HB', '2025-03-06T10:30:02'),{}) | mtcpvs_2 |  |
| 2025-03-06T10:30:26 | move_to_capture_pose_visual_servo(('HB', '2025-03-06T10:30:02'),{}) | mtcpvs_3 |  |
| 2025-03-06T10:30:38 | move_to_capture_pose_visual_servo(('HB', '2025-03-06T10:30:02'),{}) | mtcpvs_4 |  |
| 2025-03-06T10:30:50 | move_to_capture_pose_visual_servo(('HB', '2025-03-06T10:30:02'),{}) | mtcpvs_5 |  |
| 2025-03-06T10:31:02 | capture(('end1', 'HB', '2025-03-06T10:31:02'),{}) | cp_1 | 原子事件开始 |
| 2025-03-06T10:31:04 | capture(('end1', 'HB', '2025-03-06T10:31:02'),{}) | cp_2 |  |
| 2025-03-06T10:31:07 | capture(('end1', 'HB', '2025-03-06T10:31:02'),{}) | cp_3 |  |
| 2025-03-06T10:31:09 | capture(('end1', 'HB', '2025-03-06T10:31:02'),{}) | cp_4 |  |

    Hope this helps!
    """
    model = "gpt-4"

    original_content = {
        "original_content": original_content,
        "para": {
            "start_time": "2025-03-06T10:30:26",
            "time_shift": "+00:00:10"
        }
    }

    modify_func(original_content, model)
