# NoC Buffer 策略实验归档

本项目按你提供的 NocProj_v2.zip 的 configs / scripts / results 方式整理，并加入实际使用的修改版 BookSim2 源码 src。整理日期为 2026-11-28。结果来自本机 architecture_project，包内所有历史数值均直接复制自原文件。

## 从哪里开始

- 看实验结果，打开 results/INDEX.md，根据实验类型找到表格和 PDF。
- 看参数，打开对应目录的 plan.json、experiment.json 或 design.json，以及单次运行的 config.cfg。
- 看每个 seed，打开 per_seed.csv、window_results.json 或 by_group.csv。
- 看复现依据，查看 run_manifest.json 中的命令、配置哈希、trace 哈希与二进制哈希。
- 原始逐包、逐 flit 与占用日志在原电脑上。raw_data_index.json 保存它们的路径、大小和 SHA-256，可通过 scripts/restore_raw.py 取回。

## 目录

```text
NocBuffer_organized/
├── README.md
├── requirements.txt
├── source_manifest.json        原文件来源与原始 SHA-256
├── package_checksums.json      本次交付文件 SHA-256
├── raw_data_index.json         外置原始数据索引
├── configs/smoke.cfg           基础网络配置
├── src/                       实际使用的修改版 BookSim2 源码和 Mac 可执行文件
├── scripts/
│   ├── baseline_cli.py         可搬动目录的 Bernoulli sweep 入口
│   ├── cli_core.py             原统计逻辑，调整项目路径定位
│   ├── plot_cli.py             基线绘图
│   ├── replay_saved.py         按历史配置和已校验 trace 重放单次实验
│   ├── restore_raw.py          按需取回原始数据
│   ├── verify_package.py       检查交付包完整性
│   └── legacy/                历史生成器、分析与补丁脚本的原样快照
└── results/
    ├── INDEX.md               实验导航与数据口径说明
    ├── baseline_fixed/
    ├── baseline_shared/
    ├── baseline_capped/
    ├── bursty_uniform/
    ├── bursty_hotspot/
    ├── cap_sensitivity/
    ├── interference/
    └── traffic/
```

## 这种管理方式

这是一种可复现实验项目组织方式。源码定义模拟器做什么，配置定义实验条件，脚本负责生成流量、运行与统计，results 保存证据。一个实验目录对应一组明确的条件，seed 子目录对应一次独立重复运行。

plan.json 是实验计划，包括负载、种子、时间窗口和缓冲策略。run_manifest.json 是某次实际执行记录，附带 SHA-256 校验值。校验值可发现文件是否改变，帮助判断两次运行是否用了相同的输入和程序。

per_seed.csv 保留每个种子的结果，summary_ci.csv 保存跨种子统计，图像负责展示这些结果。源数据和汇总表一起保存，之后可以改变画法而复用已有测量。

版本控制可以在这个目录上使用 Git，跟踪源码、配置、脚本和说明。大日志使用索引和独立存储，Git 负责记录变化，ZIP 负责一次性交付快照。本包附有 .gitignore，尚未创建 Git 仓库。

## 文件范围与原有依赖

本包沿用上传 ZIP 的轻量交付方式，原始 trace 和事件 CSV 大文件通过索引保存在原机器上。取回这些文件后可进行原始数据复算。已有统计表、图、日志、配置和运行清单已归档，历史 pilot/smoke 也保留在各自带名称的目录中，便于追溯。

scripts/legacy 和 results 内的历史脚本快照保留原路径与校验规则。历史 JSON 中的绝对路径描述当时的运行位置。当前可搬动的入口是 scripts/baseline_cli.py 和 scripts/replay_saved.py；新结果默认写入 results/reruns。批量 ON/OFF、hotspot、interference 的历史驱动仍放在 legacy，完整重跑它们需要恢复对应原始数据并处理原路径依赖。

src/booksim 是原 Mac 使用的二进制。换系统或处理器时，在本机编译源码，运行清单会记录新的二进制哈希。Python 依赖为 numpy、scipy、matplotlib，Python 要求 3.9 或以上。

## Terminal 使用

先进入项目目录。

