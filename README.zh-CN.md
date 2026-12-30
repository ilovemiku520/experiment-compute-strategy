# 科研实验算力策略

[English](README.md) · **简体中文**

这个 Codex 技能帮你根据计费方式安排科研实验。它会逐项判断费用如何产生，检查本地可用算力，再给出实验方案，说明什么时候该停止。

**同一个实验，换一种计费方式，运行顺序也可能要调整。** 租用按时计费的 GPU 时，可以只加载一次模型，接着跑完能共用该模型的消融实验。调用按 token 计费的接口时，先检查重复的上下文和输出长度。算力时段已经预付时，优先在可用时段结束前完成最能影响决策的对照实验。如果研究的就是冷启动，则要保留冷启动过程。

[查看计费决策表](skills/experiment-compute-strategy/references/billing-models.md) · [查看技能说明](skills/experiment-compute-strategy/SKILL.md)

## 如何选择运行环境

实验可以全部在本地运行，也可以在远端运行，或按阶段分配到不同环境。具体选择取决于目标机器、工作负载和数据使用限制。这个技能不预设操作系统、硬件厂商、计算框架或云平台账号。

- **CPU 与本地加速器。** 根据任务需求，评估能否在本机的 CPU、GPU、NPU 或其他兼容设备上完成整轮实验。核对实际运行环境支持的算子和精度。即使没有 CUDA，也可能有其他硬件加速方式。
- **共享内存与多设备。** 共享内存只计入一次。对于拥有独立显存的多张卡，分别检查每张卡的可用显存。比较各卡独立跑实验和多卡分片运行同一个任务的效果，并计入通信开销。
- **远端或受限环境。** 以任务在容器内或调度器分配范围内实际可用的资源为准。暂时无法查看目标环境时，按不同条件给出方案。还要考虑数据传输时间、排队时间、其他用户的任务和数据允许存放的位置。

## 如何区分计费方式

| 计费方式 | 首先要弄清的问题 |
| --- | --- |
| 按资源占用时长计费 | 资源进入什么状态才会真正停止计费？ |
| 按实际执行时长计费 | 多个请求同时执行，或工作进程处于等待状态时，哪些时段计费？ |
| 按请求、任务或批次计费 | 一个批次中只有部分任务失败时，费用怎么算？ |
| 按 token 或其他用量单位计费 | 哪些输入、输出和缓存操作会单独收费？ |
| 预付固定算力时段 | 最晚什么时候必须把结果保存到该算力环境之外？ |
| 周期性订阅或承诺消费 | 这次运行会挤占哪些任务的额度，哪些用量可能产生额外费用？ |
| 赠送额度或算力配额 | 额度适用于哪些服务？用完后会发生什么？ |

同一个套餐可能同时采用多种计费方式。还要逐项核对最低收费、计费粒度、中断风险、数据传输费，以及释放算力后仍需支付的存储费。在保证实验质量和按时完成的前提下，比较每美元能获得多少有用的实验依据。能排除重要假设的失败实验也有价值。

## 安装

将完整的[技能目录](skills/experiment-compute-strategy)复制到以下任一 [Codex 技能安装位置](https://developers.openai.com/codex/skills/)，保留原目录名和许可证文件。

- 仅在当前仓库使用时，放到仓库根目录下的 `.agents/skills/experiment-compute-strategy/`。
- 希望当前用户在多个项目中使用时，放到 `~/.agents/skills/experiment-compute-strategy/`。

新建会话后，可以输入 `$experiment-compute-strategy` 直接调用，也可以用日常语言描述要做的算力决策。技能包包含使用说明、计费决策表、界面元数据和许可证，不含可执行钩子、凭据或固定价目表。运行前请核对当前套餐条款。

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

## 许可证

本项目采用 [MIT + NO CLAUDE 1.0](LICENSE)（`LicenseRef-MITNC-1.0`）。源代码公开可查，许可证明确排除了部分授权对象。再分发时请保留完整的许可证文本。
