# 课程基线与当前产品边界

## 两条可以复现的证据链

| 项目 | 保留的课程 MVP1 | 当前 v3 产品 |
| --- | --- | --- |
| 定位 | 30名规则居民+1名导入人物，观察/短缺/水井投票/快照 | 六个账号共享三维小镇、离线分身、生产交易与公共建设 |
| 规格 | spec/module-01 至 module-05，20条M1–M5 AC | docs/v3/game-design.md、architecture.md、acceptance-spec.md、ADR-004 |
| 代码 | src/、tests/ | backend/、frontend/、shared/ |
| 启动 | `python3 docs/tools/serve_mvp1.py` 后访问18011端口的 `/src/index.html` | `npm start`；验收使用独立测试数据库和端口 |
| 测试 | `npm run test:legacy` | `npm run test:coverage`、`npm run test:browser` |
| 历史开发证据 | Issues #7–#18、PR #21–#32 | 集中重建提交ffd3d65，后续经济PR #37；Issues #38–#47是追溯登记 |
| 课程过程限制 | PR实际采用堆叠依赖，不是全部从main独立切出；缺合并前人工裁决 | 不存在十个独立v3任务PR，不能事后虚构“一任务一PR” |

## 本次验收基准

代码核查基准：main `a9c2d3833cf2812da166f6736098169c57bc56af`。本轮文档工作分支：`docs/issue-52-course-09-11-evidence`。证据生成时记录基准commit、工作树变化与源文件SHA-256；最终PR包含新增文档及辅助脚本，不改变已测业务代码。

原20条AC只在保留MVP1执行，不迁移到不兼容的v3规则。v3追加十条有编号、Given/When/Then的当前产品验收契约和单独证据表；这是2026-12-02对已有实现的规格整理，不声称它在开发前就存在，也不倒改旧Spec。

**课堂使用哪个基线由教师/验收方确认，当前未确认。** 准备两套证据的目的，是让老师既能检查原任务的可追踪性，也能看当前产品，而不是用一套成功结果替代另一套缺项。

## 已发现的状态矛盾与处理

- 原 `docs/traceability.md` 仍写“规划，未实现”；改为链接实际测试/PR与人工待验收状态。
- 原MVP1验收记录中的 `npm test`、`npm start` 现在指向v3；新增明确的legacy命令和隔离演示入口，旧报告保留原日期。
- v3实施计划“任务1–9完成”不等于课程验收完成；以“实现已有、人工Review待完成”分别记录。
- v3不再是Phaser，不承诺旧版每日手动推进、固定水井议案与单数字人物导入。模型模拟测试不等于真实外部模型联调。

## 发布与回滚

本轮沿最新main建立文档任务分支；后续由真实非作者评审再决定合并。回滚本轮只需revert文档/辅助脚本提交；不会改写存档或游戏规则。演示数据恢复见[演示脚本](../review/mvp1-demo-script.md)。
