# 患者端开发交付说明

交付日期为 2026-11-21。源码基于下载的 `feature/fe-round01-final-fixes` ZIP，修改已在本机落地。当前目录没有 Git 元数据，本次交付保存在本机。

## 检查结果与架构决策

原目录包含 `.github`、`ai_models`、`backend`、`docs`、`frontend`、`modules`、`scripts`、`tests`。后端和模型目录仅有 `.gitkeep`，`modules` 下预留 screening、diagnosis_assist、followup。没有现成数据库、HTTP API、短信、医生消息服务或 AI 推理服务。

原前端为 React 19.2、TypeScript 5.9、React Router 7、Vite 7、Three.js。原有门户、角色演示、患者资料确认、医生工作台、医生患者中心与筛查记录管理，使用前端模拟适配器和演示状态。患者业务工作台原为占位页。

本次沿用前端架构，复用 Brand、AnimatedCheckbox、设计变量、按钮样式及原角色会话的演示衔接。新增独立 PatientContext 和统一 patientApi 请求层，已有医生端继续使用原有数据服务。

空置后端补充 Node.js 24 内置 HTTP、crypto、SQLite 服务，无新增项目运行时依赖。本机实际运行版本为 Node 24.14.0、SQLite 3.51.2。锁文件实际安装 React 19.3.1、React Router 7.18.5、TypeScript 5.9.3、Vite 7.3.7、Vitest 4.1.12。新增后端后，患者业务需要同时启动 8787 API 与 5173 前端，Vite 代理转发 `/api/patient`。SQLite 在当前 Node 版本中仍提示实验性功能。

## 已完成页面与路由

| 路由 | 页面与交互 |
| --- | --- |
| `/patient` | 重定向患者首页 |
| `/patient/login` | 手机号密码登录、原 demo.patient 演示登录、普通与康复演示入口 |
| `/patient/register` | 注册、密码确认、协议勾选、一次性恢复码展示 |
| `/patient/forgot-password` | 手机号与恢复码重置密码，恢复码轮换 |
| `/patient/terms` | 用户协议 |
| `/patient/privacy` | 健康信息授权与隐私说明 |
| `/patient/onboarding` | 首次建档与隐私授权 |
| `/patient/workspace` | 动态首页、筛查入口、报告、提醒、健康状态及科普推荐 |
| `/patient/screening` | 文件选择、手机相机输入、图片预览、基础质量检测、症状问卷 |
| `/patient/reports` | 报告状态、日期和编号查询 |
| `/patient/reports/:reportId` | 照片、问卷、模拟分析、独立审核意见、预约和交流入口、打印和保存 PDF |
| `/patient/profile` | 基本资料、自述口腔史与风险因素、自述确诊、医生核实区、资料和病理报告上传查看 |
| `/patient/appointments` | 医院及科室筛选、医生列表与详情、时间选择、本地演示预约、我的预约 |
| `/patient/appointments/:appointmentId` | 预约详情与取消 |
| `/patient/treatment` | 医生来源的诊断、只读治疗方案、治疗进度、诊疗时间轴和康复入口 |
| `/patient/followup` | 医生随访计划、复诊时间、任务问卷、疼痛进食吞咽日志、检查附件及历史记录 |
| `/patient/messages` | 医生会话切换、留言、图片及本人报告关联、历史沟通、演示账号模拟回复 |
| `/patient/education` | 七类科普、搜索、分类与收藏筛选 |
| `/patient/education/:articleId` | 文章详情、公共卫生来源链接、收藏切换 |
| `/patient/notifications` | 报告、审核、预约、模拟医生消息通知及已读状态、随访提醒 |
| `/patient/account` | 资料入口、隐私授权、提醒开关、修改密码与退出 |

原有 `/patient/confirm-profile`、`/patient/invitation` 和工作人员路由继续保留。旧患者角色演示通过 PatientProvider 对接隔离的服务端演示账号。普通手机号账号在 API 会话下工作，不依赖前端可修改的演示身份。

## 业务与数据行为

