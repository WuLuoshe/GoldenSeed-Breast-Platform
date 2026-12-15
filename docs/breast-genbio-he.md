# GenBio-HE 癌灶辅助提示模型接入说明

本页说明张斌交付的 GenBio‑PathFM 乳腺癌淋巴结 H&E 转移灶提示模型（GenBio‑HE）在乳腺肿瘤全程管理平台的本地接入方式。**Powered by GenBio AI**。模型原始说明见[模型说明](../ai_models/genbio-he/模型说明.md)，交付包启动说明见 [README](../ai_models/genbio-he/README.md)，许可与署名见 [LICENSE.txt](../ai_models/genbio-he/LICENSE.txt) 和 [NOTICE.txt](../ai_models/genbio-he/NOTICE.txt)。

## 1. 模型来源与定位

- **交付内容**：张斌交付的比赛交付版 v1，包含冻结的 GenBio‑PathFM 编码器、两套比赛分类头（`weights/c16_c17` 与 `weights/reference_a`）、首提示置信度校准参数及 Windows 推理入口。分类头结构为 `4608 → 512 → 1`，分类头训练与校准使用 CAMELYON16/CAMELYON17 数据；编码器保持冻结。
- **任务定位**：用于「HE 切片癌灶识别提示」板块，输出疑似转移灶热图、原图候选框和提示分，供医生按坐标回到原图复核。它不是自动诊断结论，不替代病理医生阅片。
- **输入范围**：仅支持 `CAMELYON` 数据集中带有效像素间距（MPP）、可由 OpenSlide 读取的淋巴结 H&E 原图 `.tif`。后端与前端均校验数据集和扩展名；`ACROBAT`、`BCNB`、`.tiff` 及其他格式不开放 AI 提示。
- **外测边界**：交付模型的训练、阈值选择和性能评估均未使用 `BCNB`，当前没有 `BCNB` 外测结果；也未做 `ACROBAT` 外测。
- **候选模式**（模型服务原生返回，平台透传）：
  - `low_fp`（低误报）：每片返回 0–2 个经冻结阈值校准的候选；需要校准参数文件，缺失时该字段为 `null`。
  - `quick`（快速筛查）：默认快筛候选。
  - `expanded`（扩展复核）：按主分类头分数做 7×7 邻域抑制，最多返回 30 个候选。
- **候选坐标**：字段为 `rank, x, y, width, height, score`，原点为原图左上角，`coordinate_level=0`；交付包约定跳转位置为 `(x + width/2, y + height/2)`，前端定位以候选框中心为参考。

## 2. 目录与 Git 边界

`ai_models/genbio-he/` 随仓库同步的内容：

- 推理与数据处理脚本（`scripts/`）、模型配置与建模代码（`models/genbio-pathfm/config.json`、`configuration_genbio_pathfm.py`、`modeling_genbio_pathfm.py`）；
- 训练/验收清单与原始指标（`evidence/`）、权重配置 `weights/release_config.json`；
- Windows 安装与启动脚本 `install.ps1`、`start.ps1`，说明与许可 `README.md`、`模型说明.md`、`LICENSE.txt`、`NOTICE.txt`；
- 全部交付文件的 SHA-256 清单 `SHA256SUMS.txt`。

不随仓库同步、仅留在本机的文件（受根 `.gitignore` 与 `ai_models/genbio-he/.gitignore` 忽略）：

- 约 4.53 GB 的 `models/genbio-pathfm/model.safetensors`；
- 分类头权重 `weights/c16_c17/s0.pt`–`s2.pt` 与 `weights/reference_a/s0.pt`–`s2.pt`；
- `.venv/`、`runtime/`、`slides/`、`数据/` 等本机环境与运行时目录。

团队成员从交付包补齐上述 `model.safetensors` 与 `.pt` 权重，放到对应相对路径后，在 `ai_models/genbio-he/` 目录按 `SHA256SUMS.txt` 逐项校验，确认 SHA-256 一致后再启动。`.venv/` 不要从他人机器拷贝，按下面步骤在本机重建。示例（PowerShell）：

```powershell
cd .\ai_models\genbio-he
Get-Content .\SHA256SUMS.txt -Encoding UTF8 | ForEach-Object {
    if ($_ -match '^([0-9a-f]{64})\s+(.+)$') {
        $file = $Matches[2] -replace '/', '\'
        $actual = (Get-FileHash -Algorithm SHA256 -LiteralPath $file).Hash.ToLower()
        if ($actual -ne $Matches[1]) { throw "SHA-256 mismatch: $($Matches[2])" }
    }
}
```

