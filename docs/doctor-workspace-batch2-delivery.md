# 口腔智护 · 医生工作台首页（第二批）交付报告

日期：2026-11-07
范围：将第一批只有外壳的医生工作台，升级为有数据、有交互、医学边界清晰的 V1.0 医生首页。
依据：第二批任务书 + 已批准设计文档 `oralcare-doctor-workspace-design-v2.md`（14 条演示任务数据表、十项决策）。
本轮未提交 Git、未推送、未创建 PR、未合并分支。

---

## A. 工程基线

| 项目 | 值 |
|---|---|
| 实际项目路径 | `D:/Project/AI-ocancer/GoldenSeed-OralCancer-AI-batch1` |
| 当前分支 | `feature/doctor-workspace-batch1` |
| 当前 HEAD | `caa65a4ca66914122d9284e7141ad192f7c61b4b` |
| Git 状态 | 工作区有第一批遗留的未提交修改（`.gitignore`、`DemoPages.tsx`、`authRoutes.ts`）与未跟踪文件；本轮在其上新增文件，未回滚、未清理任何既有内容 |
| 本轮对已跟踪文件的修改 | 仅 `.gitignore` 增加一条精确例外（见 D 节） |
| 其他 Worktree | `GoldenSeed-OralCancer-AI`（codex/oralcare-frontend-v1）、`GoldenSeed-OralCancer-AI-agent-b`（feature/v1-portal-ui-round2）均保留未动 |
| 设计文档来源 | 仓库内不存在 `oralcare-doctor-workspace-design-v2.md`；在本机 `C:/Users/LoOUuKe/Downloads/oralcare-doctor-workspace-design-v2.md` 找到完整批准稿（含 14 条任务表），未自行编造任何患者资料 |

开始前检查结论：分支与 HEAD 与任务书一致；第一批外壳、侧栏、顶栏、路由与角色保护完整；`frontend/node_modules` 是指向主工作区的目录联接（第一批回归报告已记录该联接会导致 dev server 字体 403，属既有环境问题）。

---

## B. 页面交付

### 布局

- 路由 `/doctor/workspace`，组件 `frontend/src/components/doctor/DoctorHome.tsx`（替换第一批占位，保持默认导出、无 props）。
- 复用第一批 `WorkspaceShell` / `WorkspaceSidebar` / `WorkspaceTopbar`，未在首页重复实现顶栏、侧栏或第二套导航；全页仅一个 `h1`（医生工作台）。
- 桌面 ≥1000px 内容宽度：主栏（待办）+ 340px 辅助栏；800–999px：单栏且辅助栏两列；<800px：单列。切换基于 `.dw-content` 的 container query，侧栏展开/折叠都会正确重排。
- 右栏顺序按任务书 §3.2：最近患者动态 → 最近访问患者 → 患者业务阶段分布 → 业务入口。
- 统计带为一个面板内四格竖线分隔（非四张相同卡片），数字 `tabular-nums`。

### 功能区域与交互

- 概览区：`h1` + 科研原型/演示数据标记 + 由演示数据实时计算的今日摘要 + 固定虚构数据声明。
- 统计带：管理患者 128（固定、不联动）；筛查待办 / AI 分析跟进 / 康复随访 由 14 条待办实时计算（未完成 = 待处理 + 处理中）；后三格可点击，切换待办筛选并把焦点移到任务面板；报告核对不计入三项业务指标。
- 待办任务：14 条完整呈现；分类筛选（全部/AI 分析跟进/癌前筛查/康复随访/报告核对，带计数）与状态筛选（全部状态/待处理/处理中/已完成）可组合；演示排序「优先级 → 业务阶段 → 时间」；已完成任务沉到列表底部且不重复提供操作；筛选无结果与全部已处理各有真实空状态（含「显示全部」「恢复演示数据」）。
- 状态推进：待处理 →「开始处理」→ 处理中 →「标记为已处理（演示）」→ 已处理（演示）；每次操作经 `aria-live="polite"` 播报，文案明确区分演示状态与医学审核。
- 撤销：单条「撤销上一步」，恢复操作前状态，统计同步恢复，撤销后按钮消失（只保留最近一次）。
- 三层含义：待办面板内「了解三层含义」可展开，说明演示任务状态 / 医学审核状态 / 真实临床结论三层边界。
- 最近患者动态：8 条只读演示事件，按今天/昨天分组，四类事件图标与文字各不相同，无操作按钮。
- 最近访问患者：5 条，桌面默认展开、≤768px 默认收起；用户手动开合后视口变化不覆盖其选择；「查看档案」不跳转、不改路由，只给轻量提示。
- 患者业务阶段分布：54 / 33 / 47 独立横条，只读、无 hover、不可聚焦，不显示百分比，底部固定交叉计数声明。
- 业务入口：三个入口复用第一批合法 `?module=` 规划中面板，均标「规划中」，不新建路由。

