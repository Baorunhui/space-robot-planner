import pandas as pd
from datetime import datetime, timedelta

from business.program_document_parser import main
from business.paths import EXPORT_DIR
from business.table_format import json2markdown
from pytz import timezone

def parse_func(file_name_list, model):
    """
    指令解析功能的整体封装
 
    参数:
    file_name_list (str): llm获取的文件名
    model (str): llm的名字
 
    返回:
    result (dict): 结果字典，包含markdown表格列表和下载链接列表
    error (str): 错误信息
    """
    
    try:
        output_path_list = []
        mdtb_list = []
        for file in file_name_list:
            file_name = file["file_name"]
            file_path = file["file_path"]
            tz = timezone('Asia/Shanghai')
            output_path = str(EXPORT_DIR / (datetime.now(tz).strftime("%Y%m%d%H%M%S") + file_name.split(".")[0] + ".xlsx"))
            EXPORT_DIR.mkdir(parents=True, exist_ok=True)
            json_data = main(file_path, output_path)
            output_path_list.append(output_path)
            
            headers = ['特征点代号', '指令', '注入', '指令名称', '备注', 'log']
            # json_data第一行和head重复了
            json_data = json_data[1:]
            # 把指令名称和log列的字符缩写成前五个字符和省略号
            for row in json_data:
                row[3] = row[3][:10] + '...' if len(row[3]) > 10 else row[3]
                row[5] = row[5][:15] + '...' if len(row[5]) > 15 else row[5]
            mdtb = json2markdown(json_data, headers)
            mdtb_list.append(mdtb)
        

        # 文件输出
        result = {
            'markdown_table_list': mdtb_list,
            'download_path_list': output_path_list,
        }

        return result, None
    
    except Exception as e:
        error = f"指令解析时发生错误: {str(e)}"
        print(error)
        return None, error
