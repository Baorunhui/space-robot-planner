本次更新在1_5的基础上做了如下修改：

1. 更新前端界面，增加极简模式
2. 将任务编排（task）和复杂规划（plan）的提示词整合进工具【复杂任务规划】

由于代码结构有改动，建议按照上次更新的配置方式，重新导入并安装。下面将重复安装方法。

## 目录结构
.
├── atom_and_plan_prompt        原子事件解析和基于机械臂转移图的最短路径规划 测试样例
│   ├── path_full.jpg
│   └── prompt_long_time2.txt   （**删除复杂的前置提示词**）
├── backend                     后端服务
│   ├── atom                    
│   ├── filter
│   ├── flask_server.py         后端服务主程序
│   ├── parse
│   ├── plan
│   └── utils
├── build                       （**前端修改文件夹**）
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
│       ├── parse.py
│       ├── plan_and_task.py    (**合并复杂规划和任务编排功能**)
│       ├── plan.py             （**已更新**）
│       └── task.py             （**任务编排文件，新建**）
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

## 配置前端
open-webui的前端由容器提供，并且内部只有编译好的前端文件
```
docker exec -it open-webui /bin/bash
```
进入docker

/app/build 目录下就是已经编译好的前端，要深度订制客户端界面的话，需要从源码修改，再重新编译，最后替换容器里的 /app/build 文件夹

我们提供了编译好的build文件夹

```
cd /app
mv build build_bkup
```
备份原有的build文件夹
```
docker cp /编译好的/build open-webui:/app/build
```
这时重新打开网页可以发现更新了

## 前端更新
点击右上角的头像，进入设置，在设置的界面部分，有选项“极简模式”，打开极简模式，可以改变前端展示界面，只保留必要功能（包括聊天界面和历史对话）。如果需要配置tool和action，可以切换回原版模式

## （补充）从源码编译前端修改
本项目基于 open-webui-0.5.9 ，首先下载源码
进入源码目录
```
npm install
```
这会自动安装依赖

然后进行修改

```
npm run dev
```
编译本地的预览版本

```
npm run build
```
编译生成build文件夹

## 任务编排（task）和复杂规划（plan）的提示词整合进工具【复杂任务规划】
不再需要工具 plan.py 和 task.py，直接使用 plan_and_task.py 即可
测试样例在 prompt_long_time2.txt 。相对于之前输入很长一串的前置提示词，现在只需要描述任务的核心需求