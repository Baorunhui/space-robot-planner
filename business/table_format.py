def json2markdown(data, headers):
    """
    从json形式或嵌套列表形式转成markdown表格形式

    参数:
    data (list): 数据，可以是列表中的字典或嵌套列表
    headers (list): 表头字段列表

    返回:
    str: markdown表格形式数据
    """
    if not isinstance(data, list) or not all(isinstance(item, (dict, list)) for item in data):
        print("格式错误")
        return ""

    # 生成表头
    table_header_template = "| " + " | ".join(headers) + " |\n"
    table_separator_template = "| " + " | ".join(["------"] * len(headers)) + " |\n"

    # 生成表格内容
    output = table_header_template + table_separator_template
    for item in data:
        row = []
        if isinstance(item, dict):
            for header in headers:
                row.append(str(item.get(header, "")))  # 如果字段不存在，用空字符串代替
        elif isinstance(item, list):
            row = [str(value) for value in item[:len(headers)]]  # 截取到表头长度
            row += [""] * (len(headers) - len(row))  # 补齐空字符串
        output += "| " + " | ".join(row) + " |\n"

    return output

def mdtb2json(markdown):
    """
    从markdown表格形式转成json形式

    参数:
    markdown (str): markdown表格形式数据

    返回:
    list: json形式的数据
    """
    lines = markdown.strip().split("\n")
    if not lines:
        return []

    # 解析表头
    headers = [header.strip() for header in lines[0].split("|")[1:-1]]
    json_data = []

    for line in lines[2:]:
        values = [value.strip() for value in line.split("|")[1:-1]]
        if len(values) != len(headers):
            continue
        json_data.append(dict(zip(headers, values)))

    return json_data

if __name__ == "__main__":
    # 示例数据
    json_data = [
        {"name": "Alice", "age": 25, "city": "New York"},
        {"name": "Bob", "age": 30, "city": "San Francisco"},
        {"name": "Charlie", "age": 35, "city": "Los Angeles"}
    ]
    headers = ["name", "age", "city"]

    # 如果数据是嵌套列表形式
    # json_data = [
    #     ["Alice", 25, "New York"],
    #     ["Bob", 30, "San Francisco"],
    #     ["Charlie", 35, "Los Angeles"]
    # ]

    # 调用函数
    markdown_table = json2markdown(json_data, headers)
    print(markdown_table)
    recovered_json = mdtb2json(markdown_table)
    print(recovered_json)