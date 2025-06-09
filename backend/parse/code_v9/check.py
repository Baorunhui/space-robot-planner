from openpyxl import load_workbook
from openpyxl.styles import Font


def check(gt, pred):
    # 加载工作簿
    wb1 = load_workbook(gt)
    wb2 = load_workbook(pred)

    # 创建红色字体样式
    red_font = Font(color='FF0000')

    # 遍历每个sheet
    for sheet_name in wb1.sheetnames:
        if sheet_name not in wb2.sheetnames:
            print(f"Sheet '{sheet_name}' 不存在于 {pred}，跳过")
            continue

        ws1 = wb1[sheet_name]
        ws2 = wb2[sheet_name]

        # 获取最大行列范围
        max_row = max(ws1.max_row, ws2.max_row)
        max_col = max(ws1.max_column, ws2.max_column)

        for row in range(1, max_row + 1):
            for col in range(1, max_col + 1):
                cell1 = ws1.cell(row=row, column=col)
                cell2 = ws2.cell(row=row, column=col)

                # 比较单元格值（空单元格也视为有内容）
                val1 = cell1.value
                val2 = cell2.value

                if val1 != val2:
                    cell2.font = red_font  # 设置为红色字体

    wb2.save(pred.replace('.xlsx', '_check.xlsx'))
    print(f"已保存差异标记结果到 {pred.replace('.xlsx', '_check.xlsx')}")


if __name__ == '__main__':
    for i in [1,2,3,4,5,6]:
        check(f'./data/gt/data{i}.xlsx', pred=f'data/data{i}.xlsx')