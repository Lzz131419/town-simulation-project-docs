# v3 演化小步待办清单（2026-12-15）

本文件汇总“完善小镇 + 饥荒链 + 灾害框架”这一小步的交付与未完成事项，供下一小步直接取用。

## 本小步交付

| 分支 | 提交 | 内容 |
| --- | --- | --- |
| feature/smallstep-01-polish-town | 6346922 | 部署说明文档、README `--seeds` 写法修正、requirements.lock 平台标记（Windows 可安装） |
| feature/smallstep-02-famine-chain | 0cabf34 | 饥荒事件链（dry→shortage→crisis→recovery）、开仓赈济议案、NPC 饥荒提案、深思标记、`healthy_treasury` 1650、13 项测试、20 天演示 |
| feature/smallstep-02-famine-chain | 7829b4b | 灾害模板框架（洪涝/瘟疫/雪灾/蝗灾）、气候年景、9 项测试、金样例再生成 |

- 线上 Issue：本机未安装 gh，未能创建 GitHub Issue；分支名未使用虚构编号。推送前应由发起人在 GitHub 建 Issue 并关联。
- 验证：后端 116 项、v1 回归 44 项、Ruff、Prettier、vue-tsc/build、docs 校验、gen:types 一致性全部通过（Windows 11 + Python 3.15 + Node 24）。
- 演练存档：`docs/v3/evidence/famine-20d-seed20261215.json`（饥荒 20 天）、`docs/v3/evidence/combo-famine-flood-15d.json`（饥荒+洪涝+瘟疫 15 天）。

## 未完成事项（下一小步候选）

1. **真实模型接入**（原计划子任务 4，发起人要求跳过）：`TOWN_TOWN_MODEL_*` 联调、1–2 名居民试点深思、调用预算与成本记录。
2. **瘟疫链死亡规则**：当前瘟疫只有风险计数与“病倒”叙事，不真正造成死亡；人口更替机制（出生/婚嫁/死亡/迁徙）是长期演化的硬前提。
3. **灾害与饥荒的界面呈现**：协议已带 `director.famine` / `director.disaster`，前端尚无对应的状态展示与时间线高亮（事件日志可回看）。
4. **加速模式**：`eval:economy`、`famine_eval` 已能无渲染快跑，尚未产品化为“快进档/批量档”。
5. **洪涝链与既有筑堤的联动**：`disaster.flood_chain` 与 `civic` 的筑堤捐赠目前各自独立，可合并为同一事件链的缓解手段。
6. **气候年景的运行中调整**：目前 `climate.year` 只能通过 balance.json 静态配置，尚无运行中切换入口。
7. **镇长角色与人格蒸馏**：见《01_雾河镇_长期演化设想整理与实施规划》（桌面 1 文件夹）。