- 注册和登录可实际操作，密码使用随机盐加 scrypt 哈希，Cookie 为 HttpOnly、SameSite Strict，会话 24 小时有效。数据库只保存会话令牌和恢复码的哈希。
- 所有患者业务查询在服务器上按当前会话的 patient_id 限定，文件、报告、附件关联及预约取消均验证归属。前端不会传入任意患者账号作为查询授权。
- 刷新后健康档案、筛查报告、预约、附件、留言、收藏和康复日志保持。后端重启后由 SQLite 继续保存。
- 每份报告独立编号，状态依次为 pending、ai_done、review_pending、reviewed。分析和审核字段分开存储。分析与审核申请重复提交不会重复产生状态通知。
- AI 适配器为明确标记的模拟服务，仅展示联调过程。风险显示“未评估”，无疾病结论、置信度或可疑区域。
- 普通账号提交审核申请后停留在待审核。仅服务端 demo 标记账号可生成演示审核回执与模拟医生回复，每条回执均标示虚构来源。
- 自述确诊保存在 profile.selfDiagnosed。医生核实状态保存在只读 clinical 记录，患者写入接口无法修改该记录。普通账号默认没有医生核实诊断、治疗计划或随访任务。康复演示账号带有明确标示的虚构样例。
- 随访任务提交问卷后原子更新为已完成，并保存自述日志。患者主动日志可独立提交。
- 预约号源全为虚构示例。数据库对医生与有效时间槽加唯一索引，处理并发冲突，重复预约返回同一记录，取消释放时间槽。
- 图片前端检查 MIME、5 MB 上限、可解码性、短边 320px、总像素 4000 万、整体曝光及细节强度。曝光和失焦检查为启发式摄影质量检查，需人工确认拍摄部位，无法判断口腔病变或模型适用性。
- 服务器验证文件签名、图像头部尺寸、文件容量和每账号 50 MB 总容量，支持 JPEG、PNG、WebP 和 PDF。文件通过需认证的 API 返回。删除未关联附件可释放容量，已关联医疗记录的附件受保护。正式文件病毒扫描尚需独立服务。
- 关闭健康信息授权后，服务器拒绝新增健康业务处理，保留既有记录供本人查看。授权可以重新打开。站内提醒开关控制随访提醒显示。
- 输入错误、请求失败、未登录、无权限、上传失败、号源冲突和无数据均有反馈。按钮与表单在操作期间有禁用或忙碌状态。

## API 接口

统一前缀为 `/api/patient`，成功返回 `{ data }`，错误返回 `{ error }`。业务接口需要患者会话 Cookie，写入请求使用 `application/json`。服务监听本机地址，校验 Host 和浏览器 Origin。

| 方法及路径 | 用途 |
| --- | --- |
| GET `/health` | 服务及外部服务模式 |
| POST `/auth/register` | phone、password、consent，返回账号和一次性恢复码 |
| POST `/auth/login` | 手机号密码登录 |
| POST `/auth/recover` | 手机号、恢复码和新密码，失效原会话并轮换恢复码 |
| POST `/auth/demo` | 隔离演示账号，可指定 scenario=recovery |
| GET `/auth/me` | 当前患者账号 |
| POST `/auth/logout` | 撤销当前会话 |
| PUT `/auth/password` | 原密码验证、修改密码并失效其他会话 |
| GET `/catalog` | 虚构医生、号源和科普内容 |
| GET `/dashboard` | 本人档案、报告、预约、随访、交流、资料、通知和偏好 |
| PUT `/profile` | 保存自述健康档案 |
| POST `/files` | name、mime、Base64 data，上传私有文件 |
| GET `/files/:id` | 按归属返回文件 |
| DELETE `/files/:id` | 删除本人尚未关联业务记录的附件 |
| POST `/reports` | 图片文件 ID、症状问卷和授权，建立独立报告 |
| GET `/reports/:id` | 查看本人报告 |
| POST `/reports/:id/analyze` | 执行独立模拟 AI 适配器 |
| POST `/reports/:id/review` | 记录审核申请 |
| POST `/reports/:id/demo-review` | 仅 demo 账号，生成明确标注的模拟审核回执 |
| POST `/appointments` | doctor、slot、reason，记录演示预约 |
| POST `/appointments/:id/cancel` | 取消本人预约 |
| POST `/documents` | 名称、分类和本人文件 ID，资料归档 |
| POST `/logs` | 疼痛、进食、吞咽、其他不适、文件和可选任务 ID |
| POST `/messages` | 医生、留言、本人图片与本人报告关联 |
| POST `/messages/demo-reply` | 仅 demo 账号，生成模拟回复 |
| POST `/favorites` | 切换文章收藏 |
| POST `/notifications/read` | 本人通知全部已读 |
| PUT `/preferences` | 健康信息授权和站内提醒开关 |

真实医生审核、治疗方案写入、诊断验证和随访下达的服务端写接口留待团队授权协议确认，不向患者暴露写权限。

## 数据库变更

新增 `backend/patient_data/patient.sqlite`，由服务首次运行自动创建。该目录受现有 `.gitignore` 的 patient_data 规则排除。

| 表 | 关键字段与约束 |
| --- | --- |
| accounts | id、唯一手机号、加盐密码哈希、恢复码哈希、demo 标记、创建时间 |
| sessions | 令牌哈希、patient_id 外键、过期时间 |
| records | id、patient_id 外键、kind、JSON value、创建时间，按本人和 kind 索引 |
| files | id、patient_id 外键、文件名、MIME、私有 BLOB、创建时间 |
| bookings | id、patient_id 外键、doctor、slot、status、reason，booked 号源唯一 |
| audit | id、patient_id、操作类型、时间，仅记录操作元数据 |

records.kind 包含 profile、clinical、report、document、task、log、message、notification、favorite、preferences。profile 每个账号唯一。所有数据库写入使用参数化 SQL，开启外键、WAL 和 busy_timeout。事务覆盖预约、随访任务提交、报告状态通知及密码恢复。账号、会话与上传图片保存在本机数据库中，磁盘静态加密、密钥管理、备份与生产部署仍需后续完善。

