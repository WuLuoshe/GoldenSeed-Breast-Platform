# 乳腺智护 · 网站与 PWA 上线部署指南

本指南用于将 [GoldenSeed-Breast-Platform](../README.md) 从本机调试模式部署为**公网可访问的网站 + 手机/桌面可安装的 PWA 应用**，并启用**面向真实试用的实名鉴权 + 管理员演示控制台**模式。

> 免责声明：本系统属于竞赛科研原型，所有演示病例、影像与 AI 指标仅用于展示与科研验证，不构成临床诊断或治疗建议。

---

## 1. 部署前准备

- **云服务器**：建议 Ubuntu 22.04 / 24.04（2 核 4G 起步；如需挂载多张 WSI 切片建议 4 核 8G），已安装 Docker 与 Docker Compose v2（`docker compose version` 可用）。
- **端口开放**：防火墙 / 安全组放行 `80`（HTTP）与 `443`（HTTPS）。
- **域名（强烈建议）**：
  - 手机浏览器安装 PWA 到桌面（以及摄像头/剪贴板等浏览器能力）要求网站运行在 **HTTPS** 下。
  - 将域名 `A` 记录解析到云服务器公网 IP 即可配合 Caddy 自动签发免费证书。

---

## 2. 一键初始化与启动（网站全栈）

在服务器进入项目根目录 `GoldenSeed-Breast-Platform/`：

### 2.1 生成 `.env` 与高强度随机密码

先复制模板并生成随机密码（所有工作人员与数据库密码均须至少 24 字节且彼此独立）：

```bash
cp .env.example .env
python3 - <<'PY'
import secrets
from pathlib import Path

keys = [
    "POSTGRES_OWNER_PASSWORD",
    "POSTGRES_APP_PASSWORD",
    "MINIO_ROOT_PASSWORD",
    "SCREENER_PASSWORD",
    "SCREENER2_PASSWORD",
    "CLINICIAN_PASSWORD",
    "ADMIN_PASSWORD",
]
lines = Path(".env").read_text(encoding="utf-8").splitlines()
out = []
for line in lines:
    k, sep, v = line.partition("=")
    if sep and k in keys and not v.strip():
        out.append(f"{k}={secrets.token_hex(24)}")
    else:
        out.append(line)
Path(".env").write_text("\n".join(out) + "\n", encoding="utf-8")
print("Generated credentials in .env")
PY
chmod 600 .env
```

查看管理员登录密码（妥善保管，不要提交到 Git）：

```bash
grep '^ADMIN_PASSWORD=' .env
```

> 如需自行指定更易记忆的管理员密码，直接修改 `.env` 中的 `ADMIN_PASSWORD` 即可（长度必须 ≥ 24 个字符，且不能与其他工作人员密码重复）。

### 2.2 启动全部服务

```bash
docker compose up -d --build
```

该命令会自动完成：
1. 启动 `postgres`、`redis`、`minio`；
2. `bootstrap` 初始化加密密钥卷和对象存储桶；
3. `migrate` 执行 Alembic 数据库迁移；
4. `api` 启动 FastAPI 后端，并通过 `seed` 自动导入良性/恶性/待定演示病例；
5. `worker` / `beat` 启动异步任务队列；
6. `web` 构建 React 前端与 PWA 资源，通过 Nginx 对外提供服务并反代 `/v1/`、`/api/patient`、`/health`。

查看运行状态：

```bash
docker compose ps
```

---

## 3. 配置域名与自动 HTTPS（推荐，PWA 必需）

如果没有先配域名，直接访问 `http://服务器IP/` 即可试用网页，但手机无法完整触发 PWA 桌面安装。绑定域名并开启 HTTPS 的步骤：

1. 修改 `.env`，让 Docker 内的 Nginx 只监听本机 `127.0.0.1:8080`：
   ```env
   WEB_PORT=127.0.0.1:8080
   ```
   更新容器端口：`docker compose up -d web`
2. 在宿主机安装 Caddy，复制 [Caddyfile.example](../Caddyfile.example) 到 `/etc/caddy/Caddyfile`，把 `breast.example.com` 改为你的真实域名：
   ```caddyfile
   your-domain.com {
       reverse_proxy 127.0.0.1:8080
   }
   ```
3. 重载 Caddy：`sudo systemctl reload caddy`。Caddy 会自动申请并续期 Let's Encrypt HTTPS 证书。

---

## 4. 真实试用与「管理员负责演示」操作流程

公网部署时，系统**默认关闭**未登录免密演示按钮（`/v1/demo-session` 返回 `403`），避免陌生访客绕过登录。

### 4.1 管理员登录与一键切换演示视角
1. 打开网站 `/staff/login`，选择「医护 / 影像人员」；
2. 输入账号 `admin` 和 `.env` 中设置的 `ADMIN_PASSWORD` 登录；
3. 进入任意患者的「**个人中心**」页面，即可看到「**管理员演示控制台**」：
   - 可一键切换为：**医生视角**、**影像 / WSI 视角**、**当前患者视角**、**良性患者演示视角**、**恶性患者演示视角**；
   - 切换后页面顶部会出现提示条和「**返回管理员账号**」按钮，答辩/演示结束点一下即可切回管理员，无需重新输密码。

### 4.2 给现场试用者发放患者端账号
1. 管理员在「患者列表」选择任意仿真病例，进入其「**个人中心**」；
2. 在「**为当前患者生成试用门户账号**」卡片中设置一个不少于 8 位的试用密码并提交（若该病例已有账号，可点击「重置并重新生成」）；
3. 把生成的 `pt_...` 账号和密码发给试用者，对方即可在手机端 `/patient/login` 登录体验患者随访、打卡与医患沟通。

---

## 5. 手机端安装成桌面快捷应用（PWA）

用手机打开已启用 HTTPS 的网站后：
- **安卓（Chrome / Edge / 主流浏览器）**：在工作台「个人中心」点击「**添加到桌面应用**」按钮，或在浏览器右上角菜单选择「安装应用 / 添加到主屏幕」。
- **iPhone / iPad（Safari）**：点击底部分享图标 → 选择「**添加到主屏幕**」→ 确认名称「乳腺智护」。

安装后手机桌面会出现独立应用图标，点击即以全屏独立窗口启动，无浏览器地址栏；且系统 Service Worker 严格屏蔽了对 `/v1/`、`/api/` 等敏感接口的缓存，兼顾离线壳加载速度与医疗数据隐私。

---

## 6. 可选：挂载 WSI 病理切片与远程 GPU 模型

- **挂载公开 WSI 病理切片**：
  将 `CAMELYON` / `ACROBAT` / `BCNB` 切片目录上传到服务器（例如 `/srv/wsi-data`），在 `.env` 中设置：
  ```env
  HOST_WSI_DIR=/srv/wsi-data
  ```
  然后执行 `docker compose up -d api`。
- **接入远程 GenBio-HE GPU 推理服务**：
  如果另有一台带 GPU 的机器运行 `ai_models/genbio-he/scripts/genbio_inference.py`，在 `.env` 中配置其可达地址（例如内网/隧道地址）：
  ```env
  GENBIO_HE_URL=http://your-gpu-host:8765
  ```
  然后执行 `docker compose up -d api`。未配置时系统保持基础功能可用，不阻塞网站运行。
