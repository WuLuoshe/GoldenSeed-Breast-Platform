# ORAL-FE-ROUND-01-FINAL-FIX 修复与复验报告

日期：2026-11-09。范围：任务书授权的三个 P3，全部为前端 Mock。原独立验收结论为 **CONDITIONAL PASS**：141/141 单测、类型检查和构建通过，无 P0/P1/P2，遗留本次三个 P3。

## 1. 工作区与基线

- 修复分支：`feature/fe-round01-final-fixes`。
- 新 worktree：`D:/Project/AI-ocancer/GoldenSeed-OralCancer-AI-fe-round01-final-fixes`。
- 精确起点：`fc03fb896774a8be18e3393f6db1a45fdcdda748`。首次创建前确认分支及目录不存在，创建后分支、HEAD、干净状态正确。
- 第一至第三批末提交 `e68a374`、`3183732`、`fc03fb8` 均为当前分支祖先，检查退出码均为 0，见 `history-check.json`。
- 原第三批工作区 HEAD 仍为上述精确起点，无已跟踪源码改动；原报告及 `acceptance-fe-round01-final/` 仍为原工作区两个未跟踪验收产物。未移动、覆盖、删除或清理。新目录中 `before/` 是只读复制的原证据，并明确标为历史截图；原产物当前 SHA256 清单见 `original-artifacts-sha256.json`。
- 仅本地提交。未推送、创建 PR、合并、改写历史或清理其他 worktree。

以下证据文件均位于 `frontend/.impeccable/acceptance-fe-round01-final-fix/`，该目录保存前确认不存在。

## 2. 三项修复与根因

### P3-01：PASS

本轮浏览器定位确认：320px 视口使用 10px 经典垂直滚动条，`innerWidth=320`、根 `clientWidth=310`；旧 `body min-width:320px` 使 body 及全宽后代实际达到 320px，根与 body 的 `scrollWidth=320`。这是页面级 10px 溢出的根因。SVG 内部图形越出自身坐标范围不是页面溢出的根因。

将 body 的下限改为 `min-width:min(320px,100%)`，使下限不超过实际布局宽度。没有新增全局 `overflow-x:hidden`，没有通过裁切内容掩盖问题。320px 医生工作台内容区为 270px，顶栏/主内容为 310px，所有可见按钮、输入和链接均未超出水平边界。

| 320px 页面 | 修复前 inner/client/scroll | 修复后 inner/client/scroll | 修复后 body 宽/scroll |
| --- | --- | --- | --- |
| 首页 | 320 / 310 / 320 | 320 / 310 / 310 | 310 / 310 |
| 医生工作台 | 320 / 310 / 320 | 320 / 310 / 310 | 310 / 310 |
| 工作人员登录 | 320 / 310 / 320 | 320 / 310 / 310 | 310 / 310 |
| 患者登录 | 320 / 310 / 320 | 320 / 310 / 310 | 310 / 310 |

修复前数据也可在原独立验收的 `before/responsive-browser.json` 核对；前后截图分别位于 `before/*-320.png`、`*-320.png`。本轮修复后逐项数据、主要容器宽度与越界控件列表见 `responsive-matrix.json`。医生工作台数据明确在登录后、实际 `/doctor/workspace` 下采集。

### P3-02：PASS

根因：业务入口共用“规划中”标签及统一规划说明，筛查链接还使用旧查询参数；基线工作台会将该参数重定向到已存在的真实 Mock 筛查页，造成文案与能力不符。

入口数据增加每项开放状态、状态文案及操作文案，组件通过既有 `doctorNavPath` 直达目标。筛查显示“演示开放”“进入筛查”，URL 直接为 `/doctor/screening`；面板顶部为“筛查已开放演示”。底部采用任务书完整说明，区分已开放演示的癌前筛查与仍在规划的癌中、癌后模块，并保留演示数据及非真实医疗服务声明。仅新增与现有设计相容的状态徽标和操作文字样式。

侧边栏原本已将筛查设为开放，癌中/癌后设为规划，本轮核对并保留。筛查列表、搜索、筛选、创建、详情、AI 未接入、医生审核实现和医学边界均未修改。

