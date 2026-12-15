# 口腔智护 ORAL-FE-ROUND-01 第一批交付报告：交互可靠性整改

日期：2026-11-09（Asia/Taipei）
范围：FE-01 首页导航定位与跳转异常（P0）、FE-02 医生工作台多级撤销与重做（P1）
执行：Codex，独立 worktree 与分支
上游：《口腔智护 第一轮前端整改任务单 ORAL-FE-ROUND-01 V1.0》与《ORAL-FE-ROUND-01-BATCH-01：交互可靠性整改 · Codex 执行提示词》

## 1. 本次修改目的

- FE-01：修复首页顶部导航点击后栏目高亮与实际位置不一致、手动滚动时高亮跳过栏目、浏览器前进/后退与直接访问锚点时高亮错误，以及各区块锚点偏移量不一致（`#overview` 96px、其余区块 176px）的问题。
- FE-02：把医生工作台「只保留最近一次可撤销操作」升级为至少 10 级的撤销栈 + 连续重做，支持批量事务整体撤销/重做，新操作清空重做栈，按钮在无操作时禁用而非消失。

## 2. 基线与环境

- 仓库：GoldenSeed-OralCancer-AI；基线分支 `develop` = `e9fe455`（与 `origin/develop` 一致）。
- 工作 worktree：`D:/Project/AI-ocancer/GoldenSeed-OralCancer-AI-fe-round01-batch01`，分支 `feature/fe-round01-batch01-interaction-reliability`，父提交 `e9fe455`。
- 主工作区（`codex/oralcare-frontend-v1`，落后 develop 7 个提交）未切换分支、未改动，其中未跟踪的 `docs/doctor-workspace-batch1-compatibility-audit.md` 保持原样。
- 环境：Node v24.18.0、npm 11.16.0、git 2.45.1.windows.1；React 19.3.1、react-router-dom 7.18.5、TypeScript 5.9.3、Vite 7.3.7、Vitest 4.1.12。
- 仓库无 AGENTS.md（任务单 5.1 第 2 条要求读取，实际不存在，已如实记录）；规范来源为 `CONTRIBUTING.md`、`.github/PULL_REQUEST_TEMPLATE.md`、`frontend/PRODUCT.md`、`frontend/DESIGN.md`、`frontend/QA.md`、`frontend/ASSETS.md`、`docs/collaboration-protocol.md`。
- 基线检查（改动前，在新 worktree 内）：类型检查退出码 0；`npm test` 9 个文件 / 108 项通过；生产打包退出码 0（three chunk 719.41 kB、gzip 188.42 kB 的体积警告为既有现象）。

## 3. 修改文件清单

FE-01：

- 新增 `frontend/src/services/portalNavModel.ts`：当前栏目判定的纯函数（不读 DOM，可单测）。
- 修改 `frontend/src/components/Layout.tsx`：`Header` 高亮机制、`aria-current` 语义、`PageEffects` 依赖。
- 修改 `frontend/src/styles/global.css`：锚点偏移单一来源、移除 `.section` 的叠加偏移。
- 新增 `frontend/tests/portalNavModel.test.ts`：16 项。

FE-02：

- 修改 `frontend/src/services/doctorHomeModel.ts`：新增操作历史栈（撤销/重做/批量事务）与播报文案。
- 修改 `frontend/src/components/doctor/DoctorHome.tsx`：以 `TaskHistory` 取代单条 `undoEntry`。
- 修改 `frontend/src/components/doctor/home/DoctorTaskPanel.tsx`：撤销/重做常驻并禁用、title 与 aria-label 描述。
- 修改 `frontend/src/styles/doctor-home.css`：撤销/重做按钮组与禁用态样式。
- 修改 `frontend/src/data/doctorHomeDemo.ts`：两处行为说明文案。
- 修改 `frontend/tests/doctorHomeModel.test.ts`：新增 17 项，改动 1 处用例标题与注释。

交付材料：

