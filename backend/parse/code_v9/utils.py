# By Liu Liangsheng (USTC, SA24010031), 2025/03/09

from docx import Document
import pickle
from openpyxl import Workbook
from openpyxl.styles import PatternFill, Alignment, Border, Side
from openpyxl.utils.dataframe import dataframe_to_rows
import pandas as pd
import numpy as np


def cvt_tables_to_excel(raw_tables, check_colors, save_path, split=(0, 6)):
    excel = []
    nrows = []
    for t in raw_tables:
        excel += t
        excel.append([])
        nrows.append(len(t) + 1)
    df = pd.DataFrame(data=excel)

    # 创建一个新的工作簿和工作表,  # 将DataFrame写入工作表
    wb = Workbook()
    ws = wb.active
    for r in dataframe_to_rows(df, index=False, header=False):
        ws.append(r)
    
    # 固定调整列宽
    if split[0] == 2:
        width = [20] * (ws.max_column)
    else:
        assert split[1] == 6
        width = [12, 12] + [20] * (split[0]-2) + [16, 16, 2, 20, 12, 30] + [2]
    
    for i, column_cells in enumerate(ws.columns):
        ws.column_dimensions[column_cells[0].column_letter].width = width[i]

    # 设置其他行左对齐，自动换行
    for row in ws.iter_rows(min_row=1, max_row=ws.max_row):
        for cell in row:
            cell.alignment = Alignment(horizontal='left', vertical='top', wrap_text=True)

    # 设置单元格背景颜色
    fill_0 = PatternFill(start_color="EBF1DE", end_color="EBF1DE", fill_type="solid")
    fill_1 = PatternFill(start_color="DCE6F1", end_color="DCE6F1", fill_type="solid")
    fill_2 = PatternFill(start_color="DAEEF3", end_color="DAEEF3", fill_type="solid")  
    fill_3 = PatternFill(start_color="FDE9D9", end_color="FDE9D9", fill_type="solid")  
    left_fill = [fill_0, fill_1]
    right_fill = [fill_2, fill_3]
    
    # left
    start = 1
    for i, l in enumerate(nrows):
        # print(l, start, start + l - 2)  
        for row in ws.iter_rows(min_row=start, max_row=start + l - 2):
            for cell in row[:split[0]]:
                cell.fill = left_fill[i % 2]
        start = start + l
    
    # right
    k = 0
    last = check_colors[0]
    for i, row in enumerate(ws.iter_rows(min_row=1, max_row=ws.max_row)):
        for cell in row[split[0]:split[0]+split[1]]:
            if check_colors[i] >= 0:
                if check_colors[i] != last:
                    k += 1
                    last = check_colors[i]
                cell.fill = right_fill[k % 2]
    

     # 设置边框样式
    thin_border = Border(
        left=Side(style='thin'), 
        right=Side(style='thin'), 
        top=Side(style='thin'), 
        bottom=Side(style='thin')
    )

    # 应用边框样式到所有单元格
    for row in ws.iter_rows(min_row=1, max_row=ws.max_row):
        for cell in row:
            cell.border = thin_border

    # 保存工作簿
    wb.save(save_path)


def cvt_check_table_to_result(file_path, save_path):
    check_table = pd.read_excel(file_path, header=None)

    table = check_table.iloc[:, -6:]
    table.columns = ['特征点代号', '指令', '注入', '指令名称', '备注', 'log']
    table = table.dropna(how='all')     # 删除所有空行

    empty_row = pd.DataFrame([[np.nan] * len(table.columns)] , columns=table.columns)

    new_table = []
    colors = []
    color_type = 0
    last = 0
    for i, x in enumerate(table.iloc[1:, 0]):
        if not str(x).startswith('T'):
            new_table.append(table.iloc[last:i+1])
            new_table.append(empty_row)
            colors += [color_type] * (i-last+1)
            color_type += 1
            colors.append(-1)
            last = i+1
    new_table.append(table.iloc[last:])
    colors += [color_type] * (len(table) - last)
    new_table = pd.concat(new_table, ignore_index=True)    
    

    # 创建一个新的工作簿和工作表,  # 将DataFrame写入工作表
    wb = Workbook()
    ws = wb.active
    for r in dataframe_to_rows(new_table, index=False, header=True):
        ws.append(r)

    width = [20, 20, 10, 30, 16, 30]
    for i, column_cells in enumerate(ws.columns):
        ws.column_dimensions[column_cells[0].column_letter].width = width[i]
    
    # 设置其他行左对齐，自动换行
    for row in ws.iter_rows(min_row=1, max_row=ws.max_row):
        for cell in row:
            cell.alignment = Alignment(horizontal='left', vertical='top', wrap_text=True)
    
    # 设置边框样式
    thin_border = Border(
        left=Side(style='thin'), 
        right=Side(style='thin'), 
        top=Side(style='thin'), 
        bottom=Side(style='thin')
    )

    # 设置单元格背景颜色
    fill_0 = PatternFill(start_color="EBF1DE", end_color="EBF1DE", fill_type="solid")
    fill_1 = PatternFill(start_color="DCE6F1", end_color="DCE6F1", fill_type="solid")
    fill = [fill_0, fill_1]
    
    for row in ws.iter_rows(min_row=1, max_row=1):
        for cell in row:
            cell.fill = PatternFill(start_color="FFFF00", end_color="FFFF00", fill_type="solid")

    for i, row in enumerate(ws.iter_rows(min_row=2, max_row=ws.max_row)):
        if colors[i] >= 0:
            for cell in row:
                cell.fill = fill[colors[i] % 2]

    # 应用边框样式到所有单元格
    for row in ws.iter_rows(min_row=1, max_row=ws.max_row):
        for cell in row:
            cell.border = thin_border
    
    # 保存工作簿
    wb.save(save_path)

def load_pickle(pkl_path):
    with open(pkl_path, 'rb') as fp:
        pkl_file = pickle.load(fp)
    return pkl_file


def save_pickle(pkl_file, pkl_path):
    with open(pkl_path, 'wb') as fp:
        pickle.dump(pkl_file, fp)


def str2sec(text):
    if text is None:
        return  0
    
    if len(text) == 0:
        return 0
    
    if text[0] == '+':
        sign = 1
        text = text[1:]
    elif text[0] == '-':
        sign = -1
        text = text[1:]
    else:
        sign = 1

    # 删除数字前面的字符
    for i, c in enumerate(text):
        if c.isdigit():
            break
    text = text[i:]

    h, m, s = 0, 0, 0
    if 'h' in text:
        h = int(text.split('h')[0]) * 3600
        text = text.split('h')[-1]

    if 'm' in text:
        m = int(text.split('m')[0]) * 60
        text = text.split('m')[-1]
    
    if 's' in text:
        s = int(text.split('s')[0])
    
    return sign * (h+m+s)
    

def sec2str(second):
    if second == 0:
        return ''
    
    text = '-' if second < 0 else '+'
    second = abs(second)
    s = second % 60
    m = (second % 3600) // 60
    h = second // 3600
    
    if h > 0:
        text += f'{h}h'
    if m > 0:
        text += f'{m}m'
    if s > 0:
        text += f'{s}s'
    return text