浏览器验证：首页入口直达筛查列表，初始 6 条；搜索 `DEMO-S102` 得到 1 条并进入详情，AI 模型仍未接入。选择既有 `DEMO-P125`，复用仓库公开教育图 `mouth-anatomy.png`，经确认保存生成 `DEMO-S107`，页面显示“保存成功（演示）”及“未上传任何服务器”。没有编造新患者或改变医学审核。证据：`screening-flow.txt`、`screening-list.png`、`screening-detail.png`、`screening-new-saved.png`、`business-entry-after-320.png`、`business-entry-after-1440.png`。

### P3-03：PASS

根因：`WorkspaceTopbar` 仅在 `accountOpen` 时挂载身份弹层，身份按钮却始终引用弹层 ID。采用任务书方案 A：仅展开时提供 `aria-controls`，维持原有条件渲染、事件处理和业务行为。

收起时 `aria-expanded=false`、无 `aria-controls`、弹层数量 0；展开时 `aria-expanded=true`、`aria-controls=dw-account-popover`，目标数量唯一且为 1。按钮名称“演示身份与退出”保留。

新增浏览器自动化模块 `tests/browser/doctorIdentityRegression.mjs`，通过本次 CUA 浏览器会话直接导入并调用 `runDoctorIdentityRegression(tab)`，在真实 DOM 中检查 12 个状态，另断言 Tab 到退出按钮和 Esc 后焦点返回身份按钮。覆盖初始收起、Enter 展开、Esc 关闭、Space 开/关、连续三轮点击开/关、外部点击关闭。修复前同一模块在首个收起状态断言失败，修复后全部通过。证据：`identity-before-failure.txt`、`p3-03-before.json`、`identity-regression.json` 与身份弹层前后截图。

该浏览器模块不计入 Vitest 单测总数。现有 Vitest 为 Node 环境，无 DOM 测试依赖，因此额外用现有 React 服务端渲染验证初始按钮的名称、ARIA 属性及无悬空目标；交互由上述真实浏览器自动化补足，没有新增依赖。

## 3. 修改文件与独立提交

| 缺陷 | 文件 | 提交 SHA |
| --- | --- | --- |
| P3-01 | `frontend/src/styles/global.css` | `f03a9e764b6858208c160f488083ec78f6c89f61` |
| P3-02 | `frontend/src/components/doctor/home/BusinessEntryPanel.tsx`、`frontend/src/data/doctorHomeDemo.ts`、`frontend/src/styles/doctor-home.css`、`frontend/tests/doctorHomeModel.test.ts` | `70d5ad82d810e6fa3f4879e2e412ea4f2a7c8988` |
| P3-03 | `frontend/src/components/doctor/WorkspaceTopbar.tsx`、`frontend/tests/workspaceTopbar.test.ts`、`frontend/tests/browser/doctorIdentityRegression.mjs` | `23c2bdfba98e516390582d353cdc171dbbe43766` |

文档主提交 `d087e5f` 包含本报告及新证据目录。随后仅规范类型检查日志的尾部空白，并补记最终核验：原产物清单 SHA256 差异数为 0；修复工作区干净；全部增量 `git diff fc03fb8 HEAD --check` 通过。未改写任何提交。

## 4. 自动化检查

工作目录为新 worktree 的 `frontend`。实际命令与退出码：

| 命令 | 退出码 | 结果/证据 |
| --- | --- | --- |
| `npm run typecheck` | 0 | 无类型错误，`typecheck.txt` |
| `npm test -- --reporter=json --outputFile=.impeccable/acceptance-fe-round01-final-fix/unit-tests.json` | 0 | 11 文件、143 总数、143 通过、0 失败、0 跳过，`unit-tests.json`、`test-summary.json` |
| `npm run build` | 0 | 生产构建成功，`build.txt` |
| `git diff --check` | 0 | 无补丁空白错误 |

退出码原始记录见 `exit-codes.json`。较历史 141 项增加 2 项：业务入口开放状态/路由映射测试、顶栏收起状态服务端渲染测试；没有删除或放宽既有测试。现有多级撤销、连续重做、批量事务恢复、新操作清空重做历史及医学状态保护测试仍通过。

## 5. 五档视口与关键流程