- 新增 `frontend/.impeccable/review-fe-round01-batch01/`：12 张修改前后截图。
- 新增 `docs/口腔智护-FE-ROUND-01-BATCH-01-交付报告.md`（本文件）。
- 新增 `docs/口腔智护-ORAL-FE-ROUND-01-BATCH-01-Codex执行提示词.md`（本批执行规范，随交付入库）。

## 4. 修改内容说明

### 4.1 FE-01：实测结论与方案

任务单列出的六条疑点，实测结论如下（1440×900，区块顶部 85/779/1691/2475/2927，文档高 3800）：

1. **双重滚动竞争：未复现。** SPA 内 hash 变化不会触发浏览器原生锚点滚动，`PageEffects` 的 `scrollIntoView` 是唯一滚动来源；落点在所有点击场景下都正确。未做无谓修改。
2. **偏移量不一致：复现。** `html { scroll-padding-top: 96px }` 与 `.section { scroll-margin-top: 80px }` 叠加，`.section` 区块落点为 176px，`#overview` 为 96px；粘性头部实际高 85px，导致区块标题与头部之间空出约 91px。已改为单一来源：`:root { --site-header-height }` 驱动头部高度与 `scroll-padding-top: calc(var(--site-header-height) + 16px)`，并删除 `.section` 的 `scroll-margin-top`。现在所有区块落点统一为头部下方 16px。
3. **高亮误判：复现，且是本轮主要缺陷。** 旧实现用 IntersectionObserver 在 `isIntersecting` 条目中取最大 `intersectionRatio`，而阈值 `[0, .2, .5]` 只在跨越阈值时回调：点击「核心业务」停稳后高亮是「平台概览」，点「AI 技术」高亮「核心业务」，逐项滞后；手动滚到 2600 时整段跳过「科研创新」直接高亮「关于我们」；Forward 三次与直开 `/#research` 的高亮全部错误。已改为按滚动位置直接判定（`portalNavModel.pickCurrentSectionId`）：取「顶部已越过判定线的最后一个区块」，滚到文档底部取最后一个区块（收尾区块无 id），判定线 = scrollY + 头部高度 + 48px 余量。余量必须明显大于锚点余量 16px，否则字体加载造成的十几像素漂移就能把锚点落点判给上一个栏目（实测复现过一次，故定为 48px 并有单测约束 ≥24px 余量）。
4. **连续点击定位竞争：未复现。** 快速连点与来回连点六次，最终落点都等于最后一次点击的目标。保留现状，仅修正高亮。
5. **跨页语义混用：确认存在并已理顺。** 首页内为锚点跳转（`aria-current="location"`），其余页面为路由跳转（`aria-current="page"`）；从 `/platform`、`/technology`、`/care/screening`、`/credits` 点击五个导航项的行为均已实测可预测。
6. **浏览器历史：位置一直正确，高亮一直错误。** Back×3 / Forward×3 / 直开 `/#research` / 在 `/#care` 刷新，位置全部正确，高亮在修复前仅 Back 到顶部与刷新两种情况正确；修复后 6/6 + 直开 + 刷新全部正确。另修复一个相关缺陷：重复点击当前所在导航项时 `pathname` 与 `hash` 都不变，旧实现不会重新定位（手动滚开后点同一项毫无反应）；现在把 history `key` 纳入 `PageEffects` 与抽屉关闭的依赖，重复点击会重新定位并关闭抽屉。

实现取向：几何信息（区块顶部、文档高度、头部高度）只在挂载、`resize`、`load` 与 `ResizeObserver` 通知时测量；滚动回调只读 `window.scrollY`，不读布局。中途曾试过用 rAF 排队节流，但「有待处理 rAF」的标志位一旦有一帧未执行就会永久卡住高亮（实测复现），且几何缓存后 `update` 已无布局读取，浏览器本身就把 scroll 事件对齐到帧，因此最终不加这层节流。

### 4.2 FE-02：历史栈设计

