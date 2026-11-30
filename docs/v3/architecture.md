# v3 系统架构

日期：2026-11-30。依据：[ADR-004](../../adr/ADR-004-v3-event-log-and-3d-town.md)。适用目录：`backend/`、`frontend/`、`shared/`、`scripts/`。

## 摘要

服务端仍拥有唯一世界事实。v3 的变化在于“事实”的形态：不再是一份被反复改写的 JSON，而是一条只追加的事件日志加上由它折叠出的状态。模拟宿主是唯一写者；API 只投递命令、读取投影；浏览器把状态渲染成三维水乡并提供游戏化界面。

```mermaid
flowchart LR
  subgraph Browser
    HUD[Vue HUD 与面板] --> Store[状态仓库]
    Store --> WS[WebSocket 客户端]
    Store --> World3D[Three.js 水乡场景]
  end
  WS <--> API[FastAPI 路由]
  API -- 写命令 --> Inbox[(command_inbox)]
  Inbox --> Sim[SimHost 模拟宿主]
  Sim --> Kernel[确定性内核 decide/evolve]
  Sim -- 追加 --> Log[(events + snapshots)]
  Log --> Proj[投影：价格、日报、摘要]
  API -- 读 --> Log
  API -- 读 --> Proj
  API --> AI[LangGraph 规划 / 日报]
  AI --> Provider[OpenAI 兼容 HTTPS 接口]
  AI -- 动作调用 --> Inbox
```

## 目录

```text
backend/app/
  kernel/        纯规则：内容表、状态、事件、PCG32、时钟、decide/evolve、不变量
    systems/     需求、生产、市场、订单簿、住宅睡眠、家庭、天气季节、导演、议事、成长、社交
  minds/         反射层效用 AI、习惯作息、深思决策点、记忆与流言、分身风格与委托契约
  sim/           SimHost 主循环、事件仓库、快照、回放、命令收件箱
  api/           认证、世界、市场、订单、议事、消息、分身、归档、历史、实时
  ai/            OpenAI 兼容接口适配、LangGraph 规划图、日报写作、提示词
  infra/         配置、数据库、ORM 模型、加密、遥测、迁移
  protocol.py    线上消息模型（生成 TypeScript 类型的唯一来源）
backend/migrations/  Alembic
backend/tests/       单元、性质、黄金回放、接口、模型评测
shared/world-map.json  地形、河道、桥、建筑、地点、街区（由 scripts/gen_map.py 生成）
frontend/src/
  world3d/       渲染器、相机、地形、水面、建筑、植被、人物、光照、天气、拾取、回放
  ui/            HUD、面板、对话框、日报、时间轴
  state/         仓库、协议客户端、生成的类型
  audio/         程序化环境声
```

## 内核

**状态**是可 JSON 序列化的字典，含 `tick`、`rng`、`weather`、`season`、`agents`、`market`、`book`（订单簿）、`projects`、`proposals`、`params`（可议参数）、`treasury`、`director` 等。

**命令**分两类：玩家/分身发起的动作命令（如 `act`、`post_order`、`vote`），以及 `tick`。`decide` 在工作副本上运行，每产出一条事件立即 `evolve`，后续规则看到的是最新状态；任何校验失败都抛出 `RuleError`，整条命令的事件全部丢弃。

**事件**有统一外壳：`seq`、`tick`、`type`、`actor`、`data`、`text`（中文叙述，供日志与日报使用）。`evolve` 只依赖事件本身与状态，不抽随机数。

**确定性**：随机数来自状态内的 PCG32；同一命令序列得到同一事件序列。时间只来自 `tick`。集合遍历一律排序。

**不变量**（每条命令后检查）：资金守恒（国库 + 居民现金 + 托管资金 = 总量）；库存与现金非负；精力、饥饿在 0–100；睡着的居民不执行动作；同一订单只结算一次。

## 时间

一天仍为 144 tick，每 tick 为游戏内 10 分钟；默认 `TOWN_DAY_MINUTES=30`，换算为每 12.5 秒一个 tick（现实一分钟约为游戏 48 分钟）。可统一设为 20 / 30 / 45；旧的显式 `TOWN_TICK_SECONDS` 覆盖值仍兼容，但通常应移除。tick 0 是第 1 天 08:00，首个午夜还有 20 分钟，不是完整一天。每季 4 天，停服时不补算。

