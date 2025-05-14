本次更新重构了之前的代码，建议删除之前在open-webui前端配置过的所有内容，包括action、tool和知识库

重写了之前实现的两个功能：
atom：原子事件解析
plan：基于机械臂转移图的最短路径规划

集成了一个功能：
parse：指令解析

新增了一个功能：
filter：测站筛选

## 目录结构
.
├── atom_and_plan_prompt        原子事件解析和基于机械臂转移图的最短路径规划 测试样例（之前版本已实现的）
│   ├── path_full.jpg
│   └── prompt_long_time2.txt
├── backend                     后端服务
│   ├── atom
│   ├── filter
│   ├── flask_server.py         后端服务主程序
│   ├── parse
│   ├── plan
│   └── utils
├── downloads                   下载文件夹（后续步骤中创建）
├── filter_test_files           测站筛选的测试输入样例
│   ├── 20250513073752程序格式-1.xlsx
│   └── interactive_filter.py
├── frontend                    open-webui前端
│   ├── action                  action部分修改
│   │   └── atom.py
│   └── tool                    tool部分修改
│       ├── filter.py
│       ├── parse.py
│       └── plan.py
├── parse_test_files            指令解析的测试输入样例
│   ├── 程序格式-1.docx
│   ├── 程序格式-2.docx
│   ├── 程序格式-3.docx
│   ├── 程序格式-4.docx
│   └── 程序格式-5.docx
├── python-docx                 安装环境中需要的包
│   ├── lxml-5.4.0-cp312-cp312-manylinux_2_28_x86_64.whl
│   ├── python_docx-1.1.2-py3-none-any.whl
│   └── typing_extensions-4.13.2-py3-none-any.whl
└── README.md

## 配置容器
```
docker stop open-webui
docker rm open-webui
docker run -d --network host -e OPENAI_API_BASE_URL=http://127.0.0.1:8000/v1 -e OPENAI_API_KEY=None  -e ENABLE_OLLAMA_API=False  -v open-webui:/app/backend/data -v /path/to/backend_1_4:/backend --name open-webui --restart always open-webui:ustc.1.0
```
先停止并删除旧容器
再将本文件夹/path/to/backend_1_4挂载到容器/backend上，此处OPENAI_API_BASE_URL的端口8000和vllm启动的大模型服务端口一致

### 安装环境
目前后端服务是借用open-webui原本的docker环境实现的，在把指令解析功能集成进后端的时候，这个环境还缺少一个包，需要手动安装一下
目录backend_1_4/python-docx中有安装需要的whl包，在上一步挂载中backend_1_4被挂载到了docker容器中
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
访问前端网页，按照之前的方法
添加一个action，复制atom.py的内容，需要注意要在管理员面板的模型设置中允许该action
添加三个tool，复制filter.py parse.py plan.py的内容，需要注意在每次对话前点击+号添加对话时可使用的tool

对于
atom：原子事件解析
plan：基于机械臂转移图的最短路径规划
这两部分和之前使用情况一样，样例位于 atom_and_plan_prompt 文件夹中

## 指令解析
### 配置端口
假设vllm的大模型服务端口是8000，在本地运行
在backend_1_4/backend/parse/code_v9/llm.py中修改全局变量
```
IP = 'localhost'
PORT = 8000
```

### 测试样例
本部分支持多文件同时指令解析
开启新一轮对话时，通过+号添加一个或多个“程序格式.docx”文件，同时启用parse工具
输入提示词如：“使用指令解析功能解析文档”
**注意，“解析这些文档”的说法会让大语言模型意识不到应该调用parse工具，所以应指明**
等待输出即可

一个可能的输出结果如下：
```
解析结果 ：backend/downloads/20250428124738程序格式-1.xlsx
（在线预览表格）
......
下载链接：
http://127.0.0.1:5000/backend/downloads/20250428124738程序格式-1.xlsx
http://127.0.0.1:5000/backend/downloads/20250428124751程序格式-2.xlsx
http://127.0.0.1:5000/backend/downloads/20250428124751程序格式-3.xlsx
http://127.0.0.1:5000/backend/downloads/20250428124751程序格式-4.xlsx
http://127.0.0.1:5000/backend/downloads/20250428124807程序格式-5.xlsx
已经使用指令解析函数在前端返回了文件下载链接。
```

点击下载链接即可下载，同时在backend_1_4/downloads目录下也会生成对应内容

## 测站筛选
本部分在指令解析得到的测控程序的基础上，根据后台的追踪预报，结合光照和遮挡条件，筛选可用测站，生成标称计划

### 命令行交互式测站筛选
直接运行 backend_1_4/filter_test_files/interactive_filter.py 可以在命令行进行交互式测站筛选，以此验证功能的正确性
此程序输入的测控程序是 backend_1_4/filter_test_files/20250513073752程序格式-1.xlsx 
后台的追踪预报和光照遮挡条件在 backend_1_4/backend/filter/filter_v1/tracking_file.xlsx

