# 口腔智护 V1.0 第三批交付报告：患者中心与独立患者档案

交付基线：`feature/patient-center-batch3`（独立 Worktree `D:/Project/AI-ocancer/GoldenSeed-OralCancer-AI-batch3`，
自已确认基线 `92e1422`（第一、二批成果）创建）。本轮未 commit / push / 合并，等待总控验收。

## 1. 本轮设计决策

- 路由：患者中心 `/doctor/patients`、建档 `/doctor/patients/new`、档案 `/doctor/patients/:patientId`；
  复用第一批 `WorkspaceShell` 与演示会话保护（SessionContext + demoAdapter），不新建第二套外壳。
  侧边栏「患者中心」改为真实路由（状态 open），旧的 `?module=patients` 链接在 `DoctorWorkspace` 内重定向。
- 信息层级（1440px）：标题+新增按钮 → 四项紧凑统计 → 搜索/快捷筛选/可展开高级筛选 → 表格；右侧 320px 最近访问辅助区；
  ≤1150px 辅助区下移，≤700px 表格转卡片、单列布局。
- 表格：标准医疗管理型（Q155=A），8 列含选择框与操作列；默认按最近活动倒序、分页 8 条/页；状态=文字+图标双重表达。
- 批量管理首版两项：分配负责医生、调整管理状态；归档走行内二次确认（不弹模态）；无批量删除。
- 档案：顶部紧凑摘要（非 Hero）+ 六标签（概览/全周期时间轴/癌前/癌中/癌后/基本资料）；
  时间轴按实际发生时间倒序，不强制三阶段顺序；AI 分析与医学审核分开表达，医学审核恒为「未接入」。
- 演示数据：12 条虚构患者（沿用第二批 DEMO-P 编号与「演示患者 甲」式代号）、29 条时间轴事件；
  跨路由共享状态用模块级外部 store + `useSyncExternalStore`，仅内存、刷新即恢复，不写 localStorage。
- 首页「最近访问患者」的查看档案按钮：目录中已存在的演示患者改为真实跳转（已批准决定「点击患者进入独立档案页面」）。

## 2. 页面结构

- 患者中心：`dw-pc__head`（标题+新增）→ `PatientStats` → `dw-pc__body`（主列：`PatientFilters`、`PatientBulkBar`、`PatientTable`；辅列：`PatientRecentVisits`）。
- 新增建档：页头 + `PatientForm`（单页表单 + 行内提交确认）或创建成功面板。
- 患者档案：`PatientSummaryHeader` → 标签条（role=tablist，支持方向键）→ 标签面板（概览/时间轴/阶段/基本资料）；未知 ID 显示真实空状态。

## 3. 组件结构

`components/doctor/patients/`：patientBits（阶段标签+状态标记）、PatientStats、PatientFilters、PatientBulkBar、
PatientTable、PatientRecentVisits、PatientForm、PatientSummaryHeader、PatientTimeline、PatientOverviewTab、
PatientStageTab、PatientProfileTab。页面组件在 `pages/doctor/`：PatientCenterPage、PatientNewPage、PatientRecordPage、
DoctorPatientRoutes（保护层）。每个组件 ≤200 行，只负责渲染与交互状态。

## 4. 新增文件清单

- frontend/src/data/patientsDemo.ts
- frontend/src/services/patientCenterModel.ts、frontend/src/services/patientStore.tsx
- frontend/src/components/doctor/patients/（12 个文件，见上）
- frontend/src/pages/doctor/PatientCenterPage.tsx、PatientNewPage.tsx、PatientRecordPage.tsx、DoctorPatientRoutes.tsx
- frontend/src/styles/patient-center.css
- frontend/tests/patientCenterModel.test.ts、patientStore.test.ts、patientRoutes.test.ts
- frontend/e2e/batch3-browser-checks.mjs
- frontend/.impeccable/surfaces/patient-center.md
- direction-approved.md、docs/doctor-workspace-batch3-delivery.md、docs/doctor-workspace-batch3-browser-results.json、docs/doctor-workspace-batch3-screenshots/（9 张）

## 5. 修改文件清单

- frontend/src/App.tsx（新增三条路由，置于 AuthFlow 内以复用标题副作用）
- frontend/src/data/doctorNavMeta.ts（患者中心路径与 doctorNavPath）
- frontend/src/data/doctorNav.ts（患者中心状态 open）
- frontend/src/components/doctor/WorkspaceSidebar.tsx（统一 doctorNavPath）
- frontend/src/components/doctor/home/RecentPatients.tsx（已建档患者查看档案改为真实跳转）
- frontend/src/pages/doctor/DoctorWorkspace.tsx（?module=patients 重定向）
- frontend/src/services/authRoutes.ts（三条路由标题与无权限标题）
- .gitignore（放行 frontend/src/data/patientsDemo.ts）

## 6. 数据模型说明

`DemoPatient`：id/patientCode/name/age/gender/businessStages/managementStatus/responsibleDoctor/createdAt/lastActivityAt/
contactPhone(可选演示)/administrativeNote。`DemoTimelineEvent`：id/patientId/occurredAt/businessStage/eventType/title/
description/source/processingStatus/medicalReview(仅 AI 事件，恒「未接入」)。管理状态三值：active/contact-pending/archived；
业务阶段复用第二批 CareStageId 与标签。时间轴与种子数据均为冻结常量；store 只持有患者数组与访问记录的不可变快照。