移动由同一个 SimHost 每 `TOWN_STRIDE_SECONDS=0.5` 秒发出内部 `stride` 命令，一次一格，写入相同事件日志。生产、需求、睡眠、天气和每日事件仍由 tick 驱动；到达目的地后的前往/回家/睡下立即完成；其他行动在到达的那一步就开始干活阶段（任务上记 `work_from`/`stay_until`，到期的 tick 才结算），开始前用一次“预演结算”（`actions.rehearse`，在 `tx.attempt` 中执行后整体回滚）检查能否成功。宿主发出 `tick(walk=False)` 防止重复走路；直接内核 tick 保留历史行为以兼容旧脚本。没有新增存档字段或数据库迁移。

命令收件箱仍每不超过 250 毫秒检查，内嵌模式可即时唤醒。心跳、会话、请求超时和模型限制仍用现实秒。所有客户端从 `/api/catalog.time` 读取同一速度，`hello` 和 `frame.clock` 的 `tick_progress` 用于太阳与时钟插值；API 进程重启后的相位在首次收到 tick 时重新对齐，最大一个 tick 内校准。回看历史时不外推时间。

## 进程与持久化

| 表 | 内容 |
| --- | --- |
| `events` | 全部事件，按 `seq` 递增；索引 `tick`、`actor`、`type` |
| `snapshots` | 每日黎明一份完整状态，供启动和回放 |
| `command_inbox` | 待处理命令、状态（pending/applied/rejected）、结果 |
| `users` / `sessions` | 账号与登录会话 |
| `model_configs` / `model_calls` | 每人加密的模型连接与调用记录 |
| `messages` | 私信 |
| `newspapers` | 每日日报 |
| `archives` | 个人归档（只恢复本人计划、契约与习惯） |
| `departures` | 离开检查点，供“离开期间”摘要 |

SimHost 循环：取出收件箱中的命令 → 逐条 `decide` → 到点时执行 `tick` → 在一个数据库事务中写入事件、更新命令结果、按需写快照 → 发布新的 `seq`。API 端的广播器追踪 `events.seq`，把新事件和变化后的公开状态推送给连接。内嵌模式与独立模式（`python -m app.sim`）共用同一实现。

## 实时协议

1. 连接后服务器发送 `hello`：完整公开状态 + 本人私有状态 + 当前 `seq`。
2. 之后每个提交批次发送 `frame`：`seq`、`tick`、居民紧凑状态（位置、朝向、活动、气泡）、本批事件、发生变化的状态分区（市场、订单簿、项目、议案等）。
3. 客户端发现 `seq` 不连续时请求重同步。
4. 心跳每 5 秒一次，20 秒无心跳视为离线，触发分身接管。

## AI

- 连接方式保持 v2：玩家填写 HTTPS 基础地址、API Key、模型名；请求 `基础地址/chat/completions`，Bearer 认证；只允许公网地址，限制响应大小与超时。Key 用 Fernet 加密存储。
- 规划图（LangGraph）：上下文 → 模型 → 动作校验 → 写入计划。模型输出 JSON：`{"summary": "...", "calls": [{"tool": "act", "args": {...}}]}`，每个调用都按内核命令模式校验。
- 预算：每人每日调用次数和 token 上限；同一用户同时最多一个请求。
- 日报与系统居民深思使用可选的“小镇模型”（服务器环境变量配置）；未配置时使用模板生成，功能不缺失。
- 玩家离线后不发起任何以其名义的模型请求。

## 前端

- 状态仓库只应用通过协议校验的消息；三维场景只读仓库，不计算奖励或扣款。
- 居民位置在两次 stride 间沿服务端路径插值；动作动画与镜头每帧更新，不受世界日长影响。
- 历史回放：时间轴拖动时从服务器取 `/api/history/state?tick=`（快照 + 回放），场景切换为水墨回放色调，退出后恢复实时。

## 运行约束

- SimHost 必须唯一；API worker 可多个。启动时用数据库租约防止两个 SimHost 同时写。
- SQLite 为默认本地存储；PostgreSQL 通过 `TOWN_DATABASE_URL` 切换，Compose 配方未在本环境实际运行。
