# 雾河镇：江南水乡里的多人数字分身小镇

> [!TIP]
> ### [进入雾河镇 · v3 在线体验 ↗](https://mist-river-town.app.workbuddy.host/?sharecode=74ZSIVTUSZ)
> **当前公开演示：v3 三维水乡版** · v2 → v3 版本更新  
> 点击上方链接打开公开部署页面。分享码：`74ZSIVTUSZ`。

> **第09–11周作业入口（2026-12-02）**：[全部要求核对与材料目录](docs/coursework/README.md)，含任务/PR记录、真实测试证据、演示脚本、七节验收表与补丁清单。第四组；三组交叉验收排班为拟定方案，实际结论与署名待现场填写。

六名小组成员登录同一座三维水乡，控制自己的居民生产、交易、写信、议事和共同建设；十几位系统居民按各自的性格与作息生活。每个人可以接入自己的大模型，让 AI 帮忙排计划；离线时，分身按你亲手玩出来的习惯和你定下的委托契约继续生活，不再调用模型，回来时给你一封“离开期间”的信，可以批准或撤销它替你做的决定。

当前是 **v3**：Vue 3 + TypeScript + Three.js 三维场景，FastAPI + SQLAlchemy + LangGraph 后端，确定性事件日志内核。v2（二维地图 + 管理后台式界面）保留在 Git 的 `main` 分支历史中；第 06–09 周课程材料与 v1 实现照旧保留在本仓库。

![晨间的雾河镇](docs/v3/evidence/scene-day-overview.jpg)

## 本地启动

需要 Node.js 22+、Python 3.12+。

```sh
npm run setup   # 首次：建虚拟环境、装依赖、建库与演示账号
npm start       # 打开 http://127.0.0.1:5173
```

`npm run start:split` 会把模拟单独跑成一个进程、API 开两个 worker，用来验证可扩展的部署形态。v3 使用独立的数据库文件 `.local/town-v3.db`，不会改写 v2 的 `.local/town.db`；停服后再启动，小镇从事件日志继续，停服期间不补算时间。

| 姓名 | 用户名 | 密码 |
| --- | --- | --- |
| 张果 | zhangguo | zhangguo |
| 王崛 | wangjue | wangjue |
| 李展博 | lizhanbo | lizhanbo |
| 孙祥 | sunxiang | sunxiang |
| 钱俊昊 | qianjunhao | qianjunhao |
| 姚富恩 | yaofuen | yaofuen |

## 可以做什么

- **水乡场景**：粉墙黛瓦、石拱桥、河雾、灯笼；昼夜、晴雨雪雾、四季随游戏时间变化。拖动平移、滚轮缩放、Q/E 旋转，双击居民跟随。
- **生活**：采收、打鱼、砍柴、烘焙、织布、做家具；吃饭睡觉、翻修住宅、家人一起吃晚饭；交付站每日委托。
- **集市**：与商行买卖（价格随库存和公库余钱浮动），或者在邻里订单簿挂单，价格合适自动成交。
- **议事厅**：提议调整交易税、维护金、委托酬劳、集市日间隔，拨款修石桥、灯笼街、戏台、码头，或办一场灯会；所有居民投票。
- **会自己生活的居民**：每人有性格、作息、记忆与人际关系，会聊天、传流言、送礼、串门、投票；小镇每天还有一张事件卡（商队、涨水、大雾、走水、干旱、新居民……）。
- **天灾与年景**：久旱会演化为饥荒事件链（减产、粮价飞涨、口粮冲突、瘟疫流言），还有洪涝、雪灾、蝗灾、瘟疫等灾害链；气候年景可设丰年/平年/灾年。议事厅可以开仓赈济、减免维护金，共度难关。
- **我的分身**：排最多 8 步的计划，或让 AI 排；设定委托契约（保留余额、每日上限、禁售物资、最低卖价、超过多少先问我、投票方式）。
- **雾河日报**：每天凌晨出版，回顾昨天的大事、行情与闲话。
- **回看往日**：拖动时间轴，场景变为水墨色调，看到当时的小镇。
- **信笺、生活手册、归档、小镇记事**；手机打开是轻量伴侣页。

## 模型连接

在“我的分身 → AI 规划”填写兼容 OpenAI Chat Completions 的 **HTTPS 基础地址**（服务商提供的 `/v1` 地址）、API Key 和模型名，系统请求 `基础地址/chat/completions`。密钥加密保存，只在你在线时调用，每人每天有调用上限。AI 只能从已有动作里排计划，由规则逐步校验后存入计划栏，何时执行由你决定。

