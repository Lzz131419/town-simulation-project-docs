# v3 当前产品验收契约

2026-12-02，根据已发布v3的玩法/架构和现有测试补齐编号。**这是事后整理的候选验收基线，待团队/验收方确认，不是开发前原始Spec，也不替换原MVP1的20条AC。** 来源：[玩法](game-design.md)、[架构](architecture.md)、[ADR-004](../../adr/ADR-004-v3-event-log-and-3d-town.md)。

## 用户故事与边界

作为小组成员，我希望登录共享小镇、操作自己的居民、与其他居民交易合作，并让离线分身遵守委托。作为验收者，我希望通过事件、测试、回放解释行动后果。真实模型、PG/Docker部署和六人同时在线真机试验是独立验收项；无头浏览器通过不自动覆盖它们。

### V3-AC-01：确定性内核与回放

```gherkin
Given 同一seed、初始世界和命令序列
When 执行合法/非法命令，再从初始世界回放成功事件
Then 同序列得到相同日志；回放等于实时世界；拒绝命令不改变世界
```

任务：V3-T03。测试落点：`test_kernel.py::test_replay_rebuilds_identical_world`、`test_kernel.py::test_same_seed_same_events`、`test_properties.py`。

### V3-AC-02：地图与工作结算

```gherkin
Given 居民可达的工作地点、足够原料以及独立的缺料夹具
When 开始工作、途中取消，并测试缺料到站
Then 沿路可达；完成阶段才发产物；途中取消无产物；缺料到站失败且不预发奖励
```

任务：V3-T03。测试落点：`test_kernel.py::test_every_place_is_reachable_from_the_plaza`、`test_work_phase.py`。

### V3-AC-03：离线分身与委托规则

```gherkin
Given 玩家离线并配置保留余额、禁售/需确认等委托
When 规则分身选择行动并处理大额请求或撤销
Then 离线交由规则执行；超限/禁售遵守委托；需确认请求可批准/拒绝；不把离线行为当作个人模型调用
```

任务：V3-T04。测试落点：`test_kernel.py::test_presence_hands_control_to_twin`、`test_edges.py::test_twin_reject_and_limits`、`test_society.py::test_twin_asks_before_big_spending_and_player_approves`、`test_api.py::test_model_config_and_ai_plan`。

### V3-AC-04：集市、公共议事与经济

```gherkin
Given 合法挂单/交易、独立的无效订单与政策提案夹具
When 撮合/撤单并结算通过的提案
Then 按规则转移而不增发货币；撤单退还托管；非法订单拒绝；通过的参数/拨款产生可回放结果
```

任务：V3-T04。测试落点：`test_society.py::test_book_matches_at_resting_price_with_tax`、`test_society.py::test_book_cancel_and_expiry_refund`、`test_society.py::test_param_proposal_passes_and_applies`、`test_kernel.py::test_merchant_trade_conserves_money`。

### V3-AC-05：账号、命令与实时协议

```gherkin
Given 新建演示库、六个既有账号，登录/未登录会话
When 登录、发合法和非法命令并建立WebSocket连接
Then 未登录受限接口401、错密401；合法命令进入收件箱并应用；非法命令拒绝；hello/frame和HTTP载荷符合协议，私人数据按用户投影
```

任务：V3-T05。测试落点：`test_api.py::test_login_and_profile`、`test_api.py::test_commands_go_through_the_inbox`、`test_api.py::test_http_payloads_match_protocol`、`test_api.py::test_private_events_stay_private`。

### V3-AC-06：保存恢复与模型适配

```gherkin
Given 隔离SQLite库、有效归档和内置MockTransport模型
When 保存/恢复并重建事件日志；在线规划、离线规划和非法模型动作
Then 事件日志可重建当前世界；归档操作返回明确结果；在线合法计划存入；离线个人规划拒绝；非法动作不保存；实际服务商调用另验收
```

任务：V3-T05。测试落点：`test_api.py::test_archives_roundtrip`、`test_api.py::test_log_rebuilds_the_live_world`、`test_api.py::test_model_config_and_ai_plan`。

### V3-AC-07：三维天气与场景

```gherkin
Given 测试页的晨间、灯会夜景、秋雨、冬日、集市五种固定状态
When 渲染每种场景并取画布快照
Then 没有页面异常，像素亮度差超过空白帧阈值40；只能证明非空与无异常，不代替美术或真机帧率判断
```

任务：V3-T07。测试落点：`frontend/tests/scene.spec.ts`。

### V3-AC-08：行走、画质与工作表现

```gherkin
Given 正常30分钟日长、12.5秒tick、0.5秒步进与测试场景
When 改变目的地/画质、接收抖动位置包、取消移动、显示工作/事件
Then 命令在测试限时内响应、tick间可行走；取消后停止；路线连续；选中状态保持；工作工具/进度与事件表现不报页面错误
```

任务：V3-T07。测试落点：`frontend/tests/pace.spec.ts`、`frontend/tests/work.spec.ts`。

### V3-AC-09：中文操作主链路

```gherkin
Given 新建测试库并以wangjue登录
When 依次打开八个面板、挂单/撤单、保存计划、发送信件
Then 面板可见；挂撤单反馈正确；计划模式切换；信件送达反馈；本人身份显示王崛
```

任务：V3-T08。测试落点：`frontend/tests/game.spec.ts`。

### V3-AC-10：错误反馈与辅助入口

```gherkin
Given 错误密码、初始密码账号和手机视口
When 尝试登录、修改演示密码并打开轻量伴侣页
Then 错误密码显示明确提示；改密码成功反馈；手机页没有三维canvas；桌面产品仍为主要验收范围
```

任务：V3-T08。测试落点：`frontend/tests/game.spec.ts`。

## 变更与待确认

本轮仅补齐编号、可执行预期和测试落点，不改变现有规则。验收方确认基线：【待填】；真实服务的补测见Issues #48–#50。当前验收映射见 [v3验收表](../review/v3-acceptance.md)。
