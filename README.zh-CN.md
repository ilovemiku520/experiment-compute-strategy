# 科研实验算力策略

[English](README.md) · **简体中文**

这个 Codex 技能帮你决定科研实验在哪里跑、怎么安排。它先明确实验要回答的问题、判断结果的标准和平台计费规则，再检测本地硬件。**可用显存和运行兼容性是硬约束**。如果峰值显存需求超出可用容量，或运行环境不支持所需的算子和精度，就排除该方案。

在所有能回答同一问题的可行方案中，目标是**让每美元换来尽可能多的有效实验证据**。例如，一组可复现的对照实验即使表明新方法没有改善，也能帮助你决定是否继续投入。

能在本地完成的实验优先在本地跑。必须上云时，再根据计费方式安排批处理和模型复用。租用按时计费的 GPU 时，将能共用模型的实验编成一批，加载一次模型后连续跑完。调用按 token 计费的接口时，先核对缓存计价规则，再决定是否复用相同的输入前缀。

[查看计费决策表](skills/experiment-compute-strategy/references/billing-models.md) · [查看技能说明](skills/experiment-compute-strategy/SKILL.md)

## 如何选择运行环境

实验可以全部在本地运行，也可以在远端运行，或按阶段分配到不同环境。具体选择取决于目标机器、工作负载和数据使用限制。这个技能不预设操作系统、硬件厂商、计算框架或云平台账号。

- **CPU 与本地加速器。** 根据任务需求，评估能否在本机的 CPU、GPU、NPU 或其他兼容设备上完成整轮实验。核对实际运行环境支持的算子和精度。即使没有 CUDA，也可能有其他硬件加速方式。
- **共享内存与多设备。** 共享内存只计入一次。对于拥有独立显存的多张卡，分别检查每张卡的可用显存。比较各卡独立跑实验和多卡分片运行同一个任务的效果，并计入通信开销。
- **远端或受限环境。** 以任务在容器内或调度器分配范围内实际可用的资源为准。暂时无法查看目标环境时，按不同条件给出方案。还要考虑数据传输时间、排队时间、其他用户的任务和数据允许存放的位置。

## 自动检测目标环境

需要根据实际资源决定实验在哪里运行时，技能会在目标环境中调用自带的 [Python 检测脚本](skills/experiment-compute-strategy/scripts/detect_environment.py)。也可以在仓库根目录手动运行。请使用可信的 Python 3.10 或更高版本，按需将 `python` 换成 `python3`、`py -3` 或项目使用的解释器。无需安装额外的包。

```sh
python -I -S -B skills/experiment-compute-strategy/scripts/detect_environment.py
python -I -S -B skills/experiment-compute-strategy/scripts/detect_environment.py --workload infer --billing allocated --billing quota --interruptible --ram-peak-mib 8192
```

第一条命令输出 JSON 格式的环境信息和初步方案。第二条命令为推理任务制定方案，假设算力可以被抢占、按占用时长扣减配额，新增主机内存峰值为 8192 MiB。请按实际需求替换或省略这个示例值。如果本地内存不足，脚本会建议先缩小数据分片、改用流式处理，再申请算力。如果本地有合适的加速器，可以在消耗共享配额前先比较本地运行的效果。

| 系统 | 尽可能获取的信息 |
| --- | --- |
| Windows | 通过 PowerShell 和 CIM 获取 CPU、系统可见内存、可用内存、显卡驱动和可能用于计算的设备 |
| macOS | 通过 sysctl 和 system_profiler 获取 CPU、物理内存、图形设备和统一内存相关信息 |
| Linux | 通过 procfs 和 sysfs 获取 CPU、内存、进程可使用的 CPU、标准挂载点下的 cgroup v2 限制，以及 PCI、DRM 和计算设备信息 |

在 Windows 和 Linux 上，脚本还会在常见安装位置查找 `nvidia-smi`，条件允许时分别报告每张卡的显存。不同来源可能列出同一设备，请勿重复计数。脚本会读取所选解释器环境中部分软件包的元数据，包括机器学习框架版本和 PyTorch 的静态构建信息。隔离模式下可能看不到用户级安装的包或自定义导入路径。脚本不会导入这些包、运行性能测试、提交任务或查询计费账号。缺失的信息应视为未知，实际能否使用某种计算后端仍需验证。

- 用 `--workload general|prepare|train|infer|evaluate` 指定任务类型。同一套餐包含多项收费时，重复使用 `--billing`。计费规则未知时可以省略，不同候选套餐应分别比较。
- 用 `--workdir` 指定需要检查剩余空间的可信本地目录，默认检查当前目录。对于网络挂载或来源不明的目录，使用 `--skip-disk`。如果实验只能在当前目标上完成，使用 `--local-only`。
- 已知额外需求时，用 `--ram-peak-mib` 指定新增内存峰值，用 `--scratch-mib` 指定新增临时存储需求。用 `--gpu-peak-mib` 指定单个副本在单张 NVIDIA 显卡上的显存峰值。脚本会提示余量不足的情况，通过初筛也需要在实际运行环境中验证。

