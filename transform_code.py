import re

def extract_code(original_content, model):
    """
    提取可执行代码
 
    参数:
    original_content (str): llm上一次回答的内容
    model (str): llm的名字
 
    返回:
    str: 提取去除注释和空行的可执行代码，没有为None
    """
    print('----------------extract_code-------------------')
    print(model)
    # 提取python代码
    print(original_content)
    pattern = r'```python(.*?)```'
    match_code = re.findall(pattern, original_content, re.DOTALL)
    if match_code:
        extracted_code = match_code[-1].strip()
        print("提取的部分:\n", extracted_code)
    else:
        print("未找到匹配的部分")
        return None
    # 去除注释和空行
    cleaned_code = re.sub(r'#.*', '', extracted_code)
    cleaned_code = re.sub(r'\n\s*\n', '\n', cleaned_code).strip()
    return cleaned_code

def code2json_parse(code):
    """
    逐行解析可执行代码，生成转义后指令
    以字符匹配的方式解析，无法处理复杂逻辑
    报错直接输出到表格中
 
    参数:
    code (str): 可执行代码
 
    返回:
    list: json形式的转义指令，没有为None
    [
        {'time': (int), 'instr_func': (str), 'instr_code': (str), 'explain': (str)}
    ]
    str: 报错信息（必定为None）
    """
    print('----------------code2json--parse-------------------')
    json_obj = []

    # 字符匹配的方式解析
    for line_code in code.splitlines():
        # 提取原子事件函数名
        match_func = re.search(r'\b\w+(?=\()', line_code)
        if match_func:
            instr_func = match_func.group(0)
            print("提取的函数名:", instr_func)
        else:
            print("未找到匹配的函数名")
            json_obj.append({'time': None, 'instr_func': '未匹配', 'instr_code': '未匹配', 'explain': f'未找到匹配的函数名: {line_code}'})
            continue
        # 提取原子事件发生时间
        # 匹配在括号中但不在引号内的数字，如果有多个数字，匹配最后一个
        pattern = r'\((?:[^\'"]*?|\'[^\']*\'|"[^"]*")*\s*(\d+)\s*(?:[^\'"]*?|\'[^\']*\'|"[^"]*")*\)'
        match_time = re.findall(pattern, line_code)
        if match_time:
            time_start = int(match_time[-1])
            print("提取的原子事件发生时间:", time_start)
        else:
            print("未找到匹配的原子事件发生时间")
            json_obj.append({'time': None, 'instr_func': instr_func, 'instr_code': '未匹配', 'explain': f'未找到匹配的原子事件发生时间: {line_code}'})
            continue
        # 编造指令
        if instr_func == 'init_visual_servo_state':
            instr_code_list = ['ivss']
        elif instr_func == 'move_to_capture_pose_visual_servo':
            instr_code_list = ['mtcpvs_1', 'mtcpvs_2', 'mtcpvs_3', 'mtcpvs_4', 'mtcpvs_5']
        elif instr_func == 'move_to_capture_pose_linear':
            instr_code_list = ['mtcpl_1', 'mtcpl_2', 'mtcpl_3', 'mtcpl_4', 'mtcpl_5']
        elif instr_func == 'capture':
            instr_code_list = ['cp_1', 'cp_2', 'cp_3', 'cp_4']
        elif instr_func == 'switch':
            instr_code_list = ['sw_1', 'sw_2', 'sw_3']
        elif instr_func == 'switch_check':
            instr_code_list = ['swck']
        elif instr_func == 'release_and_move_to_capture_pose':
            instr_code_list = ['ramtcp_1', 'ramtcp_2', 'ramtcp_3', 'ramtcp_4']
        elif instr_func == 'transform':
            instr_code_list = ['tsfm_1', 'tsfm_2', 'tsfm_3', 'tsfm_4']
        elif instr_func == 'set_power_off':
            instr_code_list = ['spoff']
        else:
            instr_code_list = ['not found']
        explain = "原子事件开始"
        time = time_start
        for instr_code in instr_code_list:    
            json_obj.append({'time': time, 'instr_func': line_code, 'instr_code': instr_code, 'explain': explain})
            explain = None
            # 这里默认每个指令事件隔5秒钟发生
            time += 5
    return json_obj, None

from func_lib import *
import copy
def code2json_exec(code):
    """
    逐行解析可执行代码，生成转义后指令
    以执行代码的方式解析，可以处理复杂逻辑
 
    参数:
    code (str): 可执行代码
 
    返回:
    list: json形式的转义指令，没有为None
    [
        {'time': (int), 'instr_func': (str), 'instr_code': (str), 'explain': (str)}
    ]
    str: 报错信息
    """
    print('----------------code2json--exec-------------------')
    
    try:
        # 需要 globals() 以获取在 code 中定义的变量
        exec(code, globals())
    except Exception as e:
        # 直接报错
        e = str(e)
        print('----------------error-----------------')
        print(e)
        # 清空并复制 func_lib.py 中的全局变量
        json_obj_out = copy.deepcopy(json_obj)
        json_obj.clear()
        code_lines.clear()
        return json_obj_out, e

    print('----------------code2json--exec--success-----------------')
    # 清空并复制 func_lib.py 中的全局变量
    json_obj_out = copy.deepcopy(json_obj)
    json_obj.clear()
    code_lines.clear()
    return json_obj_out, None

