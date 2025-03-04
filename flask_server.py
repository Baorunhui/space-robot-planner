from flask import Flask, request, jsonify
from transform_code import transform_code

app = Flask(__name__)
app.config['DEBUG'] = True


# 定义一个处理POST请求的路由
@app.route('/process', methods=['POST'])
def process_string():
    data = request.get_json()

    # 检查输入字段
    if 'original_content' not in data:
        return jsonify({'markdown_table': None,'error': 'Missing original_content'}), 400
    if 'model' not in data:
        return jsonify({'markdown_table': None,'error': 'Missing model'}), 400

    original_content = data['original_content']
    model = data['model']
    # 转义功能实现
    markdown_table, error = transform_code(original_content, model)

    print({'markdown_table': markdown_table, 'error': error})

    # 返回输出字段
    return jsonify({'markdown_table': markdown_table, 'error': error})


if __name__ == '__main__':
    # 运行Flask应用，监听5000端口
    app.run(host='0.0.0.0', port=5000)