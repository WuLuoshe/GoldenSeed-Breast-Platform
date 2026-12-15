# 验收记录

本机以 Python 3.14、Uvicorn 与本地文件系统运行，API 与 worker 为独立进程。分别使用 SQLite 和 WSL 中的临时 PostgreSQL 18.6，演示脚本仅通过回环地址使用公开接口。病例均为模拟，不需要医院网络。

| 验收项 | 结果 |
|---|---|
| SQLite 迁移 | `upgrade head → downgrade base → upgrade head` 通过。 |
| PostgreSQL 迁移与权限 | `upgrade head → downgrade base → upgrade head` 通过。应用账号可追加和查询审计，拒绝 UPDATE、DELETE、TRUNCATE；迁移账号在触发器生效时也不能直接改删。 |
| 自动化测试 | 7 项通过：RBAC/病例归属；幂等、重复领取与取消；超时、重试与过期租约；撤回同意、大小与速率限制；布尔规则及不可覆盖版本；问卷类型与版本；追加审计和事务回滚。 |
| 公开影像 | 内置公开解剖插图用于验证上传、对象回读与数据流；AI 阅片与 OCR 页面使用明确标注的 Mock 素材。说明见 [公开样本](public-fixture.md)。 |
| 模拟病例 | SQLite 和 PostgreSQL 均通过三条病例，分别为常规/召回、优先/监测、紧急/治疗后随访。验证曝光拒绝与补拍、纵向比较、专科改判、结构化导出和随访完成。 |
| Provider 切换 | 本地默认与院内模拟分别跑通全部三个病例；推理审计记录了各自来源。 |
| Docker Compose | WSL2 内的 Docker Engine 29.1.3 与 Compose 2.40.3 通过配置、镜像构建和 `up --build --wait`。真实 PostgreSQL 17.11、Redis 7、Celery worker/beat 和 MinIO 上跑通两种 Provider 的三病例演示、公开插图和 SMART-OM 样本。 |
| 容器隔离与权限 | MinIO 原始区和脱敏区分别建桶，原始区为空，已核验样本进入脱敏区。运行中的 API 容器没有临时构建 CA 和代理环境变量。PostgreSQL 17 上的应用账号可读、追加审计，拒绝 UPDATE、DELETE、TRUNCATE。 |
| 交付包 | 从源码 ZIP 解压运行 7 项自动化测试。归档只包含公开的非患者插图，患者样本与验收临时文件留在本机。 |

首次容器构建使用临时代理和受信 CA 访问公共依赖，随后使用本地缓存执行 `docker compose up --build --wait`。交接环境可按 README 执行同一启动命令和两种 Provider 的演示。降级验收只在可丢弃的测试数据库运行。临床样本使用、正式等保测评和真实推理接入由对应责任方确认。

隐私迁移 `0003` 在临时 SQLite 和 PostgreSQL 18.6 上通过升级验证。两种数据库均移除旧 IP 并保留事件。PostgreSQL 回退只恢复空字段，应用账号的追加审计权限保留。更新后的 8 项自动化测试通过，覆盖审计响应和按来源限流。

V1.0 扩展后的 11 项测试通过。新增测试覆盖患者越权和账号吊销、同病灶纵向比较、医生保留原结果并追加修正，以及 CT 非法输入、三方向切片、HU 标定、坐标往返和同意撤回。迁移 `0004` 在 PostgreSQL 18.6 上完成升级、回退和再次升级，并以应用账号跑通合成 CT 和原有三病例 HTTP 演示。新版 Compose 配置通过 CLI 校验，本轮运行验收使用本地 API、worker 和文件系统适配器。合成 CT 样例包收录实测切片、体数据、几何信息及标记。
