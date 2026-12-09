# MVP1强评审记录

按第11周课件第16页七节模板编排。准备人：Codex辅助；第四组提供预检资料。第3/4/5节现场内容由验收方记录人填写，第6节仅验收人下结论，第7节由验收方定优先级、本组认领。状态复核：2026-12-09；原拟定的2026-12-04验收日期已过，实际举行情况未核实，现场字段继续留空。



## 1. 基本信息

| 字段 | 内容 |
| --- | --- |
| 项目/被验收组 | 雾河镇 / 第四组 |
| 本组成员 | 张果、王崛、李展博、孙祥、钱俊昊、姚富恩 |
| 演示人（安排） | 王崛；备份姚富恩 |
| 验收组/验收人 | 拟定第一组 / 康选臣；轮转关系待教师确认 |
| 验收记录人/教师计时员 | 【待验收方、教师指定】 |
| 拟定时间/地点 | 原拟 2026-12-04 14:00–14:37 / 课程机房，教室待确认（已过期）；新安排待教师确认 |
| 实际日期/地点 | 【待现场填写】 |
| 业务代码基准 | a9c2d3833cf2812da166f6736098169c57bc56af |
| 现场完整提交号/分支 | 【现场填写git rev-parse HEAD与分支】 |
| 验收版本 | □保留MVP1（20条M1–M5 AC） □v3变更基线（另附十条AC表）；【待教师/验收方确认】 |
| 资料 | [课程入口](../coursework/README.md)、[版本边界](../coursework/version-baseline.md)、[排班与交接](../../plans/week11-roles.md) |

## 2. 演示环境自检（S1）

| 自检项 | 第四组已提供的预检事实 | 现场结果/核实人 |
| --- | --- | --- |
| 依赖 | 本地Node22.23.3、Python3.12.10，构建与测试通过；不是现场电脑确认 | 【待填】 |
| 数据库 | v1无数据库、仅内存；v3预检使用新建临时SQLite，不用正式存档 | 【待填】 |
| 端口与服务 | 隔离v1 18011，v3 18111/15173；现场需再次检查 | 【待填】 |
| 演示数据 | 固定scenario及虚构digital-profile；v3六个演示账号 | 【待填】 |
| 回滚 | v1刷新/导入刚保存快照；v3重启同一临时库或换新临时目录 | 【待填】 |
| 访问与证据 | 仓库、PR、日志可定位；私有Projects需要访问权限 | 【待填】 |

操作命令及故障步骤见[演示脚本](mvp1-demo-script.md)。如现场启动失败，记阻塞并列P0，不能以本地预检替代。

## 3. 演示脚本执行记录（S2，验收方填写）

A线为原MVP1。若采用v3，改按脚本B线并使用[v3验收映射](v3-acceptance.md)，不在下表旧AC上勾选。

| 步骤 | 预期 | 现场实际/失败现象 | 截图/日志/时间戳 | 记录人 |
| --- | --- | --- | --- | --- |
| 创建与人物导入 | 30→31人；第二人拒绝 | 【待填】 | 【待填】 | 【待填】 |
| 七日生活与观察 | day7，详情/事件可查 | 【待填】 | 【待填】 | 【待填】 |
| 粮食短缺 | 标准夹具264→211，重复拒绝 | 【待填】 | 【待填】 | 【待填】 |
| 投票/维修 | 标准夹具31赞成，资金/供水/信任按规则变化；不可重复执行 | 【待填】 | 【待填】 | 【待填】 |
| 15日保存与恢复 | 16→15日；人物和资源恢复 | 【待填】 | 【待填】 | 【待填】 |
| 坏快照拒绝 | 错误明确，原世界不变 | 【待填】 | 【待填】 | 【待填】 |
| 30日对照与边界抽测 | 全字段一致；119/120、平票、输入边界可定位 | 【待填】 | 【待填】 | 【待填】 |
| PR/复盘/回滚 | 五项分别核查，刷新重置或恢复中间点 | 【待填】 | 【待填】 | 【待填】 |

## 4. AC逐条验收（S3，验收方填写）

预检已运行44项规则测试，详见[本轮证据](test-evidence-2026-12-02.md)。自动测试通过与课堂AC结论分开；本表含全部20条，不把抽测变成全覆盖。无证据项不得判通过，歧义转入Spec坏点表。