## 3. 本机环境与启动

### 3.1 模型环境

- **系统要求**：Windows x64；Python 3.13 x64（`install.ps1` 通过 `py -3.13` 创建 `.venv`）；支持 CUDA 13.0 的 NVIDIA 驱动；验收环境为 RTX 5060 Ti 8 GB、驱动 621.14。
- **依赖**：`install.ps1` 从 PyTorch cu130 源安装 CUDA 版 `torch==2.14.1+cu130`，再安装包内 `requirements.txt` 并执行 `pip check` 与 CUDA 可用性检查。首次安装依赖需要联网；安装完成后推理从包内加载编码器与权重，平台启动时设置 `HF_HUB_OFFLINE=1`、`TRANSFORMERS_OFFLINE=1`。
- **安装**：

  ```powershell
  cd .\ai_models\genbio-he
  & .\install.ps1
  ```

- **单独启动模型服务**（可选，非平台托管时）：

  ```powershell
  cd .\ai_models\genbio-he
  & .\start.ps1 -SlidesDir 'D:\demo-slides'
  ```

  默认端口 `8765`、监听 `127.0.0.1`；`-SlidesDir` 目录下按 `<slide_id>.tif` 放置原图；可用 `-Port`、`-CacheDir`、`-Python` 覆盖默认值。推理接口：

  - `GET /health` 返回 `status` 与 `model_version`；
  - `POST /inference/jobs`（正文 `{"slide_id":"<stem>"}`）注册并推理，缓存命中返回 HTTP 200，后台任务返回 HTTP 202；
  - `GET /inference/jobs/{job_id}` 查询状态/进度/结果；`GET /inference/heatmaps/{heatmap}.jpg` 获取热图。

  首次推理包含加载模型与处理整张切片，同一原图重复提交命中对应模型版本缓存。

### 3.2 平台自动启动与降级

平台入口链：`scripts/start-breast.bat` → `scripts/dev-breast.py` → `backend/scripts/local.py`。`local.py` 在 `main()` 启动 API 与 worker 后调用 `start_genbio()`，仅在以下条件全部满足时自动拉起本地 GenBio 服务（`127.0.0.1:8765`）：

- `LOCAL_WORKFLOW_DEMO=1`（本地演示启动器自动设置）；
- `GENBIO_HE_AUTOSTART` 不等于 `0`；
- `GENBIO_HE_URL` 未设置，或去掉首尾空白与末尾 `/` 后等于默认 `http://127.0.0.1:8765`（显式设为空、`disabled`/`off` 或指向其他地址时均不自动启动；指向其他地址时视为由外部托管）；
- `WSI_DATA_DIR` 已配置且存在其下的 `CAMELYON` 目录；
- `ai_models/genbio-he/.venv/Scripts/python.exe`、`scripts/genbio_inference.py`、`models/genbio-pathfm/model.safetensors`（非空）及其配置文件、`weights/release_config.json` 以及 `weights/c16_c17/s0..s2.pt`、`weights/reference_a/s0..s2.pt` 存在；
- 本机 `127.0.0.1:8765` 端口未被占用。

满足条件时，`local.py` 以 `WSI_DATA_DIR/CAMELYON` 作为切片目录、`RUNTIME_DIR/genbio-cache` 作为缓存目录启动模型服务，并将 `stderr` 记录到 `RUNTIME_DIR/genbio.log`，同时将模型进程纳入后端生命周期管理；模型进程异常退出时，控制台提示 `GenBio stopped (exit ...)`，后端继续运行。任一条件不满足时，启动器打印 `GenBio skipped: missing environment, weights or CAMELYON slides.`（或端口占用提示）并跳过模型，平台自动降级：

- `/v1/wsi/ai/health` 返回 `available=false`（`status` 为 `disabled` 或 `unavailable`）；
- 阅片页「AI 癌灶辅助提示」提示服务不可用且运行按钮禁用；
- 人工 WSI 阅片、框选标注与医患工作流不受影响。

环境变量（在启动平台前的 shell 或系统环境中设置，修改后需重启后端）：

