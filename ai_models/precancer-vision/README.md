# 癌前病变智能视觉识别 · 模型交付包

> 模型版本 **v1.5（三域预训练）** ｜ 文档版本 **v2.0** ｜ 打包日期 2026-11-10
> 对应模型卡 `docs/25-模型卡-v1.5.md`、技术说明 `scripts/癌前病变智能视觉识别-模型技术说明-v2.0.docx`

---

## 1. 这个包里有什么

| 目录 | 内容 |
|---|---|
| `src/` | 训练、评估、推理、标定、可视化全部源码（113 个 `.py`） |
| `scripts/` | 模型技术说明 **v2.0** 文档 + 生成该文档的脚本 |
| `docs/` | 选型/数据集/模型卡 v1.0–v1.5/跨人群泛化/接口说明等 30 篇 |
| `models/current/` | `MODEL_INFO.md`、`calibration.json`、`gate.json`、`quality_model.json`、`decision_rule.json` |
| `results/` | 51 个评估结果 `json` / `csv`（指标原始记录，图片已剔除） |
| `requirements.txt` | 训练环境依赖（Python 3.13 / torch 2.11.0+cu128 / timm 1.0.30） |

## 2. 这个包里**没有**什么（重要）

| 未包含 | 原因 |
|---|---|
| `best.pt`（326.8 MB） | **超过 GitHub 单文件 100 MB 硬限制**，必须走 Git LFS 或 Release 附件，见第 4 节 |
| `datasets/`（18.6 GB）、`external/`（343 MB） | 体积过大，且原始影像涉及授权与隐私，禁止入库 |
| `results/` 下的 `.jpg` 与病例截图 | 图片可能含真实病例影像，按协作规范不入库 |
| `cbr_index.npz`、`cache/*.npz` | 由数据派生的特征/相似度索引，随数据走，不入库 |
| `.venv*/`、`logs/`、`tools/aria2*` | 环境与工具，可由 `requirements.txt` 重建 |

## 3. 怎么用

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
```

推理入口：`src/predict.py`（单图/批量）、`src/server.py`（HTTP 服务）、`src/models.py`（模型结构）。
训练入口按阶段：`step1_probe.py` → `step2_finetune.py` → `step4_merged.py` → `step5_finetune_from.py` → `step8_cv.py`。
相似病例检索：`src/cbr.py`；校准与门控：`src/calibrate_conformal.py`、`src/quality_gate.py`。

## 4. 权重怎么处理（三选一）

> ✅ **已发布（2026-11-10）**：权重已作为 Release 附件上传，直接下载即可。
> 页面：https://github.com/WuLuoshe/GoldenSeed-OralCancer-AI/releases/tag/model-v1.5
> 文件：`best.pt`（326.8 MB）｜ MD5 `1C56A58A3780DF9870EF01BB9B062981`
> 下载后放到 `models/current/best.pt`，即可用本目录的 `src/predict.py` / `src/server.py` 推理。
> 以下三种方案保留，作为无外网部署或必须入库时的备选。

**方案 A：GitHub Release 附件（推荐，最简单）**

1. 在仓库页面 `Releases → Draft a new release`，tag 例如 `model-v1.5`；
2. 把 `best.pt` 拖进附件（单文件上限 2 GB，326 MB 没问题）；
3. README 里写下载链接即可，仓库本身保持轻量。

**方案 B：Git LFS 入库（要在 clone 时拉权重）**

```powershell
git lfs install
git lfs track "*.pt"
git add .gitattributes
git add models/current/best.pt
git commit -m "feat(model): add DINOv3 v1.5 weights via LFS"
git push
```

注意：免费额度 1 GB 存储 / 1 GB 月流量，326 MB 权重每次有人 clone 都会消耗流量；且需要仓库启用 LFS。

**方案 C：不明文入库，只登记校验值**

把 `MODEL_INFO.md` 里的信息（文件名、大小、MD5）提交进去，权重放团队网盘/对象存储，README 给链接。
当前权重 MD5：`1C56A58A3780DF9870EF01BB9B062981`（已本地实算核对一致）。

## 5. 建议的上传方式

按仓库 `CONTRIBUTING.md`，不要直接推 `main`：

```powershell
git switch develop
git pull
git switch -c feature/ai-model-delivery-v1.5
# 把本包内容解到仓库的 ai_models/ 下（或与团队约定的目录）
git add ai_models
git commit -m "feat(ai): 癌前病变识别模型 v1.5 交付（代码/文档/评估结果）"
git push -u origin feature/ai-model-delivery-v1.5
# 然后在 GitHub 上开 PR 指向 develop
```

## 6. 合规提醒

- 本包已剔除原始影像、病例截图与数据集，请勿在后续提交中夹带；
- `docs/02-数据集清单与授权合规表.md` 说明了各数据集的授权状态，对外材料引用前请先核对；
- 模型定位是**筛查提示**而非诊断，交付材料中不要出现「可诊断」表述。