```bash
cd "/Users/qianli/Documents/Codex/2026-10-07/14/output/NocBuffer_organized"
```

创建本项目的 Python 环境。

```bash
python3 -m venv .venv
```

安装统计与绘图依赖。

```bash
.venv/bin/python -m pip install -r requirements.txt
```

检查交付文件的校验值。

```bash
.venv/bin/python scripts/verify_package.py
```

先运行一个低负载、单种子短测，确认可执行文件、回放和统计工作正常。这个短测用于检查流程。

```bash
.venv/bin/python scripts/baseline_cli.py --loads 0.05 --seeds 1 --warmup 2000 --measure 10000 --segment 5000 --policy fixed --no-reuse --output "$(pwd)/results/reruns/smoke_fixed"
```

正式基线示例。5 个种子，20k 预热和 200k 测量周期，输出参数、逐种子数据、统计和图。

```bash
.venv/bin/python scripts/baseline_cli.py --loads 0.05 0.10 0.20 0.30 0.40 0.50 --seeds 1 2 3 4 5 --warmup 20000 --measure 200000 --segment 50000 --policy fixed --no-reuse --output "$(pwd)/results/reruns/fixed_uniform"
```

--loads 设置 flits/node/cycle；--seeds 设置独立重复；--warmup 和 --measure 设置时间窗口；--segment 用于子窗口分析；--policy 可选 fixed、shared、capped，capped 额外指定 --cap；--output 指定结果目录。更换策略或实验条件时使用新的输出目录。

先查看需要恢复的原始数据大小。

```bash
python3 scripts/restore_raw.py --prefix bursty_uniform/load_060/
```

添加 --copy 执行复制并校验。

```bash
python3 scripts/restore_raw.py --prefix bursty_uniform/load_060/ --copy
```

复制后的文件位于包内相同的 results 相对目录。若原项目已搬家，额外使用 --source-root 指向新的 architecture_project 目录。

重放一个已有实验。它会验证输入 trace 与历史清单一致，保留原配置和命令覆盖参数，再记录新运行使用的程序哈希。

```bash
.venv/bin/python scripts/replay_saved.py --run results/bursty_uniform/load_060/on_128/seed_1/fixed --trace results/bursty_uniform/load_060/on_128/seed_1/traffic.csv.gz --output results/reruns/uniform_on128_fixed_seed1
```

需要重新编译时，在安装 make、C++ 编译器、flex、bison 后执行。

```bash
make -C src -j2
```

高负载的数据解读仍需看积压与子窗口检查。流量停止后排空得到的有限窗口延迟会随实验时长变化，归档本身不会改变其统计含义。

## 本次整理的验证

验证记录见 VALIDATION.json。已核对历史文件复制后的 SHA-256；可移植 core 只修改路径定位。已通过一组 12,000 周期的小规模运行并生成 PNG/PDF；另用历史输入重放了 baseline_fixed/baseline_curve_cli 的 load 0.05、seed 1，14,405 个包全部完成，五个窗口中所有原有统计字段与归档记录完全相同。当前分析额外增加 verified_idle_tail_cycles 字段。其余历史实验未重新运行。

为便于直接体验，包内还带有上述历史运行的压缩输入 trace（约 96 KB），可以执行：

```bash
.venv/bin/python scripts/replay_saved.py --run results/baseline_fixed/baseline_curve_cli/load_0p05/seed1 --trace results/baseline_fixed/baseline_curve_cli/load_0p05/traffic_seed1.csv.gz --output results/reruns/example_fixed_seed1
```

其余外置原始数据索引共覆盖约 7.29 GB（该总量也包含上述小样本）。这份轻量 ZIP 不是原始数据的完整备份；请保留原 architecture_project，或将原始数据另存到可靠位置。只将 ZIP 发给别人时，对方可查看已有结果并运行新基线，但恢复历史大日志仍需要原始数据文件。

以后新增实验建议：先固定参数和种子，使用新结果目录运行，保存 run_manifest，再汇总逐种子表格和图。已归档结果保持不变；修正脚本后另建运行目录，方便判断变化来自参数、代码还是统计方法。
