# 口腔智护工作台后端联调协议

本协议提交团队评审，对应癌前模块对接评审中的患者列表、筛查列表、筛查详情和按患者查询随访。后端从仓库的 `backend/` 目录启动，默认地址为 `http://127.0.0.1:8000`。启动和迁移见 [后端 README](../backend/README.md)，字段类型见 [OpenAPI](../backend/docs/openapi.json)。

| 路径（GET） | 查询参数 | 响应 |
|---|---|---|
| `/v1/patients` | `limit`、`cursor` | 分页返回模拟病例 UUID、年龄、性别和建档时间 |
| `/v1/screenings` | 可选 `patient_id`、`status`、`review_status`、`limit`、`cursor` | 分页返回就诊 UUID、患者 UUID、采集时间、就诊状态和最近一次任务复核决定 |
| `/v1/screenings/{sid}` | `limit`、`cursor` 用于影像元数据 | 返回单条筛查记录及分页的 `images`；`sid` 为就诊 UUID |
| `/v1/followups` | 必填 `patient_id`，可选 `status`、`limit`、`cursor` | 分页返回该病例的随访计划 |

分页结构为 `{"items": [...], "next_cursor": "..."}`。默认 25 条，允许 1–100 条。以相同筛选条件将 `next_cursor` 原样传为下一页的 `cursor`，到末页时该字段为 `null`。详情页的游标取自 `images.next_cursor`。结果按相应的时间字段倒序，以 UUID 作为时间相同的排序依据。

筛查状态沿用 `registered` 和 `assessed`。最新任务复核决定为 `approved`、`corrected` 或 `rejected`，没有复核时为 `pending`。随访状态为 `planned` 和 `completed`。复核记录及意见仍由原有医生复核接口提供。

四个接口均校验后端签发的 Bearer 令牌。采集员只查本人的模拟病例，医生和管理员可查全部模拟病例。患者门户账号使用原有个人资料接口。不可访问的详情和不存在的详情使用相同的 404 响应。按患者过滤的列表只返回调用方有权访问的记录。审计记录访问动作及结果条数，响应禁用缓存。

提交范围为业务后端。前端当前使用本地演示数据，接入时需要将后台 UUID、状态和分页字段映射到前端数据模型。癌前模型服务的 `/predict` 属于独立组件，本协议提供的后端预测仍来自本地模拟 Provider。
