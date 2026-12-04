# 网页管理侧栏

Open WebUI 登录后，页面右侧显示一列系统入口。它与对话页面使用同一登录状态，不需要再部署一套管理前端。

| 入口 | 页面内容 | 操作权限 |
|---|---|---|
| 系统状态 | 任务规划服务、大语言模型、本机检索模型、向量索引和配置状态 | 登录用户只读 |
| 知识库 | 数据来源、文档/切片规模、存储规模、入库文档示例和中文语义检索 | 登录用户只读 |
| 约束配置 | 能源、算力、样品/数据容量、光照阈值、充能速率、发报窗口和 10×10 地形网格 | 管理员可编辑 |
| 指令配置 | 按设备组织空间机械臂、巡视器、科学载荷和数据设备的原子事件及实际指令 | 管理员可编辑 |
| 规划结果 | 最近生成的 Excel 实际指令文件 | 登录用户查看和下载 |

鼠标悬浮在图标上会显示简要状态卡片；点击图标进入对应页面，左上角箭头返回对话。知识库页面不提供新增、删除或重建操作，生产语料与向量索引仍由离线 RAG 流程管理。

## 配置如何生效

约束配置保存在：

```text
data/openwebui_data/flight_config/constraints.json
```

新的网页任务在加载任务场景时读取该配置。因此，修改初始能源、资源容量或发报窗口后，下一次规划会按新值校核。

地形配置保存在同一目录的 `terrain.json`。网格单元支持可通行、不可通行、机械臂禁入、巡视器起点和任务目标五种属性。月球车路径规划会绕开不可通行格，机械臂作业会检查禁入格，起点与目标格用于构造网页任务的默认场景。

原子事件和实际指令的修改保存在：

```text
data/openwebui_data/flight_config/command_overrides.json
```

保存后，规则引擎立即使用新的持续时间、能源、算力、发报方式和实际指令序列；“恢复默认值”只清除所选事件的覆盖项。事件语义、必需参数和规则公式保持只读。

浏览器请求会携带 OpenWebUI 登录令牌，业务后端再向 OpenWebUI 校验用户身份。读取页面需要有效登录状态，配置修改需要管理员角色。网页不会显示或返回外部模型的 API 密钥。

## 界面示例

- [侧栏与悬浮状态卡片](ui_screenshots/rail_hover.png)
- [系统状态](ui_screenshots/status.png)
- [知识库概览](ui_screenshots/knowledge.png)
- [中文知识检索结果](ui_screenshots/knowledge_search.png)
- [约束配置](ui_screenshots/constraints.png)
- [10×10 地形编辑器](ui_screenshots/terrain_editor.png)
- [原子事件与实际指令配置](ui_screenshots/commands.png)
- [指令编辑窗口](ui_screenshots/command_editor.png)
- [对话规划结果](ui_screenshots/chat_planning_result.png)

## 部署和验证

管理侧栏随项目的 OpenWebUI 镜像构建：

```bash
docker compose --profile rag-search up -d --build --wait
```

人工检查步骤：

1. 打开 `http://服务器地址:8080` 并登录；
2. 确认模型名称为“飞控约束规划”；
3. 将鼠标移到右侧图标，检查状态卡片；
4. 进入知识库页面执行一次中文检索；
5. 在约束页面修改一个数值并保存，再恢复原值；
6. 在指令页面打开任一原子事件，检查实际指令序列；
7. 回到对话页提交月球车采样任务，检查 RAG 来源、约束校核、原子事件计划和 Excel 下载链接。

无头服务器可以运行自动截图脚本。账户信息只通过环境变量传入：

```bash
python -m pip install -r requirements-ui-test.txt
# 服务器没有 Google Chrome 时再执行：python -m playwright install chromium

UI_TEST_EMAIL='your-account' \
UI_TEST_PASSWORD='your-password' \
python tests/capture_management_ui.py
```

若还要自动提交一次完整对话任务并保存结果截图，增加 `UI_CAPTURE_CHAT=1`。
