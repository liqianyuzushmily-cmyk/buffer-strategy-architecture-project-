# NoC 缓冲共享项目 · NocProj v2

研究片上网络（NoC）中，**固定缓冲预算下**（每输入端口 32 slots、4 VC、12-flit 包）三种缓冲使用方式的性能差异：

- **fixed**：每 VC 独占 8 slots
- **shared**：4 个 VC 共享 32 slots（无每 VC 上限）
- **capped**：共享池 + 每 VC 上限 C

考察突发流量（ON/OFF）、目的地集中（hotspot）与混合干扰（mixed）如何改变上述策略的相对收益。英文题目对应 *Impact of Bursty Traffic on NoC Buffer Sharing under a Fixed Buffer Budget*。

本仓库是 **v2**（在 v1 基础上的补充与修正）。研究问题、控制变量、统计与交付要求以项目根目录的 `Final-proposal.pdf` 为准。

---

## 版本说明：v1 与 v2

### v1

v1 完成了**框架搭建与基线实验**：

- 修改版 BookSim 模拟器：开放环 trace 回放、包级延迟分解（端到端 = 源端等待 + 网络内延迟）、flit 吞吐、占用直方图、分配失败分类、完整 drain。
- 大规模五种子实验：Bernoulli uniform 15 个负载点、bursty uniform / hotspot、mixed 一个设计点。
- 初步结论：高负载突发均匀流量下 shared 明显降低延迟（主要来自源端等待减少）；热点拥塞下收益消失。
- 正确性核验：777 份 run manifest 无 replay error、四组原始数据独立重算一致、credit validation 记录。

v1 的**已知局限**（也是 v2 的出发点）：

1. cap 扫描只有 C∈{8,16,24,32}，因 12-flit 包 + `wait_for_tail_credit=1`，C≥12 不施加额外约束，退化成「fixed vs shared」两端，缺有效中间 cap。
2. hotspot 总占比实际约 18.75%，与提案「20%」不符，算法未写明。
3. mixed 的 alone / mixed 背景是两个独立随机流，非严格配对。
4. 流量生成脚本缺失（只有 trace 数据），路径写死原机器绝对路径。
5. 缺延长窗口稳态复验、局部拥塞机制、分组尾延迟、多干扰强度扫描。

### v2（本仓库）

v2 复用 v1 的模拟器与基线数据，**补齐中间 cap、修正方法学、补上验证与分析、并把流程做成可复现工具链**：

| 维度 | v1 | v2 |
|---|---|---|
| 中间 cap | 只有 8/16/24/32（退化为两端）| 补齐 **C=9/10/11**，画出完整过渡曲线，确认 C≥12 ≡ shared |
| hotspot 定义 | ~18.75%、未写明 | **精确 20%**（非热点源概率 0.2×16/15）并重跑 |
| mixed 配对 | 两个独立随机流 | alone 由 mixed **过滤热点源**得到，背景逐字节一致 |
| 稳态 | 只有 200k 分段启发式标志 | **800k 延长窗口复验**（shared 收敛、低 cap 发散）|
| 拥塞机制 | 只有全网均值 | **局部占用 + credit/arbitration 阻塞分解** |
| mixed 尾延迟 | 只有均值 | 分组 **P95/P99 + 配对 CI** |
| mixed 强度 | 单一设计点 | 补 hot_rate 0.20 / 0.25 两点 |
| 复现性 | 生成脚本缺失、路径写死 | 确定性生成器 + 分析工具链 + 并行 runner |

核心结论见 `results/SUMMARY.md`（含所有配对 CI、稳态检查与结论边界）。

---

## 目录结构

```
NocProj_v2/
├── README.md                 本文件
├── requirements.txt          Python 依赖（numpy/scipy/matplotlib）
├── source_manifest.json      v1 源码复制来源与 SHA-256 记录
├── configs/
│   └── smoke.cfg             4×4 mesh、4 VC、32 slots、12-flit 基础配置
├── scripts/
│   ├── traffic_gen.py        确定性流量生成器（bernoulli/onoff/hotspot/mixed/background_alone）
│   ├── baseline_cli.py       主 sweep 驱动（--traffic onoff/hotspot、--policy/--cap）
│   ├── cli_core.py           核心 run/summarize（回放、延迟分解、占用检查）
│   ├── mixed_cli.py          mixed 干扰实验驱动（alone/mixed 分组 slowdown）
│   ├── analyze_sweep.py      跨策略合并表 + 配对 CI + 稳态汇总
│   ├── plot_cap_curve.py     cap 曲线（按 traffic/Ton 分面）
│   ├── analyze_occupancy.py  局部占用分解
│   ├── mixed_analysis.py     mixed 汇总 + 配对 slowdown
│   ├── mixed_tail.py         分组尾延迟（P95/P99，逐 seed 比值）+ 配对 CI
│   ├── run_*_parallel.sh     并行批量 runner（cap/bursty/hotspot/mixed）
│   ├── run_extended_window.sh 800k 延长窗口复验
│   ├── run_mixed_strength.sh  多干扰强度扫描
│   └── validate_*.py/sh      生成器自检（Bernoulli 字节比对、hotspot 20%、背景过滤一致性）
└── results/
    ├── SUMMARY.md            结果汇总（v2 结论 + 边界说明）
    ├── cap_sweep_uniform/    Bernoulli cap 扫描（fixed/shared/cap8..32）
    ├── bursty_uniform_cap/   突发 uniform（Ton 8/32/128 × 策略）
    ├── hotspot_cap/          突发 hotspot（20%，3 负载 × 3 Ton × 策略）
    ├── mixed_interference/   mixed 干扰（主设计点）
    ├── mixed_strength/       mixed 多干扰强度
    └── extended_window/      800k 延长窗口复验
```

每个结果目录含各策略的 `plan.json` / `per_seed.csv` / `summary_ci.csv`（或 `summary.json`）与 `_analysis/`（合并表、配对 CI、稳态汇总、图）。**原始 trace / packets / occupancy 大文件不在此包内**，如需从原始数据复算，从完整开发副本的 `results/` 读取或按下方「复现」重新生成。

---

## 复现

1. 环境：WSL（Ubuntu/Debian）+ g++/make/flex/bison + Python venv（numpy/scipy/matplotlib）。
2. 编译模拟器：`make -C src CXX='g++ -std=c++11'`（模拟器源码沿用 v1，未改动）。
3. 自检：`bash scripts/validate_generators.sh`（生成器字节比对 + 端到端 smoke）。
4. 批量：`bash scripts/run_<experiment>_parallel.sh`（结果写入 `results/<experiment>/`）。
5. 分析：`python scripts/analyze_sweep.py --base results/<exp> --out results/<exp>/_analysis`，再 `python scripts/plot_cap_curve.py ...`。

流量/负载定义、策略映射、指标口径与结论边界详见 `results/SUMMARY.md` 与各脚本 docstring。

---

## 说明

- v2 的 Bernoulli 与 bursty uniform 主数据沿用 v1（已复现，逐位一致）；hotspot 与 mixed 因口径修正而重跑。
- 高负载（Bernoulli ρ≥0.625、hotspot ρ=0.30）结果带积压/非稳态标志，按有限窗口诊断解读，不作稳态曲线；详见 SUMMARY.md 第 7 节。
