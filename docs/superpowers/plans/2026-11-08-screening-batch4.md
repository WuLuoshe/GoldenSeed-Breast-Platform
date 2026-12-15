# 癌前智能筛查模块（第四批）实施计划

> **For agentic workers:** 本计划由当前会话内联执行（executing-plans）。步骤使用 checkbox 语法跟踪。

**Goal:** 在 batch4 Worktree 内交付癌前智能筛查三页面 + 五业务区域的可运行演示原型。

**Architecture:** 沿用第三批分层：`data/screeningDemo.ts`（纯数据与文案）→ `services/screeningModel.ts`（纯函数）→ `services/screeningStore.tsx`（模块级 store + useSyncExternalStore）→ 页面只持交互状态 → `components/doctor/screening/*` 纯渲染。路由复用 `DoctorPatientsFrame`（导出并加可选 activeKey）。

**Tech Stack:** React 19 + TypeScript + Vite + react-router-dom 7 + Vitest + Playwright（channel chromium）+ @phosphor-icons/react。零新增依赖。

**Spec:** `D:/Project/Chat GPT/AI+Cancer/口腔智护-第四批-工程预检与设计方案.md` + 本轮任务书（粘贴文本）。

## Global Constraints

- 禁止 git add / commit / push / merge / PR；禁止修改前三批 Worktree 与后端。
- `.gitignore` 仅精确放行 `!/frontend/src/data/screeningDemo.ts`。
- 不新增依赖；不修改 DESIGN.md / PRODUCT.md / tokens.css / 第三批样式与组件语义。
- 医学边界：`AI_MODEL_NOT_CONNECTED` 不可变；无病灶框/置信度/风险评分/趋势数字；审核不覆盖 AI；演示标记常驻。
- 患者数据只读 patientStore；不建第二套患者体系；不引入 anatomical_site 等未确认医学字段。
- 可读性底线：正文 ≥14px、标签 ≥12px；状态文字+图标双编码；四断点无横向溢出。

## Review Focus

- 患者编号 `DEMO-P103` 与记录编号 `DEMO-S101` 在 1440 表格内必须单行（nowrap + tabular-nums）。
- object URL 生命周期：移除图片与组件卸载必须 revoke，刷新后预览失效有文案。
- 未知 recordId 与未登录/非医生角色的保护行为。
- 审核后 aiState 仍为「未接入」（隔离测试）。
- 统计全部由演示记录实时计算，无硬编码数值。

## Ruling（计划级）

- Ruling: 计划不含 commit 步骤 — 任务书第十五节禁止 add/commit/push — 代价：git 历史不承载过程，改由 ledger 与交付报告承载。
  后续更新：总控在最终复审通过后另行授权本地保护性提交，已执行 `1cd10aa`（49 文件）；推送与 PR 仍暂缓。
- Ruling: 不修改 PatientStageTab 加跳转 — 任务书未要求且属第三批已验收组件 — 代价：档案癌前标签页与筛查记录无互链。

---

### Task 1: 数据层与纯逻辑（TDD）

**Files:** Create `frontend/src/data/screeningDemo.ts`、`frontend/src/services/screeningModel.ts`、`frontend/src/services/screeningStore.tsx`、`frontend/tests/screeningModel.test.ts`、`frontend/tests/screeningStore.test.ts`

- [ ] Step 1: 写 screeningModel 失败测试（统计/搜索/筛选/排序/分页/校验/编号/创建/审核隔离/追踪态）
- [ ] Step 2: 运行 `npx vitest run tests/screeningModel.test.ts` 确认 RED
- [ ] Step 3: 实现 screeningDemo.ts + screeningModel.ts 至 GREEN
- [ ] Step 4: 写 screeningStore 失败测试（addRecord/saveReview/reset 快照不可变）RED→GREEN
- [ ] Step 5: `.gitignore` 加精确放行并 `git check-ignore -v` 复核为 not ignored

### Task 2: 路由、导航与标题（TDD）

**Files:** Modify `.gitignore`、`frontend/src/data/doctorNavMeta.ts`、`doctorNav.ts`、`App.tsx`、`pages/doctor/DoctorWorkspace.tsx`、`services/authRoutes.ts`、`pages/doctor/DoctorPatientRoutes.tsx`（导出 Frame + activeKey）；Create `frontend/src/pages/doctor/DoctorScreeningRoutes.tsx`、`frontend/tests/screeningRoutes.test.ts`

- [ ] Step 1: 写路由/标题/导航路径失败测试 RED
- [ ] Step 2: 实现至 GREEN（含 `?module=screening` 重定向与 new/recordId 标题区分）

### Task 3: 页面一 工作台（e2e 先行 RED）

**Files:** Create `components/doctor/screening/{screeningBits,ScreeningStats,ScreeningFilters,ScreeningTable,ScreeningAside}.tsx`、`pages/doctor/ScreeningCenterPage.tsx`、`styles/screening.css`、`e2e/batch4-browser-checks.mjs`

- [ ] Step 1: 写 e2e 脚本（19 项检查 + 四宽度截图）并对 preview 运行确认 RED（页面不存在）
- [ ] Step 2: 实现页面一与样式至 e2e 相关检查 GREEN

### Task 4: 页面二 新建筛查记录

- [ ] Step 1: 实现 ScreeningForm + ScreeningNewPage（患者选择/上传预览/校验/授权提示/成功面板）
- [ ] Step 2: e2e 新建流程检查 GREEN（含上传本地测试图、预览、保存、回列表可见）

### Task 5: 页面三 详情五区域

- [ ] Step 1: 实现 ScreeningImageViewer + 四业务区域 + ScreeningRecordPage（1440 双栏）
- [ ] Step 2: e2e 详情/审核/未接入/未知 ID/角色限制检查 GREEN

### Task 6: 回归、构建、detect、截图与交付文档

- [ ] Step 1: `npm run typecheck`、`npm test`（全量）、`npm run build`
- [ ] Step 2: e2e 全量 + 第三批/第二批回归检查 GREEN；四宽度截图落 `docs/doctor-workspace-batch4-screenshots/`
- [ ] Step 3: `impeccable detect --json` 并处置 P1/P2
- [ ] Step 4: 写 `docs/doctor-workspace-batch4-delivery.md`（17 项交付）与 surface brief `frontend/.impeccable/surfaces/pre-cancer-screening.md`
