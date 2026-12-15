$stop-that-shit change -- 实施 ORAL-FE-ROUND-01 第一批（FE-01 + FE-02）前端交互可靠性整改；仅前端 Mock，不改后端、数据库与 AI 模型。

# ORAL-FE-ROUND-01-BATCH-01：交互可靠性整改

**执行平台：** Codex
**任务性质：** 前端缺陷修复与交互可靠性整改（`change` 模式）
**授权范围：** 仅 FE-01 + FE-02
**基线分支：** `develop`
**提示词版本：** V1.0 / 2026-11-08（Asia/Taipei）
**上游文档：** 《口腔智护 第一轮前端整改任务单 ORAL-FE-ROUND-01 V1.0》

> 首行是 Stop That Shit 指令，请原样保留在你自己的执行上下文里：完成任务本身，不做投机性加固，不扩大范围。

---

## 0. 授权边界（先读这一节）

### 0.1 本次已授权

- **FE-01**：首页导航定位与跳转异常（P0）。
- **FE-02**：医生工作台多级撤销与重做机制（P1）。

### 0.2 本次明确未授权

- **FE-03**（工作台空间与布局）、**FE-04**（首页三维牙颌模型）、**FE-05**（医生/患者登录页插画）**一律不得实施**，不得「顺手优化」、不得预留下一步的结构性改动、不得为了让 FE-01/FE-02 更好看而调整它们的视觉。
- 第二批、第三批的任何设计决策都不属于本批交付物。

### 0.3 技术边界

**允许：** React 组件与页面布局调整、CSS 与设计 Token 调整、前端交互逻辑优化、前端 Mock 状态管理调整、前端单元与回归测试。

**禁止（未经总控书面批准）：**

- 修改后端接口、`backend/`、`modules/`、`ai_models/`、`scripts/`、根 `tests/` 的任何内容。
- 修改数据库结构或接入真实医疗数据。
- 改动 AI 模型与推理流程。
- 改变已确定的核心业务流程（含待办任务 `待处理 → 处理中 → 已处理（演示）` 状态机方向）。
- 大规模重写前端架构、替换渲染框架、调整路由结构。
- 引入任何新的 npm 依赖（`dependencies` 与 `devDependencies` 都不得变动）。
- 以修改全局样式的方式解决局部问题。
- 把演示数据改造成真实医疗业务数据，或虚构临床结果、模型成果、认证接入。
- 提交患者隐私、未授权医学数据、密钥、大型模型权重。

### 0.4 Git 权限

- **允许：** 在为本批新建的独立分支上做本地提交。
- **禁止：** `git push`、创建 PR、合并到 `develop` 或 `main`、删除或修复任何既有 worktree、`git reset --hard`、`git checkout -- <file>`、`git clean`。
- 交付后停下来，把是否推送与开 PR 的决定交回总控。

---

## 1. 已核实基线事实（2026-11-08 实测，执行时必须重新核实）

以下是制定本提示词时在真实仓库中读到的事实，用来帮你快速定位，**不是让你跳过第 2 节的检查**。若重新核实时发现任何一项不一致，以你实测结果为准，并在报告中写明差异。

| 项 | 实测值 |
|---|---|
| 仓库根 | `D:\Project\Chat GPT\AI+Cancer\GoldenSeed-OralCancer-AI` |
| 远端 | `origin` = `https://github.com/WuLuoshe/GoldenSeed-OralCancer-AI.git` |
| 集成分支 | `develop` = `e9fe455`（与 `origin/develop` 一致） |
| 主工作区当前分支 | `codex/oralcare-frontend-v1` = `caa65a4`，**落后 develop 7 个提交**，其中不含医生工作台 |
| 主工作区未提交内容 | 1 个未跟踪文件：`docs/doctor-workspace-batch1-compatibility-audit.md` |
| 已注册 worktree | 主工作区 + `D:/Project/AI-ocancer/` 下 8 个（agent-b、batch1、batch3、batch4、pr2~pr5-merge-verify） |
| 环境 | Node v24.18.0、npm 11.16.0、git 2.45.1.windows.1、gh 2.97.0 |
| 前端技术栈 | React 19、react-router-dom 7、TypeScript 5.9（`strict` + `noUnusedLocals` + `noUnusedParameters` + `verbatimModuleSyntax`）、Vite 7、Vitest 4、three 0.181、@phosphor-icons/react 2.1.10 |
| 前端脚本 | `dev` / `build`（`tsc -b && vite build`）/ `preview` / `test`（`vitest run`）/ `typecheck`（`tsc -b --pretty false`） |
| Vitest 环境 | `frontend/vite.config.ts` 无 `test` 配置块 → 默认 `node` 环境；**未安装** jsdom / happy-dom / @testing-library / playwright |
| 现有测试 | develop 上 `frontend/tests/` 共 9 个文件，均为纯函数测试 |
| 仓库内 AGENTS.md | **不存在**（任务单 5.1 第 2 条要求读取，须如实记录「仓库无 AGENTS.md」，不得凭空假定其内容） |
| 截图证据惯例 | `frontend/.impeccable/` 已被 Git 跟踪（develop 上 34 个文件，含 jpg），如 `review-round2-auth/` |

