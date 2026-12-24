# Chapter 082 — Storage, compute and virtual warehouses

At 08:00 a load starts rebuilding the invoice report. Five seconds later, a finance analyst opens a dashboard. The dashboard may use the previous approved snapshot, but it must respond within ten seconds. The new snapshot must be ready by 08:02:10. Can both deadlines be met without copying the invoice table?

## Learning objectives

- Trace a query through storage, compute and cloud services.
- Distinguish time spent waiting for capacity from time spent executing a query.
- Compare scheduling, workload isolation, resizing and additional clusters.
- Calculate the effect of idle time and repeated starts on a compute budget.

Allow 45 minutes. Review the publication pointer in [Chapter 081](081-warehouse-architecture-and-olap.md). The lab needs Python 3.13.15 and its standard library. It uses synthetic jobs and requires no cloud account.

## What a virtual warehouse owns

The term **data warehouse** can describe an entire analytical system. In Snowflake, a **virtual warehouse** supplies compute resources for work such as executing queries and loading tables. Suspending that compute leaves the persistent tables available to other authorized compute.

Consider the three layers for standard Snowflake tables.

| Layer | Responsibility | Question during an incident |
|---|---|---|
| Persistent storage | Holds compressed columnar data organized into micro-partitions | How much data must the query read? |
| Virtual warehouse | Supplies CPU, memory and local resources for execution | Did work wait for capacity, spill or execute slowly? |
| Cloud services | Coordinate authentication, metadata, optimization and dispatch | Did preparation or access checks delay or prevent execution? |

In our example, the loader reads staged inputs and writes a candidate batch. The reporting warehouse reads the current view. Both can address the same durable tables. The publication transaction determines which version readers see. Separating compute removes direct competition for that warehouse’s execution resources, while a conflicting transaction or an incorrect publication pointer can still disrupt both workloads.

A warehouse may reuse table data held in its local cache. Suspension drops that cache. A new reporting warehouse can therefore read more from storage than a warm shared warehouse. Record cache conditions during comparisons. Keep result reuse distinct from local data reuse when interpreting unusually fast repeated queries.

## Decide which constraint to change

Start with the time from dashboard submission to usable results. Correlate it with query history. A dashboard may issue several queries in parallel, so summing every query duration can overstate user wait.

| Observation | First experiment | Trade-off |
|---|---|---|
| A scheduled load overlaps a short reporting burst | Shift the load within its delivery window | Cheap if the freshness deadline permits it |
| Reporting waits behind unrelated ingestion | Route the two classes to separate warehouses | Independent policies and extra idle capacity |
| Many similar reports queue together | Test additional clusters with a bounded maximum | More concurrent work can consume more credits |
| One large join is slow even when alone | Inspect join cardinality, filtering and spill, then test a larger size | Extra resources help only when the query can use them |
| The first request after idle is slow | Measure provisioning and cold reads separately | Longer idle windows can retain cache at a cost |

**Scale up** changes the resources available in a cluster. **Scale out** adds clusters to serve concurrent work. Snowflake multi-cluster warehouses require Enterprise Edition or higher. Additional clusters are primarily a concurrency tool. Do not assume a single long query will be divided among them. For occasional workloads that already meet their deadlines, a shared warehouse avoids managing a second pool.

## Work through the morning burst

Model a saturated warehouse as one first-come, first-served lane. This deliberately extreme assumption makes waiting visible. Actual virtual warehouses can execute concurrent statements. Each lane starts suspended, takes five seconds to become ready and suspends exactly thirty seconds after the last job finishes. An arrival exactly at suspension starts a new run. Service times stay fixed regardless of cache state.

| Job | Arrival after 08:00 (s) | Service (s) | Deadline |
|---|---:|---:|---|
| Load and publish | 0 | 120 | Finish by second 130 |
| Report A | 5 | 5 | Respond within 10 s |
| Report B | 15 | 5 | Respond within 10 s |
| Report C | 25 | 5 | Respond within 10 s |

On shared compute, the load executes from second 5 to 125. Report A finishes at 130, so its response time is 130 − 5 = 125 seconds. Reports B and C finish at 135 and 140. With separate compute, the reporting lane starts at second 5, becomes ready at 10 and finishes its first report at 15. The remaining two reports each take five seconds from arrival. The load still finishes at 125.

For each uninterrupted run the model counts the larger of 60 seconds or the interval from resume request through idle shutdown. The 60-second minimum represents Snowflake’s warehouse start minimum for this fixed-size example. Counting the entire modeled startup and using an exact shutdown instant are simplifying assumptions. Reconcile actual charges against metering data.

| Policy | Report response times (s) | Load finishes (s) | Modeled compute seconds |
|---|---|---:|---:|
| Shared, 30 s idle | 125, 120, 115 | 125 | 170 |
| Split, 30 s idle | 10, 5, 5 | 125 | 155 + 60 = 215 |
| Split, 120 s idle | 10, 5, 5 | 125 | 245 + 145 = 390 |
| Shared, load deferred to second 30 | 10, 5, 5 | 150 | 175 |