table_header_template = """
| 时间 | 指令函数 | 指令代号 | 备注 | 
|------|------|------|------|
"""
table_line_template = """| %s | %s | %s | %s |
"""
def json2markdown(json_obj):
    """
    从json形式转成markdown表格形式
 
    参数:
    json_obj (str): json形式数据
 
    返回:
    str: markdown表格形式数据
    """
    print('----------------json2markdown-------------------')
    output = ""
    output += table_header_template
    if type(json_obj) == list:
        for json_data in json_obj:
            if type(json_data) == dict:
                output += table_line_template % (json_data['time'], json_data['instr_func'], json_data['instr_code'], json_data['explain'])
            else:
                print("格式错误")
    else:
        print("格式错误")
    return output


def transform_code(original_content, model):
    """
    函数转义功能的整体封装
 
    参数:
    original_content (str): llm上一次回答的内容
    model (str): llm的名字
 
    返回:
    str: 转义的markdown形式表格的字符串，没有为None
    str: 报错信息，没有为None
    """
    error = None
    code = extract_code(original_content, model)
    print(code)
    if code == None:
        return None, '提取可执行代码错误'
    # json_obj, error = code2json_parse(code)
    json_obj, error = code2json_exec(code)
    print(json_obj)
    if error is not None:
        # code2json_exec的报错返回
        # 尝试 json2markdown 将正确的部分输出
        mdtb_part = json2markdown(json_obj)
        return mdtb_part, error
    if json_obj == None:
        # code2json_parse的报错返回
        return None, '生成转义错误'
    mdtb = json2markdown(json_obj)
    print(mdtb)
    return mdtb, error

# original_content_test1 = """```python
# # 光照条件良好，使用视觉伺服方式运动到捕获位置。
# init_visual_servo_state(200)  # 持续时间：2s
# move_to_capture_pose_visual_servo('WA', 202)  # 持续时间：60s
# # 由于end2连接适配器WB，则此时end1处于自由状态，需要使用end1去捕获WA。持续10s。
# capture('end1', 'WA', 262)  # 持续时间：10s
# # 捕获完成后，切换适配器，并检查。
# switch('WB', 'WA', 272)     # 持续时间：20s
# switch_check('WB', 'WA', 292)  # 持续时间：1s
# # 适配器切换完成后，end2释放WB，此操作会给WB断电。由于293~300s不足以完成该操作，所以需要使用下一个连续时段。
# release_and_move_to_capture_pose('end2', 'WB', 350)  # 持续时间：45s
# # 机械臂构型调整，从WB中间构型移动到WA常态构型。
# transform('WA中间构型', 395)  # 持续时间：30s
# # 由于是调整构型，且WB已经释放，此时只有WA处于供电状态，所以不需要额外设置电源操作。
# # 任务完成后，只有WA处于供电状态，所以只需要给WA断电。
# set_power_off('WA', 425)    # 持续时间：5s
# ```"""

# original_content_test2 = """```python
# available_time = [[200, 300], [350, 550]]
# class ComputeTime:
#     def __init__(self, available_time):
#         self.current_t = 0
#         self.available_time = available_time
#     def get_start_time(self, duration_t):
#         result = -1
#         for a, b in self.available_time:
#             if b < self.current_t:
#                 continue
#             if a <= self.current_t and b > self.current_t + duration_t:
#                 result = self.current_t
#                 self.current_t = self.current_t + duration_t
#                 return result
#             if a > self.current_t and b > a + duration_t:
#                 result = a
#                 self.current_t = a + duration_t
#                 return result
# timer = ComputeTime(available_time)
# # 初步检查光照条件，满足使用视觉伺服运动
# init_visual_servo_state(timer.get_start_time(2))
# move_to_capture_pose_visual_servo('WA', timer.get_start_time(60))
# # 释放end2,把目标移动到适配器WA（光照条件好，可以使用视觉伺服）
# capture('end1', 'WA', timer.get_start_time(10))
# # 适配器切换
# switch('WB', 'WA', timer.get_start_time(20))
# switch_check('WB', 'WA', timer.get_start_time(1))
# # 末端释放适配器，其中断电也将发生
# release_and_move_to_capture_pose('end2', 'WB', timer.get_start_time(45))
# # 从适配器WA切换到中间构型
# transform('WA中间构型', timer.get_start_time(30))
# # 从中间构型切换到常态构型
# transform('WA常态构型', timer.get_start_time(30))
# # 关闭适配器电源
# set_power_off('WA', timer.get_start_time(5))
# ```

# 这段代码描述了完成从适配器WB爬行到适配器WA，并从适配器WA抓取到中间构型、再转换到常态构型的整个过程。在这个过程中，确保所有的适配器操作都符合光照条件和机械臂的状态要求。
# """

# model = 'qwen'

# mdtb, error = transform_code(original_content_test2, model)