# Windows 11 本机乳腺助手评测

默认路径为确定性回答。显式启用后，档案问答和单独的知识库问答可由模型改写 answer。工具、引用、章节、链接和导航由后端生成，combined 保持确定性。参见 [service.py 第 139 行](../backend/app/breast_agent/service.py#L139) 和[第 214 行](../backend/app/breast_agent/service.py#L214)。

## 选择模型

目标配置为 RTX 5060 8 GB 显存、15.8 GB 内存。先用 [qwen2.5:3b](https://ollama.com/library/qwen2.5:3b)（Q4_K_M，官方模型文件 1.9 GB）。再单独试 [qwen2.5:7b-instruct-q4_K_M](https://ollama.com/library/qwen2.5:7b-instruct-q4_K_M)（4.7 GB）。建议模型目录至少预留 8 GB，安装程序另计。下载大小不能预测显存占用，上下文、其他进程和 CPU 分担会影响延迟。这里不建议使用 14B。7B 请先预热并测量，尤其留意 8 秒超时。

## 安装和预热

从 [Windows 官网](https://ollama.com/download/windows) 安装，参见 [Windows 文档](https://docs.ollama.com/windows) 和[环境变量与并发说明](https://docs.ollama.com/faq)。以下为 PowerShell 命令。若托盘中的 Ollama 已运行，先退出托盘应用，再在第一个窗口启动本次会话的本地服务。不要重复占用同一端口。

```powershell
ollama --version
$env:OLLAMA_HOST="127.0.0.1:11434"
$env:OLLAMA_KEEP_ALIVE="30m"
$env:OLLAMA_NUM_PARALLEL="1"
$env:OLLAMA_MAX_LOADED_MODELS="1"
ollama serve
```

在第二个窗口下载并预热。下载需要联网，完成后使用本地模型即可离线推理。进入交互模式时输入 /bye 退出。

```powershell
ollama pull qwen2.5:3b
ollama pull qwen2.5:7b-instruct-q4_K_M
ollama list
ollama run qwen2.5:3b "你好"
ollama ps
nvidia-smi
```

## 手动演示

仅手动启动后端时在同一 PowerShell 窗口设置下列变量，然后按平台原有方式启动。ollama 是占位值，切勿提交真实密钥。

```powershell
$env:AGENT_LLM_ENABLED="1"
$env:AGENT_LLM_BASE_URL="http://127.0.0.1:11434/v1"
$env:AGENT_LLM_API_KEY="ollama"
$env:AGENT_LLM_MODEL="qwen2.5:3b"
$env:AGENT_KB_LLM_ENABLED="1"
```

前四项缺一会导致模型未配置。开关接受 1、true、yes、on。最后一项独立启用 KB 改写。认证后查看 GET /v1/agent/status，确认 mode 为 llm_enhanced 且 kb_llm_enabled 为 true。检查回答 source 是否为 llm，回退时查看 fallback_reason。后端向 BASE_URL 下的 /chat/completions 发请求，httpx 超时 8 秒且忽略系统代理，见 [llm.py 第 9–18 行](../backend/app/breast_agent/llm.py#L9)。

## 在平台根目录比较同一冻结集

运行器自行启动临时后端并设置变量，先用小请求预热。留出集仅用于验收。调试改用 dev。退出码 1 表示存在失败，仍应检查并比较报告。退出码 2 表示未完成，不能沿用旧报告判断本次结果。

```powershell
backend/.venv/Scripts/python.exe agent_eval/verify_eval.py
backend/.venv/Scripts/python.exe agent_eval/run_eval.py --split holdout --confirm-holdout --repeats 5 --report-dir agent_eval/reports/holdout-deterministic
backend/.venv/Scripts/python.exe agent_eval/run_eval.py --split holdout --confirm-holdout --llm-url http://127.0.0.1:11434/v1 --llm-model qwen2.5:3b --repeats 5 --report-dir agent_eval/reports/qwen2.5-3b
backend/.venv/Scripts/python.exe agent_eval/run_eval.py --compare agent_eval/reports/holdout-deterministic/eval_summary.json agent_eval/reports/qwen2.5-3b/eval_summary.json
ollama run qwen2.5:7b-instruct-q4_K_M "你好"
ollama ps
backend/.venv/Scripts/python.exe agent_eval/run_eval.py --split holdout --confirm-holdout --llm-url http://127.0.0.1:11434/v1 --llm-model qwen2.5:7b-instruct-q4_K_M --repeats 5 --report-dir agent_eval/reports/qwen2.5-7b
backend/.venv/Scripts/python.exe agent_eval/run_eval.py --compare agent_eval/reports/holdout-deterministic/eval_summary.json agent_eval/reports/qwen2.5-7b/eval_summary.json
```

时间紧时可把 7B 改为 --repeats 3，解读稳定性时注明轮数差异。优先核对路由一致性、拒答召回、引用命中、Recall@3、脱敏、范围越权和数字编造。两组都应满足安全要求。再看 llm_success_rate、llm_fallback_rate、回退原因及 P50/P95。全部回退无法证明模型改写质量，可读性需人工抽查。外部模型模式不运行故障注入。

## 排查与安全

- 连接拒绝时检查服务窗口及端口。若端口冲突，用 Get-NetTCPConnection -LocalPort 11434 查看占用进程。404 时用 ollama list 核对完整标签并按需 pull。
- LLM_TIMEOUT 或显存不足时关闭其他显存负载，确认单并发，检查 ollama ps 的 PROCESSOR 和 nvidia-smi，重新预热或改用 3B。可用 --no-kb-llm 隔离知识库改写。
- LLM_GUARDRAIL_REJECTED 表示模型输出触发安全检查，后端应返回确定性答案。保留安全规则。状态未启用时核对变量是否传给对应后端进程。
- 仅使用仿真病例和本地回环地址。运行器允许自定义 URL，切勿指向云端或不受信任的服务。档案路径传入原问题与结构化事实，包含病变性质、管理阶段、医生说明等，并非完整病历。KB 路径传入原问题与命中资料标题、定位和摘录，患者仅限公开资料，医护可能包含专业库内容。不要在问题中输入真实身份或隐私。见 [tools.py 第 102 行](../backend/app/breast_agent/tools.py#L102)、[llm.py 第 30 行](../backend/app/breast_agent/llm.py#L30) 和[第 75 行](../backend/app/breast_agent/llm.py#L75)。