| 变量 | 作用 |
|---|---|
| `GENBIO_HE_URL` | 后端代理的目标地址。本地演示模式默认 `http://127.0.0.1:8765`；非演示模式默认空（关闭 AI）；值 `disabled`/`off`（不区分大小写）视为关闭；末尾 `/` 会被清理。设置为非默认地址时不自动拉起模型，需自行保证该地址有兼容的 GenBio 服务。 |
| `GENBIO_HE_AUTOSTART=0` | 禁止平台自动拉起模型服务，保留 `GENBIO_HE_URL` 代理配置（例如由人工用 `start.ps1` 管理模型进程）。 |

### 3.3 联调与性能参考

- 模型服务启动后，可用交付包验收脚本检查原始阳性片（需已放入切片目录）：

  ```powershell
  cd .\ai_models\genbio-he
  & .\.venv\Scripts\python.exe .\scripts\check_genbio_inference.py `
    --url http://127.0.0.1:8765 --source raw --slides tumor_043 --low-fp
  ```

  交付 README 给出的 `tumor_043.tif` MD5 为 `3f647de8418b5d220c074754c82a619d`，可作为正式 CAMELYON16 阳性原图验收样片。
- 性能口径（来自模型说明）：在已验收的 RTX 5060 Ti 主机上，比赛缓存样片请求为毫秒级；一张 3,667 图块的原始阳性 TIFF 处理约 169 秒；新切片耗时随组织面积、读盘速度和 GPU 改变。后端与前端支持后台排队和实际图块进度显示。

## 4. 平台鉴权代理接口

所有 AI 接口挂载于 `/v1/wsi` 路由，沿用工作人员鉴权（`screener` / `clinician` / `admin`）；患者门户账号访问返回 403。后端通过 `settings.GENBIO_HE_URL` 服务端代理 GenBio 服务，浏览器不直接访问 `127.0.0.1:8765`，代理请求不向 GenBio 转发用户 Authorization 头，并设置 `trust_env=False` 避免系统代理干扰。

| 接口 | 说明 |
|---|---|
| `GET /v1/wsi/ai/health` | 返回 `AiHealth`：`available`、`status`（`ok`/`disabled`/`unavailable`）、`model_version`、`detail`。后端调用 GenBio `GET /health` 并要求 `status=ok` 且包含 `model_version`；未配置 `GENBIO_HE_URL` 返回 `disabled`，调用失败返回 `unavailable`。 |
| `POST /v1/wsi/patients/{pid}/slides/{dataset}/{slide_id}/ai-jobs` | 校验患者归属与切片存在后，仅接受 `CAMELYON` 的 `.tif`（否则 422 `GENBIO_UNSUPPORTED_SLIDE`）。后端以切片文件名去扩展名作为 `slide_id` 调用 GenBio `POST /inference/jobs`；新任务返回 202，缓存命中返回 200，响应为 `AiJob`。提交成功写入审计日志 `wsi_ai_submitted`。 |
| `GET /v1/wsi/patients/{pid}/slides/{dataset}/{slide_id}/ai-jobs/{job_id}` | 轮询任务。`job_id` 必须为 64 位小写十六进制；校验患者归属、切片和 `job.slide_id` 与当前切片一致，否则 404 `GENBIO_NOT_FOUND`。返回 `AiJob`（`job_id`、`slide_id`、`status`、`progress`、`result`、`error`）。 |
| `GET /v1/wsi/ai/heatmaps/{heatmap_name}` | 代理热图 JPEG。`heatmap_name` 必须匹配 64 位小写十六进制加 `.jpg`；后端校验上游 `Content-Type` 为 `image/jpeg`，响应头设置 `Cache-Control: private, no-store`。 |

`AiJob.result` 中的 `heatmap_url` 由后端重写为 `/v1/wsi/ai/heatmaps/<64位hex>.jpg`，若上游返回非预期 URL 或结构校验失败，按 503 `GENBIO_UNAVAILABLE` 处理。AI 服务未启动或不可达时，健康检查返回 `unavailable`，任务提交/轮询/热图接口返回 503 `GENBIO_UNAVAILABLE`。这些接口已包含在 `backend/docs/openapi.json` 中，并由后端 OpenAPI 快照测试校验。

## 5. 前端「AI 癌灶辅助提示」

功能位于病理阅片工作台（`frontend/src/pages/WsiWorkspace.tsx`）右侧栏，标题为「AI 癌灶辅助提示」，仅对 `CAMELYON` `.tif` 切片开放：

- **服务状态**：页面加载时请求 `/v1/wsi/ai/health`；服务未启用时提示「AI 服务未启用」，服务暂不可用时提示「AI 服务暂不可用」并提供「重新检查」按钮（适配模型启动阶段校验 4.53 GB 权重的数秒延迟），同时禁用「运行 AI 癌灶提示」按钮（人工框选或保存锁定期间同样禁用），人工阅片、框选与保存不受影响。
- **运行与进度**：点击运行后提交任务并每 1.5 秒轮询；运行中显示中文阶段与进度（排队中 / 准备中 / 分析图块 / 生成热图 · `scored_tiles / total_tiles`，总数为 `null` 时显示「待统计」）；任务失败时显示错误信息；结果返回后校验 `coordinate_level=0` 且宽高与当前切片一致，否则提示「结果坐标与当前切片不一致，已停止显示。」
- **候选模式**：支持「低误报」（默认，`low_fp`）、「快速筛查」（`quick`）、「扩展候选」（`expanded`）切换，并显示已分析图块数与耗时；低误报无校准结果时提示「未提供低误报校准结果，请切换候选模式。」，无候选时显示「暂无达到阈值的疑似区域」。
- **候选操作**：候选列表显示排名、原图坐标与提示分，点击定位按钮在 OpenSeadragon 视图中跳转到候选区域并高亮；「采纳为人工标注」会生成一条普通人工标注（UUID + 原图坐标）并写入当前患者档案，需由医生主动点击，不会自动写入诊断或报告。
- **热力图叠加**：勾选「叠加热力图」后带鉴权获取热图并叠加在原图上，可调透明度；加载失败提示「热力图加载失败，请关闭后重新开启。」
- **文案边界**：面板固定显示「GenBio-PathFM · CAMELYON 辅助提示，仅供参考，须由医生复核确认」；筛查页面「AI 与数据支持边界」同步提示 CAMELYON 淋巴结 H&E 辅助提示须由医生复核、BCNB 外部验证仍待完成。

## 6. 合规红线与已知指标边界

以下口径严格对齐[模型说明](../ai_models/genbio-he/模型说明.md)：

### 6.1 使用范围与合规红线

- 模型用于**本机非商业比赛展示和疑似区域复核**，属于辅助提示；输出的分数用于候选排序和筛选，前端应显示提示位置或排名，由医生逐个复核，不能作为自动诊断结论，也不能据此宣称病灶类别、病理分期或所有病灶检出率。
- 输入限于带有效 MPP、可由 OpenSlide 读取的淋巴结 H&E 原始 TIFF；本平台接入进一步限定为 `CAMELYON` `.tif`。不将模型用于 BCNB、ACROBAT 或医院内部切片并对外宣称已外测。
- 未做 `BCNB` 外测，当前没有 BCNB 外测结果；未做 `ACROBAT` 外测。CAMELYON17 发布核验仅 8 例新病例，来自训练覆盖过的中心 0、2，跨地区、扫描仪和染色差异尚缺更大独立验证；BCNB 与医院内部切片外测仍待完成。
- GenBio 原始编码器及权重按随包 [GenBio AI Community License Agreement](../ai_models/genbio-he/LICENSE.txt) 提供，适用范围以原许可为准（非商业用途；保留版权与署名声明，相关界面、文档需显著标注 `Powered by GenBio AI`；对输出使用限制以许可条款为准）。项目训练的分类头与校准参数单独列出，见 [NOTICE.txt](../ai_models/genbio-he/NOTICE.txt)。
- 严禁将 `model.safetensors`、`.pt` 权重、`.venv/` 或任何患者/原始切片数据提交进 Git 仓库；原始 WSI 保存在仓库外（默认与项目同级的 `datasets-public`）；模型指纹与权重校验以 `SHA256SUMS.txt` 为准。

### 6.2 冻结版指标（低误报模式，直接应用同一冻结阈值）

> 指标来源：[CAMELYON16 原始指标](../ai_models/genbio-he/evidence/camelyon16-release.json)、[CAMELYON17 原始指标](../ai_models/genbio-he/evidence/camelyon17-release.json)。测试时使用 XML 或对应标注判定候选与病灶的交叠，一个病灶只计一次命中，重复提示与未命中提示均计入误报。小病灶指面积小于 `0.5 mm²` 的病灶。

| 指标 | CAMELYON16 冻结回归 | CAMELYON17 新病例 |
|---|---:|---:|
| 切片数 | 129 | 8 |
| 至少定位一处标注病灶的阳性片 | 49/49 | 4/4 |
| 病灶命中 | 73 | 5 |
| 其中小病灶命中 | 46 | 3 |
| 候选精确率（命中数 ÷ 提示总数） | 39.9%（73/183） | 41.7%（5/12） |
| 全集平均误报 | 0.853 次/片 | 0.875 次/片 |
| 阴性片平均误报 | 1.088 次/阴性片 | 1.000 次/阴性片 |

- **49/49 的准确含义**：表示每张阳性片至少有一处正确提示；病灶类别、病理分期以及所有病灶的检出率不由这个数字衡量。
- **数据与划分口径**：CAMELYON16 训练使用原 32 张开发片（16 阳、16 阴）加 24 张增量片（12 阳、12 阴），合计 56 张训练分类头；32 张的四折预测用于置信度校准；另有 8 张工程验收片；129 张冻结回归片（49 阳、80 阴）与训练清单分开。CAMELYON17 中心 0、2 的 8 张用于继续训练，另留出 8 张新病例（4 阳、4 阴）用于发布验证。BCNB 未参与训练、阈值选择或性能评估。
- **已知缺陷边界**：
  - 候选误报仍明显：CAMELYON16 阴性切片平均 1.088 个误报；直接收紧低误报阈值会减少提示，但可能丢失部分阳性片或小病灶。
  - 小病灶和边界病灶容易漏检：固定读窗和采样网格会稀释微小病灶信号；每片最多 2 个低误报提示也会限制多病灶切片的覆盖（扩展复核最多 30 个候选）。
  - 泛化证据范围有限：CAMELYON17 发布核验仅 8 个新病例且来自训练覆盖过的两个中心；跨地区、扫描仪和染色差异尚缺更大独立验证；BCNB 与医院内部切片外测仍待完成。
  - 数据溯源限制：CAMELYON16 现有记录可追踪切片编号与项目内图块标注规则；CAMELYON16 开发切分按切片，病例级映射未能完整核验。

## 7. 当前实现与验证状态

- **已完成**：
  - 模型交付目录与 Git 边界、`SHA256SUMS.txt` 校验入口和本机环境说明；
  - 后端鉴权代理接口 `/v1/wsi/ai/health`、`/v1/wsi/patients/{pid}/slides/{dataset}/{slide_id}/ai-jobs`（含轮询 `/{job_id}`）与 `/v1/wsi/ai/heatmaps/{heatmap_name}`，仅工作人员可访问、仅接受 `CAMELYON` `.tif`，并包含上游响应校验与降级处理；
  - 前端阅片页「AI 癌灶辅助提示」面板：低误报/快速筛查/扩展候选模式、热力图叠加与透明度、坐标定位、手动采纳为人工标注；
  - 本地启动器 `backend/scripts/local.py` 按条件自动拉起 GenBio 服务与降级，支持 `GENBIO_HE_URL`、`GENBIO_HE_AUTOSTART=0`；
  - OpenAPI 快照已包含 AI 接口；后端单测覆盖 AI 鉴权与输入校验、降级健康检查、Mock 代理与审计、OpenAPI 快照（`backend/tests/test_wsi_routes.py`）；前端单测覆盖 AI 面板离线降级、数据集/扩展名限制、运行进度、低误报空结果与校准缺失、候选模式与透明度显示（`frontend/tests/wsiAi.test.tsx`）。
  - 本机 RTX 5060 Laptop GPU 实测跑通完整链路：通过 `backend/scripts/local.py` 自动拉起后端与 `127.0.0.1:8765` GenBio 服务，对 `CAMELYON/normal_108.tif`（45,056 × 35,840）完成真实 CUDA 推理（`scored_tiles=3745`、`seconds=267.55`、`low_fp=2`、`quick=2`、`expanded=30`），并通过 `/v1/wsi/ai/heatmaps/...` 成功获取 1,779,387 字节 JPEG 热图（`normal_108.tif` 为阴性切片，结果印证了文档所述约 1.088 次/阴性片的误报边界，须由医生人工复核）。
- **待完成**：使用真实阳性原图（如 `tumor_043.tif`）的现场浏览器端到端回归，以及 BCNB / ACROBAT 独立外部测试验证。