### 1.1 一个会让你丢文件的陷阱（务必注意）

仓库根 `.gitignore` 第 73 行起：

```gitignore
!/frontend/src/data/
/frontend/src/data/*
!/frontend/src/data/content.ts
!/frontend/src/data/demoProfile.ts
```

已跟踪的 `doctorHomeDemo.ts`、`doctorNav.ts`、`patientsDemo.ts`、`screeningDemo.ts` 不受影响，但**你在 `frontend/src/data/` 下新建的任何文件都会被静默忽略**（实测 `git check-ignore -v frontend/src/data/undoHistory.ts` 命中该规则）。

因此：本批新增模块一律放在 `frontend/src/services/`（纯逻辑）或 `frontend/src/components/doctor/home/`（组件）。若确有理由必须新增 data 文件，先运行 `git check-ignore -v <path>` 确认，并在报告中说明，**不要擅自修改 `.gitignore`**。

每次提交后都要用 `git show --stat HEAD` 核对「打算提交的文件」与「实际提交的文件」完全一致。

---

## 2. 阶段 0：执行前检查（不可跳过，全部产出写进报告）

> 任务单 5.1 明确要求：不得根据旧截图或历史提交自行假定当前代码结构。

### 2.1 工作区与基线核实

在仓库根执行并记录输出：

```powershell
git fetch origin --prune
git rev-parse origin/develop
git log --oneline -8 origin/develop
git worktree list --porcelain
git status --short --branch
git status --short --ignored -- frontend/src/data
```

必须确认：

1. `origin/develop` 的实际 SHA，以及它是否仍等于 `e9fe455`。若已前进，以最新 `origin/develop` 为基线，并核对 FE-01/FE-02 涉及文件是否被改动过。
2. 主工作区停在 `codex/oralcare-frontend-v1`，有 1 个未跟踪的审计文档。**严禁覆盖、清理、移动或提交它**，也不要切换主工作区的分支。
3. 其余 8 个 worktree 的分支与 HEAD；**不得进入、修改或清理它们**。
4. `frontend/` 下是否存在未提交改动。有则停下报告，不得强行继续。

### 2.2 规范与设计文档阅读（读完再动手）

仓库无 AGENTS.md，改为阅读并在报告中逐份确认已读：

- `CONTRIBUTING.md`（分支与合并规范、提交要求、数据安全）
- `.github/PULL_REQUEST_TEMPLATE.md`（PR 六段式结构，交付报告需与之对齐）
- `README.md`（monorepo 目录用途）
- `docs/collaboration-protocol.md`
- `frontend/PRODUCT.md`、`frontend/DESIGN.md`、`frontend/QA.md`、`frontend/ASSETS.md`、`frontend/README.md`
- `frontend/.impeccable/surfaces/portal.md`、`frontend/.impeccable/config.json`、`frontend/.impeccable/design.json`
- `docs/doctor-workspace-batch1-compatibility-audit.md`（含已验证的安全命令写法）

### 2.3 代码基线阅读（FE-01）

- `frontend/src/components/Layout.tsx`：`Header`、`PageEffects`、`Footer`、`Layout`
- `frontend/src/pages/Home.tsx`：五个 `section` 的 `id` 与 class
- `frontend/src/data/content.ts`：`navigation`、`careModules`
- `frontend/src/styles/global.css`：`html`、`.site-header`、`.section`、`.skip-link`、`prefers-reduced-motion`
- `frontend/src/styles/portal-round2.css`、`frontend/src/styles/pages.css`：导航与区块相关规则
- `frontend/src/components/AuthPageEffects.tsx`、`frontend/src/services/authRoutes.ts`：确认登录侧标题与焦点机制，避免相互干扰

### 2.4 代码基线阅读（FE-02）

- `frontend/src/services/doctorHomeModel.ts`：`UndoEntry`、`applyStatusChange`、`undoStatusChange`、`nextDemoStatus`、`resetTaskStatuses`、`initialTaskStatuses`、`announceUndo`、`computeStats`、`computeSummary`、`visibleTasks`
- `frontend/src/components/doctor/DoctorHome.tsx`：`statuses` / `undoEntry` / `announcement` 状态与 `advance` / `undo` / `reset` 回调
- `frontend/src/components/doctor/home/DoctorTaskPanel.tsx`：`undoAvailable`、`onUndo`、`onReset`、`aria-live` 反馈区
- `frontend/src/components/doctor/home/DoctorTaskItem.tsx`、`DoctorStats.tsx`
- `frontend/src/data/doctorHomeDemo.ts`：`meaningLayers[].behaviour`、`taskPanelNotice`、冻结的医学审核常量
- `frontend/src/styles/doctor-home.css`：`.dw-home__feedback`、`.dw-home__undo` 及移动端断点
- `frontend/tests/doctorHomeModel.test.ts`：现有撤销相关断言

### 2.5 建立独立工作区

沿用仓库既有的 worktree 惯例，**不要动主工作区**：

