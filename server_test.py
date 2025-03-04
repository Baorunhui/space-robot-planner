from flask import Flask, request, jsonify

app = Flask(__name__)

# 定义一个处理POST请求的路由
@app.route('/process', methods=['POST'])
def process_string():
    # 从请求中获取JSON数据
    data = request.get_json()

    # 检查是否提供了字符串A
    if 'stringA' not in data:
        return jsonify({'error': 'Missing stringA'}), 400

    # 获取字符串A
    stringA = data['stringA']

    # 在这里处理字符串A，生成字符串B
    # 例如，将字符串A反转
    stringB = stringA[::-1]

    # 返回字符串B
    return jsonify({'stringB': stringB})


if __name__ == '__main__':
    # 运行Flask应用，监听5000端口
    app.run(host='0.0.0.0', port=5000)