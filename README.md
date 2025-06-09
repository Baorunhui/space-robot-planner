本次更新在1_4的基础上做了如下修改：

1. 更新了指令解析算法（parse）
2. 更新了基于机械臂转移图的最短路径规划算法（plan）中的图表示方式
3. 将指令解析（parse）和测站筛选（filter）两个功能合并，提供了新的tool

由于代码结构有改动，建议按照上次更新的配置方式，重新导入并安装。下面将重复安装方法。

## 目录结构
.
├── atom_and_plan_prompt        原子事件解析和基于机械臂转移图的最短路径规划 测试样例
│   ├── path_full.jpg
│   └── prompt_long_time2.txt
├── backend                     后端服务
│   ├── atom                    （**已更新**）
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
│       ├── generate_nominal_plan.py  (**合并指令解析和测站筛选功能**)
│       ├── parse.py
│       └── plan.py
├── parse_test_files            指令解析的测试输入样例
│   ├── 程序格式-1.docx
│   ├── 程序格式-2.docx
│   ├── 程序格式-3.docx
│   ├── 程序格式-4.docx
│   ├── 程序格式-5.docx
│   └── 程序格式-6.docx         （**新增测试样例**）
├── python-docx                 安装环境中需要的包
│   ├── lxml-5.4.0-cp312-cp312-manylinux_2_28_x86_64.whl
│   ├── python_docx-1.1.2-py3-none-any.whl
│   └── typing_extensions-4.13.2-py3-none-any.whl
└── README.md

## 配置容器
```
docker stop open-webui
docker rm open-webui
docker run -d --network host -e OPENAI_API_BASE_URL=http://127.0.0.1:8000/v1 -e OPENAI_API_KEY=None  -e ENABLE_OLLAMA_API=False  -v open-webui:/app/backend/data -v /path/to/backend_1_5:/backend --name open-webui --restart always open-webui:ustc.1.0
```
先停止并删除旧容器
再将本文件夹/path/to/backend_1_5挂载到容器/backend上，此处OPENAI_API_BASE_URL的端口8000和vllm启动的大模型服务端口一致

### 安装环境
目前后端服务是借用open-webui原本的docker环境实现的，在把指令解析功能集成进后端的时候，这个环境还缺少一个包，需要手动安装一下
目录backend_1_5/python-docx中有安装需要的whl包，在上一步挂载中backend_1_5被挂载到了docker容器中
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
添加两个tool，复制plan.py generate_nominal_plan.py的内容，需要注意在每次对话前点击+号添加对话时可使用的tool
**注意：由于parse和filter的功能已合并到generate_nominal_plan，所以它俩的tool可以不添加**

对于
atom：原子事件解析
plan：基于机械臂转移图的最短路径规划
这两部分和之前使用情况一样，样例位于 atom_and_plan_prompt 文件夹中

## 指令解析和测站筛选
由于本版本指令解析彻底不使用大模型，所以无需配置端口

### 命令行方式测试功能
以命令行方式单独运行指令解析，或者查看指令解析部分的更新说明，位置在 backend_1_5/backend/parse/code_v9

以命令行方式单独进行交互式测站筛选，直接运行 backend_1_5/filter_test_files/interactive_filter.py
此程序输入的测控程序是 backend_1_5/filter_test_files/20250513073752程序格式-1.xlsx 
后台的追踪预报和光照遮挡条件在 backend_1_5/backend/filter/filter_v1/tracking_file.xlsx
**注意：测试的时候用圈号30-137测，在提供的追踪预报文件中，7000之后的圈全都被遮挡完了**

### 网页端测试样例
本部分只支持输入单个文件
开启新一轮对话时，通过+号添加一个“程序格式.docx”文件，同时启用generate_nominal_plan工具
输入提示词如：“在圈号:31，跟踪目标:WT01，考虑光照和遮挡条件，生成标称计划”
**注意：因为使用了提示词技术，当启用generate_nominal_plan工具时，大模型一定会调用此工具**
**注意：因为指令解析和测站筛选两部分合并，所以大模型输入token数量会减少，一定程度缓解上下文长度不足的情况**

一个可能的输出结果如下：
```
## 指令解析部分
解析结果 ：backend/downloads/20250428124738程序格式-1.xlsx
（指令解析在线预览表格）
......
下载链接：
http://127.0.0.1:5000/backend/downloads/20250428124738程序格式-1.xlsx
## 测站筛选部分
已考虑光照和遮挡条件
圈号 31 和跟踪目标 WT01 的可用测站: ['测控C星WSA', '测控D星', '测控D星WSA', '测控C星']
圈号 31 和跟踪目标 WT01 的最终使用测站: 测控C星WSA
（标称计划在线预览表格）
......
结果文件下载链接: http://127.0.0.1:5000/backend/downloads/20250514201719_nominal_plan_WT01_31.xlsx
标称计划已生成，您描述的情景考虑因素已包含在计划中，无需额外操作。
```

点击两个下载链接即可下载对应结果，同时在backend_1_5/downloads目录下也会生成对应内容