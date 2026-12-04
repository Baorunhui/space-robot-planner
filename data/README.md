# 运行数据目录

该目录统一保存项目运行数据，不保存模型权重或源代码。

```text
data/
├── RAG_data/
│   ├── raw/             抓取的 NASA Standards 与 LLIS 原始文件
│   ├── processed/       Docling 解析、清洗和切片结果
│   ├── task_memory/     Demo 项目案例/历史任务切片
│   └── vector_index/    Qdrant collection、向量、payload 与索引
├── openwebui_data/      Open WebUI 用户、会话、上传文件和飞控导出文件
└── legacy/              早期工具仍需使用的样例和参考文件
```

`RAG_data/` 和 `openwebui_data/` 被 Git 忽略，由 Docker 以 bind mount
直接挂载。删除容器不会删除这些目录；删除目录本身才会丢失对应数据。
