# NoC 缓冲共享补实验：结果汇总（修订版 2026-11-23）

本仓库补齐了提案「固定缓冲预算下，突发流量对 NoC 缓冲共享的影响」的关键补实验。
所有实验均在 v2 内复现，5 seeds、95% t-CI（配对比较按 seed 对齐）。主实验用 20k warm-up + 200k measurement，延长窗口复验用 20k warm-up + 800k measurement（第 7 节）。
本修订版按 Codex 审查报告修正了：mixed 背景配对、hotspot 总占比（20%）、稳态计数、热点结论改用配对 CI、
绘图按 Ton 分面、机制表述。Bernoulli 与 bursty uniform 主数据未重跑（不受上述修复影响），结果沿用。

## 1. 复现校验（对照v1原始结果）

- Bernoulli fixed 基线**逐位一致**：ρ=0.60 mean=129.46、ρ=0.625 mean=606.70、ρ=0.65 mean=3677.61。
- 突发 uniform Ton=8 fixed/shared = 152.6 / 98.4（v1 157.2 / 99.3，CI 内一致）。
- mixed 背景 slowdown fixed/shared ≈ 10.6% / 9.7%（v1 10.2% / 9.5%，CI 内一致）。

结论：v2 环境忠实复现。

## 2. Bernoulli uniform cap 曲线

平均端到端延迟（cycles，5 seeds）：

| ρ | cap8 ≡ fixed | cap9 | cap10 | cap11 | cap12 ≡ shared |
|---|---:|---:|---:|---:|---:|
| 0.55 | 78.2 | 75.0 | 73.9 | 73.7 | 69.6 |
| 0.60 | 129.5 | 113.9 | 108.8 | 105.9 | 88.0 |
| 0.625 | 606.7 | 294.4 | 246.1 | 214.0 | 118.7 |
| 0.65 | 3677.6 | 2613.3 | 2266.8 | 2075.8 | 283.8 |

- **cap8 与 fixed 逐位一致；cap12（及 cap16/24/32）与 shared 逐位一致**——实证「C≥12 不施加约束」。
- **cap9→11 单调改善**，但改善幅度远小于 cap12 的跳跃（ρ=0.625：cap11=214.0 → cap12=118.7；ρ=0.65：cap11=2075.8 → cap12=283.8）。
- **稳态检查（分段启发式标志，非稳态证明）**：`last_segment_latency_over_120pct_first` 比较的是**末段平均延迟**（不是 P95/P99 尾延迟）。
  ρ=0.625：fixed/cap8/cap9/cap10/cap11 有任意标志的 seed 数为 3/3/2/2/2（其中 `backlog_increases` 仅 fixed/cap8 各 1/5），cap12/shared 无标志。
  ρ=0.65：cap8/9/10/11 的 backlog 与末段延迟标志均为 5/5，但 `receive_below_98pct_offer` 分别为 5/2/1/0（并非三种标志都 5/5）；cap12/shared 仅 2/5（只有末段延迟标志，无 backlog）。
  所有正式运行均完成 drain（含低 cap），因此「cap12/shared 可排空」不能作为其相较低 cap 的稳态证据。
  无标志不证明稳态，有末段延迟标志也不直接证明长期不稳定；这些是按当前 200k 窗口得到的观测，延长窗口复验见第 7 节。

机制：12-flit 包 + `wait_for_tail_credit=1` 使单个 VC 的未归还 credit 占用上界为一个包（12 slots）。
cap<12 会在每 VC 未归还占用接近 cap 时限制发送（credit 受限），停顿位置取决于 credit 归还时机，
不能仅凭包长断定发生在包的尾部 flit；cap≥12 则不再施加该约束。

## 3. 突发 uniform cap 曲线（ρ=0.60，平均延迟）

