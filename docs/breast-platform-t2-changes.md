# 乳腺智护 T2 集成变更说明

本说明以 `feature/breast-platform-v1` 的 `628808b` 为基础，覆盖前期医患工作流与 WSI / GenBio-HE 集成（`7ae8f5b`），以及本轮全站整体修复（Batch A + Batch B）。本轮修复集中在后端业务约束与随访生命周期、启动脚本与演示数据初始化、WSI / pCR / Triage 模块边界、前端角色守卫与模拟回退隔离、UI / 交互与移动端适配；未新增数据库迁移，未修改 `ai_models/genbio-he/` 交付文件与权重边界。团队可按[阅片启动说明](breast-wsi.md)准备仓库外的公开切片；GenBio-HE 的目录边界、本机环境、接口与合规口径见 [GenBio-HE 模型接入说明](breast-genbio-he.md)；独立的 pCR 研究目录 `ai_models/breast-pcr/` 已随本次工作区同步（见下文 pCR 修复）。

## 本轮全站整体修复（Batch A + Batch B）

### 后端业务约束与随访生命周期

| 问题 | 本次处理 | 代码与测试 |
|---|---|---|
| 预约可无日期创建，同一预约可被重复取消并产生多条取消事件。 | `appointment` 创建必须提供 `date`（422 `VALIDATION_ERROR`）；`appointment_cancel` 必须关联同患者 `appointment` 事件，重复取消返回 409 `NOT_READY`；同一操作人携带相同 `request_id`、标题与内容的重试幂等返回原取消记录。 | [breast_workflow.py](../backend/app/breast_workflow.py)、[test_system.py](../backend/tests/test_system.py) |
| 单条随访计划可绕过“先确认病变性质”；已失效或已完成计划的患者反馈、医生复评缺少约束。 | 单条与批量 `followup_plan` 统一要求已确认 `lesion_nature ∈ {benign, malignant}`；`feedback` 关联的随访计划必须仍为 `planned` 且每个计划只接受一次反馈；`task_complete` 必须关联有效 `feedback` 及其仍为 `planned` 的随访计划，重复复评返回 409；复查周期计划仍只在病变性质一致时续期。 | [breast_workflow.py](../backend/app/breast_workflow.py)、[test_system.py](../backend/tests/test_system.py) |
| 病变性质或复发风险变更后，旧规则模板随访计划仍留在待办表中，与新分类计划并存。 | 新增 `retire_templates`：在档案保存与规则计划生成前，把 `source=rule_template` 且病变性质/风险等级已不一致的 `planned` 计划转存为 `followup_cancelled` 事件（保留原计划详情并附 `status=cancelled`、`cancelled_at`、`lesion_nature`、`recurrence_risk_level`），再从 `followup_plan` 待办表删除；人工创建的计划不自动取消。`followup_plan` 表仍只接受 `planned/completed`，无需修改迁移。前端 `eventLabels` 补充 `followup_cancelled: 随访计划取消`。 | [breast_routes.py](../backend/app/breast_routes.py#L95)、[breast_workflow.py](../backend/app/breast_workflow.py)、[breastApi.ts](../frontend/src/services/breastApi.ts#L139)、[test_system.py](../backend/tests/test_system.py) |
| 多个接口的成功响应在 OpenAPI 中为空 schema；演示会话匹配顺序不确定。 | 为 `/workflow/report-fields`、`/demo-session`、`/workflow/me`、`/workflow/patients` 补明确响应模型；`demo-session` 与 `/workflow/patients` 增加性别匹配与 `created_at, id` 确定性排序；同步导出 [openapi.json](../backend/docs/openapi.json)，快照一致性校验包含在后端测试中。 | [breast_workflow.py](../backend/app/breast_workflow.py)、[openapi.json](../backend/docs/openapi.json)、[test_wsi_routes.py](../backend/tests/test_wsi_routes.py) |

### 启动脚本与数据库校验

| 问题 | 本次处理 | 代码与测试 |
|---|---|---|
| 8000 / 5173 端口被占用时启动报错不明确，子进程异常退出时退出码丢失；API 启动失败可能遗留 worker。 | `dev-breast.py` 启动前预检 8000 与 5173 端口，后端提前退出时立即报错并传递退出码；前端固定 `127.0.0.1:5173` 并启用 `--strictPort`；清理时 `kill` 后等待进程结束。`local.py` 预检 API 端口，将 worker / API 创建纳入 `try/finally`，迁移失败输出明确信息并返回迁移退出码，后端或 worker 异常退出时打印子进程状态。`start-breast.bat` 保存并返回 `dev-breast.py` 的真实退出码。 | [dev-breast.py](../scripts/dev-breast.py)、[local.py](../backend/scripts/local.py)、[start-breast.bat](../scripts/start-breast.bat) |
| 启动脚本直接读取固定 SQLite 文件判断是否初始化，与运行中 API 的实际数据库可能不一致；病例不完整时无法修复。 | `dev-breast.py` 改为在后端健康检查通过后调用 `seed_breast_demo` 检查并补齐演示数据。`seed_breast_demo` 通过 `/workflow/patients` 与时间线按年龄、性别、风险因素复用同一虚构病例（与 `demo_session` 一致），不覆盖已复核的临床档案，补建缺失就诊记录，门户账号已存在（409 `PORTAL_ACCOUNT_EXISTS`）时不重复创建，重复运行幂等。 | [dev-breast.py](../scripts/dev-breast.py#L37)、[seed_breast_demo.py](../backend/scripts/seed_breast_demo.py)、[test_system.py](../backend/tests/test_system.py) |

### WSI / pCR / Triage 模块修复

- **WSI 读取移出写锁并补齐错误区分**：`wsi_routes.py` 先校验患者归属，再通过 `asyncio.to_thread` 在写事务外执行切片查找与尺寸读取；标注新增/删除的数据库事务仍保留 SQLite 写锁、患者归属复核与标记范围/删除权限校验。`test_slide_read_precedes_write_reservation` 验证读取先于写锁且不在同一线程。WSI 列表、切片信息、瓦片与标注删除接口补明确响应模型（瓦片为 `image/jpeg` 二进制）。前端新增 `checkWsiResponse` / `wsiErrorMessage`，按 HTTP 状态与业务 code 区分登录过期、无权限、切片/标注不存在、格式或范围错误、OpenSlide / AI 服务不可用，以及网络中断和主动取消；切片库、元数据、标注、AI 健康检查、任务与热力图统一使用这套提示。见 [wsi_routes.py](../backend/app/wsi_routes.py)、[WsiWorkspace.tsx](../frontend/src/pages/WsiWorkspace.tsx)、[breastApi.ts](../frontend/src/services/breastApi.ts#L163)、[test_wsi_routes.py](../backend/tests/test_wsi_routes.py)、[wsiAi.test.tsx](../frontend/tests/wsiAi.test.tsx)。
- **pCR 报告字段对比修复**：`report_compare.py` 不再忽略 `<`、`>`、`≤`、`≥` 及“小于/大于/不超过/至少/至多”等限定符，改为保留原值并返回“含限定符，待核对”，不再计算精确 Δ 或百分比；基线为零时不再计算相对变化率，变化文案统一为“减少/增加”。随工作区同步的 `ai_models/breast-pcr/` 还包含训练集内拟合填补/标准化/one-hot、显式 split 按有效记录对齐、`val` / `test` 独立评测与单类别 AUROC 为 `null`（显示 N/A）等防泄露修复。见 [report_compare.py](../ai_models/breast-pcr/src/report_compare.py)、[test_report_compare.py](../ai_models/breast-pcr/tests/test_report_compare.py)、[test_tabular_split.py](../ai_models/breast-pcr/tests/test_tabular_split.py)。
- **Triage 数据集索引状态区分**：`breast_triage/datasets.py` 去掉本机绝对路径，默认使用仓库同级的 `datasets-public`（仍支持 `DATASETS_PUBLIC_DIR` 覆盖）；索引缺失、无法读取、损坏、格式错误、空索引与可用状态分别记录，`cbis_available` / `cmmd_available` 仅在存在非空条目时为真，未知状态仍回退演示基线并明确说明。见 [datasets.py](../backend/app/breast_triage/datasets.py)、[test_breast_triage.py](../backend/tests/test_breast_triage.py)。

### 前端角色守卫与模拟回退隔离

- `workflowConfig.ts` 新增 `roleBase` / `canOpenTab`，统一判断医生、影像人员、患者、管理员可访问的菜单与直达页面；`parseWorkflowPath` 仅从第二段 `patient` 解析患者路由并统一小写 tab。`App.tsx` 为三个角色入口补显式 `workspace` 路由与通配重定向；`WorkflowLayout.tsx` 校验入口与角色匹配、tab 权限以及患者只能访问本人 `patient_id`，越权时显示无权限页面与返回入口，并只在允许时拉取患者列表/记录上次患者。见 [workflowConfig.ts](../frontend/src/layouts/workflowConfig.ts)、[App.tsx](../frontend/src/App.tsx)、[WorkflowLayout.tsx](../frontend/src/layouts/WorkflowLayout.tsx)。
- 模拟回退只用于显式开启的 `VITE_DEMO_FALLBACK`：本地会话在顶部与工作区持续显示“本地模拟演示数据，未连接后端……未保存到服务器”横幅，保存成功提示也区分为“已在本地保存，未写入服务器”；本地患者只能读取本人模拟病例，未知患者 ID 直接报错，不能把未登记 ID 映射到其他病例；不支持的本地操作明确提示连接后端。见 [breastApi.ts](../frontend/src/services/breastApi.ts)、[mockDemoData.ts](../frontend/src/services/mockDemoData.ts)、[mockDemoData.test.ts](../frontend/tests/mockDemoData.test.ts)、[batchB.test.tsx](../frontend/tests/batchB.test.tsx)。
- `PatientLayout.tsx` 新增可取消的 `ReportReader`：重新选择、移除文件、切换患者/路由和卸载时取消旧读取，并用序号与患者 ID 丢弃迟到回调；读取期间显示状态、禁用保存并支持“移除文件”。OCR 页面移除固定 Mock 字段，仅允许非患者角色访问，错误改用 `pt-error` + `role="alert"`，并提供“填入示例文本”按钮（明确不会读取图片或上传识别）。见 [PatientLayout.tsx](../frontend/src/layouts/PatientLayout.tsx#L49)、[Reports.tsx](../frontend/src/pages/doctor/Reports.tsx)、[Ocr.tsx](../frontend/src/pages/doctor/Ocr.tsx)。

### UI / 交互与移动端优化

- 医生首页 KPI 与任务改标“示例统计”“示例任务”，最近事件标为“当前患者近期事件”，患者列表入口按权限显示；非患者总览中隐藏患者端的随访安排/反馈链接；患者详情页移除重复欢迎区，保留患者上下文栏与阶段进度。见 [Workspace.tsx](../frontend/src/pages/doctor/Workspace.tsx)、[PatientLayout.tsx](../frontend/src/layouts/PatientLayout.tsx)、[WorkflowLayout.tsx](../frontend/src/layouts/WorkflowLayout.tsx)。
- 移动端导航增加横向滚动渐隐提示与当前项自动滚入视区；WSI 在 480px 以下改为单列布局、控件最小触控高度 44px、候选与标注按钮允许换行，并保留人工标注与 AI 候选两个独立区域；首页替换“截图占位”等占位文案。见 [workbench.css](../frontend/src/styles/workbench.css)、[wsi-workspace.css](../frontend/src/pages/wsi-workspace.css)、[Home.tsx](../frontend/src/pages/Home.tsx)。

## 前期 WSI 集成修复（7ae8f5b 基线）

| 之前的问题 | 本次处理 | 代码或测试 |
|---|---|---|
| 未指定切片目录时，本地演示返回空列表。旧环境可能缺少阅片依赖。 | 本地启动器默认查找项目同级的 datasets-public，显式指定的 WSI_DATA_DIR 优先。Windows 启动脚本检查 OpenSlide、Pillow 和 OpenSeadragon。 | [本地启动](../backend/scripts/local.py#L22)、[依赖检查](../scripts/start-breast.bat#L12) |
| 阅片组件、样式和后端路由仅存在于集成人员的工作区，其他成员无法从基础分支复现。 | 同步组件、样式、路由、依赖清单、锁文件、迁移、演示病例和测试。 | [阅片入口](../frontend/src/pages/doctor/Viewer.tsx#L7)、[后端入口](../backend/app/main.py#L53) |
| 保存或删除后直接进入诊疗时间线，出现新记录缺失或旧记录残留。 | 写入后刷新当前患者档案。读取失败时只重试读取，切换患者后忽略旧档案的刷新请求。 | [同步逻辑](../frontend/src/pages/WsiWorkspace.tsx)、[患者切换](../frontend/src/hooks/usePatientRecord.ts#L10) |
| 标注已保存至后端，界面仍写着保存在浏览器。 | 提示标注保存在当前患者档案中，并关联当前切片。 | [标注栏](../frontend/src/pages/WsiWorkspace.tsx) |
| 非创建人看到删除按钮，删除被拒绝时页面误报保存失败。 | 后端根据创建人和管理员权限计算 can_delete 并在删除时复核。前端按权限显示按钮，区分保存和删除失败。 | [权限判断](../backend/app/wsi_routes.py)、[权限回归](../backend/tests/test_wsi_routes.py) |

## 前期 GenBio-HE 癌灶辅助提示接入（7ae8f5b 基线）

| 项目 | 本次处理 | 代码或文档 |
|---|---|---|
| 模型与目录边界 | `ai_models/genbio-he/` 的源码、配置、`evidence/` 与 `SHA256SUMS.txt` 随仓同步；约 4.53 GB 的 `model.safetensors`、`.pt` 权重和 `.venv/` 受 `.gitignore` 忽略留在本地，团队成员从交付包补齐权重并用 `SHA256SUMS.txt` 校验。 | [接入说明](breast-genbio-he.md) |
| 本机启动与自动降级 | 平台入口 `scripts/start-breast.bat` / `scripts/dev-breast.py` / `backend/scripts/local.py` 在 `LOCAL_WORKFLOW_DEMO=1`、`GENBIO_HE_URL` 为本地默认地址、权重/环境/`CAMELYON` 切片目录齐全且 8765 端口空闲时自动拉起 `127.0.0.1:8765`；支持 `GENBIO_HE_URL` 与 `GENBIO_HE_AUTOSTART=0`。缺权重或环境时自动跳过，不影响人工阅片与医患工作流。 | [启动逻辑](../backend/scripts/local.py)、[配置](../backend/app/settings.py) |
| 鉴权代理与前端面板 | 新增 `GET /v1/wsi/ai/health`、`POST/GET /v1/wsi/patients/{pid}/slides/{dataset}/{slide_id}/ai-jobs`（含 `/{job_id}` 轮询）和 `GET /v1/wsi/ai/heatmaps/{heatmap_name}`，仅工作人员可访问，仅支持 `CAMELYON` `.tif`；阅片页新增「AI 癌灶辅助提示」，支持低误报/快速筛查/扩展候选、热力图叠加、坐标定位与手动采纳为人工标注。 | [后端代理](../backend/app/wsi_routes.py)、[前端面板](../frontend/src/pages/WsiWorkspace.tsx) |
| 测试与验收状态（前期记录） | 前期接入时已完成代码、OpenAPI 快照、后端 pytest（69 项通过）、前端类型检查 / Vitest（16 文件 170 项通过） / 生产构建，以及本机 RTX 5060 GPU 对 `CAMELYON/normal_108.tif` 的全链路 API 推理实测（3,745 图块、267.55 秒、1.78 MB 热图）；阳性样片与浏览器交互实测待补充。 | [后端测试](../backend/tests/test_wsi_routes.py)、[前端测试](../frontend/tests/wsiAi.test.tsx) |

## 同步包含的前期修复

- 推理等待曾占用 SQLite 写事务。现在在事务外调用推理服务，写回前核验任务尝试次数和租约。见 [tasks.py](../backend/app/tasks.py)。
- 档案详情曾重复传输附件正文。现在返回附件元数据和下载标识，查看时单独下载。见 [breast_workflow.py](../backend/app/breast_workflow.py)。
- BI-RADS 曾依赖浏览器本地值，排除肿瘤后进度条曾误入第三阶段。现在从复核档案读取评级，并为排除肿瘤单独显示本轮结束状态。见 [前端回归测试](../frontend/tests/workflowState.test.tsx)。
- 随访重试曾生成新请求标识，保存成功后读取失败也缺少提示。现在同一患者的同一操作和内容重试复用标识，页面提供单独的刷新入口。见 [随访测试](../frontend/tests/workflowState.test.tsx)、[档案同步](../frontend/src/layouts/PatientLayout.tsx)。

## 验收范围

### 本轮（Batch A + Batch B）已完成的验收记录

| 验证项 | 结果 |
|---|---|
| 后端 pytest | **74 项通过**（另有 2 条既有依赖弃用警告），含预约日期/重复取消、随访生命周期、规则模板清理、种子重复初始化与缺账号修复、WSI 读取先于写锁、Triage 索引状态、OpenAPI 快照一致性等回归用例。 |
| pCR pytest | **12 项通过**（`ai_models/breast-pcr/tests`，使用独立测试临时目录），覆盖限定符比较、显式 split 对齐、仅训练集拟合预处理与随机划分。 |
| 独立 SQLite 启动与初始化 | 真实后端启动成功，连续执行两次 `seed_breast_demo` 后患者、档案、门户账号、就诊记录与工作流事件各保持 3 条，退出码 0；端口占用检查与模拟 API 启动失败时 worker 清理通过。 |
| 前端类型检查 | `npm run typecheck`（`tsc -b --pretty false`）退出码 0。 |
| 前端 Vitest | **17 个测试文件、185 项全部通过**。 |
| 前端生产构建 | `npm run build` 退出码 0。 |
| Edge 模拟浏览器检查 | 使用模拟接口响应的 Edge 检查通过：390×844 视口无横向溢出，5 个 WSI 控件高度均达到 44px；文件移除、OCR 错误提示与移动导航定位通过。 |

### 本轮未实测 / 仍待补充

- **未执行连接真实后端的完整浏览器 E2E**：`frontend/e2e/breast-workflow-checks.cjs` 与 `wsi-workflow-checks.cjs` 本轮未重新运行；上述 Edge 检查使用模拟接口响应，不能替代真实后端全链路浏览器回归。
- **PostgreSQL 未在本轮实际运行**：本轮未做 PostgreSQL 迁移回归、并发提交/压测或跨会话锁竞争验证；已完成的是独立 SQLite 启动与重复初始化验证。历史数据库验收记录见 [backend/docs/verification.md](../backend/docs/verification.md)。
- **GenBio-HE 真实模型推理未在本轮重跑**：前期 RTX 5060 对 `normal_108.tif` 的 GPU 推理（3,745 图块、267.55 秒、1.78 MB 热图）为 `7ae8f5b` 集成时记录；本轮未重新拉起 GenBio 服务或执行真实推理，阳性原图、BCNB / ACROBAT 外测仍待补充。
- **pCR 真实数据训练与独立评测未执行**：当前仅使用合成与单元测试验证处理逻辑，117+333 例 pCR 数据到位后再做独立评测。
- **真实移动设备、其他浏览器与读屏器未验证**：390px 检查使用桌面 Edge 的模拟视口与模拟接口，未覆盖真机触控、其他浏览器内核或辅助技术。

### 前期集成验收记录（历史，不代表本轮数字）

前期 WSI 集成验收记录：本地 Windows 环境中，后端 pytest 65 项通过，另有两条依赖弃用警告。前端 Vitest 164 项通过，类型检查和生产构建通过。当时 Edge 已运行[良恶性医患流程](../frontend/e2e/breast-workflow-checks.cjs)和[阅片回归](../frontend/e2e/wsi-workflow-checks.cjs)，包括刷新重试只写入一次、跨角色删除权限和时间线同步。GenBio-HE 前期接入记录为后端 pytest 69 项通过、前端 Vitest 170 项通过、构建及本机 RTX 5060 GPU 对 `normal_108.tif` 的 API 推理全链路实测；阳性原图及 BCNB 外测仍待完成，详见 [GenBio-HE 模型接入说明](breast-genbio-he.md)。

阅片实测使用虚构患者和 CAMELYON16 的 normal_108.tif；人工框选没有临床含义，未验证 ACROBAT、BCNB 完整切片。患者本人仍可在共享时间线查看人工标注坐标，但不能直接打开工作人员阅片接口。

## 第 4 棒 T3 平台接入与独立验证

杨人杰的前期分流通过 `POST /v1/patients/{pid}/breast-triage` 接收影像描述和已保存的受体字段。BI-RADS 6 已纳入高风险特征并单独提示核对病理。页面列出规则、证据、概率、模拟标记及 CBIS、CMMD 可用性。医生可把倾向良性预填为良性，可疑和不确定预填为待定。预填仅影响分流选项与摘要草稿，医生手动确认分流后才保存。

朱益铮的报告对比通过 `POST /v1/patients/{pid}/pcr-compare` 复用 breast-pcr 的字段比较与输出协议。带限定符的百分比保留原值，术后独有字段单列，接口不写入 pcr_response。工作人员可查询 `GET /v1/breast-pcr/status`。对比接口按患者归属授权，第二阶段页面沿用现有菜单权限，筛查员没有第二阶段菜单。表格基线仅有合成数据和单元测试验证，117+333 例真实数据仍待授权，未开展真实训练和独立外测，指标返回 null。

刘佳旋的报告文字提取通过 `POST /v1/workflow/report-fields` 返回原有字段、推导分型及依据、病理类型、分级、TNM、推导分期和部分原文。请使用“ER：阳性 90%”格式。图片识别仍在独立模块 breast-report-ocr。医生或管理员本人核对后，页面重读档案并检查更新时间，使用现有全量 `PUT /v1/patients/{pid}/breast-profile` 合并非空受体状态、明确百分比和分型。未识别值、弱阳性状态、区间和限定百分比不直接覆盖相应字段。分型优先采用报告原文。其他档案字段保留，筛查员只读。读取与写入之间没有服务端原子版本检查。

本地模拟会话使用固定分流示例、简化文本对比和文字提取，不执行模型推理或服务器写入。

### 本轮执行记录

- backend 运行 `.\.venv\Scripts\python.exe -m pytest --basetemp .\runtime\pytest-tmp -q`，81 项通过，另有 OpenTelemetry 和 Starlette TestClient 两条弃用警告。单独复跑 `tests/test_wsi_routes.py::test_openapi_snapshot` 通过。
- ai_models/breast-pcr 通过 uv 独立环境加载 requirements.txt 与 pytest，运行 `python -m pytest -q -p no:cacheprovider --basetemp ../../backend/runtime/pcr-test-t3`，12 项通过。默认临时目录首次报 WinError 5，改用独立测试目录后通过。
- frontend 运行 `npm run typecheck`、`npx vitest run`、`npm run build`，退出码均为 0。Vitest 共 18 个测试文件、189 项通过。
- 本轮覆盖后端接口、前端单元测试、静态组件渲染和生产构建。未进行浏览器端到端操作、图片 OCR 或临床性能验证。各模块测试数独立记录，不作为模型性能指标。

## 第 5 棒 T4 防质疑封板与双路线彩排

- **口腔残留清理与数据契约对齐**：移除孤立组件 `oralParticles.ts` 与测试 `oralParticles.test.ts`；将脱链旧页及接口模型 `patientApi.ts`、`PatientProfile.tsx`、`PatientRecovery.tsx` 中的残留字段替换为 `family_history` / `upper_limb`；在 `mockDemoData.ts` 中将 `pcr_response` 对齐 `not_applicable` / `non_pCR`、模拟复发风险分对齐 `0.62` / `0.18`；`TriageDecisionCard.tsx` 新增 `triageReceptors()` 过滤空字符串与 `null`。
- **文档与防质疑口径收口**：同步重写 [答辩演示操作手册](答辩演示操作手册.md) 以对齐真实 SQLite 持久化、分流提示、WSI、OCR 落库及 pCR 对比操作路径；新增 [答辩防质疑与指标口径清单](答辩防质疑与指标口径清单.md) 明确五大模块的独立指标边界与软件闭环口径。
- **真实前后端双路线端到端彩排**：新增 [baton5-rehearsal.cjs](../frontend/e2e/baton5-rehearsal.cjs)，在独立临时 SQLite 与 `VITE_DEMO_FALLBACK=false` 下完成良性路线、恶性路线（含 GenBio-HE 健康检查、WSI 多倍率浏览与人工标注、OCR 写入与持久化、pCR 限定符对比、患者打卡与医生复评、页面刷新与全新会话重登持久化）及 12 个核心路由渲染文案零口腔扫描，与 `breast-workflow-checks.cjs`、`wsi-workflow-checks.cjs` 一并全过且 0 浏览器/控制台报错。
