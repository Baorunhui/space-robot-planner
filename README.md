# 更新内容
本次更新了test_prompt，func_lib.py transform_code.py
test_prompt更新支持新版时间格式（如2025-03-06T10:00:00）
按照上次安装的原版README.md再次安装即可

## prompt区别
prompt_time1系列
prompt_time1（函数安排时间安排分开）.txt  prompt_time1（函数安排时间安排一起）.txt  prompt_time1.txt
会直接让模型输出规划的时间，这可能导致不可靠的规划时间，如规划落在不可执行任务的时间段中、错误的时间格式等问题

prompt_time1.txt 是和原版 prompt_time1.txt 最接近的版本
prompt_time1（函数安排时间安排一起）.txt 提示词会向大模型详细说明函数安排和时间安排的理由
prompt_time1（函数安排时间安排分开）.txt 会将函数安排和时间安排的说明分成两个步骤

但是限于模型能力以及时间格式的复杂性，这三种方案都效果不理想

prompt_time2
会让模型调用内置的时间规划方法 timer 得到规划时间，这样得到的规划一定可以落在可执行任务的时间段中，并且生成的时间格式一定正确，但是可能有失大模型自主灵活性
此方法生成的规划有时过长，导致预设的时间窗口（200—300s，350—450s）不够用，此时检查网页端报错可以发现。将窗口调大就可以解决这个问题（如350—550s）

# 原版README.md
本部分backend文件夹包括
action.py  flask_server.py  func_lib.py  Readme.md  request_test.py  server_test.py  transform_code.py
计划的实现是飞控中心将函数转义部分封装成为端口服务的形式，由open-webui前端调用接口完成转义
本部分代码中 action.py 是 open-webui 前端代码，其余都是我们实现的函数转义的后端demo，它将部署在host='0.0.0.0', port=5000，以模拟未来将实现的转义服务
转义服务的实现可以参考 func_lib.py 的写法

由于部署函数转义的后端demo需要重新配置环境，但是原本 open-webui 容器的环境已经足以满足，所以借用它的环境
## 重新运行docker容器，挂载backend目录
```
docker stop open-webui
docker rm open-webui
docker run -d --network host -e OPENAI_API_BASE_URL=http://127.0.0.1:8000/v1 -e OPENAI_API_KEY=None  -e ENABLE_OLLAMA_API=False  -v open-webui:/app/backend/data -v /path/to/backend:/backend --name open-webui --restart always open-webui:ustc
.1.0
```
其中```/path/to/backend```使用backend文件夹所在的路径

## 进入docker容器，测试后端服务
```
docker exec -it open-webui /bin/bash
```
进入容器（ctrl+D退出）
```ls /backend```可以发现刚才挂载的目录。在主机该目录下的所有修改都会同步到容器中
在一个终端输入
```
python /backend/server_test.py
```
在5000端口启动测试版后端
在另一个终端，无论是否进入容器，都可以运行（因为容器内外端口互通）
```
python request_test.py
```
以模拟前端访问刚才的测试版后端，若输出
```
响应数据: {'stringB': '!dlrow ,olleH'}
```
说明后端通信已经实现，在启动后端的终端ctrl+C终止程序，以释放5000端口

## 进入docker容器，运行后端函数转义demo服务
进入容器后
```
python /backend/flask_server.py
```
启动函数转义的后端demo，服务部署在5000端口，
为了让服务运行，此终端不可关闭，服务的报错可以在此终端看

## 修改open-webui前端
访问http://localhost:8080/，以管理员身份登录

### 创建前端action
按照pic文件夹中的图片指示
1.打开管理员面板
2.新建函数
3.复制函数
将action.py的内容复制进来，记得填写函数名称，函数ID，函数描述
保存即可
4.启用函数
### 修改模型配置
5.找到模型，打开修改
6.修改模型
此处可以修改模型名称
勾选函数转义功能
此时回到聊天界面可以在模型回复后看到新的按键
7.功能按键

此时可以开始测试，test文件夹下有测试prompt

## 自定义函数库
可以自定义需要解析的函数库，参考func_lib.py写法即可
只有在此处添加了自定义函数，才能转义得出来