| Ton | cap8 ≡ fixed | cap9 | cap10 | cap11 | cap12 ≡ shared |
|---|---:|---:|---:|---:|---:|
| 8 | 152.6 | 128.8 | 125.0 | 121.5 | 98.4 |
| 32 | 239.7 | 194.7 | 182.6 | 177.1 | 132.4 |
| 128 | 461.2 | 383.0 | 366.6 | 346.4 | 243.9 |

- 与 Bernoulli 一致：cap8≡fixed、cap12≡shared、cap9–11 单调、cap12 处有明显跳跃。
- 突发越长共享收益越大（Ton=128 时 fixed→shared 降 47%，Ton=8 时 35%）。

## 4. Hotspot 拥塞（总热点占比 20%，配对 CI vs fixed）

平均端到端延迟（cycles，5 seeds；ρ=0.30 接近热点 ejection 饱和界）：

| ρ=0.30, Ton | fixed | cap9 | cap10 | cap11 | shared |
|---|---:|---:|---:|---:|---:|
| 8 | 1248.0 | 1126.6 | 1333.6 | 1417.3 | 1602.5 |
| 32 | 1927.7 | 2012.5 | 2050.9 | 2262.9 | 2510.2 |
| 128 | 2238.9 | 2233.7 | 2402.0 | 2601.0 | 2985.7 |

配对差（policy − fixed，95% CI，均值差异 cycles）：

- Ton=128：cap9 −5.2 [−157.9, 147.6]（NS）；cap10 +163 [−29.9, 356.2]（NS）；**cap11 +362 [254.0, 470.3]**；**shared +747 [647.0, 846.7]**。
- Ton=32：cap9 +85 [−73.4, 243.0]（NS）；**cap10 +123 [74.2, 172.4]**；**cap11 +335 [220.4, 450.1]**；**shared +583 [400.2, 764.9]**。
- Ton=8：cap9 −121 [−318.6, 75.7]（NS）；cap10/11 NS；**shared +354 [71.1, 637.8]**。

结论（修正后）：**在热点拥塞（ρ=0.30）下，共享不仅没有收益，反而显著更差**（配对 CI 明确拒绝零差），
且 cap9 及以上的样本均值随 cap 增大而上升（fixed≈cap9 < cap10 < cap11 < shared 的点估计趋势；
相邻差异并非全部显著，例如 Ton=128 的 cap11−cap10 = +199 [−8.1, 406.0] 不显著）。这与 uniform 流量的结论相反：
缓冲区共享的收益依赖流量空间分布。以 ρ=0.30/Ton=128 为例，fixed→shared 的总延迟差 746.9 中约 718.1（96%）来自
源端等待增加（2155.8→2873.9 cycles），网络内延迟仅由 83.0 增至 111.8，端口占用由 3.03 增至 4.66；
即源端等待与占用同时增加；局部端口与阻塞分解见第 8 节。
轻载（ρ=0.25）下差异很小（部分逐对显著但幅度在 ~1 cycle 量级），应分别按负载/Ton/配对区间表述，不能笼统说「cap 不起作用」。
高负载 CI 很宽且带积压标志，应按有限窗口/拥塞诊断解释，不作稳态曲线。

## 5. Mixed 干扰（背景 slowdown，修正配对：alone 由 mixed 过滤热点源得到）

| 策略 | 背景 slowdown | 95% CI |
|---|---:|---:|
| fixed | 10.56% | [8.78, 12.34] |
| shared | **9.72%** | [8.58, 10.85] |
| cap9 | 10.47% | [9.22, 11.72] |
| cap10 | 10.45% | [8.97, 11.93] |
| cap11 | 10.81% | [8.65, 12.97] |
| cap12 | 9.72% | [8.58, 10.85]（≡shared）|