| 视口 | 首页 | 实际医生工作台 | 工作人员登录 | 患者登录 | 根 scrollWidth/clientWidth |
| --- | --- | --- | --- | --- | --- |
| 320 | PASS | PASS | PASS | PASS | 四页均 310/310 |
| 390 | PASS | PASS | PASS | PASS | 四页均 380/380 |
| 768 | PASS | PASS | PASS | PASS | 四页均 758/758 |
| 1024 | PASS | PASS | PASS | PASS | 四页均 1014/1014 |
| 1440 | PASS | PASS | PASS | PASS | 四页均 1430/1430 |

20 组页面布局数据均未发现水平越界控件。320px 医生导航抽屉正常打开，登录输入框可填并提交。检查了 320/1440 全页截图及 320px 业务入口局部上下文，没有观察到新的重叠或重要内容裁切；窄屏标题会自然换行。

FE-01：依次点击核心业务、AI 技术、科研创新、关于我们、平台概览，均到对应 hash；键盘 PageDown 可滚动，浏览器后退/前进保持正确页面 hash。FE-02：实际推进一项待办、撤销、重做，状态播报正常。更深历史边界由完整单元测试覆盖。FE-03：工作台统计、待办、业务入口和窄屏抽屉保持可用，筛查端到端流程见上。

FE-04：首页模型 canvas 实测 619×415、旋转按钮可用并成功点击；`home-model-after.png` 保存其上下文。FE-05：医生插画 900×985、患者插画 900×822，均加载完整；320px 工作人员错误密码显示失败提示，公开演示账号正确密码进入医生工作台；患者账号正确密码进入首次资料确认，再确认进入患者工作台。见 `smoke.json`、`login-regression.json`、`login-images.json`。

## 6. Console、资源与执行过程说明

最终稳定预览会话的 Console error/warn 为空，见 `console.json`。对四页、生产打包资源、模型与登录图片执行 116 个 HTTP HEAD 请求，全部 200，见 `network-head.json`；这是资源可访问性检查，不等同于完整网络性能追踪。

测试过程中一次浏览器导航正逢构建临时重写 `dist` 而失败；构建结束后使用新预览标签重新完成布局及功能验证。该工具执行过程问题未作为产品缺陷或通过证据使用。首次新标签未登录时工作台会按既有逻辑跳转登录，最终矩阵已替换为确认医生工作台标题与 URL 后的真实数据。患者首次登录需资料确认，已按实际流程完成。

## 7. 截图与复验入口

- 修复前历史截图：`before/home-320.png`、`before/doctor-workspace-320.png`、`before/staff-login-320.png`、`before/patient-login-320.png`，以及 `before/business-entry-screening-caption-1440-full.png`。
- 修复后四页：`home-320.png`、`doctor-workspace-320.png`、`staff-login-320.png`、`patient-login-320.png`；对应 `*-1440.png` 为桌面全页。
- 入口对比：`business-entry-after-320.png`、`business-entry-after-1440.png`。
- 身份交互：`identity-before-390.png`、`identity-closed-after-390.png`、`identity-open-after-390.png`。ARIA 差异以 JSON 和自动化断言为准，截图本身不能证明属性有效。
- 筛查及模型：`screening-list.png`、`screening-detail.png`、`screening-new-saved.png`、`home-model-after.png`。

## 8. 限制与交付结论

本次检查范围内未发现新增产品问题。仍为前端 Mock，没有连接真实认证、后端、数据库或 AI 模型；没有改动依赖、认证逻辑、医学审核冻结状态或业务状态机。演示内存数据刷新后恢复是既有设计。

生产构建仍有既有大 chunk 提示（入口约 565kB，Three.js 约 719kB），未为本轮三个 P3 扩展优化范围。**未运行 axe，未进行真实读屏器测试**；本轮浏览器检查为本机 Chromium/IAB，不能替代其他浏览器和真实移动设备验收。导航此次为关键流程烟测，未重做原独立验收全部覆盖项目。

最终：**P3-01 PASS；P3-02 PASS；P3-03 PASS。** 据本次代码修复及复验证据，建议第一轮前端整改通过修复后复验；正式最终通过、PR 与定版仍由 ChatGPT 前端维护专项复验及项目总控决定。本轮完成后停止，不推送、不建 PR、不合并。
