import re
from business.legacy_atomic_library import *
import copy
from business.table_format import json2markdown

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
        # 清空llm生成代码中实例化的timer
        timer = None
        return json_obj_out, e

    print('----------------code2json--exec--success-----------------')
    # 清空并复制 func_lib.py 中的全局变量
    json_obj_out = copy.deepcopy(json_obj)
    json_obj.clear()
    code_lines.clear()
    # 清空llm生成代码中实例化的timer
    timer = None
    return json_obj_out, None


def atom_func(original_content, model):
    """
    原子函数转义功能的整体封装
 
    参数:
    original_content (str): llm上一次回答的内容
    model (str): llm的名字
 
    返回:
    str: 转义的markdown形式表格的字符串，没有为None
    str: 报错信息，没有为None
    """

    headers = ['time', 'instr_func', 'instr_code', 'explain']
    result = None
    error = None

    code = extract_code(original_content, model)
    if code == None:
        result = {"markdown_table": None}
        return result, '提取可执行代码错误'
    json_obj, error = code2json_exec(code)
    print('----------------json_obj-----------------')
    print(json_obj)

    if error is not None:
        # code2json_exec的报错返回
        # 尝试 json2markdown 将正确的部分输出
        mdtb_part = None
        try:
            mdtb_part = json2markdown(json_obj, headers)
        except:
            pass
        result = {"markdown_table": mdtb_part}
        return result, error
    else:
        # code2json_exec正常返回
        mdtb = json2markdown(json_obj, headers)
        result = {"markdown_table": mdtb}
        return result, None
