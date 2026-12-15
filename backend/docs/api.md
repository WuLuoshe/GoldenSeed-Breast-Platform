# HTTP 接口与错误码

完整 JSON Schema、入参位置、返回模型及 Bearer 鉴权声明见 [OpenAPI](openapi.json)。以下是常用调用顺序。所有 UUID 均使用内部标识。

| 路径（方法） | 授权 |
|---|---|
| `/health`（GET）、`/v1/auth/token`（POST） | 无 JWT；健康检查只返回就绪状态，登录限流 |
| `/openapi.json`（GET） | 管理员 |
| `/v1/patients`、`/v1/encounters`、`/v1/patients/{pid}/image-consents`、`/v1/patients/{pid}/image-consents/{cid}/revoke`（POST） | 采集者本人的病例或管理员 |
| `/v1/patients`、`/v1/screenings`、`/v1/screenings/{sid}`、`/v1/followups`（GET） | 采集者本人的模拟病例，医生及管理员可查全部模拟病例。见 [工作台联调协议](../../docs/backend-workspace-api.md)。 |
| `/v1/questionnaire-templates`、`/v1/rulesets`（POST） | 管理员 |
| `/v1/questionnaire-templates/{version}`（GET） | 任意已登录角色 |
| `/v1/rulesets/{version}`（GET） | 医生或管理员 |
| `/v1/encounters/{eid}/questionnaire-responses`、`/v1/encounters/{eid}/images`（POST） | 采集者本人的病例或管理员 |
| `/v1/images/{iid}`、`/v1/images/{iid}/content`（GET） | 采集者本人、医生、管理员，或图片归属的患者。患者访问时检查有效授权。 |
| `/v1/images/{iid}/annotations`（GET） | 采集者本人、医生或管理员 |
| `/v1/images/{iid}/annotations`（POST） | 医生或管理员；归一化多边形坐标 |
| `/v1/tasks/lesion-detection`（POST）、`/v1/tasks/{tid}`（GET） | 采集者本人、医生或管理员 |
| `/v1/tasks/longitudinal-compare`、`/v1/tasks/triage`（POST） | 医生或管理员 |
| `/v1/tasks/{tid}/cancel`（POST） | 请求者或管理员 |
| `/v1/patients/{pid}/timeline`（GET） | 采集者本人、医生或管理员 |
| `/v1/patients/{pid}/export`（GET） | 管理员。导出单个模拟病例时间轴 JSON 和影像元数据。 |
| `/v1/triage-assessments/{aid}/override`（POST） | 医生或管理员。提交等级和理由码，保留原规则评估，重复提交同一决定返回既有记录。 |
| `/v1/followups/{fid}/complete`（POST） | 医生或管理员 |
| `/v1/audit`（GET） | 管理员。支持 `target_id` 过滤，返回操作主体和事件详情。自迁移 `0003` 起，响应省略客户端 IP。 |

患者门户、病灶、医生复核和 CT 接口见 [V1.0 联调说明](v1-workflows.md)。完整请求与响应模型见 [OpenAPI](openapi.json)。

业务错误结构：`{"detail":{"code":"QUALITY_NOT_PASSED","message":"Image quality has not passed"}}`。异步任务终态使用同语义的 `error_code/error_message`；GET 状态仍为 HTTP 200。

所有 `/v1` 响应均使用 `Cache-Control: no-store`。请求体超过各格式的体积上限时返回 413，未在 30 秒内接收完时返回 408，账号待处理任务达到上限时返回 429。

| HTTP 状态 | 业务错误 |
|---|---|
| 401 | `UNAUTHENTICATED`、`INVALID_CREDENTIALS` |
| 403 | `FORBIDDEN`、`REAL_IMAGE_DISABLED`、`IMAGE_NOT_APPROVED` |
| 404 | `NOT_FOUND`；不存在和不可访问的病例资源返回相同正文 |
| 408 | `BODY_TIMEOUT` |
| 409 | `QUALITY_NOT_PASSED`、`CONSENT_REQUIRED`、`ANATOMICAL_SITE_REQUIRED`、`IMAGES_NOT_COMPARABLE`、`DETECTION_REQUIRED`、`TRIAGE_INPUT_REQUIRED`、`TRIAGE_OVERRIDE_EXISTS`、`VERSION_EXISTS`、`RESPONSE_EXISTS`、`IDEMPOTENCY_CONFLICT`、`TASK_TERMINAL` |
| 413 / 415 | `BODY_TOO_LARGE`、`IMAGE_TOO_LARGE` / `INVALID_MEDIA_TYPE`、`INVALID_IMAGE` |
| 422 | `VALIDATION_ERROR`、`INVALID_ANSWERS`、`DUPLICATE_LINK_ID`、`INVALID_RULESET` |
| 429 / 503 | `RATE_LIMITED`、`TASK_QUEUE_FULL` / `NOT_READY` |
| 500 | `INTERNAL_ERROR` |
| 仅异步 | `TASK_TIMEOUT`、`LEASE_EXPIRED`、`INFERENCE_FAILED`；终态为 failed 时读取错误 |