报告输出到标准输出，默认留在本地。脚本不主动查询主机名或序列号，不输出工作目录路径。对于影响设备可见性的环境变量，只报告变量名。硬件型号和软件版本仍可能暴露机器配置，分享前请先检查。

## 如何区分计费方式

| `--billing` | 计费方式 | 首先要弄清的问题 |
| --- | --- | --- |
| `allocated` | 按资源占用时长计费 | 资源进入什么状态才会真正停止计费？ |
| `active` | 按实际执行时长计费 | 多个请求同时执行，或工作进程处于等待状态时，哪些时段计费？ |
| `request` | 按请求、任务或批次计费 | 一个批次中只有部分任务失败时，费用怎么算？ |
| `unit` | 按 token 或其他用量单位计费 | 哪些输入、输出和缓存操作会单独收费？ |
| `prepaid` | 预付固定算力时段 | 最晚什么时候必须把结果保存到该算力环境之外？ |
| `commitment` | 周期性订阅或承诺消费 | 这次运行会挤占哪些任务的额度，哪些用量可能产生额外费用？ |
| `quota` | 赠送额度或算力配额 | 额度适用于哪些服务？用完后会发生什么？ |

同一个套餐可能同时采用多种计费方式。还要逐项核对最低收费、计费粒度、中断风险、数据传输费，以及释放算力后仍需支付的存储费。在保证实验质量和按时完成的前提下，比较每美元能获得多少有用的实验依据。能排除重要假设的失败实验也有价值。

## 安装

将完整的[技能目录](skills/experiment-compute-strategy)复制到以下任一 [Codex 技能安装位置](https://developers.openai.com/codex/skills/)，保留原目录名和许可证文件。

- 仅在当前仓库使用时，放到仓库根目录下的 `.agents/skills/experiment-compute-strategy/`。
- 希望当前用户在多个项目中使用时，放到 `~/.agents/skills/experiment-compute-strategy/`。

新建会话后，可以输入 `$experiment-compute-strategy` 直接调用，也可以用日常语言描述要做的算力决策。技能包包含检测脚本、使用说明、计费决策表、界面元数据和许可证，不含安装钩子、凭据或固定价目表。运行前请核对当前套餐条款。

如果希望在 [AGENTS.md](https://developers.openai.com/codex/guides/agents-md/) 中明确指定何时使用这个技能，可以在已有指令末尾追加以下内容。

```markdown
规划或执行科研实验时，如果涉及选择运行环境、计费、配额、分批处理、重试或释放资源，
请使用 $experiment-compute-strategy。
用户只要方案时，停在规划阶段。遵守数据使用范围和已有的支出授权。
```

## 试一试

> 请使用 $experiment-compute-strategy。我有一份快到期的 GPU 额度，另有一个按 token 收费的接口，手边的笔记本内存有限。我想在同一个模型上比较几种提示词。只给方案，先别运行。

一份实用的方案会先核对 GPU 额度适用于哪些服务，尽量把 CPU 能完成的准备工作移出付费算力环境，并说明在什么情况下应扩大实验规模，什么情况下应停止。如果超额费用或停止计费的条件还不明确，应该在分配资源前明确指出这些不确定性。

> 我的工作站有两张 GPU，每张都能单独跑一次实验，数据必须留在本机。几组互相独立的对照实验该怎么安排？

方案应考虑让每张空闲的 GPU 各跑一组实验，检查并发时是否争用主机内存和磁盘带宽，再与单卡基线比较端到端耗时和结果质量。

## 分类依据

- [按请求和按实例计费](https://cloud.google.com/run/pricing)以及[加载和空闲时段计费](https://modal.com/pricing)的说明展示了不同的计时规则。[虚拟机状态与计费说明](https://learn.microsoft.com/en-us/azure/virtual-machines/states-billing)解释了为什么在虚拟机内关机后仍可能继续收费。
- [不同类型的 token 计费](https://developers.openai.com/api/docs/pricing)、[预付算力时段](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/capacity-blocks-how.html)、[承诺消费的适用范围](https://docs.aws.amazon.com/savingsplans/latest/userguide/sp-applying.html)和[算力额度](https://research.google.com/colaboratory/faq.html)的说明展示了哪些因素会影响多跑一次实验的成本。
- [托管任务的故障恢复机制](https://docs.skypilot.ai/en/latest/examples/managed-jobs.html)和[有截止时间约束的竞价实例调度研究](https://www.usenix.org/conference/nsdi24/presentation/wu-zhanghao)说明了为什么要验证检查点能否恢复任务，并评估中断后能否按时完成。

在仓库根目录执行 `python -I -S -B tests/test_detector.py`，即可运行[离线模拟测试](tests/test_detector.py)。

## 许可证

本项目采用 [MIT + NO CLAUDE 1.0](LICENSE)（`LicenseRef-MITNC-1.0`）。源代码公开可查，许可证明确排除了部分授权对象。再分发时请保留完整的许可证文本。