### 响应式

390 / 768 / 1024 / 1440 四档实测无横向溢出；手机端单列、统计 2×2、待办纵向卡片、操作按钮整宽且 ≥44px、抽屉导航与 Esc 关闭正常；平板单列且辅助栏单列；1024 单列且辅助栏两列；1440 双栏。

---

## C. 数据交付

- 14 条任务逐条来自设计文档 6.1 数据表，未删减、合并或替换；ID 唯一（T01–T14）；类型计数 AI 5 / 筛查 4 / 随访 3 / 报告核对 2；优先级计数 紧急 2 / 高 4 / 常规 6 / 低 2；初始状态 T02、T10 为处理中，其余待处理。
- 初始统计 128 / 4 / 5 / 3 与任务书 §4.1 完全一致，无需篡改任务数据凑数。
- 患者均为 `DEMO-Pxxx` + 「演示患者 甲/乙/…」代号，不使用类似真实姓名的字符串；不含真实患者资料、临床结论、模型指标。
- 医学审核状态：AI 任务固定显示「医学审核：未接入」，来自数据文件中的不可变常量并运行期冻结；与演示任务状态是两个独立字段；推进、完成、撤销、重置均不改变它（有专门测试）。
- 数据口径：三项动态统计属「演示待办口径」；128 与 54/33/47 为虚构演示值，允许交叉、不要求相加；统计带与分布区均固定展示声明。
- 无假加载、假网络错误、假 AI 推理进度、假接口请求。

---

## D. 代码清单

### 新增

| 文件 | 职责 |
|---|---|
| `frontend/src/data/doctorHomeDemo.ts` | 演示数据与类型：14 条任务、8 条动态、5 条最近访问、阶段分布、业务入口、不可变医学审核常量、固定声明文案；运行期冻结 |
| `frontend/src/services/doctorHomeModel.ts` | 纯逻辑：筛选、排序、统计、摘要、状态推进、撤销、重置、播报文案；不依赖 React/DOM，可单测 |
| `frontend/src/components/doctor/home/doctorHomeIcons.ts` | 阶段/类型/状态/事件图标映射（仅 Phosphor） |
| `frontend/src/components/doctor/home/OverviewHeader.tsx` | 概览区：唯一 h1、演示标记、实时摘要、虚构数据声明 |
| `frontend/src/components/doctor/home/DoctorStats.tsx` | 统计带：四格、可点击筛选、口径声明 |
| `frontend/src/components/doctor/home/DoctorTaskPanel.tsx` | 待办面板：双维筛选、排序说明、三层含义、反馈区、撤销、空状态 |
| `frontend/src/components/doctor/home/DoctorTaskItem.tsx` | 单条待办行：优先级/标题/患者/阶段/类型/医学审核/时间/状态/操作 |
| `frontend/src/components/doctor/home/PatientActivity.tsx` | 只读患者动态时间线 |
| `frontend/src/components/doctor/home/RecentPatients.tsx` | 可折叠最近访问 + 档案未开放提示 |
| `frontend/src/components/doctor/home/PatientDistribution.tsx` | 只读阶段分布 |
| `frontend/src/components/doctor/home/BusinessEntryPanel.tsx` | 三个规划中业务入口（合法 `?module=` 导航） |
| `frontend/src/styles/doctor-home.css` | 首页专属样式，全部限定在 `.dw-home*` 命名空间 |
| `frontend/tests/doctorHomeModel.test.ts` | 27 项单元测试，覆盖任务书 §14.2 的 11 类要求 |
| `docs/doctor-workspace-batch2-screenshots/` | 四档宽度与交互态截图证据 |

### 修改

| 文件 | 变更 |
|---|---|
| `frontend/src/components/doctor/DoctorHome.tsx` | 替换第一批临时占位为首页组合与页面状态 |
| `.gitignore` | 仅新增一条精确例外 `!/frontend/src/data/doctorHomeDemo.ts`（该目录被 `/frontend/src/data/*` 规则整体忽略）；已用 `git status` 确认新数据文件未被忽略 |

### 组件依赖

`DoctorHome` → `OverviewHeader` / `DoctorStats` / `DoctorTaskPanel` / `PatientActivity` / `RecentPatients` / `PatientDistribution` / `BusinessEntryPanel`；`DoctorTaskPanel` → `DoctorTaskItem`；数据与逻辑分别来自 `data/doctorHomeDemo` 与 `services/doctorHomeModel`。未引入任何新依赖（无 Zustand/Redux/React Query/新测试框架）。

### 明确未触碰

