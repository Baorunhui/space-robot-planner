from flask import Flask, request, jsonify
from flask import send_from_directory
import os

# from backend import filter_func, parse_func, atom_func, plan_func

from filter.filter_func import filter_func
from parse.parse_func import parse_func
from atom.atom_func import atom_func
from plan.plan_func import plan_func
from modify.modify_func import modify_func

app = Flask(__name__)
app.config['DEBUG'] = os.getenv('FLASK_DEBUG', 'False').lower() == 'true'


@app.route('/health', methods=['GET'])
def health():
    return jsonify({'status': 'ok'})

# action和tool功能的路由
@app.route('/func/<subpath>', methods=['POST'])
def tool_subpath(subpath):
    data = request.get_json()
    if subpath not in ['filter', 'parse', 'atom', 'plan', 'modify']:
        return jsonify({'error': f'Invalid subpath: {subpath}'}), 404
    # 检查输入字段
    if 'original_content' not in data:
        return jsonify({'error': 'Missing original_content'}), 400
    if 'model' not in data:
        return jsonify({'error': 'Missing model'}), 400
    original_content = data['original_content']
    model = data['model']
    # 测站筛选规则
    if subpath == 'filter':
        result, error = filter_func(original_content, model)
        print('debug: \n result:', result, '\n error:', error, '\n')
        return jsonify({'result': result, 'error': error})
    # 指令解析规则
    elif subpath == 'parse':
        result, error = parse_func(original_content, model)
        print('debug: \n result:', result, '\n error:', error, '\n')
        return jsonify({'result': result, 'error': error})
    # 原子事件规则
    elif subpath == 'atom':
        result, error = atom_func(original_content, model)
        print('debug: \n result:', result, '\n error:', error, '\n')
        return jsonify({'result': result, 'error': error})
    # 复杂规划规则
    elif subpath == 'plan':
        result, error = plan_func(original_content, model)
        print('debug: \n result:', result, '\n error:', error, '\n')
        return jsonify({'result': result, 'error': error})
    elif subpath == 'modify':
        result, error = modify_func(original_content, model)
        print('debug: \n result:', result, '\n error:', error, '\n')
        return jsonify({'result': result, 'error': error})

# 文件下载的路由
@app.route('/backend/downloads/<path:filename>')
def serve_file(filename):
    return send_from_directory('/backend/downloads', filename)

if __name__ == '__main__':
    # 运行Flask应用，监听5000端口
    port = int(os.getenv('FLIGHT_BACKEND_PORT', '5000'))
    app.run(host='0.0.0.0', port=port, debug=app.config['DEBUG'])