## 7. 搜索与筛选逻辑

搜索匹配姓名与编号（忽略大小写、trim）。业务阶段多选为「任一命中」；管理状态快捷单选；高级筛选（年龄区间、负责医生、
建档时间区间、最近活动时间区间）为草稿态，需「应用筛选」提交；三类条件与搜索共同生效（AND），摘要 chips 展示当前条件，
「清空筛选」一次还原。筛选变化后页码归一、选择集裁剪。纯函数在 patientCenterModel.ts，全部有单测。

## 8. 批量管理逻辑

选择集为 id 数组；表头复选框作用于当前页。批量分配/调整状态通过 store 生成新患者数组，统计与列表同帧更新；
归档先走行内确认。操作仅修改演示管理字段，不触碰时间轴、AI 或审核状态；不提供批量删除。

## 9. 患者建档流程

独立页面单页表单 → 必填/年龄/性别校验（role=alert + aria-invalid）→ 行内提交确认 → store.addPatient 生成下一号
（DEMO-P141 起）→ 成功面板（查看档案/返回中心/继续新增）。手机号仅演示字段并明确不发送短信；不收集身份证与真实病历。

## 10. 患者档案与时间轴实现

打开档案即 recordVisit（去重、置顶、上限 5）。概览区分基本资料、阶段参与、最近业务活动、最近检查/资料登记、
AI 分析状态（仅有演示记录时显示）与医学审核状态（恒「未接入」）。时间轴按 occurredAt 倒序、同时间按事件 ID 稳定收尾；
阶段标签页无记录时显示「模块尚未接入」真实空状态，有记录时标注「模块尚未接入，以下为内置演示记录」。

## 11. Impeccable 实际使用情况

- Operate 模式：通读 reference/operate.md 与 reference/craft-floor.md 后开工。
- 新增 surface brief：frontend/.impeccable/surfaces/patient-center.md（信息层级、密度、交互、移动端与验收口径）。
- 在 frontend 目录执行 `impeccable context --target src/pages/doctor/PatientCenterPage.tsx`：成功解析 PRODUCT.md、
  DESIGN.md 与项目根（首次以不存在的路由为目标时按插件提示改为以已实现文件为目标重跑）。
- 交付前执行 `impeccable detect --json`（覆盖新增页面/组件/样式）：全部为 advisory 级 design-system 漂移提示
  （12/13/14/22px 字号、8px 圆角、状态语义色），与第一、二批既有 CSS 口径一致，属有意继承而非漂移；无阻断级发现。
- 按 craft-floor 完成一轮批量视觉检查（1440/1024/768/390 截图）并一次性修复：医学审核徽章宽度、桌面表格单元格换行。

## 12. Taste 实际使用情况

选用 frontend-ui-engineering 工作流：容器/展示分离（页面持有状态、组件纯渲染）、纯逻辑服务与 Vitest 覆盖、
URL 之外不引入新状态库、键盘与焦点（tablist 方向键、复选框与链接原生可聚焦、aria-live 播报批量与筛选结果）、
真实空状态与错误状态、设计系统 token 继承、320/768/1024/1440 断点实测。

## 13. TypeScript 检查结果

`npm run typecheck`（tsc -b）：0 错误。

## 14. Vitest 测试结果

`npm test`：6 个测试文件、75/75 通过（原有 44 + 第三批新增 31）。新增覆盖：搜索、阶段多选、状态筛选、高级组合、
统计、建档校验、编号生成、批量分配/调整、最近访问去重排序、时间轴排序、分页、档案缺失（模型层空结果；UI 层见浏览器检查 19）。

## 15. 生产构建结果

`npm run build`：成功（tsc + vite build）。既有 chunk >500kB 警告与第二批相同，未在本轮扩大。

## 16. 浏览器验证结果

Playwright（chromium channel，headless）实际操作系统，32/32 通过，结果存
docs/doctor-workspace-batch3-browser-results.json。覆盖任务书 14.2 的 18 步（登录、搜索姓名/编号、阶段多选、组合筛选、
高级筛选、批量选择/分配/调整、建档与成功反馈、目录检索、进入档案、六标签切换、时间轴顺序、最近访问、未知 ID、
角色保护三条）+ 第二批首页 14 条待办回归 + 四宽度无横向溢出 + 全流程无页面脚本错误。

## 17. 响应式截图

docs/doctor-workspace-batch3-screenshots/：patients-1440/1024/768/390.png、record-1440/1024/768/390.png、new-patient-1440.png。

## 18. 尚未解决的问题

- 演示状态仅存内存：刷新后新增患者与批量修改恢复初始值（任务书允许的演示边界，界面已用「演示数据」标记说明）。
- 基本资料标签本轮为只读；编辑边界（哪些演示管理字段可改）留待总控决议。
- Impeccable detect 的 advisory 项（状态语义色与小字号）如需纳入 DESIGN.md 色板/字阶，需总控确认后统一更新设计文档。
- 本机 Playwright headless shell 下载失败，e2e 使用完整版 Chromium（channel: 'chromium'）；脚本已注释说明。

## 19. 是否具备总控验收条件

具备。核心演示路径完整可跑：医生登录 → 患者中心 → 搜索/筛选 → 新增患者 → 批量管理 → 患者档案 → 全周期时间轴；
类型检查、75 项单测、生产构建、32 项浏览器检查与四宽度截图齐备；第一、二批功能无回归。等待总控验收。
