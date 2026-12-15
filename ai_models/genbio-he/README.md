# HE 病灶提示模型交付包

**Powered by GenBio AI**

本包包含 GenBio‑PathFM 编码器、两套比赛分类头、冻结置信度参数、Windows 推理入口及模型说明。适用于同机运行的非商业比赛原型。模型说明、训练清单及验收原始指标可随包查阅。 [模型说明](模型说明.md) · [许可](LICENSE.txt) · [署名](NOTICE.txt)

## Windows 启动

使用 Windows x64、Python 3.13 x64 和支持 CUDA 13.0 的 NVIDIA 驱动。验收环境为 RTX 5060 Ti 8 GB、驱动 621.14、PyTorch `2.14.1+cu130`。依赖首次安装需要联网，完成后模型推理从包内加载编码器及权重。 [PyTorch 安装来源](https://pytorch.org/get-started/previous-versions/)

在解压目录打开 PowerShell。

```powershell
& .\install.ps1
& .\start.ps1 -SlidesDir 'D:\demo-slides'
```

默认端口 `8765`，监听 `127.0.0.1`。可用 `-Port 8767` 运行另一实例，另用 `-CacheDir` 指定结果缓存。已有兼容环境时可用 `-Python 'D:\pathfm\Scripts\python.exe'`。接口进程保持运行，关闭前台进程会停止服务。

包内提供数据清单与去标识化切片编号。原始 WSI、预提特征与演示缓存由使用方另行提供。需要现场样片快速打开时，可在彩排前提交一次实际样片，把成功结果留在比赛机的缓存目录。 [公开样片来源](https://gigadb.org/dataset/100439)

## 平台调用

| 动作 | 约定 |
|---|---|
| 检查接口 | `GET /health` 返回 `status` 和 `model_version`。 |
| 注册并推理 | 原图以 `<slide_id>.tif` 存入 `-SlidesDir`，写入完成后调用 `POST /inference/jobs`，示例请求体见下。命中缓存返回 HTTP 200，后台任务返回 HTTP 202。 |
| 追踪任务 | `GET /inference/jobs/{job_id}` 查询状态。`queued` 或 `running` 时可显示 `progress`，读取 `phase`、`scored_tiles`、`total_tiles`；总数为 `null` 时展示准备状态。`succeeded` 后读 `result`，`failed` 后读 `error`。 |
| 热图及候选 | `GET {result.heatmap_url}` 获取 JPEG 热图。`low_fp` 返回 0–2 个低误报提示，`quick` 为默认快筛，`expanded` 最多返回 30 个候选。 |
| 原图跳转 | `coordinate_level=0`。候选框字段为 `rank,x,y,width,height,score`，原点为原图左上角。跳转位置为 `(x + width/2, y + height/2)`。没有候选时显示「暂无达到阈值的疑似区域」。 |

```json
{"slide_id":"tumor_043"}
```

本机验收可使用正式 CAMELYON16 `tumor_043.tif` 演示阳性原图，MD5 为 `3f647de8418b5d220c074754c82a619d`。在接口已启动且对应 TIFF 已放入切片目录后运行。

```powershell
& .\.venv\Scripts\python.exe .\scripts\check_genbio_inference.py `
  --url http://127.0.0.1:8765 --source raw --slides tumor_043 --low-fp
```

每个交付文件的 SHA‑256 见 `SHA256SUMS.txt`。首次推理的耗时包含加载模型及处理整张切片，随后提交同一原图会命中对应模型版本的缓存。
