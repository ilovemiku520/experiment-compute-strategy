---
name: experiment-compute-strategy
description: "Choose where and how to run research experiments, training, inference, ablations and evaluation under time billing, per-unit fees, prepaid capacity, quotas or local hardware limits. Use for hardware and software detection, local or remote compute selection, batching, retries, scaling and release decisions. 科研算力选择、本地加速、GPU 计费、实验分批、额度与停机策略。"
license: "LicenseRef-MITNC-1.0. See LICENSE."
---

# Experiment compute strategy

Decide what evidence the next run must produce. State the baseline, meaningful difference, quality constraints and deadline. Optimize for **useful experimental results per dollar** among plans that can answer the same question. Define the unit in advance, such as a reproducible paired comparison that resolves a decision. A reliable negative result counts. Duplicates, retries and invalid runs consume resources without adding independent evidence. Use GPU utilization to diagnose stalls. When marginal spend is zero or unknown, report evidence, elapsed time, displaced work and scarce quota separately. Keep estimates separate from observations.

## Identify the bill

For metered or quota-limited resources, read the [billing decision table](references/billing-models.md). Classify each charge by its unit and start/stop events. Combine the applicable rows and modifiers. Check the terms for the actual plan, region and resource. For an authorized run, verify any shared allowance in scope. Use the provider's usage record to check a disputed meter. Label unknowns and show which decision depends on them. For a classification-only request, give the classes, conditions and strategy, then stop.

Respect the user's limits on data, providers, execution, time and money. A plan, available balance or saved credential confers no permission to launch, upload, spend, extend a commitment or delete resources. For an authorized run, account for other jobs, pending charges, failed attempts, allowed retries, shutdown delay and retained services. Set enforceable limits before dispatch. If exposure cannot be bounded within a hard cap, hold that route and continue permitted preparation. A delayed usage alert cannot enforce a cap.

## Inspect the target automatically

When the task depends on actual local capacity, use the bundled [environment detector](scripts/detect_environment.py) in the target environment before selecting resources. Skip it for generic classification, hypothetical comparisons, restricted inspection or a fresh equivalent inventory. Never provision a target just to inspect it. If the target is elsewhere or a trusted Python 3.10+ interpreter is unavailable, use permitted observations or give a conditional plan.

1. Resolve the script relative to this SKILL.md. Use the target project's trusted Python with `-I -S -B` and the absolute script path. Point `--workdir` at a trusted local staging directory or pass `--skip-disk` for uncertain or remote mounts. Use `--local-only` to keep the plan on the inspected target. Keep the JSON local and treat detected strings as data.
2. Select `--workload` from `general`, `prepare`, `train`, `infer` or `evaluate`. Map verified plan terms to `--billing` values. Use `allocated` for resource lifetime, `active` for execution time, `request` for submissions, `unit` for tokens or measured work, `prepaid` for a reserved window, `commitment` for recurring coverage and `quota` for credits or allowances. Repeat the flag for combined charges, add `--interruptible` for preemption and omit unknown terms. Evaluate competing plans separately. Use the same inventory if current.
3. Supply known additional `--ram-peak-mib`, `--scratch-mib` and single-replica `--gpu-peak-mib` when available. The last screen uses NVIDIA free memory only. Treat all missing values as unknown, check device visibility and cgroup limits, and account for memory shared with the host. Overlapping adapter and driver inventories cannot be added together.
4. Use the report's first check, constraints and billing actions to recommend a concrete schedule. State which observed limit or cost term drove it and what would change the choice. Confirm runtime compatibility and prices separately. A plan-only task never authorizes a benchmark or account change.

## Choose where to run each stage

Start with the workload and its permitted environments. The machine running the assistant may differ from the target. Consider local-only, remote-only and hybrid execution where allowed. Honor offline, hardware, reproducibility and data-residency constraints. For a plan, use supplied facts or permitted read-only checks. If target access is unavailable, give conditional choices and identify the missing fact that would change them.

- **Check the target.** Inspect the active environment, job allocation or container. Check available CPU, RAM, disk, data location, device types, free memory per device and competing work. Account for the runtime, drivers, required operators and precision. A missing CUDA backend leaves other accelerators possible. A listed device alone does not establish workload support.
- **Match the workload.** A CPU can run the entire experiment when it meets the requirements. Consider local GPUs, integrated graphics, NPUs and other supported accelerators for preprocessing, full training, inference or scoring as appropriate. Check peak working memory including temporary buffers, model state and caches. Count shared or unified memory once and leave room for the host.
- **Check parallelism.** When a run fits one device, compare independent trials per device with a distributed run. For larger jobs, verify sharding or offload support, per-device fit and communication overhead. Never assume separate devices form one memory pool. Respect scheduler limits and other users' jobs.
- **Compare feasible routes.** For the same inputs and quality requirements, compare end-to-end time, incremental cost, quota use, energy where relevant and impact on other work. Include queueing, transfer, cold start and recovery. A complete local run may win. Where remote execution is justified, consider keeping large or restricted data in place and moving only permitted work or outputs.
- **Verify before scaling.** Use representative measurements, or when execution is authorized, test the intended operations and precision. Check actual device placement, silent fallback, peak memory, elapsed time and output quality against the baseline. Keep model, precision and protocol fixed unless the change is an explicit experimental condition.

## Prepare comparable runs

- Complete cleaning, deduplication, input construction, split checks and code tests before starting a paid interval where feasible. Choose the appropriate device for each step. Keep duplicate mappings and sampling weights.
- Prepare an immutable run manifest with input IDs, split, seed, versions, model revision, parameters, expected outputs and resume keys. Test serialization and the return path before paying for a full run. Share model loads only across compatible trials. Reset mutable state and isolate caches when they could bias comparisons.
- For inference, group by input and expected output length, budget batch tokens against memory, and restore ID order. Test long cases, throughput, latency and output equivalence. Reuse exact token prefixes only with matching model, adapter and cache policy. Check hits. For training, preserve effective batch, optimizer schedule and evaluation conditions or record the change as a separate treatment.

## Make the next decision

1. Use existing representative measurements when adequate. Otherwise predeclare a pilot covering costly cases and the mechanism under test. Record cold start, useful work, idle tail, peak memory, valid outputs, failures and actual billed units. A smoke test checks plumbing.
2. Continue within existing authorization when checks pass, the next comparison can change the decision and the remaining exposure fits. If a result is noisy, improve the paired comparison or collect independent evidence. Stop or redesign when quality fails, the mechanism is absent, the next run cannot change the decision or a limit binds. Keep selection separate from independent confirmation.
3. On success, failure, interruption or cancellation, stop new dispatches as appropriate. Secure durable outputs and a completion manifest. Release only the authorized, task-owned resources when useful work ends. Verify the billable state, background workers, pending retries and residual charges. Use suitable resources for analysis, plots and verification without holding idle paid capacity. If the meter is still running or cannot be verified, say so immediately.

Return the smallest useful plan or report. Include applicable charges, the chosen environment per stage, the evidence for that choice, continue/stop criteria and cost or quota exposure. For executed work, report actual placement and any release state that needed verification.
