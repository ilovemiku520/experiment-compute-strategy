# Experiment Compute Strategy

**English** · [简体中文](README.zh-CN.md)

This Codex skill helps you decide where and how to run research experiments. It first defines the research question and the criteria for interpreting the results, checks how the platform bills for usage, then inspects local hardware. **Available GPU memory and runtime compatibility are hard constraints.** The skill rules out plans that exceed available memory at peak usage or lack support for the required operations or precision.

Among feasible plans that answer the same question, the goal is to **maximize useful experimental evidence per dollar**. A reproducible comparison showing no improvement can still tell you whether a new method is worth pursuing.

Run locally whenever feasible. When the experiment requires cloud resources, use the billing rules to guide batching and model reuse. On a time-billed GPU, group compatible experiments so they can run back to back after a single model load. On a token-priced API, check how the provider charges for cached tokens before planning around a shared input prefix.

[Read the decision table](skills/experiment-compute-strategy/references/billing-models.md) · [Inspect the skill](skills/experiment-compute-strategy/SKILL.md)

## Choose the execution environment

Where the experiment runs depends on the target machine, the workload and the data policy. The skill can plan fully local, remote or hybrid runs. It makes no assumptions about the operating system, hardware vendor, framework or cloud account.

- **CPU or local accelerator.** Consider the whole experiment on a CPU, GPU, NPU or another compatible device. Check the actual runtime, supported operations and precision. A missing CUDA backend leaves other acceleration options open.
- **Shared memory or multiple devices.** Budget shared memory once. For separate devices, check free memory on each. Compare independent trials with sharding, including communication overhead.
- **Remote or restricted environments.** Use the resources visible to the job inside its container or scheduler allocation. If access is unavailable, give a conditional plan. Account for transfer time, queues, other users and where the data may go.

## Detect the target environment

When placement depends on local resources, the skill runs the bundled [Python detector](skills/experiment-compute-strategy/scripts/detect_environment.py) on the target. You can also run it from the repository root with a trusted Python 3.10+ interpreter. Replace `python` with `python3`, `py -3` or the project interpreter as needed. No additional packages are required.

```sh
python -I -S -B skills/experiment-compute-strategy/scripts/detect_environment.py
python -I -S -B skills/experiment-compute-strategy/scripts/detect_environment.py --workload infer --billing allocated --billing quota --interruptible --ram-peak-mib 8192
```

The first command prints a JSON inventory and a preliminary plan. The second considers an interruptible allocation billed against a quota, with an example host RAM requirement of 8192 MiB. Replace that value with your estimated peak or omit it. A local memory shortfall can change the first step to streaming smaller shards before reserving capacity. An eligible local accelerator can justify a local comparison before spending shared quota.

| System | Best-effort observations |
| --- | --- |
| Windows | CPU, visible and available RAM, display drivers and compute device candidates via PowerShell and CIM |
| macOS | CPU, physical RAM, graphics devices and unified-memory hints via sysctl and system_profiler |
| Linux | CPU, memory, process affinity, standard cgroup v2 limits, PCI, DRM and compute devices via procfs and sysfs |

On Windows and Linux, the detector also checks standard locations for `nvidia-smi` and reports memory per device when available. Device lists can overlap. It reads selected package metadata for the chosen interpreter, including machine learning frameworks and static PyTorch build information. User-site and custom import paths may be absent in isolated mode. It does not import those packages, run benchmarks, submit jobs or query billing accounts. Treat missing fields as unknown and verify actual backend support.

- Select `--workload general|prepare|train|infer|evaluate`. Repeat `--billing` for charges on the same plan. Omit it for unknown terms and compare separate plans individually.
- Set `--workdir` to a trusted local directory to check free space. The default is the current directory. Use `--skip-disk` on network or uncertain mounts and `--local-only` for a plan confined to this target.
- Supply known additional needs with `--ram-peak-mib` and `--scratch-mib`. Use `--gpu-peak-mib` for a single replica's peak on one NVIDIA device. The screen flags insufficient headroom. Passing it does not guarantee that a job fits.

