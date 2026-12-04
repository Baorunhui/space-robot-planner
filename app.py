import os
from time import perf_counter

from flask import Flask, jsonify, request, send_from_directory

from business.arm_graph import plan_func
from business.legacy_atomic import atom_func
from business.plan_editing import modify_func
from business.plan_export import export_plan_workbook
from business.paths import EXPORT_DIR
from business.program_ingestion import parse_func
from business.station_plan import filter_func
from business.task_planning import AssistantUnavailable, plan_from_task
from business.ui_api import scenario_defaults, ui
from constraint_engine import InputError, plan_task

app = Flask(__name__)
app.config['DEBUG'] = os.getenv('FLASK_DEBUG', 'False').lower() == 'true'
app.json.sort_keys = False
app.register_blueprint(ui)


@app.after_request
def browser_api_headers(response):
    """Allow the authenticated OpenWebUI page to call the management API."""
    origin = request.headers.get("Origin")
    if origin:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Vary"] = "Origin"
    response.headers["Access-Control-Allow-Headers"] = "Authorization, Content-Type"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS"
    return response


@app.route('/ui/<path:_path>', methods=['OPTIONS'])
def ui_options(_path):
    return '', 204


@app.route('/health', methods=['GET'])
def health():
    return jsonify({'status': 'ok'})


@app.route('/internal/scenario-defaults/<kind>', methods=['GET'])
def internal_scenario_defaults(kind):
    if request.remote_addr not in {'127.0.0.1', '::1'}:
        return jsonify({'error': '仅供本机规划管线调用'}), 403
    try:
        label, context = scenario_defaults(kind)
        return jsonify({'label': label, 'context': context})
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 404


@app.route('/schedule', methods=['POST'])
def schedule():
    try:
        return jsonify(plan_task(request.get_json(silent=True)))
    except InputError as exc:
        return jsonify({'error': str(exc)}), 400


@app.route('/schedule/from-task', methods=['POST'])
def schedule_from_task():
    started = perf_counter()
    try:
        result = plan_from_task(request.get_json(silent=True))
        filename = export_plan_workbook(result, str(EXPORT_DIR))
        result['timings']['total_seconds'] = perf_counter() - started
        count = len(result['plan'].get('commands', []))
        result['timings']['seconds_per_command'] = result['timings']['total_seconds'] / count if count else None
        if filename:
            result["command_workbook"] = {
                "filename": filename,
                "path": f"/backend/downloads/{filename}",
                "command_count": len(result["plan"].get("commands", [])),
            }
        return jsonify(result)
    except InputError as exc:
        return jsonify({'error': str(exc)}), 400
    except AssistantUnavailable as exc:
        return jsonify({'error': str(exc)}), 502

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
    return send_from_directory(EXPORT_DIR, filename, as_attachment=True)

if __name__ == '__main__':
    # 运行Flask应用，监听5000端口
    port = int(os.getenv('FLIGHT_BACKEND_PORT', '5000'))
    app.run(host='0.0.0.0', port=port, debug=app.config['DEBUG'])
