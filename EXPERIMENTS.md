# 实验导航与两位合作者的工作衔接

先确认相同缓冲预算下的基线响应，再观察时间突发、空间热点和背景干扰，最后通过 cap 扫描与延长窗口检查策略机制及结论边界。下面按这个研究顺序对应两个版本；历史数值不跨版本合并。

| 研究环节 | v1 的内容 | v2 的补充 | 合并后使用方式 |
|---|---|---|---|
| Bernoulli 基线与饱和 | `results/v1/baseline_fixed`、`baseline_shared`、`baseline_capped`，覆盖较完整负载曲线 | `results/v2/cap_sweep_uniform`，聚焦 0.55–0.65 与中间 cap | 保留 v1 广负载范围；v2 补 cap 过渡。fixed/shared 有 40 条完全相同的 seed 记录，按同一证据处理 |
| 时间突发 | `results/v1/bursty_uniform`，ON=8/32/128 等条件 | `results/v2/bursty_uniform_cap`，突发条件下更完整的 cap 组合 | 两版生成器不同，分别展示，不把相同编号 seed 当作跨版本配对输入 |
| 目的地热点 | `results/v1/bursty_hotspot`，负载 0.20/0.25/0.30 等 | `results/v2/hotspot_cap`，负载 0.25/0.275/0.30，多个 ON 时长与 cap | 相同目标参数不表示相同 trace；保留两版定义和结果。高负载按有限窗口解释 |
| cap 敏感性 | `results/v1/cap_sensitivity` 已有 9–15；另有 8/16/24/32 | v2 在多个负载、突发和热点条件系统扫描 9/10/11/12 等 | v2 是覆盖范围补充，不能说目前上传的 v1 从未测过 9–15 |
| 对背景流量的干扰 | `results/v1/interference`，背景与混合运行、五种子、cap 比较 | `results/v2/mixed_interference`，均值及分组 P95/P99；`mixed_strength` 增加干扰强度 | 两种生成方法各自在版内保持 alone/mixed 背景一致；各自计算 slowdown 与配对 CI |
| 观察窗口与拥塞诊断 | v1 的子窗口和 backlog 记录 | `results/v2/extended_window`，800k measurement 对比 200k | 这是窗口敏感性证据，不能单凭排空或少量窗口宣称一般稳态证明 |

## 推荐阅读顺序

1. `results/v1/INDEX.md`：旧实验导航（其中相对路径按本目录下 v1 理解）。
2. `results/v2/SUMMARY.md`：第二位合作者的补实验结果与原解释。
3. 对应实验的 `plan.json` / `design.json` → `per_seed.csv` → `summary_ci.csv` / `_analysis`。
4. `validation/REPORT.md`：本次合并实际检查了哪些、还缺什么。

`EXPERIMENT_CATALOG.json` 汇集 139 个计划/设计文件及其原始参数，不需要在两个目录中逐个找。这个数量是文件级目录，不是独立实验或独立样本数量。

## 不能直接沿用原 README 的几句话

原 README 和 SUMMARY 作为历史文档完整保留，但不能代替检查：

- v2 README 对 v1 的描述对应的可能是更早快照。当前 v1 已含 cap 9–15 扫描、热点总概率修正和背景配对检查代码，不能一概称这些缺失。
- v1 ON/OFF 使用分离的状态、生成、目的地随机数流；v2 使用单个 seeded RNG 和几何时长采样。即使 seed 同为 1、目标负载相同，具体包序列通常不同。
- v1 hotspot 对已有输入重写目的地；v2 hotspot 在生成过程中决定目的地。这影响随机数消费及时间序列，不能拿同 seed 的结果直接做跨版本 paired test。
- v1 mixed 使用独立背景/热点生成流并检查背景一致性；v2 从 mixed 输入过滤热点源得到 alone。这两种方法都可做版内配对，但两个版本的背景序列不同。
- “热点 20%”指生成模型的目标／期望份额。有限随机 trace 的实测份额会波动，不是每次恰好 20%。本次检查样本实测 19.89%。
- 原图、表及文字中的 v2 结果保持作者原样。本次合并不把来源不同的数字重写成一组统一结论，也不把两份相同的基线当作额外重复实验。