- 无限制 shared（及 cap12）对背景流量的干扰最小；**当前设计点下中间 cap 9–11 未发现比 shared 更好地保护背景**。
- 该结论覆盖主设计点及下方两个更强干扰点，但新增强度仅测 fixed/shared/cap9/cap12，未测 cap10/11，不能推广到所有中间 cap。
- 分组尾延迟：背景 P99 slowdown（逐 seed 比值平均）shared/cap12=0.866 最低、fixed≈cap10=0.910、cap9=0.939、cap11=0.942；但**配对 P99 slowdown vs fixed 全部跨零**（shared−fixed=−0.045 [−0.145, 0.056]），五种子未确认 shared 的 P99 优势；P95 slowdown shared 相对 fixed 显著更低（−0.025 [−0.039, −0.011]）。热点组自身 P99 约 394–408 cycles，各策略相近。
- 多干扰强度（hot_rate 0.20/0.25，bg_rate=0.20/Ton=128）：背景 slowdown 随干扰增强而升高，但 **shared 始终优于 fixed 且优势扩大**（hr=0.20：shared 66.5% vs fixed 89.0%；hr=0.25：shared 139.1% vs fixed 204.8%），cap9 仍≈fixed（84.8%/213.9%），cap12≡shared。高干扰点已明显拥塞（slowdown >100%），按有限窗口观察解读。

## 6. 结论表述（可直接用于报告）

> 在 4×4 mesh、4 VC、每输入端口 32-flit 预算、12-flit 包及 `wait_for_tail_credit=1` 下：
> 1. 缓冲共享在高负载均匀/突发流量下显著降低端到端延迟，收益随突发时长增加，主要来自源端等待减少。
> 2. 在当前采样点（ρ=0.55–0.65 Bernoulli、ρ=0.60 突发）下，cap 9–11 的样本均值随 cap 单调部分改善，cap≥12（=全共享）与 shared 逐位一致；已测高负载点中 cap≤11 出现持续积压标志、cap12/shared 无 backlog 标志。是否「只有 cap≥12 才能避免饱和」、是否存在「实用甜点 cap」，需延长窗口与更多负载点验证，不能仅据当前点排除。
> 3. 目的地集中（20% hotspot）后，共享收益反转——在 ρ=0.30 附近 shared 显著更差，且 cap9 及以上样本均值随 cap 增大而上升（点估计）。
> 4. 混合干扰下 shared 对背景流量的保护最好，中间 cap 无额外收益。

不应表述为「共享始终更好」或「C=16/24/32 是最优配置」；高负载（ρ≥0.625 Bernoulli、ρ=0.30 hotspot）结果带饱和/积压标志，应按有限窗口诊断而非稳态曲线报告。

## 7. 延长窗口稳态复验（800k measurement）

对带积压/稳态标志的关键点，把测量窗口从 200k 扩到 800k（cycle-limit 4M），比较 mean/P99 是否收敛：

| 配置 | 200k mean | 800k mean | 200k P99 | 800k P99 | 判定 |
|---|---:|---:|---:|---:|---|
| Bernoulli ρ=0.65 shared | 283.8 | 274.6 | 1980 | 1839 | **收敛** |
| Bernoulli ρ=0.625 shared | 118.7 | 117.4 | 559 | 513 | **收敛** |
| Bernoulli ρ=0.65 fixed | 3677.6 | 12373 | 15828 | 56970 | 发散（饱和）|
| Bernoulli ρ=0.65 cap11 | 2075.8 | 6478 | — | 28982 | 发散（饱和）|
| Bernoulli ρ=0.625 fixed | 606.7 | 930.2 | 4079 | 8434 | 增长 |
| hotspot ρ=0.30/T128 fixed | 2238.9 | 6102 | — | 91253 | 发散 |
| hotspot ρ=0.30/T128 shared | 2985.7 | 8920 | — | 122473 | 发散（更快）|

