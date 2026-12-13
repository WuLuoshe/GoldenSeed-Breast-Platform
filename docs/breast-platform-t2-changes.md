# 乳腺智护 T2 集成变更说明

本次同步以 `feature/breast-platform-v1` 的 `628808b` 为基础，包含前期医患工作流集成和本轮病理阅片修复。团队可按[阅片启动说明](breast-wsi.md)准备仓库外的公开切片。首次安装依赖需要联网。

## 本轮 WSI 集成修复

| 之前的问题 | 本次处理 | 代码或测试 |
|---|---|---|
| 未指定切片目录时，本地演示返回空列表。旧环境可能缺少阅片依赖。 | 本地启动器默认查找项目同级的 datasets-public，显式指定的 WSI_DATA_DIR 优先。Windows 启动脚本检查 OpenSlide、Pillow 和 OpenSeadragon。 | [本地启动](../backend/scripts/local.py#L22)、[依赖检查](../scripts/start-breast.bat#L12) |
| 阅片组件、样式和后端路由仅存在于集成人员的工作区，其他成员无法从基础分支复现。 | 同步组件、样式、路由、依赖清单、锁文件、迁移、演示病例和测试。 | [阅片入口](../frontend/src/pages/doctor/Viewer.tsx#L7)、[后端入口](../backend/app/main.py#L53) |
| 保存或删除后直接进入诊疗时间线，出现新记录缺失或旧记录残留。 | 写入后刷新当前患者档案。读取失败时只重试读取，切换患者后忽略旧档案的刷新请求。 | [同步逻辑](../frontend/src/pages/WsiWorkspace.tsx#L170)、[患者切换](../frontend/src/hooks/usePatientRecord.ts#L10) |
| 标注已保存至后端，界面仍写着保存在浏览器。 | 提示标注保存在当前患者档案中，并关联当前切片。 | [标注栏](../frontend/src/pages/WsiWorkspace.tsx#L273) |
| 非创建人看到删除按钮，删除被拒绝时页面误报保存失败。 | 后端根据创建人和管理员权限计算 can_delete 并在删除时复核。前端按权限显示按钮，区分保存和删除失败。 | [权限判断](../backend/app/wsi_routes.py#L125)、[权限回归](../backend/tests/test_wsi_routes.py) |

## 同步包含的前期修复

- 推理等待曾占用 SQLite 写事务。现在在事务外调用推理服务，写回前核验任务尝试次数和租约。见 [tasks.py](../backend/app/tasks.py)。
- 档案详情曾重复传输附件正文。现在返回附件元数据和下载标识，查看时单独下载。见 [breast_workflow.py](../backend/app/breast_workflow.py#L118)。
- BI-RADS 曾依赖浏览器本地值，排除肿瘤后进度条曾误入第三阶段。现在从复核档案读取评级，并为排除肿瘤单独显示本轮结束状态。见 [前端回归测试](../frontend/tests/workflowState.test.tsx#L45)。
- 随访重试曾生成新请求标识，保存成功后读取失败也缺少提示。现在同一患者的同一操作和内容重试复用标识，页面提供单独的刷新入口。见 [随访测试](../frontend/tests/workflowState.test.tsx#L82)、[档案同步](../frontend/src/layouts/PatientLayout.tsx#L136)。

## 验收范围

本地 Windows 环境中，后端 pytest 65 项通过，另有两条依赖弃用警告。前端 Vitest 164 项通过，类型检查和生产构建通过。Edge 已运行[良恶性医患流程](../frontend/e2e/breast-workflow-checks.cjs)和[阅片回归](../frontend/e2e/wsi-workflow-checks.cjs)，包括刷新重试只写入一次、跨角色删除权限和时间线同步。

阅片实测使用虚构患者和 CAMELYON16 的 normal_108.tif。人工框选没有临床含义。未验证 ACROBAT、BCNB 完整切片或 AI 癌灶识别效果。本次未同步独立的 pCR 研究目录。患者本人仍可在共享时间线查看人工标注坐标。
