# 固定缓冲预算下，突发流量对 NoC 缓冲共享的影响

本项目使用 BookSim2，研究在缓冲容量相同的条件下，固定分区、完全共享和带每 VC 上限的共享策略如何影响片上网络的延迟、吞吐量及流量间干扰。

实验采用 **4×4 mesh、XY 路由、每个输入端口 4 个 VC、总计 32 个 flit 缓冲槽，以及 12-flit 数据包**。主要比较三种策略：

| 策略 | 缓冲分配方式 |
|---|---|
| `fixed` | 每个 VC 固定使用 8 个槽，不能借用其他 VC 的空闲空间 |
| `shared` | 4 个 VC 共用 32 个槽，不额外设置每 VC 上限 |
| `capped` | 共享 32 个槽，同时限制单个 VC 最多使用 C 个槽 |

研究从均匀 Bernoulli 流量的负载扫描开始，依次考察时间突发、目的地热点和背景流量干扰，再通过 cap 扫描及延长测量窗口分析收益来源与适用范围。

## v1：仿真框架与主要实验

v1 建立了流量回放和指标采集流程，并完成了主要场景的五种子实验：

- **仿真框架**：预先生成数据包序列，使流量生成独立于网络反压；不同缓冲策略重放相同输入。记录端到端延迟、源端等待、网络内延迟、实际生成率／注入率／送达率，以及缓冲占用和阻塞原因。
- **基线与突发实验**：扫描均匀 Bernoulli 负载，并在 ON/OFF 流量下比较不同突发时长，观察共享缓冲在相同平均负载下的作用。
- **热点与干扰实验**：比较均匀目的地和热点目的地，并用同一批背景包的 alone/mixed 运行测量热点流量带来的额外延迟。
- **cap 敏感性**：测试 8、16、24、32，并进一步扫描 9–15，分析限制单个 VC 占用是否能保留突发收益、改善背景流量表现。

结果保存在 `results/v1/`。基线和历史 trace 重放入口位于 `scripts/v1/`。

## v2：扩大参数覆盖与补充验证

v2 沿用相同的模拟器和缓冲预算，补充更系统的参数扫描、诊断和运行工具：

- **中间 cap 扫描**：在 Bernoulli、均匀突发和热点场景下系统比较 cap 9、10、11、12 等取值，观察从固定分区到完全共享的性能变化。
- **热点实验扩展**：覆盖负载 0.25、0.275、0.30，以及平均 ON 时长 8、32、128；明确热点总流量份额的目标为 20%。
- **干扰分析扩展**：增加背景与热点分组的 P95/P99 分析，并提高热点源的生成率，检查更强干扰下的策略表现。
- **延长观察窗口**：对关键配置将测量窗口从 200k 延长至 800k 周期，检查延迟和积压是否随运行时间持续增长。
- **运行与分析工具**：提供确定性流量生成器、按实验计划运行的入口、批量脚本、配对置信区间统计和局部占用分析。

结果保存在 `results/v2/`，当前运行入口位于 `scripts/`。v2 的详细结果见 [结果汇总](results/v2/SUMMARY.md)。

## 实验方法与结果阅读

主实验通常使用 20k 周期预热、200k 周期测量和 5 个随机种子。数据包停止生成后继续排空，统计测量窗口内生成的包的完整延迟；吞吐量按固定测量窗口内实际送达的 flit 数计算。高负载下若积压持续增长，延迟应作为有限窗口结果解读。

两版各自在相同输入下比较缓冲策略，但 ON/OFF、hotspot 和 mixed 的流量生成实现不同，**同一个 seed 编号不代表跨版本输入相同**。因此，结果和配对统计按版本分别保存。Bernoulli 的部分基线记录相同，不能重复计入样本数。

- [实验导航](EXPERIMENTS.md)：各研究问题对应的结果位置，以及两版实验的关系。
- `EXPERIMENT_CATALOG.json`：实验计划、参数和所属版本。
- [核验报告](validation/REPORT.md)：汇总统计复算、代表性重跑和源码编译的检查结果及范围。

## 项目目录

```text
NocProj_merged/
├── README.md                    项目介绍与使用方法
├── EXPERIMENTS.md                实验导航
├── EXPERIMENT_CATALOG.json       实验计划与参数索引
├── src/                         BookSim2 源码与 Mac 可执行程序
├── configs/smoke.cfg             基础网络配置
├── requirements.txt / LICENSE.md
├── scripts/                     当前运行、分析和验证工具
│   └── v1/                      v1 基线、重放入口和历史脚本
├── results/
│   ├── v1/                      v1 实验结果
│   ├── v2/                      v2 补充实验结果
│   └── reruns/                  新运行的输出
├── provenance/                  历史脚本、版本记录和文件来源
├── validation/                  统计复算、重跑比对和编译记录
├── raw_data_index.json          外置原始数据索引
└── package_checksums.json       文件完整性校验清单
```

## 环境与快速检查

先切换目录（搬到其他位置后，改这一行即可）。

```bash
cd "/Users/qianli/Documents/Codex/2026-10-07/14/output/NocProj_merged"
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python scripts/verify_package.py
```

