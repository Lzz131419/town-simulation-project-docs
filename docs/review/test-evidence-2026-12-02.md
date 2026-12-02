# 第09–11周测试证据

## 运行身份与基线

- 日期：2026-12-02；本地开始19:15（北京时间），各运行精确UTC时间见JSON清单。
- 运行人：Codex自动执行，需求提出者王崛；没有冒充组员手工测试。
- 运行位置：本地仓库根目录；macOS 27.2.1 arm64，Node v22.23.3，Python 3.12.10，Chrome 158.0.8127.107。
- 分支：`docs/issue-52-course-09-11-evidence`；业务代码基线：`a9c2d3833cf2812da166f6736098169c57bc56af`。
- 运行时文档/工具尚未提交，变动清单保存在checks.json；业务源文件及测试的SHA-256见[源清单](evidence/2026-12-02/retest/source-sha256.json)。本轮未修改这些源码或既有断言。
- 人工测试确认、非作者裁决和交叉验收均待真实执行；本记录仅证明以下自动运行。

## 实际结果

| 检查 | 命令 | 结果与原始日志 |
| --- | --- | --- |
| v1业务规则 | `npm run test:legacy` | [44通过、0失败](evidence/2026-12-02/local/legacy.txt) |
| 原子执行/回放探针 | `node --test docs/spike/atomic-replay-probe.mjs` | [5通过](evidence/2026-12-02/local/spike.txt)；探针不代替业务验收 |
| v3后端 | `npm run test:coverage` | 首轮[88通过、2失败](evidence/2026-12-02/local/backend.txt)；修正辅助脚本预算后[90通过、覆盖率91.95%](evidence/2026-12-02/retest/backend.txt) |
| 协议生成一致性 | `.venv/bin/python scripts/gen_types.py --check` | [通过](evidence/2026-12-02/local/types.txt) |
| 格式/静态检查 | `npm run lint` | [通过](evidence/2026-12-02/local/lint.txt) |
| 前端类型与构建 | `npm run build` | [通过](evidence/2026-12-02/local/build.txt) |
| 内置规划评测 | `npm run eval:planner` | [4正常样例得分1、1负例得分0](evidence/2026-12-02/local/planner.txt)；tokens=0，不是真模型测评 |
| 经济短程回归 | `npm run eval:economy -- --days 1 --seeds 7` | [通过](evidence/2026-12-02/local/economy.txt)；仅1日1种子，不外推60日稳定性 |
| SQLite迁移演练 | `.venv/bin/python docs/tools/verify_course_migration.py` | [通过](evidence/2026-12-02/retest/migration.txt)；新建6用户/1快照的隔离库，原行不变、重复升级不变、schema与完整性检查通过 |
| v1浏览器 | `node docs/tools/verify_mvp1_browser.mjs <新证据目录>` | [PASS与原始采样](evidence/2026-12-02/browser/mvp1-browser.json)；无pageerror；[实际截图](evidence/2026-12-02/browser/mvp1-day30.png) |
| v3浏览器 | `npm run test:browser -- --reporter=line`（由隔离启动器提供环境） | [21通过，3.6分钟](evidence/2026-12-02/browser/v3-browser.txt)：主流程7、节奏4、场景5、工作5 |

本轮业务测试没有跳过以上用例。尚未执行的真模型、PostgreSQL/Docker和六人真机试验属于独立待办，不算作本表“跳过0”的覆盖范围。

## 首轮失败与复测

1. 新写采集器把模型调用预算设为0，连内置MockTransport测试也被拒绝，导致2项后端测试失败。恢复测试预算30/40，仍清空真实供应商地址/密钥/模型名；同一业务代码和断言复测90项通过。
2. 新写采集器最初直接调用迁移验证脚本，遗漏必需的`--source`，返回exit 2，见[首轮日志](evidence/2026-12-02/local/migration.txt)。改用生成隔离演示库的包装脚本，按真实参数执行后通过；不拿用户存档试错。

原始失败日志保留。[首轮清单](evidence/2026-12-02/local/checks.json)、[复测清单](evidence/2026-12-02/retest/checks.json)记录每条命令、退出码、耗时、日志哈希。两次源清单应完全一致。整改的是辅助工具配置，不是删断言或降低AC。

## 浏览器测量边界

v1：每项预热10次、正式100次；31人、day29→30；恢复完整快照；导入16KiB人物。P95单步7.3ms/目标100ms，恢复11.8ms/1000ms，导入0.8ms/500ms，界面更新33.4ms/500ms。产品视口1200×800；UI包含DOM更新和两次animation frame。该结果不代表其他电脑、长期运行、Edge独立兼容性或v3帧率。

v3：临时SQLite、端口18111/15173、tick12.5秒、游戏日30分钟、步进0.5秒；浏览器关闭模型调用，测试库退出时清理。21项用例不等于六人真机联调或所有画面效果都经过人工判断。数据库恢复只证明测试实际断言；不把返回成功扩大为所有归档字段等值。

## AC对应与复跑

辅助工具最终版已执行语法检查、参数帮助和探针/迁移冒烟；调整仅涉及未知检查名拒绝、严格端口与超时进程清理，不变更原业务断言。

原MVP1全部20条的“预期→具体测试文件→任务→Issue→PR”见[机器可读映射](../coursework/ac-test-map.json)与[追踪矩阵](../traceability.md)。v3十条单独见[当前产品验收映射](v3-acceptance.md)。边界用例名称可在日志中逐项搜索AC编号。

首次环境按README安装依赖；以下命令在仓库根运行，输出目录必须是新的，避免覆盖既有证据：

```sh
python3 docs/tools/collect_course_evidence.py --output .local/course-rerun-01
python3 docs/tools/run_course_browser.py --output .local/course-browser-01 --channel chrome
python3 docs/tools/validate_docs.py
python3 docs/tools/validate_coursework.py
```

浏览器未装Chrome时去掉`--channel chrome`，使用已安装的Playwright Chromium。启动器先检查端口、生成临时库，只停止自身创建的进程。单独使用v1演示命令见[演示脚本](mvp1-demo-script.md)。仓库`npm start`启动的是v3，不能替代v1入口。

## 远端与人工状态

本轮核查的基线CI：[46571124447](https://github.com/Lzz131419/town-simulation-project-docs/actions/runs/46571124447)，commit a9c2d38，validate/browser均成功，见[API快照](evidence/2026-12-02/github-ci-snapshot.json)。这不是本轮新文档PR的CI；新PR须按自身提交另查。

人工确认人/日期/测试对应性意见：【待填】。没有证据的历史测试先行批准、人工裁决、课堂演示，不在本记录中补写为已完成。
