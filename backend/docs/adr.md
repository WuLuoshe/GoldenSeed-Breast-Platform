# 架构决策

## ADR-001：Python、FastAPI、PostgreSQL 和 Alembic
状态：采用。FastAPI 与 Pydantic 共享输入输出契约；SQLAlchemy 异步访问 PostgreSQL，JSONB 保存问卷、结果和规则快照。Alembic 显式创建/回退所有表。SQLite 仅用于同一领域逻辑的本机演示及测试。

## ADR-002：Celery + Redis，SQL 负责恢复
状态：采用。API 同一事务写入任务与审计；Beat 重扫数据库，Redis 丢消息可补投。领取和提交由条件更新及租约令牌保护；重复交付不会重复落业务结果。数据库为任务状态唯一来源。

## ADR-003：Provider 按配置选择
状态：采用。worker 通过 `submit/get_result` 使用适配器，适配器按需解析节点本地对象引用。中心逻辑只消费经契约验证的结构化结果。[ASSUMPTION] `hospital_sim` 以进程内模拟验证替换；实际院内部署的引用签发与调度协议待定。

## ADR-004：本地 MinIO 与文件系统双适配器
状态：采用。Compose 使用两个本地 MinIO 桶；非容器演示使用两个目录命名空间。数据库只保存与图像 ID 绑定的 AES-GCM 密封对象引用，密钥单独保存。默认不接收原始临床图像。

上游已归档 Community Edition，并停止提供社区二进制和容器。Compose 从最后一个社区发行版的固定提交构建，`go.sum` 锁定 Go 校验服务发布的源码与模块定义摘要。生产存储选型由医院运维确认，应用通过对象存储接口接入。参见 [上游最后一个社区版本](https://github.com/minio/minio/releases/tag/RELEASE.2025-10-15T17-29-55Z)。

## ADR-005：版本化规则分诊
状态：采用。使用可验证的 JSON 布尔条件，规则集发布后 API 不允许改写。评估记录命中规则、版本和输入快照；示例规则没有临床效力。[UNKNOWN] 医学侧签发的规则和症状字典。
