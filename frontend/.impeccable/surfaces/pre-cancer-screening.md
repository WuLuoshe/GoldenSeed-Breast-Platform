# 癌前智能筛查（第四批）方向
Mode：Operate（医生实际执行任务的业务工作台）。Extend an existing surface：继承 DESIGN.md、tokens.css 与第三批 dw-* 词汇，不新建视觉体系、不改 DESIGN.md。
范围：/doctor/screening、/doctor/screening/new、/doctor/screening/:recordId 三条路由与五个业务区域。
观众与任务：口腔肿瘤科医生在竞赛演示中快速判断「这条筛查记录缺什么」：影像是否齐、AI 是否接入、审核是否完成。
信息层级：工作台 = 标题+新建 → 四项紧凑统计（实时计算）→ 搜索+三组状态筛选（≥1151px 三列）→ 医疗业务表格（桌面）/纵向卡片（≤700px）→ 右侧待审核辅助区；详情 = 摘要头 → 页内目录 → ≥1151px 左影像查看区（sticky）+ 右四业务区域。
密度与可读性：表格正文 14px、标签 12px；记录编号与患者编号 tabular-nums + nowrap 单行；状态一律文字+图标双编码。
医学状态表达：AI 恒「未接入」（不可变常量），分诊恒「未接入」，追踪恒「未测量病灶变化，须由医生核实」；审核为中性工作流词汇且独立于 AI；演示标记三处常驻。
空/错误/未接入状态：无记录、无影像、加载失败、未知 recordId、未登录与非医生角色均有真实状态，不制造无效按钮。

## Direction contract

THESIS：筛查工作台是「记录—影像—三类来源标记」的操作台，拒绝门户式 Hero、营销卡堆与任何模型指标表演。
OWN-WORLD：医疗蓝 #165dd8、白、浅蓝灰 #f4f8fc；Noto Sans SC 单一字族；dw-panel/dw-page-title/dw-caption/dw-note 词汇；新增仅 dw-sc__* 前缀；圆角 14/9/8/6px 沿用既有尺度。
STORY：医生三秒内看懂每条记录的完整性与审核缺口；进入详情后左影像右业务同屏对照，审核动作不离开当前视图。
FIRST VIEWPORT（1440）：head（标题+新建筛查记录）→ 4 项统计 → 筛选面板（搜索+三组 chips 三列）→ 8 列表格含操作列；详情为左查看器（56vh）+ 右区域栈。
FORM：Extend an existing surface（new-work §3），无概念竞赛；签名交互为查看器缩放/切换与审核保存后的只读摘要+追加日志。
FINISH：unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
