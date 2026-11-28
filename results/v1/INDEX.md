# 实验导航

| 实验问题 | 目录 | 优先查看 |
|---|---|---|
| 均匀 Bernoulli 下固定分区的负载响应 | baseline_fixed/baseline_curve_cli、baseline_fixed/formal_high_load | per_seed.csv、summary_ci.csv、metric_report/figures |
| 相同预算完全共享的表现 | baseline_shared/bernoulli_uniform_curve | plan.json、per_seed.csv、metric_report |
| 每 VC 上限对基线的影响 | baseline_capped/cap_8、cap_16、cap_24、cap_32 | bernoulli_uniform_curve 内的参数与结果 |
| 时间突发怎样改变策略收益 | bursty_uniform/load_060、load_060_capped | experiment.json、per_seed.csv、summary_ci.csv、reports |
| 目的地集中怎样改变策略收益 | bursty_hotspot/load_020、load_025、load_025_on8_32、load_030 | reports、per_seed.csv、subwindows.csv |
| 9–15 的中间 cap | cap_sensitivity | cap_comparison.csv、per_seed.csv、interference_summary.csv、runs |
| 热点对原有背景包的影响 | interference/pilot/seed_1 到 seed_5、interference/capped | slowdown.csv、by_group.csv、paired_slowdown_5seeds.csv、reports |
| 早期流程核验与探测 | 各 smoke_test、pilot、probe 目录 | run.log、窗口与守恒核验结果 |

interference/pilot 的目录名源于最初建立实验时的命名，内部已包括五个种子的记录；名称本身不代表运行样本数。

## 与模板的关系

本包使用 NocProj_v2.zip 的组织形式，归档对象为本机现有实验。模板中的新结果、800k 扩窗结果及多干扰强度实验没有被当成本机实验复制进来。

检查本机历史代码可见，cap_sensitivity/run.py 已扫描 9–15，interference_pilot.py 对背景包的生成时间、源、目的地与包长计算一致性签名，hotspot_onoff.py 使用 fraction × 16/15 并处理非热点分支。模板 README 对旧版本的概述应结合每次运行的代码快照与 trace 验证，不能作为本包已确认的缺陷列表。

## 指标含义

- 总延迟为包生成到尾 flit 到达，分解为源端等待和网络内延迟。
- generated、injected、received 分别描述生成需求、进入网络与实际送达，统一单位后再比较。
- 占用按输入端口和 VC 统计，边界端口是否纳入需以对应图表标注为准。
- 阻塞数据保留 VC 分配阶段和交换分配阶段各自的分母。
- 干扰比较同一批背景包单独运行和加入热点后的延迟增幅。
- summary_ci.csv 的区间来自独立种子，尾延迟稳定性继续结合 subwindows.csv 检查。

## 证据链

配置 / 流量 trace → run_manifest.json 与 run.log → 每次运行的 window_results.json → per_seed.csv → summary_ci.csv → 图。

raw_data_index.json 中的原始日志尚需按需恢复。历史文件保持原样，可用 source_manifest.json 追踪复制来源；package_checksums.json 用于检查本次交付内容。
