# 口腔智护 V1.0 第二批——排序修复最终独立验收报告

验收日期：2026-11-08
验收角色：独立工程验收员
验收性质：只读检查、命令验证与报告；未修改任何源码、测试、配置、快照或既有报告。

## 一、工程位置与分支

- 实际路径：`D:/Project/AI-ocancer/GoldenSeed-OralCancer-AI-batch1`
- 当前分支：`feature/doctor-workspace-batch1`
- 当前 HEAD：`caa65a4ca66914122d9284e7141ad192f7c61b4b`，与已知第一批基线一致
- 其他 Worktree：`codex/oralcare-frontend-v1`、`feature/v1-portal-ui-round2` 保持登记，未访问修改

## 二、Git 检查前后对比

检查前与所有验证完成后的结果完全一致：

- `git status --short`：只有第一批既有 3 个已跟踪修改，第二批交付与相关报告保持未跟踪；无新增暂存项。
- `git diff --stat`：`.gitignore`、`DemoPages.tsx`、`authRoutes.ts` 共 3 文件，+14/−3，无变化。
- `git diff --cached --stat`：为空，前后一致。
- `git worktree list --porcelain`：三个 Worktree 及其 HEAD/分支前后一致。
- 未执行 reset、clean、checkout、restore、add、commit、push、merge。

本报告是完成 Git 前后对比后新增的唯一文件。

## 三、sortTasks 修复逻辑审查

位置：`frontend/src/services/doctorHomeModel.ts` 第 127–139 行。

当前实现：

```ts
export function sortTasks(tasks: readonly DoctorDemoTask[], statuses: TaskStatusMap): DoctorDemoTask[] {
  return [...tasks].sort((a, b) => {
    const aDone = STATUS_ORDER[statusOf(a.id, statuses)] === 2
    const bDone = STATUS_ORDER[statusOf(b.id, statuses)] === 2
    if (aDone !== bDone) return aDone ? 1 : -1
    const priorityDelta = PRIORITY_ORDER[a.priority] - PRIORITY_ORDER[b.priority]
    if (priorityDelta !== 0) return priorityDelta
    const stageDelta = STAGE_ORDER[a.stage] - STAGE_ORDER[b.stage]
    if (stageDelta !== 0) return stageDelta
    const timeDelta = a.sortMinutes - b.sortMinutes
    if (timeDelta !== 0) return timeDelta
    return a.id.localeCompare(b.id)
  })
}
```

核对结论：

- 待处理与处理中统一视为未处理，只有 `STATUS_ORDER === 2` 的已处理任务才沉底，符合要求。
- 已处理区与未处理区内部都按优先级 → 业务阶段 → 时间 → ID 排序，与批准排序规则一致。
- 修复报告描述与实际代码一致；没有继续依赖三元表达式减法的歧义写法。
- 输入数组通过 `[...tasks]` 复制后排序，不修改调用方数组。

## 四、比较器正确性检查

1. **反对称性**：比较键为 `(是否已处理, 优先级, 业务阶段, 时间, ID)` 的固定字典序，`compare(a,b)` 与 `compare(b,a)` 必然符号相反。
2. **传递性**：对同一组全序键做字典序组合仍是全序，不存在循环偏序。
3. **同值返回 0**：两对象所有键相同时最后落入唯一 `id` 比较；同一 ID 返回 0，符合 ECMAScript 比较函数要求。
4. **三元优先级**：已处理的 `? :` 各自位于独立 `if` 分支内，不存在 `?:` 与减法混合的旧错误。
5. **输入顺序稳定性**：每一步只读取任务不可变字段和状态表，结果不依赖传入数组的原始排列。

## 五、新增测试覆盖检查

位置：`frontend/tests/doctorHomeModel.test.ts` `describe('演示排序')`，新增用例「多条已处理任务按优先级 → 业务阶段 → 时间排序，且多次排序结果一致」。

覆盖核对：

- 使用真实 14 条任务数据 T01、T05、T03，不是拼写固定字符串的伪测试。
- 通过 `nextDemoStatus` 与 `applyStatusChange` 按合法路径推进任务，不绕过状态流转。
- 实际调用 `sortTasks`，并验证最后三项为 `T01, T05, T03`。
- 验证未处理区保持原排序 `T02,T04,T06,T08,T09,T10,T07,T11,T12,T13,T14`；
- 对原数组与拷贝各排序一次，验证结果一致。
- 原有两项排序测试（初始排序、单条已处理沉底）继续通过，说明行为没有发生范围外变化。

未覆盖但不构成阻断：未直接导出比较器做逐对反对称性单元测试；本报告通过代码级全序构造分析补足。

## 六、独立命令验证结果

全部在 `frontend` 目录执行，使用项目本地依赖：

| 项目 | 实际命令 | 结果 |
|---|---|---|
| TypeScript | `tsc -p tsconfig.json --incremental false --pretty false` | 退出码 0 |
| 全量 Vitest | `vitest run --cache=false` | 3 个文件、44/44 通过 |
| 新增排序用例定向 | `vitest run tests/doctorHomeModel.test.ts -t "多条已处理任务" --cache=false` | 1 通过、27 跳过 |
| 生产构建 | `vite build --outDir %TEMP%\oralcare-sort-final-accept-dist --emptyOutDir false` | 退出码 0；仅既有 three chunk >500kB 提示 |
| 本地 Vitest 版本 | `vitest --version` | 4.1.12，与项目依赖一致 |

实际测试数量 44 的构成：`doctorHomeModel.test.ts` 28 项，第一批原有 `demoAdapter.test.ts` 9 项与 `authRoutes.test.ts` 7 项，合计 44。新增排序用例比修复前 43 项多 1 项，与修复报告一致。构建输出写入系统临时目录，未覆盖工作区 `dist` 或 `tsconfig.tsbuildinfo`。

## 七、医学业务边界与第一批功能保护

- 14 条演示数据的数量、ID、类型、优先级均有测试锁定，本次排序修改不读写数据来源，只使用只读字段。
- 任务状态推进与撤销测试全部通过；排序逻辑没有打开状态表外写路径。
- 四项统计口径、医学审核恒为「未接入」、任务操作与医学审核隔离的专门测试全部通过。
- 医生壳路由和框架、影像人员与患者工作台、登录认证，均位于 `demoAdapter.test.ts` 与 `authRoutes.test.ts`，其 16 项原有测试全部通过。
- 本次修复没有修改第一批框架、认证、其他角色、后端或医学审核字段。
- 按任务要求保留非阻断限制：没有重新做完整视觉验收，没有实机读屏器或其他浏览器复测。

## 八、遗留问题

1. 非阻断：第一批已记录的 dev server 字体 403 来自 `node_modules` 目录联接，生产构建正常。
2. 非阻断：触控目标逐项测量、对比度工具、真实读屏器、其他浏览器与超长文本极端排版仍沿用交付报告里的未验证声明。
3. 非阻断：状态筛选实现为原生 `select`，既有验收记录为 P3，本轮未扩大范围处理。

以上均不涉及排序修复的阻断风险。

## 九、最终验收建议

**PASS。**

`sortTasks` 修复与新增回归测试经独立代码审查、比较器正确性分析和命令复测确认有效；44/44 测试、TypeScript 检查、隔离生产构建全部通过；Git 状态与验收前一致，未产生任何意外修改；第一批、医学边界与三角色功能保护均满足要求。
