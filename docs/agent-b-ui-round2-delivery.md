# Agent B UI 优化专项交付（公共门户）

- Worktree：`C:/Users/LoOUuKe/.codex/worktrees/oralcare-ui-agent-b/GoldenSeed-OralCancer-AI`
- 分支：`feature/v1-portal-ui-round2`，基线 `b380ab7defa141d3d8ff4374786f0126e9d92a05`
- 未提交、未推送、未合并。

## ⚠️ 基线缺陷（需主 Agent 处理）
根目录 `.gitignore` 的 `data/` 规则使 `frontend/src/data/`（含 `content.ts`、`demoProfile.ts`）**没有进入基线提交**，新 worktree 无法构建。
Agent B 已把主工作区这两个文件复制到 worktree 的 `frontend/src/data/`（仍被 Git 忽略）。其中 `content.ts` 已被修改，**不会出现在 `git diff` 中**。
建议：在 `.gitignore` 加 `!frontend/src/data/` 例外并提交，或把 `data/` 规则限定到仓库根目录（`/data/`）。整合时请直接取 worktree 的 `frontend/src/data/content.ts`。

## 修改/新增文件
| 类型 | 文件 | 说明 |
|---|---|---|
| 修改 | `src/components/Layout.tsx` | 登录入口、页脚进入系统改为 `/login`；公共页面标题；`.public-site` 包裹；引入新 CSS |
| 修改 | `src/pages/Home.tsx` | 首屏能力方向说明、角色入口链接、业务卡片改用 `CareArt`、技术卡片状态徽标 |
| 修改 | `src/pages/Details.tsx` | 通用「进入系统」改 `/login`；业务详情配图；AI 技术页状态看板 |
| 修改 | `src/components/MedicalVisual.tsx` | 仅把浮卡「CT 影像分析」改为「CT 三维影像」，避免暗示已具备分析能力；`compact` 接口未变 |
| 修改（被 Git 忽略） | `src/data/content.ts` | 业务配图说明、能力状态、状态图例与状态清单 |
| 新增 | `src/components/CareArt.tsx` | 三个业务的非诊断示意图 |
| 新增 | `src/styles/portal-round2.css` | 公共门户可读性与响应式覆盖，作用域限定 `.public-site` / `.site-footer` |
| 新增 | 本文档 | |
未修改任何禁改文件；`pages.css`、`global.css` 未改动。无删除。

## P1/P2/P3 状态
| 项 | 状态 | 说明 |
|---|---|---|
| P1 患者入口 | 已完成 | 导航「登录入口」、首屏「进入系统」、底部「进入演示体验」、页脚与详情页「进入系统」统一指向 `/login`（按交接说明，由主 Agent 的 `LoginEntry` 承担角色选择）。首屏另增「选择登录身份：医生 / 影像工作人员 → `/staff/login`，患者 → `/patient/login`」，仅为导航链接，不授予任何权限 |
| P2 可读性 | 已完成 | 辅助文字最小 12px（品牌小字 10px、SVG 示意图内文字除外），正文 15–16px，对比度提升；平板业务卡片改横向布局，手机单列 |
| P2 能力状态 | 已完成 | 首屏标签前加「产品能力方向」，去掉暗示已完成的对勾；AI 技术页新增四态状态看板。状态依据见下 |
| P3 业务视觉 | 已完成 | 筛查：口腔黏膜局部裁切 + 虚线区域框；诊疗：头颈部剖面 + 坐标轴/定位线；康复：矢量计划清单与随访时间线（不含解剖图）。图中均标注示意，非 AI 结果 |
| P3 Footer | 部分完成 | 保留结构；联系方式、指导老师、竞赛届次仍为「待补充」，仓库内无正式资料，未编造 |
| P3 页面标题 | 已完成 | 在 `Layout.tsx` 内的 `PageEffects` 设置。`/` 平台首页、`/platform` 平台概览、三个 `/care/*`、`/technology`、`/research`、`/about`、`/credits`、404 |

### 状态依据
- 已实现：公共门户、登录入口与角色演示（模拟，不含真实认证）、授权三维教育模型。均为仓库中可运行并经本次构建验证。
- 规划中：医生复核与信息分层，仅见设计原则文字。
- 待确认：智能影像模型、多模态关联、真实认证/后端/工作台。仓库无可靠证据。
- 研发中：暂无经核实条目，图例中明示。
- 未出现任何准确率、数据集、临床验证数字。

## 需主 Agent / 总控决策
1. 解决 `data/` 被忽略的问题（见上）。
2. 首页标题当前为「口腔智护 - 平台首页」，与 `/platform` 的「平台概览」区分；任务书示例中的「平台概览」若要指首页，请告知。
3. 「真实认证、后端服务与业务工作台」标为待确认，因远程存在 `feature/v1-backend-security` 分支但本仓库无法核实其状态，请主 Agent 提供准确状态。
4. 团队、指导老师、联系方式、竞赛届次资料。
5. 浏览器默认标题（`index.html`）与 favicon：控制台有一次 404（疑似 `favicon.ico`，基线即存在，未处理）。

## 验证
见下方「验证结果」，由最终回归填写。

## 验证结果（2026-11-05 实测）
- `npm run typecheck`：通过。
- `npm test`：2 个文件、16 项测试全部通过，0 失败（未新增测试）。
- `npm run build`：通过，仅有 three 分包超过 500 kB 的既有警告。
- Edge + Playwright 实测：390/768/1024/1440 四个宽度均无横向溢出；标题、全部入口链接（`/login`、`/staff/login`、`/patient/login`）跳转、返回顶部、键盘 Tab 焦点轮廓（3px）、图片 alt 与示意图 aria-label 均正常。
- 控制台仅 1 次 404（疑似 favicon，基线即存在）和 WebGL 性能提示。
- 截图：`docs/agent-b-screenshots/`（`before-*` 取自主工作区 5173，`after-*` 取自本 worktree，含首屏与整页，四个宽度）。
- 未执行：屏幕阅读器实测、色彩对比度工具扫描（仅按配色人工提升）、真机触控、登录页与工作台回归（未改动，由主 Agent 全站回归）、Impeccable/Taste 插件命令（本环境未提供，以人工评审替代，已降级）。
- 已知：SVG 示意图内部文字 11–14px 随图缩放，手机上约 10–13px。
