# GitHub 迁移与全新部署

项目按三类内容迁移：Git 仓库保存核心代码和配置模板；GitHub Release 保存
RAG 语料与向量索引；本地模型在目标机重新下载。Open WebUI 的用户、会话、
上传文件、缓存和历史导出不迁移。

RAG 流水线与在线检索容器分别使用 `requirements-rag.lock.txt` 和
`requirements-rag-search.lock.txt` 固定已验证的依赖组合，避免目标机重新构建
时自动升级到未经验证的 CUDA 版本；在线检索镜像不安装 Docling/OCR 依赖。

## 1. Git 仓库包含什么

仓库包含业务后端、RAG 流程代码、约束引擎、Open WebUI 扩展前端、测试、
Dockerfile、Compose 配置和说明文档。以下内容被 `.gitignore` 排除：

- `data/RAG_data/`：由 Release 数据包恢复；
- `data/openwebui_data/`：新机器上重新初始化；
- `model_layer/weights/`：在新机器重新下载；
- `.env.local`：包含部署密钥，只在目标机填写；
- `acceptance/results/`、`release_assets/`：可重新生成的测试与发布产物。

## 2. RAG Release 附件

在已有完整数据库的机器上运行：

```bash
PATH="/ssd/baorunhui/miniconda3/bin:$PATH" \
  ./scripts/package_rag_release.sh v1.1.0
```

生成两个附件：

- `flight-rag-corpus-v1.1.0.tar.zst`：原始资料、清洗切片和任务记忆；
- `flight-rag-qdrant-index-v1.1.0.tar.zst`：已建好的 Qdrant 向量索引。

前一个是可重新建库的生产资料，后一个用于快速启动。若以后更换向量模型或
索引格式，应保留语料包并重新构建索引包。

## 3. 目标机准备

目标机需要：

- Linux、Git、Docker Engine、Docker Compose 插件和 `zstd`；
- NVIDIA 驱动和 NVIDIA Container Toolkit；
- 当前用户可执行 Docker；
- 至少约 35 GB 的可用空间用于首次构建、模型和运行数据。

如果当前用户不在 `docker` 组，由管理员执行一次：

```bash
sudo usermod -aG docker "$USER"
```

退出并重新登录后用 `docker info` 验证。`docker` 组具有接近 root 的权限；
多人服务器也可以改为由管理员统一启动 Compose 服务。

## 4. 新机器部署

```bash
git clone <GitHub SSH 地址>
cd <仓库目录>
cp .env.example .env.local
```

在 `.env.local` 填写外部大模型 API 地址、密钥和模型名。不要把该文件提交到
Git。

从 GitHub Release 下载两个 RAG 附件后恢复：

```bash
./scripts/restore_rag_release.sh \
  /path/to/flight-rag-corpus-v1.1.0.tar.zst \
  /path/to/flight-rag-qdrant-index-v1.1.0.tar.zst
```

使用一次性下载任务获取本地检索模型，权重会写入项目的
`model_layer/weights/`。该任务复用在线检索镜像，不需要先构建 Docling：

```bash
docker compose --profile rag-models run --rm rag-model-download
```

启动三个常驻服务：

```bash
docker compose --profile rag-search up -d --build --wait
docker compose --profile rag-search ps
```

随后访问 `http://<服务器地址>:8080`。由于不迁移 Open WebUI 数据，第一次打开
时需要重新创建管理员账户；知识库、约束引擎和指令规划代码不受影响。

## 5. 不要迁移的内容

不要复制 `/var/lib/docker`，也不要导出旧容器或旧命名卷。当前项目用项目目录
中的 bind mount 保存运行数据；Docker 镜像应在目标机按固定 Dockerfile 重建。
共享服务器上不要执行全局 `docker system prune`，以免删除其他用户的镜像、
构建缓存或停止容器的数据。
