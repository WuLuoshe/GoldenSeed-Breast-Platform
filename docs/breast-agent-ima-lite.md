# ima-lite 本地使用指南

以下请求沿用平台登录凭证。示例使用脱敏文本，文档 UUID 请替换为当前账号可见的实际文档 ID。

## @指定文档

在 `POST /v1/agent/query` 中提交选择结果，例如：

```json
{"request_id":"kb-demo-001","query_mode":"kb","question":"复查有哪些注意事项？","kb_doc_ids":["4189dbab-3061-40ee-ad17-10469c19a688"]}
```

直接检索可用 `POST /v1/kb/search`，传入 `query`、`limit` 和相同的 `kb_doc_ids`。最多指定 20 个 UUID。省略时检索全部有权访问的文档，传空数组时不检索任何文档。非空列表只检索权限交集，全部不可用时不扩大范围。患者只可检索公开文档。组合问答中的患者证据不受文档选择影响。

## 本地 Ollama 与 bge-m3

在仓库根目录的 Windows PowerShell 中执行：

```powershell
.\scripts\ollama-agent.ps1 start
.\scripts\ollama-agent.ps1 pull -EmbeddingModel bge-m3
.\scripts\ollama-agent.ps1 env -EmbeddingModel bge-m3
```

默认模型是 `qwen2.5:3b` 和 `nomic-embed-text`，可用 `-ChatModel`、`-EmbeddingModel` 覆盖。`env` 只打印命令。将需要的行复制到后端终端，再启动或重启后端。仅启用向量检索时只复制 `AGENT_KB_EMBEDDING_*` 三行。默认关闭，服务不可用时检索回退到词法匹配。

工作人员调用 `POST /v1/kb/embeddings/reindex`，请求体可用 `{"limit":16}`，每批最多 32 个分块，可用 `doc_ids` 限定文档。检查 `model_id`、`embedded`、`skipped` 和 `failed`。有失败先排查，连续处理到没有待建索引的分块。新增、修改资料或切换模型后重新执行。收到 503 时核对启用开关、模型及服务地址。

游戏前暂停发起推理的后端任务，再执行：

```powershell
.\scripts\ollama-agent.ps1 stop -EmbeddingModel bge-m3
.\scripts\ollama-agent.ps1 status
```

新启动的服务仅监听 `127.0.0.1:11434`，模型空闲保留 5 分钟，并行数和同时加载模型数均限制为 1。已有服务沿用原配置。`stop` 会卸载该服务上所有已加载模型，包括其他应用使用的模型，复查 `ollama ps` 后仅关闭脚本启动的服务。已有服务仍可能重新加载模型。模型列表为空不能证明整张显卡显存占用为零，可查看 `status` 的 NVIDIA 显存信息。

## 私人会话

会话仅用于展示，不会自动进入问答、检索、模型提示或 Hindsight 记忆。每次写入前请人工脱敏并明确确认。不要提交 `patient_id`、个人标识或链接。独立数据库默认位于 `RUNTIME_DIR/agent_sessions.db`，可用 `AGENT_SESSIONS_PATH` 指定单独路径。

| 操作 | 请求 |
|---|---|
| 创建 | `POST /v1/agent/sessions`，正文 `{"title":"复查问答","confirm_no_phi":true}` |
| 分页 | `GET /v1/agent/sessions?limit=20&offset=0`，最近更新优先 |
| 追加 | `POST /v1/agent/sessions/{id}/messages`，正文 `{"role":"user","content":"如何理解 BI-RADS？","confirm_no_phi":true}` |
| 查看 | `GET /v1/agent/sessions/{id}`，消息按 ordinal 升序排列 |
| 删除 | `DELETE /v1/agent/sessions/{id}`，同时删除全部消息 |

标题默认“新对话”，最多 80 字。消息角色为 user 或 assistant，每条最多 2000 字。每个角色和账号组合最多 50 个会话，每个会话最多 50 条消息。超限返回 409 SESSION_LIMIT_EXCEEDED。未确认或疑似包含个人信息返回 422 SESSION_PHI_REJECTED。其他账号或角色访问返回 404，管理员也无例外。

## 保存到知识库

工作人员人工复核并确认脱敏后，可将选定内容另存为笔记，复用 `POST /v1/kb/documents/note`。知识库会独立检查权限和隐私。保存后具有相应范围权限的其他人也能检索这份笔记。

```json
{"title":"复查问答","content":"复查前整理既往检查资料。","scope":"clinical_staff","tags":["复查"],"confirm_no_phi":true}
```

## 复测

先运行 `backend\.venv\Scripts\python.exe agent_eval/verify_eval.py`。用同一组脱敏问题与人工标记的相关文档，分别在关闭向量、启用向量并完成索引后调用 `/v1/kb/search`，固定 `limit=3`，分别测试全范围和指定文档。记录模型、权限、Recall@3 和延迟 P50/P95。

本机 RTX 5060 已完成真实实测（详见 [breast-agent.md](breast-agent.md) 第 16 节）：`qwen2.5:3b` 在 `dev` 单轮评测中 **48/48 通过**（LLM 成功率 **96.875%**，P50/P95 **300.676 / 581.219 ms**）；`bge-m3` 对 12 个演示分块完成重建耗时 **449.2 ms**，二次重建幂等（`embedded=0`），热混合检索 **63.6–80.8 ms**；`scripts\ollama-agent.ps1 stop -EmbeddingModel bge-m3` 已实测将显存从 `3936 MiB` 释放回 `1291 MiB`。