- 在已测 ρ=0.625/0.65 及最长 800k 窗口内，shared 的 mean/P99 相对稳定（ρ=0.65 仍有 3/5 seeds 末段均值增长标志、无逐边界持续积压；P99 五 seed CI 仍较宽），提供**经验稳定性证据**；ρ=0.65 的 fixed/cap11 积压随窗口持续增长，有较强过载证据。这些是已测条件的经验检查，不构成对所有负载/所有低 cap 的一般稳态证明。
- hotspot ρ=0.30 下 fixed 与 shared 的窗口均值与 P99 均明显增长（800k 显著大于 200k），因此「shared 比 fixed 更差」应作为**有限窗口统计**（非稳态比较）表述，不能外推为稳态延迟曲线。

## 8. hotspot 拥塞机制（局部占用 + 阻塞分解）

以 ρ=0.30/Ton=128（5 seeds 平均）为例：

- **局部占用**（以下为**路由器聚合**指标，即该路由器所有输入端口占用之和，单端口预算仅 32）：通往热点节点 5 的 XY 路径上的路由器 9/13/5/14/10/15 是瓶颈，路由器聚合占用 shared 全部高于 fixed。例如 router 13 聚合占用 fixed 43.9 → shared 70.4（其输入 0：20.7→27.2、输入 4：9.2→22.6），router 9 为 50.0 → 68.0，且 4 个 VC 都更满。
- **阻塞分解**（switch 阶段）：fixed 的 `credit_policy_limit` 占 29.3%（cap=8 限制发送）、`credit_full` 仅 4.9%；shared 的 `credit_policy_limit` 仅 0.10%、`credit_full` 升至 17.3%、`switch_arbitration` 由 23.4% 升至 31.4%。
- **机制（解释性）**：fixed 被 per-VC cap=8 限制、缓冲填不深（占用 3.03）；shared 无 cap，32-slot 池在瓶颈处被填满（credit_full 升高、占用 4.66），多吸收的 flit 只增加了在网排队与源端等待（2155.8→2873.9，占总差 96%）。节点 5 的测量窗口接收率 fixed=0.944、shared=0.938 flits/cycle（均接近但低于单节点物理上限 1），全网 delivered 率 fixed=0.2964、shared=0.2945（shared 点估计略降）；即 shared 没有改善吞吐、点估计反而略降。20% hotspot 的名义热点输入 16×0.30×0.20=0.96 已接近上限，但链路/VC/credit/仲裁形成的有效容量也可能限制吞吐；局部占用与 credit_full 增长支持热点路径拥塞加剧，但**尚未唯一证明物理 ejection 容量是根因**（也未排除上游路径或 credit 周转限制），故作为机制解释而非直接证明。

## 9. 复现入口

- 生成器：`scripts/traffic_gen.py`（bernoulli / onoff / hotspot / mixed / background_alone）
- 驱动：`scripts/baseline_cli.py`（`--traffic onoff/hotspot`，`--hotspot-frac` 为总热点占比）、`scripts/mixed_cli.py`
- 批量：`scripts/run_*_parallel.sh`、`scripts/run_extended_window.sh`、`scripts/run_mixed_strength.sh`；分析：`scripts/analyze_sweep.py` + `scripts/plot_cap_curve.py`（按 Ton 分面）、`scripts/analyze_occupancy.py`（局部占用）、`scripts/mixed_analysis.py`（mixed 汇总）、`scripts/mixed_tail.py`（分组尾延迟）
- 结果：`results/cap_sweep_uniform/`、`results/bursty_uniform_cap/`、`results/hotspot_cap/`、`results/mixed_interference/`、`results/mixed_strength/`、`results/extended_window/`（800k 复验）
- 三个主实验（cap/bursty/hotspot）的 `_analysis/` 含 `combined_summary.csv`、`paired_vs_fixed.csv`、`paired_vs_shared.csv`、`stability_summary.csv` 与按 (traffic,Ton) 分面的图；`mixed_interference/_analysis/` 含 `combined_summary.csv`、`paired_vs_shared.csv`、`grouped_tail.csv`、`grouped_tail_per_seed.csv`、`paired_tail_vs_fixed.csv`（由 `scripts/mixed_analysis.py` 与 `scripts/mixed_tail.py` 生成）。