可选的“小镇模型”（`.env` 里的 `TOWN_TOWN_MODEL_*`）用于系统居民的每日打算和日报润色；不配置时居民照常按规则生活，日报用模板编排。**真实外部模型尚未在本环境联调**，自动测试使用模拟的模型服务。

## 工程结构

```text
backend/app/
  kernel/        确定性规则内核：事件、回放、内容表、需求、生产、市场、订单簿、议事、导演、社交、分身
  minds/         居民心智：反射层打分、作息习惯、深思层（模型调用入口）
  sim/           模拟宿主（唯一写者）、事件日志与快照、命令收件箱
  api/           FastAPI 路由、实时连接与世界镜像、可见性投影
  ai/            OpenAI 兼容接口、LangGraph 规划、小镇模型与日报
  infra/         配置、数据库、加密
  protocol.py    线上协议（生成前端类型的唯一来源）
backend/evals/   AI 规划评测
frontend/src/
  world3d/       Three.js 水乡场景
  ui/            日晷、人物卡、行动栏、竖排面板、日报、离开摘要、手机页
  state/         数据仓库、实时连接、生成的协议类型
shared/world-map.json   由 scripts/gen_map.py 生成的地图
```

设计与架构见 [v3 文档索引](docs/v3/README.md) 与 [ADR-004](adr/ADR-004-v3-event-log-and-3d-town.md)。

## 检查

```sh
npm test                 # 后端测试
npm run test:coverage    # 覆盖率门禁 85%
npm run build            # 前端类型检查与构建
npm run lint             # Ruff 与 Prettier
npm run test:browser     # 需先 npm start：三维场景与界面流程
npm run gen:types        # 修改 backend/app/protocol.py 后重新生成前端类型
npm run eval:planner     # AI 规划评测（内置样例）
npm run docs:check       # 文档结构与链接
npm run test:legacy      # v1 规则回归
```

每次检查的实际结果记录在 [v3 验证记录](docs/v3/verification.md)。

## 课程文档与历史版本

第 06–09 周文档、五模块 Spec、十二项任务与 v1 原生 JavaScript 实现保留，方便对照课程交付；它们不是 v3 的技术与功能约束。

| 历史材料 | 入口 |
| --- | --- |
| 06 上下文与协作 | [context](context.md)、[AI 规则](agent-rules.md)、[团队安排](docs/team-guide.md) |
| 07 原版 Spec | [v1 范围](spec/mvp1-scope.md)、[五模块 Spec](spec/README.md)、[冷启动记录](docs/test/cold-start-01.md) |
| 08 原版架构 | [v1 架构](docs/architecture.md)、[ADR-001](adr/ADR-001-runtime-and-state.md)、[ADR-002](adr/ADR-002-atomicity-and-replay.md) |
| 09 原版任务 | [十二项 Plan](plans/mvp1-plan.md)、[Issue 材料](plans/issues/README.md) |
| v2 | [产品设计](docs/v2/product-design.md)、[架构](docs/v2/architecture.md)、[ADR-003](adr/ADR-003-shared-town-v2.md)；代码见 Git `main` 分支 |

`src/` 与 `tests/` 是保留的 v1。运行时数据库、密钥与本地截图位于被 Git 忽略的 `.local/`。

### 调整水乡节奏与画质

默认一个完整游戏日约现实 30 分钟。复制 `.env.example` 为 `.env` 后修改 `TOWN_DAY_MINUTES=20`、`30` 或 `45`，重启服务生效；已有 `TOWN_TICK_SECONDS` 会优先覆盖日长，改用日长设置时删除该旧配置。行走独立以 `TOWN_STRIDE_SECONDS=0.5` 更新，操作、心跳与登录超时不会跟着变慢。生活手册中的“画面细节”可即时选择细腻、均衡或轻巧档。

本轮画面、性能与节奏验证见 [续作验证记录](docs/v3/continuation-verification.md)。浏览器回归需使用独立测试数据库；可用 `TOWN_API_PROXY` 为单独启动的 Vite 指定测试后端，避免测试修改实际账号与存档。


## 长期经济评估

运行多随机种子的 60 天经济模拟，检查项目进度、市场与公库资金是否持续运行：

```sh
npm run eval:economy -- --days 60 --seeds 42 73
```

### 保留MVP1课程演示

```sh
python3 docs/tools/serve_mvp1.py
npm run test:legacy
```

打开 `http://127.0.0.1:18011/src/index.html`。当前产品v3仍按上文启动；两套验收语义见[版本边界](docs/coursework/version-baseline.md)。
