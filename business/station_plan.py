# 有约束条件
import pandas as pd
from datetime import datetime, timedelta
from business.station_filter import main

from business.table_format import json2markdown

def filter_func(original_content, model):
    """
    筛选测站功能的整体封装
 
    参数:
    original_content (directory): 大模型调用参数，包含以下字段
        circle_num (int): 圈数
        target_object (str): 目标对象
        program_path (str): 程序文件
        consider_conditions (bool): 是否考虑条件
        tracking_file (str): 追踪文件（默认tracking_file.xlsx）
    model (str): llm的名字
 
    返回:
    result (dict): 结果字典，包含markdown表格和下载链接
    error (str): 错误信息
    """

    output_data, error = main(original_content['circle_num'],
                             original_content['target_object'],
                             original_content['program_path'],
                             original_content['consider_conditions'])

    if error:
        return None, error
    else:
        # 可视化输出
        headers = ["事件ID", "事件名称", "事件代码", "事件类型", "目标标识", "发令次数", "发令间隔", "持续时间", "代传标识", "执行方向", "发令方式", "开始时刻约束", "偏移量", "主备标识", "修正标识", "会签标识", "消息ID", "备注"]
        mdtb = json2markdown(output_data['nominal_plan'], headers)

        result = {
            'markdown_table': mdtb,
            'download_path': output_data['output_path'],
            'output_info': output_data['output_info'],
        }

        return result, error
