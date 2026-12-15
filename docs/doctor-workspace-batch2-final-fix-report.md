# 口腔智护 V1.0 第二批最终验收前修复报告

日期：2026-11-08
任务：修复 `sortTasks` 已处理任务排序比较器，并补充回归测试。
范围：仅修改排序逻辑与对应 Vitest 测试；未动演示数据、状态流转、医学审核、首页布局、第一批框架、认证、其他角色与后端。
Git：未 stage、未 commit、未 push、未创建 PR、未合并。

## 一、修改前后排序逻辑

文件：`frontend/src/services/doctorHomeModel.ts`
函数：`sortTasks`

修改前（存在优先级歧义）：

```ts
const doneDelta = STATUS_ORDER[statusOf(a.id, statuses)] === 2 ? 1 : 0
  - (STATUS_ORDER[statusOf(b.id, statuses)] === 2 ? 1 : 0)
if (doneDelta !== 0) return doneDelta
```

问题：三元表达式 `?:` 优先级低于减法，两条任务都已处理时比较器恒返回 `1`，违反排序比较器的反对称；多个已处理任务之间的顺序退化为数组原序。

修改后（只区分已处理与未处理，避免逐状态分层）：

```ts
const aDone = STATUS_ORDER[statusOf(a.id, statuses)] === 2
const bDone = STATUS_ORDER[statusOf(b.id, statuses)] === 2
if (aDone !== bDone) return aDone ? 1 : -1
```

行为保持不变：

- 已处理任务仍排在列表底部。
- 所有未完成（待处理 + 处理中）任务仍只按优先级 → 业务阶段 → 时间 → ID 排序，不因处理中而单独分层。
- 已处理任务内部按优先级 → 业务阶段 → 时间排序。

## 二、修改文件清单

- `frontend/src/services/doctorHomeModel.ts`：仅修改 `sortTasks` 内的完成度判断。
- `frontend/tests/doctorHomeModel.test.ts`：在 `describe('演示排序')` 下新增一项回归测试。
- `docs/doctor-workspace-batch2-final-fix-report.md`：本报告。

## 三、新增测试内容

用例名：`多条已处理任务按优先级 → 业务阶段 → 时间排序，且多次排序结果一致`

覆盖断言：

- 将 T01、T05、T03 合法推进到已处理后，已处理区顺序为 `T01, T05, T03`。
- 已处理任务仍位于列表末尾（最后三项）。
- 前 11 项未完成顺序保持原规则，即 `T02, T04, T06, T08, T09, T10, T07, T11, T12, T13, T14`。
- 对原数组与显式拷贝分别排序一次，结果完全一致。

## 四、验证结果

| 检查 | 命令 | 结果 |
|---|---|---|
| TypeScript 类型检查 | `tsc -p tsconfig.json --incremental false --pretty false` | 退出码 0 |
| 全量 Vitest | `vitest run --cache=false` | 3 个文件、44/44 通过（原 43 项 + 新增 1 项） |
| 新增用例定向运行 | `vitest run tests/doctorHomeModel.test.ts -t "多条已处理任务"` | 1 通过、27 跳过 |
| 生产构建 | `vite build --outDir %TEMP%\oralcare-sort-fix-dist` | 退出码 0；仅保留既有 three chunk >500kB 提示 |
| 排序功能回归 | 上述新增测试 | T01/T05/T03 顺序、沉底、未完成顺序、重复排序稳定性全部通过 |

构建产物写入系统临时目录 `oralcare-sort-fix-dist`，未修改工作区 `dist` 或 `tsconfig.tsbuildinfo`。

## 五、Git 工作区状态

分支：`feature/doctor-workspace-batch1`
HEAD：`caa65a4ca66914122d9284e7141ad192f7c61b4b`

本轮前已有第二批旧工作区状态，本轮未回滚、未清空既有内容：

- 已跟踪修改：`.gitignore`、`frontend/src/pages/DemoPages.tsx`、`frontend/src/services/authRoutes.ts`。
- 未跟踪第二批交付：`docs/` 二批文档与截图、`frontend/src/components/doctor/`、`frontend/src/data/doctorNav*.ts` 与 `doctorHomeDemo.ts`、`frontend/src/pages/doctor/`、`frontend/src/services/doctorHomeModel.ts`、`frontend/src/styles/doctor-home.css` 与 `doctor-workspace.css`、`frontend/tests/doctorHomeModel.test.ts`、本报告。

本轮行为总结：只更新 `doctorHomeModel.ts`、`doctorHomeModel.test.ts`，新增本报告；没有临时测试残留，没有 stage/commit/push/merge。
