# 从一笔订单到一张海报

```mermaid
flowchart TD
    A[Vue 经营驾驶舱] --> B[FastAPI 工作区与权限]
    C[经营工作台] --> B
    B --> D[订单批次与 SQLite 指标]
    D --> E[问数计划与口径校验]
    D --> F[SKU 快照与规则建议]
    F --> G[创意任务队列]
    G --> H[商品信息与卖点]
    H --> I[文案]
    I --> J{复核}
    J -->|可修订| K[修订一次并复审]
    K --> L[海报与可选视频]
    J -->|完成| L
    L --> M[素材与执行记录]
```

## 为什么冻结商品快照

在 [catalog.py](../backend/engine/creative/catalog.py) 里，统计周期只接受固定批次的 7、14 或 30 天。任务创建后保留商品与策略快照，便于对照生成结果。退款占比较高时提醒用户核对规格。这个信号不能证明退款原因。

## 问数与生成分开验证

[query_bi.py](../backend/engine/query_bi.py) 负责查询校验和执行。[问数用例](../tests/test_bi.py) 同时检查固定金额、含糊指标、数据范围和非法请求。金额断言以分为单位。经营数据与模型生成的解释应分别核对。

## 失败时发生什么

[工作流](../backend/engine/creative/workflow.py) 使用 LangGraph 条件边控制修订次数。部分供应商错误会转入本地模板，同时记录警告。任务完成不代表质量合格，需检查报告的 quality、warnings 和 trace。外部调用的耗时及用量取决于供应商回执。未启用外部视觉服务且缺少本地权重时，上传照片需要人工核实。

[任务管理](../backend/engine/creative/jobs.py) 保存任务状态，重试生成新任务。进程中断后避免自动重复提交计费请求。后台复核进程由主服务管理，/healthz 检查数据库，/readyz 检查进程心跳。每个数据目录只启动一个主服务。

## 部署边界

本地工作区使用 SQLite。可选 Compose 使用 MySQL 8.4 保存工作区数据，业务数据仍有本地文件。复制 .env.example 为 .env，分别设置随机 OP21_SETUP 和 OP21_DB_PASSWORD，运行 docker compose -p officepilot-public up --build。首次访问 http://127.0.0.1:18721/#setup=替换为初始化口令 。请勿分享此链接。容器路径未经过本机实测，默认仅绑定回环地址。不要用真实业务数据做公网演示。

