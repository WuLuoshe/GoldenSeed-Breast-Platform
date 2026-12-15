# 乳腺智护 · 公共前端与共享工作台

基于 feature/breast-platform-v1，对接 Python /v1 API。首页、公共介绍、医生与病理影像工作台、患者端、临床档案及随访时间线已迁移为乳腺肿瘤主题。

## 启动

需要 Node.js 24、Python 3.12 或更新版本。Windows 双击 scripts/start-breast.bat。首次运行会建立虚拟环境并安装锁定依赖，等待完成后访问 http://127.0.0.1:5173/。

手动启动时，在 backend 目录执行 .venv/Scripts/python.exe -m scripts.local，在 frontend 目录执行 npm run dev。首次需要安装 requirements-dev.txt、运行 scripts.configure，并导入 scripts.seed_breast_demo。

## 演示

工作人员登录页提供本机医生和病理影像角色演示，患者页提供一良一恶两条虚构病例路径。所有业务均按后端 JWT 授权，患者只可查看自己的资料，临床字段和医生计划由医生维护。随访计划、患者反馈、医生复评、检查资料和留言共用同一份持久化时间线。

LOCAL_WORKFLOW_DEMO 仅由本机启动器启用，公网部署必须关闭演示登录入口并使用正式授权账号。

## 验证

前端执行 npm test、npm run build。后端执行 .venv/Scripts/python.exe -m pytest。

当前 AI 模型并未由公共前端调用，静态风险字段来自明确标记的虚构病例或医生录入。医院挂号、支付及离线推送仍需外部服务。
