# 方向确认记录（huashu-design 三方向门豁免说明）

本文件记录第三批（患者中心与独立患者档案）为何不重新走三方向初稿门。

## 豁免依据（huashu-design「三方向门」豁免条款 2：同一项目内已选定方向后的迭代）

1. 视觉方向在第一、二批已经选定并验收：医疗蓝白、Noto Sans SC 本地字体、dw-* 工作台词汇、
   tokens.css 与 DESIGN.md 为唯一视觉来源（见 frontend/DESIGN.md、frontend/src/styles/tokens.css）。
2. 第三批任务书明确约束：「不要将本项目改造成全新的视觉体系」「继承现有 DESIGN.md 和 tokens.css」。
3. 用户/总控授权原话（第三批任务书第一节）：「本轮用户已明确授权：后续未逐项讨论的产品设计选择，
   由 ChatGPT 总控提出推荐并作出默认决策。不要再把大量设计选择题交还用户。」
4. 任务书附带的总控决定表（Q155 患者字段=A 标准医疗管理型、建档方式=独立页面、批量操作=分配医生/调整管理状态、
   患者数据约 12 条、时间轴按真实事件时间排序、档案六标签、不虚构临床结论）即为本轮的设计选定结果。

## 本轮实际执行的设计流程

- Impeccable Operate 模式：加载 reference/operate.md 与 reference/craft-floor.md；
  新增 surface brief：frontend/.impeccable/surfaces/patient-center.md；
  在 frontend 目录运行 `impeccable context --target src/pages/doctor/PatientCenterPage.tsx`；
  交付前运行 `impeccable detect --json`（结果均为 advisory，见交付报告）。
- Taste 插件 frontend-ui-engineering 工作流：组件职责、数据与展示分离、可访问性与响应式基线。
- 可读性底线与模板装饰禁令按 huashu-design 窄桥执行（正文 ≥14px、标签 ≥12px、状态文字+图标双重表达）。