## 新增文件

```text
backend/patient/ai.mjs
backend/patient/catalog.mjs
backend/patient/files.mjs
backend/patient/server.mjs
backend/patient/server.test.mjs
frontend/src/components/patient/PatientShell.tsx
frontend/src/components/patient/PatientUi.tsx
frontend/src/pages/patient/PatientAuth.tsx
frontend/src/pages/patient/PatientHome.tsx
frontend/src/pages/patient/PatientProfile.tsx
frontend/src/pages/patient/PatientScreening.tsx
frontend/src/pages/patient/PatientAppointments.tsx
frontend/src/pages/patient/PatientRecovery.tsx
frontend/src/pages/patient/PatientMessages.tsx
frontend/src/pages/patient/PatientEducation.tsx
frontend/src/pages/patient/PatientAccount.tsx
frontend/src/services/patientApi.ts
frontend/src/services/PatientContext.tsx
frontend/src/styles/patient-portal.css
frontend/e2e/patient-browser-checks.mjs
scripts/dev-patient.mjs
scripts/start-patient.bat
docs/patient-portal-delivery.md
```

修改 `frontend/src/App.tsx`、`frontend/vite.config.ts`、`frontend/package.json` 和 `frontend/README.md`。项目依赖及锁文件继续沿用。

## 启动与测试

环境需要 Node.js 24.14 或更新的 24.x。首次启动在 frontend 目录运行 `npm ci`，之后使用 `npm run dev:patient`。也可双击 `scripts/start-patient.bat`。该脚本同时启动 API 和前端。

前端入口为 [患者登录](http://127.0.0.1:5173/patient/login)。同一浏览器已有演示会话时会继续该会话，切换普通与康复演示需先退出。演示账号仍支持 demo.patient / demo123，手机号注册需要使用虚构资料进行本地测试。

独立启动 API 可运行 `npm run api:patient`，独立启动前端可运行 `npm run dev`。统一启动前需释放 5173 和 8787 端口。服务关闭后可重新启动，SQLite 数据保留。

验证命令在 frontend 目录执行。

```powershell
npm run typecheck
npm test
npm run test:patient-api
npm run build
$env:PLAYWRIGHT_MODULE_PATH='D:\GSC\.patient-qa\node_modules\playwright'
$env:PATIENT_QA_OUTPUT='D:\GSC\patient-delivery'
node e2e/patient-browser-checks.mjs
```

浏览器测试工具安装在项目外 `D:\GSC\.patient-qa`，使用本机 Edge。测试本身保存在源码中，可使用其他环境的 Playwright 模块路径复现。API 测试使用临时数据库和 18787 端口，完成后清理该次测试数据库。

测试结果包括原有 12 个 Vitest 文件、151 项测试通过，新增 5 组后端集成测试通过，11 组浏览器端到端检查通过。浏览器检查覆盖注册建档、上传和问卷、分析和审核、打印 PDF、预约取消、资料上传、康复日志、留言报告关联、收藏通知、退出深链和跨账号隔离、康复演示、医生端和门户回归。检查桌面 1440px、手机 390px 与 320px，患者模块未发现横向溢出。报告 PDF 和页面截图保存于 `D:\GSC\patient-delivery`。

新增检查图片过暗的反馈，保留复选框勾选后文字正常显示的回归断言。

## 外部依赖与已知限制

- 医学模型未连接，当前 AI 适配器只返回模拟说明。真实图像质量模型、病变定位与风险评估需要后续模型服务和验证。
- 医院、医生及号源为虚构演示，本地预约无法替代真实挂号，无支付流程。
- 普通账号的审核申请、留言可持久保存，真实医生工作流、机构认证与联网消息待接入。医生端现有演示数据与患者数据库尚未互通。
- 短信验证码、手机号核验、邮件和离线推送待外部服务支持。当前密码找回使用一次性恢复码。
- 相机入口采用浏览器原生 capture 能力，实际手机相机授权与设备差异需真机验收。本轮使用桌面 Edge 的手机视口验证响应式。
- 图片曝光与清晰度阈值为通用启发式，可能误报。服务端主要做签名、尺寸和容量验证，完整内容审核与病毒扫描待完善。
- 本地服务使用 HTTP、SQLite 文件及开发服务器。正式提供服务仍需 HTTPS、会话安全配置、机构授权、速率限制基础设施、隐私生命周期、静态加密与备份策略。
- 前端构建成功，但延续现有 Three.js 和主包超过 500 kB 的分包提示，尚未实施性能分包专项。

## 科普资料来源

科普按一般健康教育编写，文章详情附原始公共卫生来源。

- [NHS 口腔癌症状](https://www.nhs.uk/conditions/mouth-cancer/symptoms/)
- [英国政府口腔癌预防资料](https://www.gov.uk/government/publications/delivering-better-oral-health-an-evidence-based-toolkit-for-prevention/chapter-6-oral-cancer)
- [NCI 肿瘤治疗的口腔并发症患者资料](https://www.cancer.gov/about-cancer/treatment/side-effects/mouth-throat/oral-complications-pdq)
