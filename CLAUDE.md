# 雾河镇 Agent 输入入口

适用于本项目内使用Claude/Codex等工具时的显式上下文。工具是否自动加载由各客户端决定；不声称已验证所有工具的加载行为。

先读 [agent-rules.md](agent-rules.md)、[课程版本边界](docs/coursework/version-baseline.md)、当前任务Issue和明确的Spec/AC。v3当前依据是 [验收契约](docs/v3/acceptance-spec.md)、玩法/架构和ADR-004；原MVP1任务按spec/module-*执行，不混用两套语义。

## 每任务输入

真实Issue号、真实分支名、1–2条AC或明确交付物、允许修改文件、验证命令、人工Reviewer。课程测试先行任务先生成测试并由人确认，再实现；不得声称已有人工确认。

## 本轮Issue #52白名单

README.md、CLAUDE.md、agent-rules.md、docs/、plans/、.github/PULL_REQUEST_TEMPLATE.md。仅限课程文档和验证工具；业务源码、原测试断言、数据库、依赖不在本轮修改范围。需要修业务问题应另建有具体AC的补丁任务。

## 黑名单与防复发规则

1. 禁止把`npm test`当作v1规则回归；v1使用`npm run test:legacy`，v3才用`npm test`。禁止把`npm start`的v3首页说成旧MVP1演示。
2. 禁止凭名字调用脚本：先读`--help`或参数定义。`scripts/verify_sqlite_migration.py`必需`--source`；课程使用生成的隔离数据库，不能省略参数或试用用户存档。
3. 模拟模型测试不可用“调用预算=0”封锁，否则测试预期正常计划会被预算拒绝。单元测试使用内置MockTransport；浏览器演示可关闭模型预算；不得接入真实模型掩盖测试错误。
4. 禁止把`MockTransport`、模板日报、内置评分样例冒充真实供应商调用；禁止给定token数据冒充账单。
5. 禁止杜撰不存在的API/字段/依赖；新增调用必须定位定义和签名、运行相应检查。课件示例`checkLimitV2()`不是本项目API，不得复制。
6. 禁止为“绿灯”删断言、放宽阈值、无理由重写golden。测试变更须记录原断言、新断言、AC依据、理由和人工确认。
7. 禁止把PR合并、CI通过、AI建议当作人工裁决；不得替其他组签名或倒填测试确认、评审和课堂结论。
8. 禁止自动修改既有存档；验收使用临时数据库与独立端口。恢复演练只在隔离副本进行。

本轮真实教训及核实范围见 [AI幻觉/错误复盘](docs/review/ai-hallucination-log.md)。这些是可执行规则，不是所有风险均已被自动拦截的保证。
