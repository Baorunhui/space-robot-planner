# 飞控指令解析 Demo

## Docker Compose 部署（推荐）

仓库提供了 Open WebUI 和飞控 Flask 后端的双容器部署配置。两个服务使用 host 网络，分别监听 `8080` 和 `5000`，并共享 Open WebUI 数据卷。

先创建本地配置文件并填写 OpenAI 兼容接口信息：

```bash
cp .env.example .env.local
```

至少需要配置：

```dotenv
OPENAI_API_BASE_URL=https://example.com/v1
OPENAI_API_KEY=replace-me
LLM_API_BASE_URL=https://example.com/v1
LLM_API_KEY=replace-me
LLM_MODEL=qwen-chat
RESET_CONFIG_ON_START=False
```

启动并检查服务：

```bash
docker compose up -d --build
docker compose ps
curl http://127.0.0.1:8080/health
curl http://127.0.0.1:5000/health
```

停止服务：

```bash
docker compose down
```

`.env.local`、运行日志和 `downloads/` 中的结果文件均不会提交到 Git。

## 1.7 内部迭代说明

本次更新在1_6的基础上做了如下修改：

1. 更新了可以通过语言描述在前端调整输出表格的功能

## 目录结构
.
├── atom_and_plan_prompt        原子事件解析和基于机械臂转移图的最短路径规划 测试样例
│   ├── path_full.jpg
│   └── prompt_long_time2.txt   
├── backend                     后端服务
│   ├── atom                    
│   ├── filter
│   ├── modify                  **新增，调整输出表格的后端功能**
│   ├── flask_server.py         后端服务主程序 **已修改**
│   ├── parse
│   ├── plan
│   └── utils                   **有修改**
├── downloads                   下载文件夹（后续步骤中创建）
├── filter_test_files           测站筛选的测试输入样例
│   ├── 20250513073752程序格式-1.xlsx
│   └── interactive_filter.py
├── frontend                    open-webui前端
│   ├── action                  action部分修改
│   │   └── atom.py
│   └── tool                    tool部分修改
│       ├── filter.py
│       ├── generate_nominal_plan.py
│       ├── modify.py           **新增，调整输出表格的前端配置**
│       ├── parse.py
│       ├── plan_and_task.py    
│       ├── plan.py             
│       └── task.py             
├── parse_test_files            指令解析的测试输入样例
│   ├── 程序格式-1.docx
│   ├── 程序格式-2.docx
│   ├── 程序格式-3.docx
│   ├── 程序格式-4.docx
│   ├── 程序格式-5.docx
│   └── 程序格式-6.docx
├── python-docx                 安装环境中需要的包
│   ├── lxml-5.4.0-cp312-cp312-manylinux_2_28_x86_64.whl
│   ├── python_docx-1.1.2-py3-none-any.whl
│   └── typing_extensions-4.13.2-py3-none-any.whl
└── README.md


## 配置更新

由于对后端 backend 实现有更改，建议重新启动一个新的 docker 容器
```
docker stop open-webui
docker rm open-webui
docker run -d --network host -e OPENAI_API_BASE_URL=http://127.0.0.1:8000/v1 -e OPENAI_API_KEY=None  -e ENABLE_OLLAMA_API=False  -v open-webui:/app/backend/data -v /path/to/backend_1_7:/backend --name open-webui --restart always open-webui:ustc.1.0
```
先停止并删除旧容器
再将本文件夹/path/to/backend_1_7挂载到容器/backend上，此处OPENAI_API_BASE_URL的端口8000和vllm启动的大模型服务端口一致

*上述命令中 /path/to/backend_1_7 按照实际路径填写*

### 安装环境
目前后端服务是借用open-webui原本的docker环境实现的，在把指令解析功能集成进后端的时候，这个环境还缺少一个包，需要手动安装一下
目录backend_1_7/python-docx中有安装需要的whl包，在上一步挂载中backend_1_7被挂载到了docker容器中
```
docker exec -it open-webui /bin/bash
```
进入docker
```
pip install python-docx==1.1.2 --no-index --find-links /backend/python-docx
```
安装包即可

### 配置下载文件夹
还是在docker容器中
```
cd /backend
mkdir downloads
```
新建下载文件夹，由于/backend是和docker外部文件夹有挂载关系，所以downloads文件夹也可以在外部访问
如果需要删除downloads文件夹或其中内容，由于权限关系，应在docker容器中操作

### 启动后端服务主程序
```
cd /backend/backend
python flask_server.py
```
这个程序会将前端的不同POST请求分别用对应的后端模块处理，并把结果返回给前端

