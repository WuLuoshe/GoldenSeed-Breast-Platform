# ORAL-FE-ROUND-01-FINAL-FIX-02 修复报告

日期：2026-11-09。范围：仅修复 FE-02 恢复入口受任务筛选影响的 P3（ORAL-FE-POST-01）。本次修复完成，本轮规定场景全部通过；未重新开发其他 FE 功能。

## 1. 工作区检查与提交

- 工作区：`D:/Project/AI-ocancer/GoldenSeed-OralCancer-AI-fe-round01-final-fixes`。
- 实际分支：`feature/fe-round01-final-fixes`。
- 开工时重新查询的 HEAD：`90b04be3ef1c834620396801295816c07547a293`，没有假定沿用旧 SHA。
- 开工时没有未提交应用源码改动，只有既有独立复验报告及 `acceptance-fe-round01-post-fix-independent/` 未跟踪产物，全部保留。已阅读现有报告、检查截图目录，保存其文件哈希清单；收尾比对差异为 0。
- 修复提交：**`6c9cfe701cf29513aec720aeca9b5e7c750cc8c3`**。
- 提交标题：`fix: keep undo recovery control visible across task filters`。
- 报告及本轮证据另作文档交付，不改写修复提交。未使用 reset/clean、未修改前三批历史、未推送、未创建 PR、未合并 develop。

## 2. 实际组件、入口职责与根因

经源码和真实浏览器 DOM 确认：医生首页由 `DoctorHome.tsx` 持有历史及筛选状态，`home/DoctorTaskPanel.tsx` 渲染任务列表和操作入口，历史模型位于 `services/doctorHomeModel.ts`。

页面上的两个入口不能混用：

| 控件 | 原有职责 | 能力判定 |
| --- | --- | --- |
| 撤销（accessible name 为“撤销上一步…”） | 撤销历史栈顶事务，移入重做栈 | `canUndo(history)`；空栈时保留按钮并禁用 |
| 恢复演示数据 | 将全部任务重置为初始演示状态，作为一条批量事务入栈 | 全量任务当前状态是否存在与初始值不同的项；无差异时保留按钮并禁用 |

修复前“撤销/重做”已经常驻，并未受筛选影响。缺失的是独立的“恢复演示数据”按钮：它嵌在 `tasks.length === 0 && allDone` 对应的空列表分支中。默认全部状态包含已完成项，所以 14 项全完成后 `tasks.length` 仍为 14，进入列表分支而不显示恢复按钮；切换“待处理”后列表为空，才进入恢复按钮所在分支。

本轮修复前重新操作得到：筛选值为 `all`、14 项 DOM 状态均为 `done`、恢复按钮数量为 0。见 `before-all-done.json` 与 `before-all-done.png`，并非直接复用上次验收截图。

## 3. 最小修改方案

1. 将“恢复演示数据”从筛选结果的空列表分支移至常驻历史操作区，只渲染一个实例。
2. 在 `DoctorHome` 根据全量任务与初始状态差异推导 `resetAvailable`，传给面板作为恢复按钮的禁用条件。该判断不读取当前分类或状态筛选。
3. 撤销和重做继续使用原有 `canUndo/canRedo`，原回调、历史入栈/出栈、十级上限及批量事务实现均不变。
4. 操作区允许自然换行；新按钮沿用已有文字按钮样式、禁用态和窄屏 44px 高度，避免 320px 下新增水平溢出。

批量恢复与撤销能力保持各自准确：恢复后全量任务已经是初始值，恢复按钮禁用，但撤销按钮仍可撤回刚才的批量事务。另一个已验证的边界是：12 次操作后撤销满 10 次，撤销栈耗尽，但较早两次操作仍有状态差异，因此批量恢复仍可用，不能机械地用 `canUndo` 禁用这个独立入口。

修改文件：

- `frontend/src/components/doctor/DoctorHome.tsx`：推导并传递全量重置能力。
- `frontend/src/components/doctor/home/DoctorTaskPanel.tsx`：常驻恢复按钮，删除空列表分支内的旧按钮。
- `frontend/src/styles/doctor-home.css`：操作区换行及新按钮的既有样式适配。
- `frontend/tests/doctorTaskPanel.test.ts`：新增 8 项针对性组件渲染/历史组合测试。
- `frontend/tests/browser/taskRecoveryRegression.mjs`：新增可通过现有 CUA 执行的实际浏览器回归。

`doctorHomeModel.ts`、演示任务数据及医学审核常量、依赖文件相对开工基线无差异；没有通过改历史栈修复显示问题，没有新增依赖或后端调用。

## 4. 自动化结果