第一批外壳/侧栏/顶栏/`doctor-workspace.css`、认证与 `SessionContext`/`demoAdapter`、`App.tsx`、`authRoutes.ts`、门户与登录页、患者与影像占位页、后端。

---

## E. 测试结果

| 检查 | 结果 |
|---|---|
| `npm run typecheck`（tsc -b，strict + noUnusedLocals） | 通过 |
| `npm test`（Vitest，3 个文件 43 项，含第一批 16 项） | 43/43 通过 |
| `npm run build` | 通过（three chunk >500kB 警告为既有） |
| `git diff --check` | 通过 |
| 浏览器（Chromium，Playwright） | 76/76 项通过：登录、首页 14 条、初始统计、五类分类筛选、状态筛选、组合筛选、空状态、推进/完成/撤销、统计同步、医学审核不变、三层含义、最近访问折叠与档案提示、分布只读、入口跳转与返回、非法 module 回退、退出、影像与患者角色回归、越权拒绝 |
| 响应式截图 | 390/768/1024/1440 各档实测无横向溢出，截图见 `docs/doctor-workspace-batch2-screenshots/` |
| 触控目标 | 手机端 chips、折叠开关、入口、操作按钮、下拉均 ≥44px |
| Console | 无应用级错误 |

已知环境限制：本 worktree 的 `node_modules` 是指向主工作区的目录联接，位于 Vite dev server 根之外，`/@fs/*.woff2` 字体请求被 403 拒绝（第一批回归报告已记录同一现象，未修改的门户首页与登录页同样出现 15 次）。生产构建已把字体打包进 `dist`，不受影响；本轮未以 dev server 的字体表现声称精确视觉已验证。

---

## F. 未完成事项

- 未接入任何后端：全部数据为本地演示，刷新即恢复；任务状态不持久化。
- 患者档案页未建设：「查看档案」只给未开放提示，不提供详情。
- 三个业务模块、消息通知、系统设置均为第一批的规划中说明面板；铃铛无未读数。
- 无搜索能力，因此不提供搜索控件。
- 医学审核流程未接入，AI 任务恒为「医学审核：未接入」。
- 测试为模型层单元测试 + 浏览器行为检查；未引入组件级 DOM 测试（需要新增 jsdom/testing-library 依赖，任务书要求不新增测试框架）。
- 浏览器验证仅在 Chromium 完成；未用真实读屏器或其他浏览器验证；对比度未用工具逐项核验（沿用设计文档估算与既有 token）。
- 超长任务标题/编号的极端排版未穷举验证；标题使用 `overflow-wrap: anywhere` 防溢出。

### 与两份依据文档的差异（均已按「任务书优先、医学边界优先」取舍，请总控知悉）

1. 设计文档 §4.5 的「默认 6 行 + 展开其余 8 项」未采用：任务书 §5.1 要求完整呈现 14 条，改为全部呈现（已完成项沉底）。
2. 设计文档 §4.5 的按类型按钮文案（开始随访/开始核对）未采用：统一为任务书 §5.6 的「开始处理」。
3. 设计文档 §4.7 事件类型「医生复核状态」改称「AI 分析跟进」：本原型医学审核恒为未接入，出现「复核」字样会与该边界冲突（任务书 §5.9、§6.3）。
4. 右栏顺序采用任务书 §3.2（动态 → 最近访问 → 分布 → 入口），未采用设计文档 §3.2 的「业务全周期」置顶；分布与入口仍为两个独立标题的只读/可操作分区，满足 M2 的区分要求。
5. 分布条按三类之间的相对比例绘制且不显示百分比（任务书 §8.2 禁止误导性百分比），未采用设计文档 §4.6 的按 128 刻度。
6. 统计标签采用任务书 §4.1（管理患者/筛查待办/AI 分析跟进/康复随访），未采用设计文档含「复核」字样的标签。
7. 已完成任务不做折叠分组，而是沉到同一列表底部：任务书 §5.4 已提供「已完成」状态筛选，折叠会与筛选冲突。
8. 任务行采用设计文档 ASCII 的三行结构（标题行 / 患者·阶段·类型·医学审核行 / 时间·状态·操作行）：真实主栏宽度约 764px，「单行六段」在该宽度下会过度压缩标题，违反任务书 §11.3。

---

## G. 最终建议

**PASS（建议总控批准集成）**

理由：任务书 §3–§13 的全部功能要求均已实现并通过类型检查、43 项单元测试、生产构建与 76 项浏览器检查；14 条任务与初始统计与批准设计文档逐条一致；医学边界（任务状态与医学审核状态分离、恒为未接入、不生成临床结论）有数据冻结与专门测试双重保证；第一批外壳、认证、其他角色工作台与后端均未被触碰。

集成前请总控确认 F 节列出的 8 项文档差异取舍；dev server 字体 403 为既有环境问题，不影响生产构建。