The split reporting lane runs from second 5 through second 60. Its 55-second interval rounds up to 60. At an illustrative equal rate of one credit per lane-hour, the split policy adds 45 / 3,600 = 0.0125 compute credits per burst over the original shared policy. Overlapping lanes consume resources simultaneously. Storage, cloud services and negotiated prices are outside this calculation.

Choose the thirty-second split for a trial. Deferring the load misses its deadline by twenty seconds. Keeping the split warehouses warm longer buys nothing in this trace. The first report has zero safety margin, so measure cold starts before promising this target.

## Hands-on lab — replay the trace

From the repository root run the [scheduler](../labs/chapter-082/lab.py).

```sh
python --version
python -B labs/chapter-082/lab.py
```

Expect totals of 170, 215 and 390 seconds followed by seven passing tests. Each run stores its resume request and the finish time of its last job. For an active lane the next job starts at the later of its arrival or the preceding finish. Response time includes waiting and execution.

Change into the lab directory for two additional experiments.

```sh
cd labs/chapter-082
python -B -c "from lab import replay,TRACE; print(replay(TRACE,True,boot=12))"
python -B -c "from lab import replay,TRACE; print(replay(TRACE[1:]+[(30,'load',120)]))"
```

1. A twelve-second startup produces report times of 17, 12 and 7 seconds. The load finishes at second 132. Both classes now miss a deadline. Restore the original startup assumption by running the baseline again. In a real trial test scheduled readiness before the burst and include that additional runtime in the budget.
2. Deferring the load gives 10, 5 and 5 seconds for reports and 175 total compute seconds. The trace begins its first run at second 5. Its last job ends at 150 and the lane suspends at 180.

All state is in memory. The commands provision no resources and create no persistent dataset. Return to the repository root with `cd ../..`.

## Measure a production trial

The platform team owns warehouse limits and cost alarms. The reporting team owns response targets and the data team owns publication deadlines. Agree on the current snapshot’s maximum permitted age. A report that returns quickly with unacceptable data still fails.

- Compare equivalent bursts across several days. Record warehouse size, generation, cluster limits, idle policy, query mix and input volume. Use bounded workload tags without customer identifiers or SQL literals.
- In Snowflake Account Usage query history, inspect `QUEUED_OVERLOAD_TIME`, `QUEUED_PROVISIONING_TIME` and `EXECUTION_TIME` in milliseconds. Preserve timeouts and errors in the denominator. Compare the distribution of end-to-end waits with individual query phases.
- Sum `CREDITS_USED_COMPUTE` from warehouse metering history by warehouse and aligned hourly window. Include idle hours and both pools. Aggregate independently before comparing with query counts. Joining an hourly credit row directly to every query would multiply spend.
- Give consumers access to the approved view and usage on their assigned compute. Keep resizing and publication privileges separate. Restrict history access because query text may contain sensitive values.
- Route a small reporting cohort first. If publication slips or spend exceeds the agreed ceiling, stop expanding the trial. Restore the prior routing for new sessions, drain existing work and verify the next publication and metering window.

### Troubleshooting

If overload time falls but users still wait, inspect provisioning, compilation, client connection pools and result transfer. If execution grows after isolation, compare bytes scanned and cache conditions on equivalent inputs. If credits increase despite fewer queries, count resume events and look for long idle intervals. A short suspension policy can repeatedly incur minimum charges, while a long one can keep unused compute running.

## Exercises and knowledge checks

1. Two six-second runs start ninety seconds apart with thirty seconds of idle time each. What does the model charge?
2. Would a dedicated reporting warehouse allow a report submitted at second 5 to return the new batch within ten seconds?
3. A larger configuration doubles the hourly rate and reduces one uninterrupted run from 100 to 55 seconds before applying the minimum. Does it save compute credits?

**Worked answers**

1. Each 36-second interval reaches the 60-second floor. The total is 120 modeled seconds.
2. No. The new batch becomes available at second 125. Change the upstream schedule or the freshness contract.
3. No. At the original rate the equivalent cost rises from 100 to 2 × 60 = 120 seconds. The faster result might still justify the increase for a deadline.

## Sources and validation

Snowflake documentation consulted 2026-12-24 for standard tables and fixed-size warehouse examples. Confirm edition and configuration before applying these policies.

- [Architecture and storage](https://docs.snowflake.com/en/user-guide/intro-key-concepts) and [warehouse billing considerations](https://docs.snowflake.com/en/user-guide/warehouses-considerations)
- [Multi-cluster behavior](https://docs.snowflake.com/en/user-guide/warehouses-multicluster) and [warehouse cache](https://docs.snowflake.com/en/user-guide/performance-query-warehouse-cache)
- [Query history fields](https://docs.snowflake.com/en/sql-reference/account-usage/query_history) and [warehouse metering history](https://docs.snowflake.com/en/sql-reference/account-usage/warehouse_metering_history)

The [validation record](../labs/chapter-082/VALIDATION.txt) covers deterministic replay only. Live Snowflake behavior, billing, role enforcement and independent review remain unverified. Publication approval is pending. Chapter 083 follows the load into staging.
