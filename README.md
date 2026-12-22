![OfficePilot · 模拟店群订单数据](docs/cover.svg)

# OfficePilot · 从经营数据到营销创意

[English](README_EN.md) · [评测与 Agent 回放](docs/evaluation.md) · [架构与设计取舍](docs/architecture.md) · [查看实际界面](docs/creative.png) · [示例海报](docs/poster.png)

一家店的退款占比偏高，商品文案能做什么？OfficePilot 先核对订单和贡献利润，再把「提醒顾客核对尺寸」写进纸袋文案。你可以沿着执行记录查看每一步用了什么数据、做了什么检查。安装依赖后，模拟店群可以离线运行。

| 本地验收 | 实测结果 |
|---|---|
| ChatBI | 16 个固定场景全部通过，48 次进程内请求中位数 23.7 ms |
| 协作 Agent | 两人同时验收同一版本，只写入一条跟踪记录 |
| 营销工作流 | 从画面测量到海报排版共 5 步，可查阅执行记录 |

[查看口径与限制](docs/evaluation.md) · [下载原始评测数据](docs/benchmark.json) · [阅读工作流代码](backend/engine/creative/workflow.py)

![在模拟店群选择纸袋，生成带尺寸提示的文案和海报](docs/demo.gif)

*两帧实机演示，已压缩等待时间。示例使用预标注插画、本地文案模板和 Pillow 排版。*

## 用一个商品走完流程

1. 首次启动后用浏览器自动打开的页面创建管理员，密码至少 10 位。初始化链接含一次性口令，请勿转发。
2. 进入经营工作台，在智能问数中试试「2026年11月贡献利润」。模拟数据回归用例的预期结果为 233,400.71 元。改问「2026年11月利润」，观察指标澄清。
3. 打开「营销创意中心」，选择模拟店群、近 7 天和 OP0014。样例销售 42 件，贡献利润 693.55 元。退款占比触发了规格提醒，系统不会据此推断消费者为什么退款。
4. 选本机制作，首次建议取消短视频，点击「生成营销素材」。检查文案是否提醒核对尺寸，在执行记录中查看生成步骤、质量检查与提示词。换成自己的照片后请人工确认图文一致。

## 启动

准备 Python 3.12、Node.js 22 和 npm。Windows 可在解压目录双击 **start.cmd**，首次需联网安装依赖。已安装依赖且前端构建完成后，运行 `.venv\Scripts\python.exe backend\server.py` 即可再次启动。

手动安装时，在项目根目录执行以下命令。Windows 使用 PowerShell。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
npm ci --prefix frontend
npm run build --prefix frontend
.\.venv\Scripts\python.exe backend/server.py
```

默认监听 http://127.0.0.1:18721 ，本地 SQLite 工作区保存在 data/。首次请使用自动打开的链接。按 Ctrl+C 关闭。仅供本机体验，使用独立账号和模拟数据。

## 从哪里读代码

| 想了解的问题 | 入口 |
|---|---|
| 问数如何校验指标与查询范围 | [查询校验](backend/engine/query_bi.py) · [测试](tests/test_bi.py) |
| 商品数据怎样影响生成策略 | [SKU 快照](backend/engine/creative/catalog.py) |
| 哪些问题会触发文案修订 | [LangGraph 工作流](backend/engine/creative/workflow.py) · [检查规则](backend/engine/creative/prompts.py) |
| 为什么重试会创建新任务 | [任务队列](backend/engine/creative/jobs.py) |
| 如何处理权限、复核和协作 | [工作区服务](backend/service/) · [集成测试](tests/test_company.py) |

前端由 Vue 3 + TypeScript 驾驶舱和原生 JavaScript 经营工作台组成。后端采用 FastAPI，按需启用外部模型服务。图文质检分数只代表内置规则的检查结果。

## 选配与限制

- 本地模式无需 .env。若启用外部生成，可复制 .env.example 为 .env，配置 MODEL_URL、MODEL_NAME、MODEL_KEY 或 DASHSCOPE_API_KEY。DeepSeek 文本适配器使用 https://api.deepseek.com/chat/completions 和 deepseek- 开头的模型名。请确认数据发送范围和费用再使用。
- 未包含 CLIP、FastWan 权重、商业部署配置或 Windows 专用数据源凭据。离线短片使用本地排版和 FFmpeg，生成式视频及特定企业连接器在默认包中不可用。
- [容器部署说明](docs/architecture.md) 为可选路径。实际验证环境为 Windows、Python 3.12 和本地 SQLite。未验证公网部署、计费模型或 GPU 推理。

## 验证

在已激活的虚拟环境执行以下命令。测试脚本分进程运行，避免服务全局状态互相污染。

```sh
python -m pip install pytest
python scripts/check.py
python scripts/smoke.py
python scripts/evaluate.py
python scripts/check.py --replay
```

当前发布候选版在干净源码副本中通过 21 项工作区测试和 23 项问数及创意测试。启动检查另外验证数据库、后台进程心跳、登录页和工作台。模型响应使用测试替身，结果不代表模型准确率。

发布时只使用 Git 跟踪的文件。不要提交 .env、运行数据、备份、输出、模型权重或真实订单。
