# 成果验收测评

测评范围：规划文档纠错、知识检索、指令生成时延、时间/位置/安全等约束。仿真环境执行成功率不在本次范围内。

测试集、标准答案和判定条件在运行前写入 `cases/`；原始响应、逐项评分和汇总记录写入 `results/`。生成报告记录运行时间和测试范围，不将接口/代码测试描述为人工网页操作。

纠错以预先列出的错误字段为单位，严格比较标准字符串；未修正和修错均不得分。检索固定 Top-3，并同时报告 Top-1。时延包括检索、大模型、校核和文件导出，不使用计划执行时间替代实测耗时。约束既测试可行计划，也测试不可行情形的阻断。

现有项目案例保留其模拟案例属性；测试问题和标准答案不会写入知识库。

## 复测命令

```bash
docker start flight-command-demo-rag-search-1
docker restart flight-command-backend
backend/.venv/bin/python backend/acceptance/run_acceptance.py
backend/.venv/bin/python backend/acceptance/build_report.py
```

测试程序生成：

- `results/final/summary.json`：四项指标汇总；
- `results/final/验收测试明细.xlsx`：错误项、30道检索题、时延和约束逐项记录；
- `results/final/成果验收测试报告.docx`：正式验收报告；
- `results/final/screenshots/acceptance_dashboard.png`：网页验收界面截图。

本次正式结果为：规划文档错误项42/42，知识库Top-3检索26/30，完整任务输出22条实际指令、平均0.771秒/条，9类约束的11个用例全部通过。
