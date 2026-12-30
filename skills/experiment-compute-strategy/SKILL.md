---
name: experiment-compute-strategy
description: "Choose where and how to run research experiments, training, inference, ablations and evaluation under time billing, per-unit fees, prepaid capacity, quotas or local hardware limits. Use for compute selection, batching, retries, scaling and release decisions. 科研算力选择、GPU 计费、实验分批、额度与停机策略。"
license: "LicenseRef-MITNC-1.0. See LICENSE."
---

# Experiment compute strategy

Decide what evidence the next run must produce. State the baseline, meaningful difference, quality constraints and deadline. Optimize for **useful experimental results per dollar** among plans that can answer the same question. Define the unit in advance, such as a reproducible paired comparison that resolves a decision. A reliable negative result counts. Duplicates, retries and invalid runs consume resources without adding independent evidence. Use GPU utilization to diagnose stalls. When marginal spend is zero or unknown, report evidence, elapsed time, displaced work and scarce quota separately. Keep estimates separate from observations.

## Identify the bill

Read the [billing decision table](references/billing-models.md). Classify each charge by its unit and start/stop events. Combine the applicable rows and modifiers. Check current terms for the actual plan, region and resource, including the account's remaining shared allowance. Use the provider's usage record to check a disputed meter. Label unknowns and show which decision depends on them. For a classification-only request, give the classes, conditions and strategy, then stop.

Respect the user's limits on data, providers, execution, time and money. A plan, available balance or saved credential confers no permission to launch, upload, spend, extend a commitment or delete resources. For an authorized run, account for other jobs, pending charges, failed attempts, allowed retries, shutdown delay and retained services. Set enforceable limits before dispatch. If exposure cannot be bounded within a hard cap, hold that route and continue permitted preparation. A delayed usage alert cannot enforce a cap.

## Place the work

- Check current CPU, free RAM, accelerator and usable device memory, backend compatibility, disk space, contention and data location. Keep cleaning, deduplication, input construction, split checks, code tests and scoring on a suitable CPU when feasible. For large or restricted data, compare streaming or CPU preprocessing near the data with local transfer. Keep duplicate mappings and sampling weights.
- Prepare an immutable run manifest with input IDs, split, seed, versions, model revision, parameters, expected outputs and resume keys. Test serialization and the return path before paying for a full run. Share model loads only across compatible trials. Reset mutable state and isolate caches when they could bias comparisons.
- For inference, group by input and expected output length, budget batch tokens against memory, and restore ID order. Test long cases, throughput, latency and output equivalence. Reuse exact token prefixes only with matching model, adapter and cache policy. Check hits. For training, preserve effective batch, optimizer schedule and evaluation conditions or record the change as a separate treatment.

## Make the next decision

1. Use existing representative measurements when adequate. Otherwise predeclare a pilot covering costly cases and the mechanism under test. Record cold start, useful work, idle tail, peak memory, valid outputs, failures and actual billed units. A smoke test checks plumbing.
2. Continue within existing authorization when checks pass, the next comparison can change the decision and the remaining exposure fits. If a result is noisy, improve the paired comparison or collect independent evidence. Stop or redesign when quality fails, the mechanism is absent, the next run cannot change the decision or a limit binds. Keep selection separate from independent confirmation.
3. On success, failure, interruption or cancellation, stop new dispatches as appropriate. Secure durable outputs and a completion manifest. Release only the authorized, task-owned resources when useful work ends. Verify the billable state, background workers, pending retries and residual charges. Move analysis, plots and proof checking to suitable CPU resources. If the meter is still running or cannot be verified, say so immediately.

Return the smallest useful plan or report. Include the charge class and evidence, local and remote stages, continue/stop criteria, spend or quota exposure, and verified release state for executed work.