- `TaskHistory = { statuses, past, future }`，栈按「最旧在前」存放，栈顶在数组末尾；`HISTORY_LIMIT = 10`，超出丢弃最旧记录。
- 一条 `HistoryEntry` 可含多条 `UndoEntry` 变更，批量事务整体进出历史：`replayForward` / `replayBackward` 逐条校验前置状态，任一不符整批返回 null，不产生半批状态。
- `commitEntry` 提交即清空 `future`（新操作清空重做历史）；`advanceTask` 仍只允许 `待处理 → 处理中 → 已处理（演示）`，状态机方向未变。
- 「恢复演示数据」改为一条 `kind: 'reset'` 的批量事务（把所有与初始演示状态不同的任务打包），一次撤销恢复整批；无差异时返回 null，不产生空记录。
- 撤销/重做按钮常驻渲染并 `disabled`，不再条件渲染消失；`title` 与 `aria-label` 写明下一步会动到什么（单条为任务标题，批量为「恢复演示数据（N 项）」）；操作结果仍走原有常驻 `aria-live="polite"` 区域，不弹模态框。
- 防连点：组件用 ref 镜像最新历史，连点时后一次计算基于前一次结果，不依赖尚未发生的重渲染。
- 历史只存在于 React 状态，未引入任何本地存储；刷新即回到初始演示值（已实测）。
- 患者中心的批量分配/批量改状态未接入本历史栈（走 `patientStore`，属范围外），见第 12 节。

## 5. 测试执行结果

- 类型检查：`tsc -p tsconfig.json --incremental false --pretty false`，退出码 0。
- 单元测试：`npm test`，10 个文件 / 141 项通过（基线 9 个文件 / 108 项，新增 33 项）。
  - `tests/portalNavModel.test.ts` 16 项：导航标识一致性、判定线余量约束、字体漂移 ±12px 下锚点落点不变、逐区块落点高亮自己、手动滚动逐段与边界、底部特例、传入顺序无关、未知 id 忽略、空输入返回 null、移动端头部高度、高亮单调不回跳。
  - `tests/doctorHomeModel.test.ts` 新增 17 项：初始空栈、至少连续撤销 10 步且第 11 步不可用、最旧记录被丢弃的语义、连续重做对称、部分撤销后重做、新操作清空重做栈、批量事务一次撤销/重做整批、无差异不产生空记录、事务原子性、空变更集、未知任务拒绝、终态不可再推进、不可变性、统计随撤销/重做同步、播报与描述内容、栈空描述为 null、重做栈有界；另在医学边界分组新增 1 项：多级撤销/重做/批量事务都不改变医学审核状态。
- 既有断言改动：仅 `doctorHomeModel.test.ts` 中一条用例的标题与注释（原「撤销恢复上一步状态，且只保留最近一次」改为描述原语行为「undoStatusChange 只还原传入的那一条变更」），因为该断言验证的是原语而非产品策略；断言本身未放宽，覆盖面未删除。
- 生产构建：`npm run build`（`tsc -b && vite build`）退出码 0；three chunk 体积警告为既有现象，未消除也未当作失败。

## 6. 浏览器回归结果

最终证据取自 `vite preview`（生产构建，端口 4173），1440×900 为主，另测 1024/768/320。

FE-01 A 连续导航：5 个导航项依次点击，落点 678/1590/2374/2826/0 且高亮均为自身；快速连点 5 项（间隔 120ms）与来回连点 6 项（间隔 130ms）最终都停在最后一次点击的目标；手动滚到 2600 后再点「核心业务」会重新定位到 678（修复前无反应）。全部通过。

FE-01 B 手动滚动：17 个位置（含上下两个方向、区块交界与文档底部）高亮全部正确，其中 2400→科研创新、1200→核心业务、200→平台概览 三项在修复前错误；滚动停止后无回跳。全部通过。

FE-01 C 浏览器历史：点击 3 项后 Back×3、Forward×3，每次位置与高亮都对应正确历史条目（修复前 Forward 三项高亮全错）；直开 `/#research` 与在 `/#care` 刷新均定位与高亮正确。全部通过。