1. **测控程序文件** (20250513073752程序格式-1.xlsx)
   
     - 第1列：时间标记（如TR2+20s）
     - 第2列：指令代码
     - 第5列：指令类型（R指令/判发）
     
2. **追踪预报文件** (tracking_file.xlsx)
   
     - `rptrk`：测站跟踪时段（含cTimeIn/cTimeOut）
       | iNumSerial | cOperator | cStaName | cObject | iCircle | cTimeIn | cTimeOut | cTraceStatus |
       | --- | --- | --- | --- | --- | --- | --- | --- |
       | 1079 | XX1Y | 样例3号YYY | XX01 | 22519 | 2025-04-08T08:23:04.6948 | 2025-04-08T08:40:16.3256 | Z |
       | 1080 | XX1Y | 样例3号YYY | XX02 | 2503 | 2025-04-08T08:23:04.6948 | 2025-04-08T08:50:50.3393 | F |
       | 1081 | XX1 | 样例3号 | XX01 | 22519 | 2025-04-08T08:23:04.6948 | 2025-04-08T09:01:43.1762 | Z |
       | ... | ... | ... | ... | ... | ... | ... | ... |
     - `rlight`：光照时间窗口（tInShade/tOutShade，判断阴影开始结束时间）
       
       | Comment | tInShade | szInShadePhase | nInShadeRev | tOutShade | szOutShadePhase | nOutShadeRev | dLength |
       | --- | --- | --- | --- | --- | --- | --- | --- |
       | DataID = 204 | 2025-04-08T08:14:55.5249 | YX | 22519 | 2025-04-08T08:46:20.6030 | YX | 22519 | 1885.078 |
       | DataID = 205 | 2025-04-08T09:47:04.5043 | YX | 22520 | 2025-04-08T10:18:31.5747 | YX | 22520 | 1887.07 |
       | ... | ... | ... | ... | ... | ... | ... | ... |
     - `TH_Shade`：遮挡时段预报（cTimeIn，确认测站跟踪时段是否在光照窗口内）
       
       | 序号 | 计算目标 | 开始时间 | 遮挡物a角 | 遮挡物b角 | 结束时间 | 信号转发器 | 遮挡时长(分钟) | 遮挡目标 |
       | --- | --- | --- | --- | --- | --- | --- | --- | --- |
       | 1 | XX01 | 2025-04-08T08:01:47.5000 | -3.5 | 40 | 2025-04-08T08:07:39.5000 | XX1Y1 | 5.87 | 机构1遮挡 |
       | 2 | XX01 | 2025-04-08T08:01:47.5000 | -3.5 | 40 | 2025-04-08T08:07:39.5000 | XX1Y | 5.87 | 机构1遮挡 |
       | ... | ... | ... | ... | ... | ... | ... | ... | ... |

一个可能的交互式输入输出如下：

```
请输入圈号:31
请输入跟踪目标(例如 XX1):WT01
圈号 31 和跟踪目标 WT01 的可用测站:['测控C星WSA','测控D星','测控D星WSA','测控C星']
是否考虑光照和遮挡条件?(y/n):y
圈号 31 和跟踪目标 WT1 的最终可用测站: 测控C星WSA
标称计划已保存到 nominal_plan_WT01_31.xLsx
```

**注意：测试的时候用圈号30-137测，在提供的追踪预报文件中，7000之后的圈全都被遮挡完了**

### 测站筛选原理

**三级过滤机制**：

   A[原始事件] --> B[光照条件过滤]
   B --> C[遮挡条件过滤]
   C --> D[测站可用性匹配]

**约束条件**：

✅ 必须处于光照时段（非阴影期）

✅ 通信链路无遮挡

✅ 测站跟踪状态为'Z'（主跟踪站）

### 网页端测试样例
本部分只支持在单个指令解析的结果基础上进行
开启新一轮对话时，同时启用filter工具和parse工具，添加一个指令解析的“程序格式.docx”文件
输入提示词如：“用工具解析这个文件”，完成第一步指令解析
再输入提示词如：“不需要再次使用指令解析工具。在圈号:31，跟踪目标:WT01，考虑光照和遮挡条件，对前一步的结果进行测站筛选”
**注意，如果不注明“不需要再次使用指令解析工具”，大语言模型有概率会再次调用parse工具，所以应指明**

一个可能的输出结果如下：

```
已考虑光照和遮挡条件
圈号 31 和跟踪目标 WT01 的可用测站: ['测控C星WSA', '测控D星', '测控D星WSA', '测控C星']
圈号 31 和跟踪目标 WT01 的最终使用测站: 测控C星WSA
（标称计划在线预览表格）
......
结果文件下载链接: http://127.0.0.1:5000/backend/downloads/20250514201719_nominal_plan_WT01_31.xlsx
```


点击下载链接即可下载，同时在backend_1_4/downloads目录下也会生成对应内容