# Experiment Compute Strategy

**English** · [简体中文](README.zh-CN.md)

A Codex skill for choosing how to run research experiments under different billing models. It classifies each charge, checks local capacity and proposes an experiment plan with a stopping rule.

**The same experiment can call for different schedules.** On a rented GPU, queue compatible ablations behind one model load. On a token-priced endpoint, check repeated context and output length. In a prepaid window, run the decisive comparisons before the usable cutoff. When cold starts are the research question, preserve them.

[Read the decision table](skills/experiment-compute-strategy/references/billing-models.md) · [Inspect the skill](skills/experiment-compute-strategy/SKILL.md)

## Choose the execution environment

Where the experiment runs depends on the target machine, the workload and the data policy. The skill can plan fully local, remote or hybrid runs. It makes no assumptions about the operating system, hardware vendor, framework or cloud account.

- **CPU or local accelerator.** Consider the whole experiment on a CPU, GPU, NPU or another compatible device. Check the actual runtime, supported operations and precision. A missing CUDA backend leaves other acceleration options open.
- **Shared memory or multiple devices.** Budget shared memory once. For separate devices, check free memory on each. Compare independent trials with sharding, including communication overhead.
- **Remote or restricted environments.** Use the resources visible to the job inside its container or scheduler allocation. If access is unavailable, give a conditional plan. Account for transfer time, queues, other users and where the data may go.

## What the skill distinguishes

| Billing model | First question |
| --- | --- |
| Allocated resource time | Which state actually ends the charge? |
| Active execution time | Which intervals count when requests overlap or a worker waits? |
| Per request, job or batch | What happens to the fee on partial failure? |
| Per token or other work unit | Which inputs, outputs and cache operations are priced separately? |
| Prepaid capacity window | When must outputs be safe outside the allocation? |
| Recurring fee or commitment | What would this run displace or push into overage? |
| Credits or quota | Which services qualify, and what happens at exhaustion? |

A single plan can combine several rows. Apply minimums, billing increments, interruption risk, data transfer and retained storage wherever relevant. Compare useful evidence per dollar, including informative failures, while protecting quality and deadlines.

## Install

Copy the entire [skill directory](skills/experiment-compute-strategy) into one [Codex skill location](https://developers.openai.com/codex/skills/). Keep the folder name and its license.

- For one repository, use `.agents/skills/experiment-compute-strategy/` under the repository root.
- For one user, use `~/.agents/skills/experiment-compute-strategy/`.

Open a new session and invoke `$experiment-compute-strategy`, or describe a compute decision in ordinary language. The package consists of instructions, a reference table, interface metadata and a license. It has no executable hooks, credentials or fixed price list. Check current plan terms before acting.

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

## License

[MIT + NO CLAUDE 1.0](LICENSE) (`LicenseRef-MITNC-1.0`). This is a source-available release with exclusions. Keep the full license with redistributed copies.