FE-01 D 既有功能：从 `/platform`、`/technology`、`/care/screening`、`/credits` 点击导航项行为可预测，路由跳转 `aria-current="page"`、锚点跳转 `aria-current="location"`；768/320 下抽屉打开后点击导航项会关闭抽屉并正确定位；skip-link、页脚、登录入口未受影响；首页与工作台 Console 无 error/warning。全部通过。

FE-02：初始状态撤销/重做均存在且禁用；连续推进 5 次后连续撤销 5 次、再连续重做 5 次，每一步播报都准确描述任务与恢复到的状态，栈空时对应按钮禁用；撤销 2 次后执行新推进，重做立即禁用；连点撤销 12 次无重复执行与状态错乱；全部待办处理完后经筛选空状态触发「恢复演示数据」，一次撤销即恢复整批 14 项；刷新后状态与历史回到初始演示值。全部通过。

环境说明：内嵌浏览器在后台标签页时会节流 rAF 与平滑滚动，早期开发服务器会话中曾出现高亮更新延迟与开发服务器中断，均与代码无关；最终回归改在生产构建上执行，稳定窗口 ≥600ms。

## 7. 修改前后截图

目录：`frontend/.impeccable/review-fe-round01-batch01/`

- `fe01-home-nav-before-1440.png` / `fe01-home-nav-after-1440.png`：`/#care` 落点对比（修复前高亮停在「平台概览」且标题上方空出约 91px；修复后高亮「核心业务」、留白收紧）。
- `fe01-home-nav-before-1024/768/320.png` 与对应 after：同场景三档宽度。
- `fe01-nav-highlight-manualscroll-before-1440.png` / after：手动滚到 2600 时的高亮对比。
- `fe01-nav-highlight-bottom-before-1440.png` / after：文档底部高亮对比。
- `fe02-doctor-home-before-1440/768/320.png` 与对应 after：工作台反馈区对比。
- `fe02-single-undo-before-1440.png`、`fe02-undo-hidden-before-1440.png`：修复前只有「撤销上一步」、撤销到底后按钮从 DOM 消失。
- `fe02-undo-redo-enabled-after-1440.png`、`fe02-undo-redo-disabled-after-1440.png`：修复后撤销/重做的可用态与禁用态。

## 8. 已知问题及未完成事项

1. 320px 宽度下存在 10px 横向溢出：`body { min-width: 320px }` 与 10px 经典滚动条叠加（`scrollWidth` 320 / `clientWidth` 310）。该现象在基线即存在，与本次改动无关，未在本批修改（属全局样式与布局议题）。
2. `prefers-reduced-motion` 未做浏览器级实测；定位判定不依赖动画，单测已覆盖 instant 滚动路径，CSS 规则保持原样。
3. 读屏器未实测；`aria-live` 区域与按钮 `aria-label` 为静态实现，播报文案有单测覆盖。
4. 撤销/重做未提供键盘快捷键（任务单未要求，且会与浏览器/输入框行为冲突）。
5. FE-03、FE-04、FE-05 未实施，也未为它们预留结构性改动。

## 9. Git 分支与提交信息

- 分支：`feature/fe-round01-batch01-interaction-reliability`（自 `origin/develop` = `e9fe455` 创建）。
- 提交：FE-01 与 FE-02 分开提交，交付材料单独提交；提交 SHA 见 `git log`。
- 未推送、未创建 PR、未合并，等待总控决定。

## 10. 是否存在范围外修改

无。未触碰 `backend/`、`modules/`、`ai_models/`、`scripts/`、根 `tests/`、数据库与 AI 模型；未改 `package.json` / `package-lock.json`（无新依赖）；未改 `.gitignore`；未触碰其他 worktree 与主工作区未跟踪文件；未实施 FE-03/04/05。新增文件均不在 `.gitignore` 的忽略范围内（`git check-ignore -v` 已验证）。

## 11. 待总控确认事项

1. 患者中心的批量分配/批量改状态是否纳入本撤销历史（默认不纳入，跨模块且走 `patientStore`）。
2. 320px 的 10px 横向溢出是否在后续批次处理。
3. 是否推送分支并创建以 `develop` 为目标分支的 PR。