The report goes to standard output. Keep it local unless you choose to share it. The detector does not request hostnames or serial numbers. It omits the working path and reports visibility flags by name only. Hardware models and software versions can still identify a configuration.

## What the skill distinguishes

| `--billing` | Billing model | First question |
| --- | --- | --- |
| `allocated` | Allocated resource time | Which state actually ends the charge? |
| `active` | Active execution time | Which intervals count when requests overlap or a worker waits? |
| `request` | Per request, job or batch | What happens to the fee on partial failure? |
| `unit` | Per token or other work unit | Which inputs, outputs and cache operations are priced separately? |
| `prepaid` | Prepaid capacity window | When must outputs be safe outside the allocation? |
| `commitment` | Recurring fee or commitment | What would this run displace or push into overage? |
| `quota` | Credits or quota | Which services qualify, and what happens at exhaustion? |

A single plan can combine several rows. Apply minimums, billing increments, interruption risk, data transfer and retained storage wherever relevant. Compare useful evidence per dollar, including informative failures, while protecting quality and deadlines.

## Install

Copy the entire [skill directory](skills/experiment-compute-strategy) into one [Codex skill location](https://developers.openai.com/codex/skills/). Keep the folder name and its license.

- For one repository, use `.agents/skills/experiment-compute-strategy/` under the repository root.
- For one user, use `~/.agents/skills/experiment-compute-strategy/`.

Open a new session and invoke `$experiment-compute-strategy`, or describe a compute decision in ordinary language. The package includes the detector, instructions, a reference table, interface metadata and a license. It has no install hooks, credentials or fixed price list. Check current plan terms before acting.

For an optional explicit [AGENTS.md](https://developers.openai.com/codex/guides/agents-md/) rule, append the following to your existing instructions.

```markdown
Use $experiment-compute-strategy when planning or running research workloads
that involve compute placement, billing, quotas, batching, retries or release.
Respect plan-only requests, data boundaries and existing spending permissions.
```

## Try it

> Use $experiment-compute-strategy. I have an expiring GPU allowance, a separate token-priced endpoint, and a laptop with limited RAM. I need to compare prompts on one model. Give me a plan only.

A useful answer checks which service the allowance covers, moves feasible CPU preparation off billed hardware, and names the evidence needed to scale or stop. It should flag any unknown overage or release condition before committing resources.

> I have two local GPUs. Each can run one trial, and my data must stay on this workstation. How should I schedule independent comparisons?

The plan should consider running a separate trial on each available GPU, check host memory and I/O contention, and compare end-to-end time and result quality against a single-device baseline.

## Evidence behind the categories

- [Request and instance billing](https://cloud.google.com/run/pricing) and [load and idle time](https://modal.com/pricing) illustrate different clocks. [VM billing states](https://learn.microsoft.com/en-us/azure/virtual-machines/states-billing) explain why guest shutdown may leave an allocation billable.
- [Token categories](https://developers.openai.com/api/docs/pricing), [capacity windows](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/capacity-blocks-how.html), [commitment coverage](https://docs.aws.amazon.com/savingsplans/latest/userguide/sp-applying.html) and [compute unit allowances](https://research.google.com/colaboratory/faq.html) illustrate how the marginal charge can change.
- [Managed job recovery](https://docs.skypilot.ai/en/latest/examples/managed-jobs.html) and [research on spot scheduling under deadlines](https://www.usenix.org/conference/nsdi24/presentation/wu-zhanghao) motivate checkpoint and deadline checks.

To run the [offline fixture tests](tests/test_detector.py) from the repository root, use `python -I -S -B tests/test_detector.py`.

## License

[MIT + NO CLAUDE 1.0](LICENSE) (`LicenseRef-MITNC-1.0`). This is a source-available release with exclusions. Keep the full license with redistributed copies.
