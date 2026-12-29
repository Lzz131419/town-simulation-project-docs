# 雾河镇后端架构

项目采用模块化单体架构。Docker Compose 将同一份后端代码启动为两个独立进程，一个接收请求，另一个负责消费与调度。三个基础服务分别负责持久化、消息传递和报表缓存。

[高清 PNG](architecture/雾河镇项目架构图.png) · [矢量 SVG](architecture/雾河镇项目架构图.svg) · [可编辑 Draw.io](architecture/雾河镇项目架构图.drawio)

![雾河镇项目架构图](architecture/雾河镇项目架构图.png)

## 一笔订单的处理过程

1. **接口接收。** 浏览器向 `POST /api/command` 提交操作。FastAPI 认证后将用户身份绑定到命令。[命令服务](../../backend/app/services/command_service.py)负责提交和等待结果。
2. **请求去重。** [持久化提交](../../backend/app/infra/delivery.py)将命令和待投递状态写入 PostgreSQL。用户与请求编号在各自表中唯一。请求重试时传相同的 `Idempotency-Key` 可复用结果。相同编号对应不同内容返回 409。主动再次下单需使用新编号，旧客户端不传编号时每次都独立提交。
3. **消息发布。** 数据库事务提交后发出通知。[消息发布器](../../backend/app/workers/outbox_publisher.py)读取待办并将编号交给 RabbitMQ，等待发布确认。正常情况下使用通知唤醒，以两秒一次的补查应对丢失的通知。数据库保留投递状态，长时间待处理的记录可以重投。
4. **串行消费。** [命令消费者](../../backend/app/workers/command_worker.py)在单个写入租约下按命令编号处理共享数据。它在副本上执行[领域规则](../../backend/app/domain/engine.py)，核对库存和资金。成功挂出的订单可以尚未成交。定时结算与命令执行共用同一把进程内锁。
5. **事务提交。** [事件仓库](../../backend/app/repositories/event_store.py)在提交时复核租约，把命令结果、事件、必要的快照和快进余量写进同一事务。消费者完成处理后确认消息。收到已完成的编号时跳过，防止重复扣款。
6. **查询与推送。** [查询模型](../../backend/app/api/realtime_service.py)按序号应用已提交事件，维护供实时读取的小镇状态。数据经过[可见性筛选](../../backend/app/api/projection.py)后通过 WebSocket 推送。HTTP 返回命令结果，WebSocket 推送状态，两者到达顺序可以不同。

用户资料、会话、信件等普通业务由接口直接读写相应表。接口超时并不取消已入库的命令，使用原请求编号重试，或凭响应中的命令编号查询 `GET /api/commands/{cid}`。

## 一个 Worker，两个消费者

| 进程内模块 | 输入 | 输出 |
| --- | --- | --- |
| 消息发布器 `outbox_publisher` | PostgreSQL 中的命令与任务记录 | 向两条队列投递编号，写回发布状态 |
| 命令消费者 `command_worker` | `town.commands` 和内部时钟 | 单写者处理交易、居民行为、移动和周期结算 |
| [任务消费者](../../backend/app/workers/task_worker.py) `task_worker` | `town.jobs` | 个人 AI 规划、模型连接测试及每日新闻 |

[Worker 启动入口](../../backend/app/workers/__main__.py)在同一进程启动这三个模块。它们复用一条 AMQP 连接，每条队列有自己的通道，预取数量为 1。消息体只传编号。处理完成或后续命令持久化后才确认消息。队列与数据库之间允许重复投递。按任务状态和编号去重，避免把传输层描述为严格的仅一次投递。

个人规划由 [LangGraph](../../backend/app/services/ai/planner.py) 编排。任务消费者校验模型返回内容，合规计划转为普通命令。最终写入时再次确认在线状态与原计划，避免覆盖用户后来修改的计划。未配置模型时，居民仍按[决策规则](../../backend/app/services/decisions/__init__.py)生活，日报使用模板。两个消费者共享一个进程，重启时会一起恢复。

## 持久化与缓存

| 组件 | 职责 |
| --- | --- |
| PostgreSQL | 命令、任务、事件、快照、账号及会话的持久化存储。写入租约沿用 `sim_lease` 表名，以便直接复用已有数据 |
| 内存读模型 `WorldReadModel` | 启动时从快照和事件恢复，用于当前状态查询与推送。每次数据库通知后追赶新事件 |
| [Redis 报表缓存](../../backend/app/infra/report_cache.py) | 只缓存最近 30 个快照聚合的公共报表历史，按快照序号区分版本，300 秒到期。未命中或服务中断时查询主库 |

角色路径由 [A* 寻路](../../backend/app/domain/grid.py) 按当次起点、终点及桥梁开放状态计算。业务资产与交易结果由命令消费者统一结算。快进期间每份快照都按照对应时间步的最后一条事件编号保存，重启后只需回放快照之后的事件。

[运行手册](deployment.md) · [Docker 集成验证](docker-verification.md)