```powershell
cd "D:\Project\Chat GPT\AI+Cancer\GoldenSeed-OralCancer-AI"
git worktree add -b feature/fe-round01-batch01-interaction-reliability `
  "D:/Project/AI-ocancer/GoldenSeed-OralCancer-AI-fe-round01-batch01" origin/develop
cd "D:/Project/AI-ocancer/GoldenSeed-OralCancer-AI-fe-round01-batch01/frontend"
npm ci
```

分支名符合 CONTRIBUTING 的 `feature/*` 规范；父提交必须是 `origin/develop`。若 `npm ci` 失败，停下报告，不要改用 `npm install` 悄悄改动 lockfile。

### 2.6 记录基线（改代码之前）

在新 worktree 的 `frontend/` 下执行，三条命令的完整输出与退出码都要留档：

```powershell
.\node_modules\.bin\tsc.cmd -p tsconfig.json --incremental false --pretty false
npm test
.\node_modules\.bin\vite.cmd build --outDir "$env:TEMP\oralcare-fe-round01-batch01-build" --emptyOutDir false
```

说明：这样拆成两段跑，是为了在不覆盖仓库里已有的 `frontend/dist/` 与 `frontend/tsconfig.tsbuildinfo` 的前提下取得与 `npm run build` 等价的证据（该写法已在既有审计中验证通过）。如果你另外运行了 `npm run build`，需在报告中写明它覆盖了这两个被 gitignore 的构建产物。

记录基线测试通过数（预期 9 个文件全部通过），以及 three chunk >500 kB 的既有 Vite 体积警告——**这是既有现象，不是你的失败，也不要去「修掉」它**。

### 2.7 采集「修改前」截图

在**尚未修改任何源码**时启动开发服务器并采集修改前证据：

```powershell
npm run dev            # 默认 127.0.0.1:5173（strictPort）
npm run dev -- --port 5199   # 若 5173 被其他 worktree 占用
```

修改前截图清单（存入 `frontend/.impeccable/review-fe-round01-batch01/`，命名见 5.3）：

- 首页在 1440 / 1024 / 768 / 320 下点击「核心业务」后的实际落点（含顶部导航与目标区块标题，能量出偏移）。
- 首页在 1440 下滚动到页面底部时的导航高亮状态。
- 医生工作台首页在 1440 / 768 / 320 下的待办任务反馈区（展示当前只有「撤销上一步」、无重做、无历史计数）。
- 医生工作台首页执行 3 次状态推进后连点撤销的表现。

用真实浏览器实际操作采集，不要只做 HTTP 检查。同时记录修改前的 Console 是否有 error/warning。

### 2.8 阶段 0 产出

在动手改代码之前，先在报告草稿里写下：

1. 实测基线（SHA、分支、worktree、环境版本、未提交内容）。
2. 三条基线命令的结果。
3. **明确的修改范围清单**：预计改动的文件、每个文件改什么、为什么。
4. 与第 1 节「已核实事实」的任何差异。

范围清单未成形前不要开始编辑文件。

---

## 3. 阶段 1：FE-01 首页导航定位与跳转异常（P0）

### 3.1 现状代码事实（develop@e9fe455）

- `frontend/src/data/content.ts` 的 `navigation`：
  `平台概览 → id overview / path /platform`、`核心业务 → id care / path /#care`、`AI 技术 → id technology / path /technology`、`科研创新 → id research / path /research`、`关于我们 → id about / path /about`。
- `Layout.tsx` 的 `Header`：链接目标为 `to={pathname === '/' ? '/#' + item.id : item.path}`；高亮 class 与 `aria-current="page"` 由 `(pathname === '/' ? active === item.id : pathname === item.path)` 决定；`active` 来自 IntersectionObserver。
- `Layout.tsx` 的 IntersectionObserver：`rootMargin: '-80px 0px -40% 0px'`、`threshold: [0, .2, .5]`，在 `isIntersecting` 的条目中取 `intersectionRatio` 最大者的 `target.id`。
- `Layout.tsx` 的 `PageEffects`：位置变化时，有 hash 就 `requestAnimationFrame(() => document.getElementById(hash.slice(1))?.scrollIntoView())`；无 hash 就 `window.scrollTo(0, 0)` 并 `focus` 到 `main`。另有 `useEffect(() => setOpen(false), [pathname, hash])` 关闭移动抽屉。
- `Home.tsx` 的区块：`#overview`（class 为 `hero container`，**不是** `.section`）、`#care`（`.section care-section`）、`#technology`（`.section`）、`#research`（`.section research-section`）、`#about`（`.section`），最后还有一个 **没有 id** 的 `.closing-section`。
- `global.css`：`html { scroll-behavior: smooth; scroll-padding-top: 96px; }`（第 2 行）、`.site-header { position: sticky; top: 0; height: 85px; }`（第 44 行）、`.section { padding: 88px 0; scroll-margin-top: 80px; }`（第 60 行）、`prefers-reduced-motion` 下 `scroll-behavior: auto`（第 84 行）。

### 3.2 需要在浏览器中确认的疑点（是假设，不是结论）

逐条实测确认后再改，**不得凭这份清单直接下手**：

1. **双重滚动竞争**：改变 hash 时浏览器原生锚点滚动与 `PageEffects` 里的 `scrollIntoView()` 同时发生，两者叠加或被互相打断，落点不可预测。
2. **偏移量不一致**：`scroll-padding-top: 96px`（作用于滚动容器）与 `.section` 的 `scroll-margin-top: 80px` 可能叠加，使 `.section` 类区块的有效留白约 176px，而 `#overview`（非 `.section`）只有约 96px；粘性头部实际高 85px。请**实测**每个区块落点与头部底边的距离并记录数值。
3. **高亮误判**：以「最大 intersectionRatio」选中当前区块，在平滑滚动过程中会被中途经过的区块抢走；滚到页面底部时 `.closing-section` 无 id、`#about` 较矮，可能出现无区块命中而高亮停滞在旧值。
4. **连续点击**：上一次平滑滚动未结束就点下一个导航项，动画被打断后停在中途。
5. **跨页语义混用**：在非首页路由上，`平台概览` 指向路由 `/platform`，而 `核心业务` 指向锚点 `/#care`；同页锚点使用 `aria-current="page"` 的语义是否恰当需要判断。
6. **浏览器历史**：连续锚点跳转产生多条历史条目，Back/Forward 时位置与高亮是否与历史条目一致；直接访问 `/#research` 或在该地址刷新时定位是否正确（此时元素可能尚未完成布局/字体加载）。

把每条疑点的实测结论（复现 / 未复现 / 部分复现，附证据）写进报告。**未复现的不要去「修」。**

### 3.3 必须达成的整改要求

对应任务单 FE-01 的 8 条具体要求：

1. 核对导航项与内容区块的映射关系，为每个导航目标设置唯一、稳定的定位标识。
2. 修复点击后定位错误，落点必须可预测：目标区块标题紧贴粘性头部下方，留白一致，不被遮挡。
3. 正确处理固定/粘性顶部导航造成的滚动偏移，且**各区块偏移量必须一致**。
4. 用 IntersectionObserver 或等效机制同步当前栏目高亮，滚动停止后高亮必须等于视口实际内容；滚动过程中不得抖动或回跳。
5. 明确区分「页面内锚点跳转」与「独立页面路由跳转」，两者行为都要可预测；不要改变现有五个导航项的名称与产品信息架构。
6. 支持连续点击不同导航项，不出现定位竞争；最后一次点击必须胜出。
7. 正确处理浏览器前进、后退，以及直接访问锚点地址与在锚点地址刷新。
8. 滚动动画必须尊重 `prefers-reduced-motion`，且降低动效时定位依然准确。

实现取向（Stop Ladder 第 2 步：先用直接方案）：

- 优先复用现有机制：统一 CSS 偏移（`scroll-padding-top` / `scroll-margin-top` 二选一，不要两处叠加）、由单一入口负责滚动、去掉与之竞争的那一次滚动。
- 高亮判定改成对滚动过程稳健的规则（例如取「顶部边缘已进入视口阈值的最后一个区块」，并保留页面底部特例），而不是简单取最大 ratio。
- 若需要新的纯函数（如偏移计算、当前区块判定），抽到可被 Vitest 直接测试的位置并加单测——**注意当前是 node 环境，没有 DOM**，纯函数不要依赖 `window`/`document`。
- 不得引入滚动库、smooth-scroll polyfill 或任何新依赖。

### 3.4 FE-01 回归测试（含总控额外要求）

必须在真实浏览器中逐条实操并留证据（截图或录屏 + 文字结论）。**总控额外指定的三类回归为重点，一条都不能省。**

**A. 连续导航**

1. 依次点击 5 个导航项，每次等滚动完全结束再点下一个：每次落点与高亮都正确。
2. 快速连点（不等上一次结束）5 个导航项：最终位置必须等于最后一次点击的目标，高亮与之一致，无中途卡死。
3. 在同两个导航项之间来回连点 6 次：无抖动、无错位、无高亮残留。

**B. 手动滚动**

1. 用滚轮从页首缓慢滚到页尾：高亮按 `平台概览 → 核心业务 → AI 技术 → 科研创新 → 关于我们` 顺序推进，不回跳、不闪烁。
2. 直接拖动滚动条快速跳到页面中部与底部：高亮在滚动停止后正确，页面底部不得停留在过时的高亮上。
3. 手动滚动到两个区块交界处停留：高亮唯一且与视口主要内容一致。
4. 手动滚动后立刻点击导航项：定位准确，不受先前滚动位置影响。

**C. 浏览器历史导航**

1. 依次点击 3 个不同导航项，然后连按 Back 三次：每次位置与高亮都对应正确的历史条目。
2. 接着连按 Forward 三次：同上。
3. 直接在地址栏打开 `/#research`：定位正确、高亮正确。
4. 在 `/#care` 上刷新页面：定位正确、不被重置到页首。
5. 从 `/platform`、`/technology`、`/research`、`/about`、`/care/screening`、`/credits` 与 404 页面分别点击 5 个导航项：行为可预测、与首页锚点语义一致，返回后不产生错误落点。
6. Back 回到首页时的滚动位置与焦点不得错乱，`main` 焦点行为与既有实现保持一致。

**D. 既有功能不受影响**

1. 顶部「登录入口」按钮与 `/login`、`/staff/login`、`/patient/login` 全部正常。
2. 「跳到主要内容」skip-link 仍可用。
3. 移动端抽屉（320 / 768）：打开抽屉点击导航项后抽屉关闭、定位正确、焦点处理正常，Esc 行为不回退。
4. 页脚「返回顶部」与各页脚链接仍正常。
5. 登录流程、患者资料确认、角色访问限制、退出登录不受影响。
6. `prefers-reduced-motion` 开启时定位仍准确。
7. 1440 / 1024 / 768 / 320 四视口无横向溢出、无内容被粘性头部遮挡、无元素重叠。
8. Console 无 error / warning。

### 3.5 FE-01 明确禁止

- 不改动五个导航项的名称、顺序与产品信息架构。
- 不改动路由结构，不新增或删除页面。
- 不为「修局部偏移」而改 `global.css` 里的全局 `html`/`body`/`button`/`input` 规则的既有语义。
- 不因为 FE-04 未实施而调整三维模型区域（`MedicalVisual.tsx`）的高度或占位来迁就滚动偏移；若发现落点问题确实源于该区域，先记录并报告，不要顺手改。
- 不加滚动进度条、不加回到顶部浮动按钮等新装饰功能。

---

## 4. 阶段 2：FE-02 医生工作台多级撤销与重做（P1）

### 4.1 现状代码事实（develop@e9fe455）

- `doctorHomeModel.ts`：`UndoEntry = { taskId, from, to }`，注释明确写着「只保留一条（任务书 5.7）」；`applyStatusChange()` 返回 `{ statuses, undo }`；`undoStatusChange(statuses, undo)` 恢复单条；`nextDemoStatus()` 为 `pending → in-progress → done`，`done` 为终态返回 `null`；`announceUndo(task, restored)` 生成播报文案。
- `DoctorHome.tsx`：`const [undoEntry, setUndoEntry] = useState<UndoEntry | null>(null)`；`undo` 回调执行一次后置 `setUndoEntry(null)`；`reset` 调用 `resetTaskStatuses()` 并清空 `undoEntry`；向面板传 `undoAvailable={undoEntry !== null}`。
- `DoctorTaskPanel.tsx`：撤销按钮是 **条件渲染**（`{undoAvailable && (<button ...>撤销上一步</button>)}`），即「没有可撤销操作时按钮消失」而非禁用；**完全没有重做按钮**。反馈区为常驻 `role="status" aria-live="polite"`。
- `doctor-home.css`：`.dw-home__undo { margin-left: auto; white-space: nowrap; }`（第 167 行），移动端 `.dw-home__undo { margin-left: 0; min-height: 44px; }`（第 391 行）。
- `frontend/tests/doctorHomeModel.test.ts`：现有断言**明确要求单级撤销**，例如「撤销恢复上一步状态，且只保留最近一次」「只撤销最近一次，T01 的变更保留」，并断言 `second.undo` 的形状。
- `frontend/src/data/doctorHomeDemo.ts`：第 245 行 `behaviour` 文案为「可操作：待处理 → 处理中 → 已处理（演示）；可撤销上一步；刷新页面即恢复。」；第 250 行声明医学审核状态「不随任何操作或撤销改变」；第 27 行声明界面操作与撤销都不得修改演示数据常量。
- 医生工作台首页**当前不存在任何批量操作按钮**。患者中心的批量能力在 `frontend/src/components/doctor/patients/PatientBulkBar.tsx` + `frontend/src/pages/doctor/PatientCenterPage.tsx`（批量分配医生、批量调整管理状态，走 `patientStore`），属于第三批改动的成果，**不在 FE-02 本批范围内**。

### 4.2 必须实现的能力

1. **操作历史栈**：在 `frontend/src/services/` 下建立明确的历史机制（快照式或命令式，二选一并说明理由），每条记录具备可识别的操作信息（任务 id、标题、from/to 状态、单条或批量、时间顺序）。
2. **至少 10 级撤销**：容量以显式常量定义（如 `UNDO_HISTORY_LIMIT = 10`），超出时丢弃最旧记录。单元测试必须覆盖「连续 12 次操作后只能撤销 10 次，第 11 次不可用」。
3. **重做**：新增重做能力，撤销后可以**连续重做**直到回到最新状态。
4. **新操作清空重做历史**：撤销之后执行任何新的有效状态变更，必须清空重做栈，重做按钮随之禁用。
5. **批量事务**：历史记录的数据结构必须支持「一条记录包含多个变更」，一次撤销恢复整批、一次重做重放整批，不得出现半批状态。事务必须是原子的：任一变更非法则整条事务不生效。
6. **按钮禁用而非隐藏**：没有可撤销/可重做操作时，对应按钮保持渲染并处于 `disabled` 状态（含可辨识的禁用样式）。把现有条件渲染改为禁用态，避免布局跳动与焦点丢失。
7. **清晰反馈**：复用现有常驻 `aria-live="polite"` 区域，撤销与重做都要说明**具体撤销/重做了什么**（任务标题 + 恢复到的状态），批量事务要说明条数。不得弹模态框。
8. **防重复执行**：快速连续点击撤销/重做/推进不得重复执行或造成状态错乱。用状态机层面的正确性解决（例如基于当前栈指针计算，而不是靠计时器 debounce）；若确需节流，说明理由。键盘重复触发同样要安全。
9. **统计与列表同步**：撤销/重做后 `DoctorStats` 统计、`OverviewHeader` 摘要、任务列表可见性与筛选结果必须同步恢复。
10. **不持久化**：历史栈只存在于页面 React 状态中，刷新即恢复初始演示值。**禁止**引入 localStorage / sessionStorage 持久化，这会与现有演示文案「刷新页面即恢复」冲突。

### 4.3 范围判定（按此默认执行，并在报告中显式回报）

任务单要求「批量操作必须作为完整事务处理」，但医生工作台首页目前没有任何批量按钮。默认处理方式：

1. 历史机制**按事务能力设计**（一条记录可含 N 个变更），并为此写单元测试（构造多任务事务，验证一次撤销/重做恢复整批、原子性、与 10 级容量的交互）。
2. 首页现有的「恢复演示数据」（`reset`）是唯一的整批状态变更：把它改为**一条可撤销的批量事务**（前提是它确实只改演示处理状态）。若你判断它不应进入历史，写明理由并保持原行为。
3. **不得新增任何未被批准的批量操作 UI**（例如「一键全部标记已处理」按钮）。
4. **不得把患者中心的批量分配/批量改状态接入本历史栈**。它们走 `patientStore`，跨模块接入属于范围外改动；如发现确有必要，写进「待总控确认事项」，不要实施。
5. **不得新增反向状态迁移动作**。任务单提到的「恢复待办任务为未处理」由撤销实现，不要为此新增「退回上一步」按钮或改动 `nextDemoStatus` 的状态机方向。
6. 搜索、筛选、排序、页面滚动、统计格点击、抽屉开合等纯 UI 操作**不进入**撤销历史（与任务单一致）。

### 4.4 必须同步修改的既有资产

- `frontend/tests/doctorHomeModel.test.ts` 中所有断言「只保留最近一次撤销」的用例都会与新行为冲突。**必须有意修改它们**，并在报告中逐条列出：原断言 → 新断言 → 修改理由。不得为了让测试变绿而删除覆盖面；原有「不修改原对象」「统计同步恢复」「非法迁移不产生部分修改」等保证必须继续被覆盖。
- `frontend/src/data/doctorHomeDemo.ts` 中描述撤销行为的文案（如 `meaningLayers` 的 `behaviour`、`taskPanelNotice`）需更新为多级撤销/重做的准确描述。**不得**触碰其中冻结的医学审核常量与「不随任何操作或撤销改变」的边界声明。
- `frontend/src/styles/doctor-home.css`：为常驻的撤销/重做按钮组与禁用态补样式，移动端保持 ≥44px 命中区、不溢出、不重叠。
- 新增/修改的组件必须满足 `verbatimModuleSyntax`（type-only 导入用 `import type`）与 `noUnusedLocals` / `noUnusedParameters`。

### 4.5 FE-02 回归测试

单元测试（Vitest，node 环境，纯函数）至少覆盖：

1. 连续 12 次有效推进后：可撤销 10 次，第 11 次返回不可用；最旧记录已被丢弃。
2. 撤销 1 次后可连续重做 1 次回到最新；撤销 5 次后可连续重做 5 次，顺序与内容完全对称。
3. 撤销 3 次后执行一次新推进：重做栈清空，重做不可用，新记录进入撤销栈。
4. 批量事务：一次撤销恢复整批全部任务，一次重做重放整批；含非法变更的事务整体不生效、不产生部分修改。
5. 空栈时撤销/重做均返回不可用，且不改动状态表。
6. 所有操作返回新对象，不修改传入的状态表与演示数据常量（不可变性）。
7. 撤销/重做后 `computeStats` / `computeSummary` / `visibleTasks` 结果与预期一致。
8. 播报文案函数在单条与批量场景下都能准确描述被撤销/重做的内容。

浏览器实操（真实浏览器，留证据）：

1. 医生登录后进入工作台首页，连续推进 5 个不同任务的状态，然后连续点撤销 5 次：每次恢复正确的任务与状态，反馈文案逐次准确。
2. 连续点重做 5 次：完全恢复；重做到顶后按钮禁用。
3. 撤销 2 次后推进一个新任务：重做按钮立即禁用。
4. 快速连点撤销 10 次（含按住键盘 Enter/Space 重复触发）：无重复执行、无状态错乱、无异常文案。
5. 撤销到底时撤销按钮为**禁用**而非消失，反馈区无布局跳动。
6. 「恢复演示数据」触发后，一次撤销恢复整批（若按 4.3 第 2 条纳入历史）。
7. 筛选（分类 + 状态组合）与统计格点击在撤销/重做前后表现一致；这些操作本身不产生历史记录。
8. 刷新页面：状态与历史全部回到初始演示值；医学审核状态始终显示「未接入」且从未改变。
9. 键盘可达：Tab 能到达撤销/重做按钮，禁用态不会被聚焦后静默无响应，`aria-live` 播报可被读屏器捕获（若无法实测读屏器，如实标注为未验证）。
10. 1440 / 1024 / 768 / 320 四视口：按钮不溢出、不重叠、不遮挡反馈文案。
11. 患者中心、筛查中心、影像工作人员占位、患者登录与资料确认、退出登录、公共门户全部不受影响。
12. Console 无 error / warning。

### 4.6 FE-02 明确禁止

- 不重做工作台布局（那是 FE-03）。移动「最近访问患者」、压缩留白、调整栏宽一律不做。
- 不接入后端、不发请求、不改 `patientStore` / `screeningStore` 的既有语义。
- 不引入状态管理库（Redux / Zustand / Immer 等）或任何新依赖。
- 不实现跨页面/跨模块的全局撤销，不加全局 `Ctrl+Z` 快捷键（会与浏览器和输入框行为冲突，且任务单未要求）。
- 不把撤销历史持久化到本地存储。
- 不修改演示任务的医学含义、优先级、阶段等既有数据语义。

---

## 5. 阶段 3：验证与证据

### 5.1 强制检查（每条都要有命令与退出码）

在 `frontend/` 下执行：

```powershell
.\node_modules\.bin\tsc.cmd -p tsconfig.json --incremental false --pretty false
npm test
.\node_modules\.bin\vite.cmd build --outDir "$env:TEMP\oralcare-fe-round01-batch01-build" --emptyOutDir false
```

三项必须全部通过。测试通过数必须 ≥ 基线，且新增用例数量要在报告中写明。

### 5.2 目标页面实际运行

启动开发服务器，实操验证 3.4 与 4.5 的**全部**条目。不要以「代码看起来对」替代浏览器验证；未能验证的条目必须显式标注「未验证」及原因，不得沉默跳过。

### 5.3 修改前后截图

存放路径：`frontend/.impeccable/review-fe-round01-batch01/`（沿用仓库既有且已被跟踪的证据惯例）。

命名规范：

```text
fe01-home-nav-before-1440.jpg      fe01-home-nav-after-1440.jpg
fe01-home-nav-before-1024.jpg      fe01-home-nav-after-1024.jpg
fe01-home-nav-before-768.jpg       fe01-home-nav-after-768.jpg
fe01-home-nav-before-320.jpg       fe01-home-nav-after-320.jpg
fe01-nav-highlight-bottom-before-1440.jpg   fe01-nav-highlight-bottom-after-1440.jpg
fe02-doctor-home-before-1440.jpg   fe02-doctor-home-after-1440.jpg
fe02-doctor-home-before-768.jpg    fe02-doctor-home-after-768.jpg
fe02-doctor-home-before-320.jpg    fe02-doctor-home-after-320.jpg
fe02-undo-redo-disabled-after-1440.jpg
```

要求：

- `before` 必须来自 2.7 的基线状态，`after` 来自改动完成后的同一视口、同一页面、同一操作序列，两者可直接对比。
- FE-01 的对比截图要能看出落点差异（包含粘性头部与目标区块标题）。
- FE-02 的 `after` 必须包含撤销与重做两个按钮的**可用态**与**禁用态**各一张。
- 截图内不得出现真实个人信息；演示数据保持虚构。

### 5.4 重点视口

320px、768px、1024px、1440px。四视口均无横向溢出、无卡片重叠、无内容裁切。

---

## 6. 阶段 4：提交与交付

### 6.1 提交

FE-01 与 FE-02 **分开提交**，避免相互影响（任务单第四节要求）：

```text
fix(oralcare): stabilize home section navigation and active highlight (FE-01)
feat(oralcare): multi-level undo/redo history for doctor home demo tasks (FE-02)
```

提交前用 `git status --short --ignored` 与 `git diff --stat` 自查；提交后用 `git show --stat HEAD` 核对文件清单（特别是 1.1 的 gitignore 陷阱）。截图证据可并入对应提交或单独一个 `docs(oralcare):` 提交。

**不推送、不开 PR、不合并。** 完成后向总控请示。

### 6.2 交付报告

写入 `docs/口腔智护-FE-ROUND-01-BATCH-01-交付报告.md`，结构对齐 `.github/PULL_REQUEST_TEMPLATE.md` 与任务单 5.4，包含：

1. **本次修改目的**：FE-01、FE-02 各自解决的问题。
2. **基线与环境**：`origin/develop` SHA、分支名、worktree 路径、Node/npm/git 版本、与第 1 节事实的差异。
3. **修改文件清单**：按 FE-01 / FE-02 / 测试 / 样式 / 文案 / 证据分组，标注新增或修改。
4. **修改内容说明**：每个文件改了什么、为什么；FE-01 需给出 3.2 六条疑点的实测结论与最终采用的方案及取舍。
5. **测试执行结果**：三条命令的完整结果与退出码、测试文件数与用例数（基线 vs 现在）、新增用例清单、被修改的既有断言逐条说明。
6. **构建结果**：产物路径、体积、既有 three chunk 警告说明。
7. **浏览器回归结果**：3.4 与 4.5 的逐条结论（通过 / 未通过 / 未验证 + 原因），含连续导航、手动滚动、浏览器历史导航三项重点。
8. **修改前后截图**：路径清单与对比说明。
9. **已知问题及未完成事项**。
10. **Git 分支与提交信息**：分支名、每个提交的 SHA 与 message、`git show --stat` 摘要。
11. **是否存在范围外修改**：逐项声明有无触碰 FE-03/04/05、后端、数据库、AI 模型、依赖、`.gitignore`、其他 worktree、主工作区未跟踪文件。若有任何范围外改动，必须写明原因与影响，不得隐藏。
12. **待总控确认事项**：见第 8 节。

### 6.3 收尾

- 保留新 worktree 与分支，等待总控决定推送 / PR / 合并；**不要自行清理**。
- 关闭你启动的开发服务器等后台进程。
- 最终回复中给出报告路径、分支名、两个提交 SHA、三条命令结果、以及是否有任何范围外改动的一句话结论。

---

## 7. 红线速查

1. 只做 FE-01 + FE-02。FE-03/04/05 一行代码都不碰。
2. 只改前端。后端、数据库、AI 模型、真实医疗数据一律不动。
3. 不加新依赖，不改 `package.json` / `package-lock.json`。
4. 不推送、不开 PR、不合并、不删分支、不清理 worktree。
5. 不动主工作区的分支与那个未跟踪的审计文档。
6. 不擅自修改 `.gitignore`。
7. 不改导航名称与信息架构，不改待办状态机方向，不改冻结的医学审核常量。
8. 不新增未获批准的功能（批量按钮、全局快捷键、历史持久化、滚动进度条、装饰内容）。
9. 不用全局样式修局部问题，不为局部问题重写组件架构。
10. 不虚构测试结果、不虚构临床或模型成果、不把未验证写成已验证。
11. 不为了让测试变绿而削弱既有覆盖面。
12. 遇到与红线冲突的「顺手改一下更好」的念头，记进报告的「已知问题」，不要动手。

---

## 8. 待总控确认事项（按默认保守方案执行，不因此阻塞）

遇到以下情形，采用给出的默认方案继续，并在报告第 12 节列出：

| # | 情形 | 默认方案 |
|---|---|---|
| 1 | 首页无批量操作，FE-02 的「批量事务」如何落地 | 历史机制按事务能力设计 + 单测覆盖合成批量事务；「恢复演示数据」作为一条可撤销批量事务；不新增批量 UI |
| 2 | 患者中心批量分配 / 批量改状态是否纳入撤销历史 | 不纳入（跨模块、走 `patientStore`，属范围外） |
| 3 | `reset` 是否应进入历史 | 纳入为批量事务；若判断不应纳入，保持原行为并说明理由 |
| 4 | FE-01 偏移不一致若源于 hero/三维区域高度（FE-04 范围） | 只用 CSS 偏移与滚动逻辑解决；不改三维区域，把发现记入报告 |
| 5 | 是否需要撤销/重做的键盘快捷键 | 不加 |
| 6 | 现有单级撤销断言的处置 | 有意修改并逐条说明，保留全部既有保证的覆盖面 |
| 7 | `origin/develop` 已前进且改动了本批涉及文件 | 以最新 `origin/develop` 为基线，重新读取相关文件后再实施，并在报告中写明差异 |

只有当出现「必须违反红线才能完成任务」的情况时，才停下来向总控请示；其余一律按默认方案推进。

---

## 9. 完成定义（DoD）

全部满足才算完成：

- [ ] 阶段 0 的基线、规范阅读、代码阅读、独立 worktree、基线命令、修改前截图全部完成并留档。
- [ ] FE-01 的 8 条整改要求全部实现，3.4 的 A/B/C/D 四组回归全部有结论。
- [ ] FE-02 的 10 项能力全部实现，4.5 的单元测试与浏览器实操全部有结论。
- [ ] 类型检查、单元测试、生产构建三项通过，测试数不低于基线。
- [ ] 四视口（320 / 768 / 1024 / 1440）无横向溢出、无重叠、无裁切。
- [ ] Console 无 error / warning。
- [ ] 修改前后截图齐备且可对比。
- [ ] 两个独立提交，文件清单与意图一致，无被 gitignore 吞掉的文件。
- [ ] 交付报告写入 `docs/口腔智护-FE-ROUND-01-BATCH-01-交付报告.md`，12 节齐备。
- [ ] 明确声明无范围外修改，或如实列出范围外改动及原因。
- [ ] 未推送、未开 PR、未合并，已把后续决定交回总控。

---

**任务制定：** 前端维护与体验优化专项
**执行负责人：** Codex
**产品决策与审批：** 项目总控
**实际体验与最终复测：** 项目负责人

本提示词仅授权第一批（FE-01 + FE-02）。FE-03、FE-04、FE-05 未获实施授权。