要求 Python 3.9 或以上。已测试的 Python、numpy、scipy、matplotlib 版本见 `validation/environment.json`。`src/booksim` 是 Mac 二进制；在 Linux/WSL 或其他架构上应先安装 C++ 编译器、make、flex、bison，再编译：

```bash
make -C src -j2
```

源码编译及运行检查记录见 `validation/`。不同平台或编译环境生成的二进制哈希可能不同，运行清单会记录实际使用的程序。重新编译后 `verify_package.py` 会如实报告原二进制已改变，这不等于仿真错误。

## 运行 v2 实验

例：按照归档计划重跑 bursty uniform、ON=128、fixed 的 seed 1。默认只打印命令；添加 `--run` 执行。参数从 `plan.json` 读取，不需要手工重抄。去掉 `--seeds 1` 则使用该实验归档中的所有种子。

```bash
.venv/bin/python scripts/reproduce.py --experiment bursty_uniform_cap/ton128_fixed --seeds 1 --output results/reruns/onoff_fixed_seed1 --run
```

其他例子：

```bash
.venv/bin/python scripts/reproduce.py --experiment hotspot_cap/load0p30_ton128_fixed --seeds 1 --output results/reruns/hotspot_fixed_seed1 --run
.venv/bin/python scripts/reproduce.py --experiment mixed_interference/fixed --seeds 1 --output results/reruns/mixed_fixed_seed1 --run
```

`--experiment` 是 `results/v2/` 下包含 `plan.json` 或 `design.json` 和 `per_seed.csv` 的目录。复现入口使用原流量生成与统计逻辑，重建保存的基础参数；mixed 的 cycle-limit 使用原脚本默认 2,000,000，因为其 design.json 未单独保存该参数。输出必须是新目录或空目录。脚本拒绝写入 `results/v1` 和 `results/v2`。

手动新增低负载短测（检查流程，不作为正式统计）：

```bash
.venv/bin/python scripts/baseline_cli.py --loads 0.05 --seeds 1 --warmup 2000 --measure 10000 --segment 5000 --policy fixed --no-reuse --output results/reruns/smoke_fixed
```

批量脚本位于 `scripts/run_*.sh`，使用当前项目 `.venv`（或系统 python3），输出到带时间标识的 `results/reruns/v2/`。`NOC_PYTHON` 可指定解释器，`NOC_RUN_ROOT` 可指定新运行根目录，三个 xargs 并行 sweep 可通过 `NOC_JOBS` 调整并发，默认 2。长窗口和 mixed-strength runner 保留原并发方式。整组实验耗时明显高于单种子检查。

## 重放 v1 实验与读取原始数据

项目附带一个已验证的 v1 trace，可直接重放：

```bash
.venv/bin/python scripts/v1/replay_saved.py --run results/v1/baseline_fixed/baseline_curve_cli/load_0p05/seed1 --trace results/v1/baseline_fixed/baseline_curve_cli/load_0p05/traffic_seed1.csv.gz --output results/reruns/v1_reference
```

v1 原始数据约 7.29 GB，存放在外部 `architecture_project` 目录，文件位置记录在 `raw_data_index.json` 中。先查看匹配的文件，再按需复制：

```bash
.venv/bin/python scripts/restore_raw.py --prefix v1/bursty_uniform/load_060/
.venv/bin/python scripts/restore_raw.py --prefix v1/bursty_uniform/load_060/ --copy
```

原始数据目录移动后，添加 `--source-root` 指向新的 architecture_project。复制前后均校验 SHA-256。`scripts/v1/legacy` 保留旧路径，完整旧批量流程还需处理其路径依赖；应优先使用已有 trace 与 `scripts/v1/replay_saved.py` 重放，不用 v2 生成器替代旧输入。

v2 当前保存了实验计划、逐种子结果、汇总统计和图像，未附原始 trace、逐包日志或单次运行清单。已有表格可以直接复算；从原始事件重新统计时，需要读取完整运行目录，或按保存的计划重新运行并记录新的运行清单。

## 统计复算与画图

```bash
.venv/bin/python scripts/audit_tables.py --out results/reruns/table_audit.json
.venv/bin/python scripts/audit_pairs.py --out results/reruns/paired_audit.json
.venv/bin/python scripts/validate_traffic_gen.py
.venv/bin/python scripts/analyze_sweep.py --base results/v2/bursty_uniform_cap --out results/reruns/bursty_analysis
.venv/bin/python scripts/mixed_analysis.py --base results/v2/mixed_interference --out results/reruns/mixed_analysis
```

复算区间的单位沿用原表：`diff_pp_mean` 是百分点；`bg_slowdown_frac` 是小数比例，不能直接混用。`mixed_tail.py` 和 `analyze_occupancy.py` 需要逐包数据或每次运行的占用汇总，通过 `--base` 指定数据目录。重新分析和绘图时，将输出写入 `results/reruns/`，便于与已有结果对照。

## 版本记录

`provenance/` 保存各版本的原始说明、脚本和文件清单，可用于追踪实验使用的方法。需要导出某个版本的归档内容时，可运行：

```bash
.venv/bin/python scripts/export_original.py --version v1 --output results/reruns/archived_v1.zip
.venv/bin/python scripts/export_original.py --version v2 --output results/reruns/archived_v2.zip
```

外置原始日志需要单独保存；版本归档和汇总结果不能替代原始数据备份。
