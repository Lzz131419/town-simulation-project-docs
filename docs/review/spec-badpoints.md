# Spec坏点复盘

2026-12-02，被验收方材料由Codex辅助整理；验收方核实人、日期、意见：【待现场填写】。以下是文档歧义/缺失/矛盾，未把普通代码bug凑为Spec坏点。

| ID | 原表述与可查来源 | 问题类型 | 影响AC | 建议/已做修订 | 是否回写与复查 |
| --- | --- | --- | --- | --- | --- |
| SP-01 | M4-FR-05原只有紧凑Result类型；首轮冷启动遗漏ok:false，见cold-start-01 | 接口表达缺失 | M4-AC-03 | 在M4 v2.1补完整失败JSON，明确error/events及无副作用 | 历史已回写；第二轮独立回答符合。原输入/输出和哈希保留；外组仍需核实 |
| SP-02 | docs/traceability.md说“规划，未实现”，但PR已合并；当前首页已是v3，旧Spec仍描述30+1与固定水井 | 现行版本指向矛盾 | M1–M5全部20条 | 显式区分课程MVP1与v3；补当前产品AC，旧矩阵改为真实测试/PR链接 | 本轮回写version-baseline、traceability、v3 acceptance-spec；不改旧业务阈值 |
| SP-03 | 旧implementation-results.md要求npm test/npm start，根脚本现指向v3 | 验收执行前提缺失 | DEMO-01、M1-AC-01、M5-AC-04 | 明确v1命令test:legacy与隔离静态服务；写重置/快照恢复步骤 | 本轮补演示脚本与旧报告提示；重新执行legacy浏览器和30日恢复验证 |

## 原始证据与新依据

- SP-01：[冷启动记录](../test/cold-start-01.md)、[原回答](../test/cold-start-round-01-answer.md)、[复测回答](../test/cold-start-round-02-answer.md)、[M4现行课程规格](../../spec/module-04-public-decision.md)。
- SP-02：[版本边界](../coursework/version-baseline.md)、[追踪矩阵](../traceability.md)、[v3验收契约](../v3/acceptance-spec.md)。
- SP-03：[演示与恢复](mvp1-demo-script.md)、[本轮测试](test-evidence-2026-12-02.md)。

本轮未改原20条AC的通过线，没有以“文档跟着代码改”隐藏实现偏差。课堂如发现新的语义歧义，先列原句、影响AC与建议，由Spec Owner和验收方确认再改；明确的代码错误则修实现。
