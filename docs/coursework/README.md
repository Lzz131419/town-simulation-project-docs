# 第09–11周课程交付入口

核对日期：2026-12-02。核对者与材料起草：Codex；项目联系人：王崛；成果全组六人共享。此次只补课程交付与验证工具，不增加玩法、不修改生产存档。关联 [Issue #52](https://github.com/Lzz131419/town-simulation-project-docs/issues/52)。

## 先看什么

1. [逐项要求核对表](requirements-09-11.md)：对应三份课件的物理页码、交付位置、已完成与待实际执行事项。
2. [版本与验收边界](version-baseline.md)：原课程 MVP1 与当前 v3 分开验证。
3. 第09周：[12项任务](../../plans/mvp1-plan.md)、[分支表](../../plans/branch-plan.md)、[PR准入](../review/pr-checklist.md)、[线上工单与PR索引](../review/pr-index.md)。
4. 第10周：[冲刺记录](../../plans/week10-sprint.md)、[PR #27详细评审](../review/pr-27.md)、[测试证据](../review/test-evidence-2026-12-02.md)、[AI使用说明](../review/ai-use-2026-12-02.md)。其余11项任务也有独立pr-XX记录。
5. 第11周：[角色排班](../../plans/week11-roles.md)、[演示脚本](../review/mvp1-demo-script.md)、[七节验收表](../review/mvp1-acceptance.md)、[Spec坏点](../review/spec-badpoints.md)、[AI幻觉复盘](../review/ai-hallucination-log.md)、[分级补丁清单](../review/mvp1-patch-list.md)。
6. 当前产品另看 [v3验收契约](../v3/acceptance-spec.md)、[v3任务表](../v3/implementation-plan.md) 和 [当前产品验收映射](../review/v3-acceptance.md)。

## 当前能提交什么

文档、任务关联、自动验证原始日志、浏览器采样、PR事实快照和演示辅助工具均可交付。自动检查结果只证明所列程序断言；不能代替老师/其他组现场验收。

尚不能宣称“课程全部通过”：历史PR没有可查的非作者裁决，测试先行的人工确认过程缺失；交叉验收尚未执行。用户已提供第一/四/八组及康选臣/王崛/陈梓宁；轮转、时间拟定待教师确认。所有人工签名、结论、课堂实际结果保持未填写，不倒签，不把旧PR重写成合并前完成评审。

## 现场最后要完成的事

| 动作 | 谁做 | 填写位置 | 完成证据 |
| --- | --- | --- | --- |
| 确认以保留MVP1还是v3变更契约为课堂验收基线 | 教师/验收方与本组 | 版本边界、验收表第1节 | 明确版本与commit |
| 按真实PR逐文件复核并做裁决 | 非作者Reviewer | pr-XX人工部分、GitHub Review | 评审URL、姓名、日期、问题与复查 |
| 测试先行过程补救 | 教师确认是否接受历史过程偏差；如需演练则选一个真实后续补丁 | 第10周冲刺第3节 | 先确认测试再实现的真实记录 |
| 交叉验收及优先级裁决 | 拟定第一组康选臣，待教师确认 | 验收表第3–7节（第6节由验收人署名） | 现场实际结果、证据、署名 |
| 真模型/部署/六人真机检查 | 对应任务负责人 | Issues #48、#49、#50 | 真实运行记录；未执行不勾选 |

原始课件与模板仅本地读取，不上传课件PDF，不复制图书馆示例当作本项目事实。

## 本次提交

[PR #53](https://github.com/Lzz131419/town-simulation-project-docs/pull/53)已发布，关联Issue #52；[本PR评审记录](../review/pr-53.md)。保留打开等待非作者评审，不自动合并。远端CI以PR对应提交为准，旧main绿灯不代替新提交结果。
