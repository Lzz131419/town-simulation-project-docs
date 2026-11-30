# v3 测试体系

所有命令在 `backend/` 目录下运行（根目录的 `npm test`、`npm run test:coverage` 会调用它们）。

| 测试 | 文件 | 保证什么 |
| --- | --- | --- |
| 内核单元 | `tests/test_kernel.py` | 生产、进食、交易、睡眠、路线、委托、工程、防洪、计划、契约等规则行为 |
| 社会系统 | `tests/test_society.py` | 订单簿撮合与托管、议事厅、导演事件卡、流言、家庭晚餐、分身请求与撤销 |
| 心智 | `tests/test_minds.py` | 30 天无人值守模拟：每条命令后不变量成立、全程可回放、无睡醒死循环；作息、风格、契约、深思预算 |
| 性质测试 | `tests/test_properties.py` | Hypothesis 生成随机命令序列（合法与非法混合）：被拒命令不改变世界；不变量始终成立；回放一致；同一序列得到同一日志 |
| 黄金回放 | `tests/test_golden.py` | 固定三天剧本的事件哈希与最终世界哈希不得漂移 |
| 接口集成 | `tests/test_api.py` | 真实应用 + 临时数据库：登录、命令收件箱、WebSocket、日报、历史回放、AI 规划（模拟模型服务）、日志重建 |
| 边界 | `tests/test_edges.py` | 模型服务错误/超时/超大响应、地址校验、不变量检测、分身撤销各路径 |
| 规划评测 | `tests/test_eval.py` + `evals/planner_eval.py` | 评分器能区分合理、不可行与胡乱的计划 |

```sh
python -m pytest tests -q
python -m pytest tests --cov=app --cov-fail-under=85
```

## 黄金回放的更新

规则有意修改后，`test_golden.py` 会失败并列出各类事件数量的变化。确认变化符合预期后执行：

```sh
python -m tests.golden update
```

把 `tests/golden_expected.json` 的变化与规则修改放在同一次提交里，评审者能直接看到“这次改动让集市成交多了几笔、睡眠事件少了几次”。

## 规划评测

评测把每个场景（饥饿、背包满、冬季、捐建、胡乱输出）的回答按四项打分：步骤合法率、在世界副本中实际完成的比例、场景常识（如饥饿时先吃）、token 消耗。

```sh
python -m evals.planner_eval            # 内置样例回答，不联网
TOWN_EVAL_BASE_URL=https://服务商/v1 TOWN_EVAL_KEY=... TOWN_EVAL_MODEL=... \
  python -m evals.planner_eval --real   # 调用你自己的 OpenAI 兼容模型
```

`--real` 会产生真实调用费用；结果只代表当时的模型与提示词，不写入自动测试。
