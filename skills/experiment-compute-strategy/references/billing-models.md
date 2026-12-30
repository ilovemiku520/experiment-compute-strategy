# Classify the charge

Use every row that applies. An hourly quote alone leaves the billing interval, minimum and release event unresolved. A bundle can have a base fee, metered overages and separate storage charges.

| Billing class | What to establish | How to run the experiment |
| --- | --- | --- |
| Allocated resource time | Which event allocates the resource, which state releases it, and whether load, CPU waits, warm replicas and idle tails count | Stage inputs first. Load once for ready, compatible arms. Keep a worker warm across a gap only if a measured restart or deadline justifies the billed wait. Verify scale to zero or deallocation when done. |
| Active execution time | Which startup, request, shutdown or active CPU intervals count, whether overlapping calls share a clock, and how idle minimum replicas are priced | Move setup outside the paid interval where allowed. Tune concurrency against measured billed duration, contention and latency. Separate any warm floor. |
| Per request, job or batch | What constitutes a charged submission, including partial failures, limits and retries | Pack compatible work to the allowed size when the fee is per submission. Keep failures recoverable with item IDs and partial results. Avoid making a giant batch that must be replayed in full. |
| Per token or other work unit | Input, cache reads and writes, output, tool calls, images, samples or other separately priced units | Deduplicate identical work where the protocol allows. Preserve intentional replicates. Trim irrelevant context, validate output limits and check cache or async discounts on actual usage. Faster batching alone need not change this bill. |
| Prepaid capacity window | Booked resources, usable start, forced termination cutoff, refund and extension rules | Prepare before the window. Schedule decisive comparisons first, backfill with ready useful work and allow time to export before eviction. Never assume early release refunds the booking. |
| Recurring fee or spend commitment | Which capacity or spend is covered, sharing, renewal, carryover and the excess rate | Separate sunk cost from incremental spend. Check what other work would lose coverage. Fit compatible work into existing coverage and bound overage. A discount commitment may provide no capacity guarantee. |
| Credits, free tier or compute quota | What consumes the balance, eligible services, expiry, reset, session limits and paid fallback | Track the underlying meter and remaining shared units. Reserve enough for independent confirmation, checkpoint before session cutoffs and prevent unauthorized spillover. Report lost opportunities even when cash spend is zero. |

## Terms that change the strategy

- **Minimums and rounding** can apply per worker, allocation, restart or invoice. Check time and monetary floors separately. Consolidate short compatible trials when each launch incurs a fresh minimum. At a boundary, weigh the next useful result against the next charge. Avoid useless work to fill a paid block.
- **Spot or preemptible capacity** changes interruption risk and sometimes rates. Check who pays for partial runs. Use idempotent shards or tested durable checkpoints, limit replay and allow for requeue time. Restore training state, data position and randomness. A scheduler restart alone may repeat the entire job. Switch to guaranteed capacity only if authorized and justified by deadline or replay risk.
- **Ancillary charges** can include CPU, RAM, attached volumes, snapshots, logs, IP addresses, network egress and cross-region copies. Check what is bundled and what persists. Place computation near large data and transfer verified compact results when allowed.
- **Release semantics** vary. Process exit, guest shutdown, stopped, deallocated and destroyed can have different billing effects. Before allocation, establish a safe authorized exit. If destruction is necessary, verify durable copies and deletion authority first. Preserve shared resources and flag unresolved charges.
- **Retries and cancellation** can be billable. After a timeout or lost response, look up the job, committed items and usage before retrying. Reconcile by stable ID. Stop new retries on cancellation and check for detached workers.

## Same experiment, different decisions

For several comparisons on one model, a time-billed worker can reuse the load and process ready inputs back to back. A token-billed endpoint calls for inspecting repeated context and measured cache credits. A prepaid slot calls for sequencing by decision value before its actual cutoff. For a cold-start test, define the timed events before grouping work. Measuring provisioning requires fresh allocations and their minimum charges. Measuring application startup may allow reuse of a host if process and cache state can be reset reliably. Keep the same timing boundary across arms.