## 配置前端
访问前端网页，按照之前的方法添加action和tool：
添加一个原有的action，复制atom.py的内容，需要注意要在管理员面板的模型设置中允许该action
添加四个原有的tool，复制generate_nominal_plan.py, filter.py, parse.py, plan_and_task.py 的内容，需要注意在每次对话前点击+号添加对话时可使用的tool

**添加一个本次更新新增的tool**，复制modify.py 的内容，需要注意在每次对话前点击+号添加对话时可使用的tool

## 大模型辅助修改输出表格

在上一轮对话中，大模型已经输出了一个表格，形如：

| time | instr_func | instr_code | explain |
| ------ | ------ | ------ | ------ |
| 2025-03-06T10:30:00 | init_visual_servo_state(('2025-03-06T10:30:00',),{}) | ivss | 原子事件开始 |
| 2025-03-06T10:30:02 | move_to_capture_pose_visual_servo(('HB', '2025-03-06T10:30:02'),{}) | mtcpvs_1 | 原子事件开始 |
| 2025-03-06T10:30:14 | move_to_capture_pose_visual_servo(('HB', '2025-03-06T10:30:02'),{}) | mtcpvs_2 |  |
| 2025-03-06T10:30:26 | move_to_capture_pose_visual_servo(('HB', '2025-03-06T10:30:02'),{}) | mtcpvs_3 |  |
| 2025-03-06T10:30:38 | move_to_capture_pose_visual_servo(('HB', '2025-03-06T10:30:02'),{}) | mtcpvs_4 |  |
| 2025-03-06T10:30:50 | move_to_capture_pose_visual_servo(('HB', '2025-03-06T10:30:02'),{}) | mtcpvs_5 |  |
| 2025-03-06T10:31:02 | capture(('end1', 'HB', '2025-03-06T10:31:02'),{}) | cp_1 | 原子事件开始 |
| 2025-03-06T10:31:04 | capture(('end1', 'HB', '2025-03-06T10:31:02'),{}) | cp_2 |  |
| 2025-03-06T10:31:07 | capture(('end1', 'HB', '2025-03-06T10:31:02'),{}) | cp_3 |  |
| 2025-03-06T10:31:09 | capture(('end1', 'HB', '2025-03-06T10:31:02'),{}) | cp_4 |  |

对这个表格的小修小补可以直接在输出结果界面编辑。

如果对表格整体不满意，如需要将
| 2025-03-06T10:30:26 | move_to_capture_pose_visual_servo(('HB', '2025-03-06T10:30:02'),{}) | mtcpvs_3 |  |
这一行（包含其自身）之后的行的编排时间统一向后移动10秒，可以开始新一轮对话，输入：“把 2025-03-06T10:30:26 这行之后的向后移动10秒” 之类的自然语言指令。

可以得到修改结果：


| time | instr_func | instr_code | explain |
| ------ | ------ | ------ | ------ |
| 2025-03-06T10:30:00 | init_visual_servo_state(('2025-03-06T10:30:00',),{}) | ivss | 原子事件开始 |
| 2025-03-06T10:30:02 | move_to_capture_pose_visual_servo(('HB', '2025-03-06T10:30:02'),{}) | mtcpvs_1 | 原子事件开始 |
| 2025-03-06T10:30:14 | move_to_capture_pose_visual_servo(('HB', '2025-03-06T10:30:02'),{}) | mtcpvs_2 |  |
| 2025-03-06T10:30:36 | move_to_capture_pose_visual_servo(('HB', '2025-03-06T10:30:12'),{}) | mtcpvs_3 |  |
| 2025-03-06T10:30:48 | move_to_capture_pose_visual_servo(('HB', '2025-03-06T10:30:12'),{}) | mtcpvs_4 |  |
| 2025-03-06T10:31:00 | move_to_capture_pose_visual_servo(('HB', '2025-03-06T10:30:12'),{}) | mtcpvs_5 |  |
| 2025-03-06T10:31:12 | capture(('end1', 'HB', '2025-03-06T10:31:12'),{}) | cp_1 | 原子事件开始 |
| 2025-03-06T10:31:14 | capture(('end1', 'HB', '2025-03-06T10:31:12'),{}) | cp_2 |  |
| 2025-03-06T10:31:17 | capture(('end1', 'HB', '2025-03-06T10:31:12'),{}) | cp_3 |  |
| 2025-03-06T10:31:19 | capture(('end1', 'HB', '2025-03-06T10:31:12'),{}) | cp_4 |  |
