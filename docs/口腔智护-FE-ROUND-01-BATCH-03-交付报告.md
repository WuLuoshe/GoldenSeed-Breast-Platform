# 口腔智护 ORAL-FE-ROUND-01 第三批交付报告：首页三维模型与双角色登录视觉

日期：2026-11-09（Asia/Taipei）
范围：仅 FE-04 首页三维牙颌模型视觉升级、FE-05 医生/患者登录页角色化视觉。其余页面与业务未触碰。
执行：Codex，独立 worktree 与分支；设计指导来自 Impeccable（context / layout / polish / detect）与 Taste（design-taste-frontend、frontend-ui-engineering）。

## 1. 实际 Git 基线

- 父分支 `feature/fe-round01-batch02-doctor-workspace-layout`，HEAD `3183732`；已用 `git merge-base --is-ancestor` 确认其包含 `787e763` 与第一批全部提交（`6d090d6`、`6277991`、`e68a374`）。
- 第一、二批 worktree 均干净；主工作区仅有既有未跟踪审计文档；未触碰其他 worktree；未使用 reset/clean；未推送、未开 PR、未合并。
- 本批分支：`feature/fe-round01-batch03-visual-refresh`，worktree `D:/Project/AI-ocancer/GoldenSeed-OralCancer-AI-fe-round01-batch03`。

## 2. 分支和提交记录

- FE-04：`FE-04: refine homepage 3D dental visualization`
- FE-05：`FE-05: add role-specific login illustrations`
- 交付材料：`docs: add batch 03 visual refinement report and evidence`
- 提交 SHA 见 `git log`；分支保留在本地。

## 3. 插件实际执行情况

- 在 batch03 的 `frontend/` 下真实运行 `impeccable context`（读取 PRODUCT.md、DESIGN.md 与 `.impeccable` 配置）。
- `surface-brief` 启动器对本次调用返回候选列表而非内容，因此直接读取 `.impeccable/surfaces/portal.md`：首页 Persuade、登录与角色演示 Operate、详情 Read，Taste 档位 5/3/4。Design Read：信任优先的医学竞赛原型，延续既有蓝白 token 体系，低动效、中密度，不做品牌重设计。
- 读取并遵循 `reference/layout.md` 与 `reference/polish.md` 的工作流：先结构诊断与渲染证据，再修改，最后一轮集中视觉检查（1440 首页/医生登录/患者登录、768 医生登录、390 首页与两个登录页），发现问题一次修完，未做循环微调。
- 机械检测：`impeccable detect --json --scope layout` 修改前与修改后均为 `[]`。
- Taste：读取 `design-taste-frontend` 与 `frontend-ui-engineering` 两个技能说明；插画风格判定为「精致 3D 卡通角色渲染」，与用户提供的参照图同族但重新成对生成以保证统一。

## 4. 修改前视觉问题（实测）

- 首页模型：环境光 2.4 + 主光 3.5 + 蓝色补光 2.0 且无色调映射，整体过曝；补光色 `0xb3d7ff` 使全模型偏蓝；材质判断只匹配 `teeth`，资产中的牙列节点 `VH_F_tooth_row` 与全部牙龈节点（`VH_F_gingiva*`）落进默认蓝灰 `#afc6e2`，牙龈呈蓝色塑料感；机位 `(0.6, 2.6, 5.7)` 偏高，主视图只见上颌团块，上下牙列与咬合线不清楚。
- 登录页：医生与患者共用同一个三维示意左栏，无角色身份差异。

## 5. FE-04 具体修改内容（情况 A：优化现有授权资产，不替换模型）

仅改 `frontend/src/components/MedicalVisual.tsx`：

- 灯光：改为半球光 0.95（柔和环境底）+ 暖白主光 1.55 + 弱冷边缘光 0.5；删除高强度环境光与蓝色补光。
- 渲染：启用 `ACESFilmicToneMapping`、曝光 1.05，压回釉质高光。
- 材质按节点名分四层：牙列（`teeth`/`tooth`）象牙白 `#ece4d4` 的 `MeshPhysicalMaterial`，clearcoat 0.35 表现薄釉质光泽；牙龈（含资产拼写 `ginviva`）低饱和粉 `#bd9793`；舌 `#b97674`；腭部与颌部支撑结构冷白灰 `#c2ccd8`。
- 镜头：`(1.1, 0.32, 5.6)` 的偏正面 3/4 视角，`root.rotation.y = -.42`、`rotation.x = -.05`，上下牙列与咬合线清楚，顶部腭部切面转出主视线；缩放 3.25→3.05 给三张演示浮卡留出呼吸空间。
- 交互与降级：左右旋转按钮保留并实测有效（旋转前后渲染像素不同）；无自动旋转；加载失败回退解剖示意图的分支未改动。

## 6. FE-05 具体修改内容