新增测试先在修复前代码上运行：8 项中 7 项失败、1 项通过，失败为恢复按钮不存在；修复后 8 项全部通过。初始测试脚手架补齐实际首页所需的 Router 后才保存正式失败日志，不把缺少测试环境当作产品缺陷。证据见 `targeted-before.txt` 和 `targeted-after.txt`。

实际命令在 `frontend` 执行：

| 命令 | 退出码 | 结果 |
| --- | --- | --- |
| `npm test -- tests/doctorTaskPanel.test.ts` | 0（修复后） | 8/8 通过 |
| `npm run typecheck` | 0 | 无类型错误 |
| `npm test -- --reporter=json --outputFile=.impeccable/acceptance-fe-round01-final-fix-02/unit-tests.json` | 0 | 151 总数，151 通过，0 失败，0 跳过 |
| `npm run build` | 0 | 生产构建通过 |
| `git diff --check` | 0 | 无补丁空白错误 |

本轮组件测试使用现有 React 服务端渲染及真实历史模型，验证初始首页、全完成后的三种筛选、筛选排除当前操作、撤销到初始状态、14 项批量事务和新操作清空重做后的按钮状态。真实 DOM 交互另由浏览器脚本验证，不能把服务端渲染当作点击测试。

浏览器执行方式：在本轮生产预览、已登录的初始医生工作台中，通过 CUA 导入 `tests/browser/taskRecoveryRegression.mjs`，调用 `runTaskRecoveryRegression(tab, checkpoint)`；共 **12 个检查点通过，0 失败**。截图通过 checkpoint 保存。浏览器检查不混入 151 项 Vitest 统计。

## 5. 必需场景与实际结果

| 场景 | 实际结果 |
| --- | --- |
| 全部任务完成，默认视图 | 唯一恢复按钮显示并可用 |
| 全部完成，切到待处理 | 仍显示且可用，不依赖列表是否为空 |
| 待处理切回全部任务/全部状态 | 仍显示且可用；逐项状态不变 |
| 切换癌前筛查分类 | 恢复和撤销能力不变 |
| 存在可撤销事务 | 撤销按钮显示可用；有状态差异时批量恢复也可用 |
| 无可撤销事务、初始状态 | 恢复、撤销和重做按钮均显示并禁用 |
| 点击撤销 | 正确还原栈顶事务，不重复撤销空栈 |
| 撤销后执行新操作 | 重做栈清空，重做按钮禁用 |
| 连续撤销与重做 | 12 次操作后撤销 10 次精确回到第 2 次操作状态，再连续重做 10 次精确回到第 12 次状态 |
| 恢复全部 14 项 | 创建整批事务；恢复按钮禁用，撤销可用；一次撤销恢复全部完成状态，一次重做返回初始 14 项 |
| 已恢复后再次执行恢复 | 按钮禁用；模型返回无新事务的既有行为保持不变 |
| 刷新 | 返回初始 14 项并清空历史，三个操作按钮正确禁用 |
| 医学审核 | 5 项 AI 任务仍为“医学审核：未接入” |

工作台常驻操作区另检查 320/390/768/1440px：根 scrollWidth 等于 clientWidth，三个按钮均未水平越界。320px 操作区自然分两行，按钮高度均 44px。见 `toolbar-layouts.json`。本轮浏览器 Console error/warn 为 0，见 `console.json`。

## 6. 修复前后截图与证据

全部本轮证据位于 `frontend/.impeccable/acceptance-fe-round01-final-fix-02/`，创建前确认目录不存在。已有独立验收产物保持原样。

![修复前：全部完成，默认视图没有恢复按钮](../frontend/.impeccable/acceptance-fe-round01-final-fix-02/before-all-done.png)

![修复后：默认视图常驻恢复按钮](../frontend/.impeccable/acceptance-fe-round01-final-fix-02/after-all-done-default.png)

其他截图：`after-initial-disabled.png`、`after-all-done-pending.png`、`after-batch-reset.png`、`after-toolbar-320.png`。结构化结果：`browser-regression.json`、`unit-tests.json`、`exit-codes.json`、`before-all-done.json`、`toolbar-layouts.json`。

## 7. 结论与限制

本次授权的入口显示问题 **PASS**：默认视图可见、筛选独立、常驻禁用态准确、单步撤销与整批恢复职责分离、历史机制未改、新增测试及完整检查通过。本轮检查范围未发现新增问题。

未重新进行整轮 FE-01～FE-05 浏览器验收，未运行 axe 或真实读屏器；仍为前端 Mock。构建保留已有入口及 Three.js 大 chunk 提示，不扩展性能优化范围。本报告是本次修复交付，不替代维护专项后续独立复验和总控定版。
