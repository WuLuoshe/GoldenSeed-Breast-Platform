# 乳腺智护后端 · 本地演示

面向竞赛演示的非临床后端骨架，围绕乳腺癌全周期管理提供患者档案、临床字段、良恶性分流、诊疗事件与随访记录的接口。

> 所有病例、影像与 AI 指标均为虚构或公开数据演示，不构成临床诊断或治疗建议。

## 启动与验收

在本目录使用支持 `--wait` 的 Docker Compose：

```powershell
python -m scripts.configure
docker compose up --build --wait
python -m scripts.demo --expect-provider local_stub
```

API 绑定 `127.0.0.1:8000`。就绪状态见 `/health`。联调用 [docs/openapi.json](docs/openapi.json)，运行中的 `/openapi.json` 要求管理员令牌。

没有 Docker 时，用 Python 3.14 执行：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m scripts.configure
.\.venv\Scripts\python.exe -m scripts.local
```

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

备用方式启动独立 API 和轮询 worker，使用迁移后的 SQLite 与本地文件系统。数据、对象和启动密钥位于默认 `runtime/`，数据库文件为 `runtime/breastcare.db`。可通过 `RUNTIME_DIR` 隔离测试运行。任何方式都必须先运行 Alembic。

已有 PostgreSQL 卷升级时，需同步更新库内 `breastcare_owner`、`breastcare_app` 角色密码与 `.env`。修改 MinIO 密码时同时更新 MinIO 和应用使用的环境配置。POSIX 主机上的已有 `runtime` 目录须由运行账户拥有且仅该账户可访问，密钥文件与 `.env` 使用 `0600`。

需要自定义 CA 的环境可通过 Compose 覆盖文件，把可信 CA 作为构建 secret `breastcare_build_ca` 传给应用和 MinIO 的 `build.secrets`。CA 只在构建时挂载。

## 演示接口

- `POST /v1/demo-session`：仅本机演示模式开放，可签发医生、影像人员或患者演示会话。
- `GET /v1/workflow/patients`：当前身份可见的演示病例。
- `GET /v1/workflow/patients/{id}`：患者档案、临床字段、流程事件与时间轴。
- `POST /v1/workflow/patients/{id}/events`：新增症状、报告、治疗、随访与沟通记录。
- `PUT /v1/patients/{id}/breast-profile`：更新临床字段与良恶性分流结果。

## 交接文档

[接口与错误码](docs/api.md) · [ADR](docs/adr.md) · [合规对照](docs/compliance.md) · [未知项与假设](docs/assumptions.md) · [验收记录](docs/verification.md)