- 新增 `frontend/src/components/AuthRoleIllustration.tsx`：按 `audience` 选择医生或患者插画，带 alt、显式宽高（900×985 / 900×822，避免 CLS）、`onError` 降级面板；不含任何认证逻辑。
- `frontend/src/pages/Login.tsx`：左栏 `<MedicalVisual compact/>` 替换为 `<AuthRoleIllustration audience={audience}/>`；表单、校验、身份判断、跳转、错误提示、返回首页一律未动。
- `frontend/src/styles/pages.css`：插画沿用原三维示意的槽位与伸缩规则，`object-fit: contain; object-position: bottom`；≤700px 与既有左栏一起隐藏。
- 实测：`/staff/login` 显示医生插画、`/patient/login` 显示患者插画；错误密码仍显示原错误文案；患者登录成功仍跳转 `/patient/confirm-profile`；768 双栏不挤不叠，390 左栏按既有规则隐藏。

## 7. 图片资产来源与授权情况

- 两张插画为本项目原创：2026-11-09 由 Codex 内置图像生成能力成对生成（同一渲染风格、光影与蓝白配色），虚构角色，非真实人物、非第三方作品改编；原始 PNG 生成件留在本机临时目录未入库，交付为 900px JPEG（91KB / 128KB），背景压成与左栏相同的 `#f0f6ff` 以消除边界。已登记进 `frontend/ASSETS.md`。
- 用户随任务附带的两张参照图均为医生形象且彼此风格不一致，不满足任务 5.4 的「同一套视觉语言」与角色差异要求，因此只作为风格参照，未直接入库使用；如总控希望改用其中某张，替换 `public/assets` 下对应文件即可，组件与样式无需改动。
- 三维模型仍为 HRA / NIH 3D（CC BY 4.0）教育资产，署名与许可记录未变。

## 8. 修改文件清单

- `frontend/src/components/MedicalVisual.tsx`（FE-04）
- `frontend/src/components/AuthRoleIllustration.tsx`（新增，FE-05）
- `frontend/src/pages/Login.tsx`（FE-05）
- `frontend/src/styles/pages.css`（FE-05）
- `frontend/public/assets/login-doctor.jpg`、`login-patient.jpg`（新增，FE-05）
- `frontend/ASSETS.md`（资产台账）
- `frontend/.impeccable/review-fe-round01-batch03/`（前后截图与模型细节裁切）
- 本交付报告

## 9. 测试结果

- 类型检查退出码 0；`npm test` 10 文件 / 141 项通过；浏览器实测见第 4、6 节与截图；Console 在首页与两个登录页均无 error/warning。
- 键盘与辅助技术：插画带描述性 alt 与降级 `role="img"`；旋转按钮保留可访问名称；登录表单结构未变。读屏器未实测（沿用第一批口径，留待集中验收）。

## 10. 构建结果

- `npm run build` 退出码 0；两张插画随 `dist/assets` 输出（91KB / 128KB）；three chunk 体积警告为既有现象。
- 资源加载：插画为普通 `<img>`，首屏不阻塞；三维模型仍为动态 import，登录页不再加载 three.js（左栏改为图片后该页不再引入三维运行时）。

## 11. 修改前后截图

目录 `frontend/.impeccable/review-fe-round01-batch03/`：

- FE-04：`fe04-home-before-1440.png` / `after-1440.png`、`fe04-model-detail-before-1440.png` / `after-1440.png`（模型细节裁切）、`fe04-model-rotated-after-1440.png`（旋转后）、`fe04-home-before-390.png` / `after-390.png`。
- FE-05：`fe05-staff-login-before-1440.png` / `after-1440.png` / `after-768.png` / `after-390.png`，`fe05-patient-login-before-1440.png` / `after-1440.png` / `after-768.png` / `after-390.png`，以及修改前 390 两张。

## 12. 已知问题

1. 资产顶部腭部仍存在低模切面，已通过机位后仰弱化但未消除；彻底解决需要更高精度模型资产（情况 B），本轮按情况 A 处理并保留现有授权资产。
2. 模型加载失败降级分支为代码级验证，未做浏览器故障注入（与第一批口径一致）。
3. 320px 下 `/`、`/staff/login`、`/patient/login` 均为既有 10px 横向溢出（`body min-width` + 经典滚动条），本轮未新增溢出（768/390 为 0）。
4. 读屏器与 `prefers-reduced-motion` 的浏览器级实测留待第一轮集中独立验收。

## 13. 是否存在范围外修改

无。未改 FE-01/02/03 的任何代码与测试；未改门户其他页面、工作台、患者中心、筛查中心；未改后端、数据库、AI 模型与医学业务逻辑；未改 `.gitignore`、依赖与全局 token；未重写 DESIGN.md 或品牌体系。

## 14. 后续建议

1. 第一轮集中独立验收时统一复核 FE-01～FE-05，并处理第一批遗留的 Reduced Motion 与读屏器实测项。
2. 若总控希望首页模型进一步提升精度，可评估情况 B 的替换资产（需核对授权、体积与坐标兼容）。
3. 三批分支均未推送；是否开 PR 及合并顺序由总控决定。