| AC | 预期（摘要，完整以Spec为准） | 自动预检定位 | 现场实际/证据/失败现象 | 验收结论 |
| --- | --- | --- | --- | --- |
| M1-AC-01 | 初始化day0/30人/暂停；错误配置不覆盖旧世界；重复创建重置 | [world-control.test.mjs](../../tests/world-control.test.mjs), [shared.test.mjs](../../tests/shared.test.mjs); [PR #30](pr-30.md) | 【待现场填写】 | 【待验收方判定】 |
| M1-AC-02 | 暂停单步、1000ms调度、busy/revision/注入异常无副作用 | [world-control.test.mjs](../../tests/world-control.test.mjs); [PR #30](pr-30.md) | 【待现场填写】 | 【待验收方判定】 |
| M1-AC-03 | 总览/详情最近10条、倒序筛选、未知居民、查询副本；页面另核查 | [observer-ui.test.mjs](../../tests/observer-ui.test.mjs); [PR #31](pr-31.md) | 【待现场填写】 | 【待验收方判定】 |
| M1-AC-04 | 库存floor(F×0.8)，F=0/1/181；重复短缺拒绝且世界不变 | [observer-ui.test.mjs](../../tests/observer-ui.test.mjs); [PR #31](pr-31.md) | 【待现场填写】 | 【待验收方判定】 |
| M2-AC-01 | energy19/20、公库1/2，生产/休息/工资差额 | [livelihood.test.mjs](../../tests/livelihood.test.mjs); [PR #22](pr-22.md) | 【待现场填写】 | 【待验收方判定】 |
| M2-AC-02 | hunger49/50、粮0/1、cash1/2；waterNeed69/70，库存不足不消费 | [livelihood.test.mjs](../../tests/livelihood.test.mjs); [PR #22](pr-22.md) | 【待现场填写】 | 【待验收方判定】 |
| M2-AC-03 | 容量10、双向关系上限100、单次配对、关闭/零容量/一人 | [social-invariants.test.mjs](../../tests/social-invariants.test.mjs); [PR #23](pr-23.md) | 【待现场填写】 | 【待验收方判定】 |
| M2-AC-04 | 固定输入30日逐日等值、资金1600守恒、范围截断、每天行动 | [social-invariants.test.mjs](../../tests/social-invariants.test.mjs), [e2e.test.mjs](../../tests/e2e.test.mjs); [PR #23](pr-23.md) | 【待现场填写】 | 【待验收方判定】 |
| M3-AC-01 | 导入digital-001、31人/默认cash0；进入每日生活和表决 | [profile-import.test.mjs](../../tests/profile-import.test.mjs), [e2e.test.mjs](../../tests/e2e.test.mjs); [PR #24](pr-24.md) | 【待现场填写】 | 【待验收方判定】 |
| M3-AC-02 | 16KiB边界、UTF8/JSON/白名单/授权布尔/职业与错误顺序 | [profile-validation.test.mjs](../../tests/profile-validation.test.mjs); [PR #25](pr-25.md) | 【待现场填写】 | 【待验收方判定】 |
| M3-AC-03 | 同名允许；第二人和投票已关闭拒绝 | [profile-import.test.mjs](../../tests/profile-import.test.mjs); [PR #24](pr-24.md) | 【待现场填写】 | 【待验收方判定】 |
| M3-AC-04 | 20/21码点/空白/住宅、HTML按文本呈现、最小化诊断 | [profile-validation.test.mjs](../../tests/profile-validation.test.mjs), [world-control.test.mjs](../../tests/world-control.test.mjs); [PR #25](pr-25.md) | 【待现场填写】 | 【待验收方判定】 |
| M4-AC-01 | score10为499/500、自己affinity50、唯一计票与多数 | [proposal-vote.test.mjs](../../tests/proposal-vote.test.mjs); [PR #26](pr-26.md) | 【待现场填写】 | 【待验收方判定】 |
| M4-AC-02 | 15:15平票、无人、重复关闭与无效ID无副作用 | [proposal-vote.test.mjs](../../tests/proposal-vote.test.mjs); [PR #26](pr-26.md) | 【待现场填写】 | 【待验收方判定】 |
| M4-AC-03 | 资金119拒绝/120成功、缺口message、信任截断、一次事件 | [proposal-execution.test.mjs](../../tests/proposal-execution.test.mjs), [e2e.test.mjs](../../tests/e2e.test.mjs); [PR #27](pr-27.md) | 【待现场填写】 | 【待验收方判定】 |
| M4-AC-04 | 重复/状态/版本/ID/注入失败、过期revision；完全回滚 | [proposal-execution.test.mjs](../../tests/proposal-execution.test.mjs), [world-control.test.mjs](../../tests/world-control.test.mjs); [PR #27](pr-27.md) | 【待现场填写】 | 【待验收方判定】 |
| M5-AC-01 | 事件必需字段、连续序号/ID、日内失败事实/拒绝命令不写世界事件 | [snapshot-core.test.mjs](../../tests/snapshot-core.test.mjs), [world-control.test.mjs](../../tests/world-control.test.mjs); [PR #28](pr-28.md) | 【待现场填写】 | 【待验收方判定】 |
| M5-AC-02 | 第15日导出/恢复保留state/events/RNG，重新导出等值 | [snapshot-core.test.mjs](../../tests/snapshot-core.test.mjs), [e2e.test.mjs](../../tests/e2e.test.mjs); [PR #28](pr-28.md) | 【待现场填写】 | 【待验收方判定】 |
| M5-AC-03 | 坏JSON、5MiB边界、版本/字段/负数/序号/引用；原世界/revision不变 | [snapshot-validation.test.mjs](../../tests/snapshot-validation.test.mjs), [world-control.test.mjs](../../tests/world-control.test.mjs), [e2e.test.mjs](../../tests/e2e.test.mjs); [PR #29](pr-29.md) | 【待现场填写】 | 【待验收方判定】 |
| M5-AC-04 | 连续30日与15+恢复+15逐字段等值 | [snapshot-validation.test.mjs](../../tests/snapshot-validation.test.mjs), [e2e.test.mjs](../../tests/e2e.test.mjs); [PR #29](pr-29.md) | 【待现场填写】 | 【待验收方判定】 |

验收结论可填：通过/整改/阻塞/待核实；豁免必须写批准人、原因与范围。当前均未判定。

## 5. PR闭环检查（S4，验收方填写）

先查[PR #27](https://github.com/Lzz131419/town-simulation-project-docs/pull/27)完整案例，再按[十二项索引](pr-index.md)抽查；不能只听口述。本轮Agent记录是合并后追溯，不能替代合并前人工批准。

| 必查项 | 当前可查证据/缺口 | 现场核实/证据URL | 结论 |
| --- | --- | --- | --- |
| 关联Issue与Spec/AC | Issue15、T09、M4-AC-03/04；其余见索引 | 【待填】 | 【待填】 |
| 测试证据可复现 | 当前保留实现44项与命令/源哈希，非重新执行旧提交树 | 【待填】 | 【待填】 |
| Agent评审存在 | pr-21至32五项记录，本轮追溯补齐 | 【待填】 | 【待填】 |
| 人工裁决明确 | 未找到原GitHub Review；责任人/人工确认待填写 | 【待填】 | 缺项须整改，最终由验收方填 |
| 整改复查完整 | 工具首轮失败/复测可查；历史人工整改复查缺失 | 【待填】 | 缺项须整改，最终由验收方填 |

补充核实：测试先行人工确认缺失、历史堆叠分支、T12文档超白名单均已在冲刺/PR记录披露，教师对过程补救的决定：【待填】。

S5 Spec复盘：[spec-badpoints](spec-badpoints.md)（原句/类别/影响AC/修改/回写）；验收方核实结果：【待填】。

S6 AI复盘：[ai-hallucination-log](ai-hallucination-log.md)（无已证实生产幻觉的说明、实际工具错误、防复发规则）；验收方核实黑名单结果：【待填】。

## 6. 验收结论（S7，仅验收人填写）

- 结论：□通过 □整改 □阻塞（均未选择）。
- 已核实AC、未核实AC及豁免：【待填写】。
- 主要依据/证据链接：【待填写】。
- PR流程缺口处理意见：【待填写】。
- 验收人：康选臣（拟定验收第一组代表）；**本人签名：【待本人填写】**。
- 实际验收组、日期时间：【待填写】。
- 记录人签名/教师确认（如需）：【待填写】。

## 7. 补丁清单与复查约定

[分级补丁初稿](mvp1-patch-list.md)是被验收方提供的候选项，验收方决定最终优先级；本组再认领。P0阻塞立即处理，P1进入MVP2前处理，P2排期完善。

- 验收方新增/调整项与优先级：【待填写】。
- 本组认领确认人/日期：【待填写】。
- 复查人/时间/需提供证据：【待填写】。
- 实际交接记录及材料提交号：【待填写】。
