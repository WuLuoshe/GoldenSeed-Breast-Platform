# 乳腺智护 T2 集成变更说明

本次同步以 `feature/breast-platform-v1` 的 `628808b` 为基础，包含前期医患工作流集成、本轮病理阅片修复和 GenBio-HE 癌灶辅助提示接入。团队可按[阅片启动说明](breast-wsi.md)准备仓库外的公开切片；GenBio-HE 的目录边界、本机环境、接口与合规口径见 [GenBio-HE 模型接入说明](breast-genbio-he.md)。首次安装依赖需要联网。

## 本轮 WSI 集成修复

| 之前的问题 | 本次处理 | 代码或测试 |
|---|---|---|
| 未指定切片目录时，本地演示返回空列表。旧环境可能缺少阅片依赖。 | 本地启动器默认查找项目同级的 datasets-public，显式指定的 WSI_DATA_DIR 优先。Windows 启动脚本检查 OpenSlide、Pillow 和 OpenSeadragon。 | [本地启动](../backend/scripts/local.py#L22)、[依赖检查](../scripts/start-breast.bat#L12) |
| 阅片组件、样式和后端路由仅存在于集成人员的工作区，其他成员无法从基础分支复现。 | 同步组件、样式、路由、依赖清单、锁文件、迁移、演示病例和测试。 | [阅片入口](../frontend/src/pages/doctor/Viewer.tsx#L7)、[后端入口](../backend/app/main.py#L53) |
| 保存或删除后直接进入诊疗时间线，出现新记录缺失或旧记录残留。 | 写入后刷新当前患者档案。读取失败时只重试读取，切换患者后忽略旧档案的刷新请求。 | [同步逻辑](../frontend/src/pages/WsiWorkspace.tsx#L170)、[患者切换](../frontend/src/hooks/usePatientRecord.ts#L10) |
| 标注已保存至后端，界面仍写着保存在浏览器。 | 提示标注保存在当前患者档案中，并关联当前切片。 | [标注栏](../frontend/src/pages/WsiWorkspace.tsx#L273) |
| 非创建人看到删除按钮，删除被拒绝时页面误报保存失败。 | 后端根据创建人和管理员权限计算 can_delete 并在删除时复核。前端按权限显示按钮，区分保存和删除失败。 | [权限判断](../backend/app/wsi_routes.py#L125)、[权限回归](../backend/tests/test_wsi_routes.py) |

## 本轮 GenBio-HE 癌灶辅助提示接入

| 项目 | 本次处理 | 代码或文档 |
|---|---|---|
| 模型与目录边界 | `ai_models/genbio-he/` 的源码、配置、`evidence/` 与 `SHA256SUMS.txt` 随仓同步；约 4.53 GB 的 `model.safetensors`、`.pt` 权重和 `.venv/` 受 `.gitignore` 忽略留在本地，团队成员从交付包补齐权重并用 `SHA256SUMS.txt` 校验。 | [接入说明](breast-genbio-he.md) |
| 本机启动与自动降级 | 平台入口 `scripts/start-breast.bat` / `scripts/dev-breast.py` / `backend/scripts/local.py` 在 `LOCAL_WORKFLOW_DEMO=1`、`GENBIO_HE_URL` 为本地默认地址、权重/环境/`CAMELYON` 切片目录齐全且 8765 端口空闲时自动拉起 `127.0.0.1:8765`；支持 `GENBIO_HE_URL` 与 `GENBIO_HE_AUTOSTART=0`。缺权重或环境时自动跳过，不影响人工阅片与医患工作流。 | [启动逻辑](../backend/scripts/local.py#L13)、[配置](../backend/app/settings.py#L44) |
| 鉴权代理与前端面板 | 新增 `GET /v1/wsi/ai/health`、`POST/GET /v1/wsi/patients/{pid}/slides/{dataset}/{slide_id}/ai-jobs`（含 `/{job_id}` 轮询）和 `GET /v1/wsi/ai/heatmaps/{heatmap_name}`，仅工作人员可访问，仅支持 `CAMELYON` `.tif`；阅片页新增「AI 癌灶辅助提示」，支持低误报/快速筛查/扩展候选、热力图叠加、坐标定位与手动采纳为人工标注。 | [后端代理](../backend/app/wsi_routes.py#L198)、[前端面板](../frontend/src/pages/WsiWorkspace.tsx#L187) |
| 测试与验收状态 | 本次接入已完成代码、OpenAPI 快照、后端 pytest（69 项通过）、前端类型检查 / Vitest（16 文件 170 项通过） / 生产构建，以及本机 RTX 5060 GPU 对 `CAMELYON/normal_108.tif` 的全链路 API 推理实测（3,745 图块、267.55 秒、1.78 MB 热图）；阳性样片与浏览器交互实测待补充。 | [后端测试](../backend/tests/test_wsi_routes.py#L97)、[前端测试](../frontend/tests/wsiAi.test.tsx) |

## 同步包含的前期修复

- 推理等待曾占用 SQLite 写事务。现在在事务外调用推理服务，写回前核验任务尝试次数和租约。见 [tasks.py](../backend/app/tasks.py)。
- 档案详情曾重复传输附件正文。现在返回附件元数据和下载标识，查看时单独下载。见 [breast_workflow.py](../backend/app/breast_workflow.py#L118)。
- BI-RADS 曾依赖浏览器本地值，排除肿瘤后进度条曾误入第三阶段。现在从复核档案读取评级，并为排除肿瘤单独显示本轮结束状态。见 [前端回归测试](../frontend/tests/workflowState.test.tsx#L45)。
- 随访重试曾生成新请求标识，保存成功后读取失败也缺少提示。现在同一患者的同一操作和内容重试复用标识，页面提供单独的刷新入口。见 [随访测试](../frontend/tests/workflowState.test.tsx#L82)、[档案同步](../frontend/src/layouts/PatientLayout.tsx#L136)。

## 验收范围

前期 WSI 集成验收记录：本地 Windows 环境中，后端 pytest 65 项通过，另有两条依赖弃用警告。前端 Vitest 164 项通过，类型检查和生产构建通过。Edge 已运行[良恶性医患流程](../frontend/e2e/breast-workflow-checks.cjs)和[阅片回归](../frontend/e2e/wsi-workflow-checks.cjs)，包括刷新重试只写入一次、跨角色删除权限和时间线同步。上述数字为前期集成记录，不含本轮 GenBio-HE 新增用例。

阅片实测使用虚构患者和 CAMELYON16 的 normal_108.tif。人工框选没有临床含义。未验证 ACROBAT、BCNB 完整切片。GenBio-HE 已完成后端 pytest（69 通过）、前端 Vitest（170 通过）、构建及本机 RTX 5060 GPU `normal_108.tif` API 推理全链路实测，阳性原图及 BCNB 外测仍待完成，详见 [GenBio-HE 模型接入说明](breast-genbio-he.md)。本次未同步独立的 pCR 研究目录。患者本人仍可在共享时间线查看人工标注坐标。
