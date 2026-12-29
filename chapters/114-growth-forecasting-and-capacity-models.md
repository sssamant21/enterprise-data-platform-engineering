# Chapter 114 — Growth forecasting and capacity models

**Draft · 50 minutes including the lab**  
[Chapter 113](113-workload-characterization-and-benchmarks.md) · [Master outline](../MASTER-TOC.md) · [Progress](../PROGRESS.md)

Five workers serve a peak of 400 requests per second. Each has a planning budget of 120 requests per second. The procurement team asks whether it can wait another month before ordering capacity. The answer depends on the failure the service must survive and the time required to bring new workers online.

## Learning objectives

Translate observed demand into a dated capacity plan, compare forecasts at the procurement horizon, model retention separately from traffic and identify when a planned launch changes an infrastructure decision.

You need Chapter 113's distinction between offered traffic and completed work, basic percentages and Python. The figures below are synthetic. No throughput assumption comes from the preceding SQLite experiment.

## Separate the forecast from the decision

A **forecast** estimates demand at a future time. A **capacity model** translates that demand into resources under specific operating conditions. A **provisioning plan** adds installed inventory, lead times and owners. Keeping the three separate lets engineers change a throughput assumption without rewriting the demand history.

For a parcel service, measure the highest five-minute average offered request rate in each month. Preserve the same operation mix, tenant scope and aggregation window across observations. Track rejected requests so a saturated service cannot make growth look flat. Keep shorter bursts for queue testing. A monthly series of five-minute peaks cannot establish a per-request deadline.

Different resources need different drivers.

| Resource | Demand input | Constraint to validate |
|---|---|---|
| Application workers | Coincident peak by operation class | Sustainable throughput at the target latency during a failure |
| Hot storage | Retained ingestion cohorts | Copies, indexes, temporary space and free capacity |
| Network | Bytes per operation and replication traffic | Peak link throughput while rebuilding |
| Database connections | Concurrent transactions and session lifetime | Pool limits under failover and retries |

The planning service should ingest versioned demand observations, an inventory snapshot and explicitly owned assumptions. Produce one dated requirement per resource and scenario. Record the first shortfall, latest safe start and responsible team. The [Google SRE capacity planning case study](https://sre.google/sre-book/software-engineering-in-sre/) describes the recurring work of revising plans as assumptions and constraints change.

## Choose and check a forecast

The carrier platform has six monthly peak observations in requests per second, oldest first.

```text
250   275   300   330   365   400
```

Consider two fixed candidates. The flat baseline repeats the latest observation. The growth model compounds by 10% each month. For an origin with rate R and horizon h months, the growth prediction is R × 1.10ʰ. A fixed increase in requests per month would call for an additive model instead. Use seasonal comparisons when recurring peaks dominate and sufficient history exists.

Workers take two months to provision. Test each candidate by advancing the forecast origin one month at a time and comparing the prediction with the actual value two months ahead. [Forecasting: Principles and Practice, third edition](https://otexts.com/fpp3/tscv.html) describes this rolling approach to time-series evaluation.

| Origin | Actual two months later | Flat forecast | Growth forecast | Actual minus growth forecast |
|---:|---:|---:|---:|---:|
| 250 | 300 | 250 | 302.50 | −2.50 |
| 275 | 330 | 275 | 332.75 | −2.75 |
| 300 | 365 | 300 | 363.00 | 2.00 |
| 330 | 400 | 330 | 399.30 | 0.70 |

Mean absolute error is the average magnitude of the four misses. It is 60 requests/s for the baseline and 1.9875 for the growth candidate. The worst underforecast falls from 70 to 2 requests/s. Positive errors matter here because they can leave the service short of capacity.

Use 10% for the worked plan. Four overlapping comparisons give little evidence about seasonal variation or future changes in growth. Keep a separate launch scenario and re-evaluate the chosen rule against future observations. A scenario has no implied probability.

## Worked plan — workers and storage

Month 0 is the current planning point. New capacity must be ready before the specified month's peak. Assume five installed workers, three installed storage blocks and the following constraints.

### Compute during a worker failure

Each surviving worker has a budget of 120 requests/s at the required service level. That budget already includes operating headroom. Assume balanced traffic and one unavailable worker. New workers take two months from approval through readiness testing.

```text
peak(m) = 400 × 1.10^m + launch traffic in month m
required workers = ceil(peak(m) / 120) + 1
```

Five workers can cover 480 requests/s after one loss. Month 1 needs 440. Month 2 needs 484. The extra four requests per second cross an integer boundary and require a sixth worker. **Start provisioning in month 0.** Waiting a month leaves a gap even though the healthy fleet appears to have 200 requests/s of unused capacity today.

### Storage with rolling retention

The hot tier retains the current monthly ingestion cohort and the preceding two. Assume expired space is reusable before the replacement cohort needs it. If reclamation lags, include the overlap in peak occupancy. Months −2 and −1 contributed 80 and 90 GiB respectively. Month 0 contributes 100 GiB. New monthly logical volume grows by 10% independently of the traffic calculation.

Two copies each include 25% index overhead. Each 500 GiB block can be 75% occupied under this policy. Storage expansion takes one month.

```text
retained(m) = ingestion(m−2) + ingestion(m−1) + ingestion(m)
physical GiB = retained(m) × 1.25 × 2
required blocks = ceil(physical GiB / 375)
```

Month 0 retains 270 GiB. Month 1 retains 90 + 100 + 110 = 300 GiB. Its 750 physical GiB fit exactly in two blocks at the occupancy limit. Three installed blocks accommodate 450 logical GiB. Separate backup capacity, replica placement and rebuild throughput still need their own checks.

### Add a scheduled launch

Starting in month 3, a new carrier adds a constant 120 requests/s at the coincident peak and 30 GiB of new logical data each month. The fixture encodes this particular launch as one additional GiB per four requests/s of added peak. Confirm these inputs independently in a real deployment. A change in read traffic alone need not change stored volume.

| Month | Base workers | Launch workers | Base retained GiB | Launch retained GiB | Blocks, base / launch |
|---:|---:|---:|---:|---:|---:|
| 0 | 5 | 5 | 270.00 | 270.00 | 2 / 2 |
| 2 | 6 | 6 | 331.00 | 331.00 | 3 / 3 |
| 3 | 6 | 7 | 364.10 | 394.10 | 3 / 3 |
| 4 | 6 | 7 | 400.51 | 460.51 | 3 / 4 |
| 5 | 7 | 8 | 440.56 | 530.56 | 3 / 4 |
| 6 | 7 | 8 | 484.62 | 574.62 | 4 / 4 |

The launch moves the fourth storage block's start from month 5 to month 3. It also requires the seventh worker by month 3, so start that request in month 1. The eighth worker is due in month 5. Distinguish these later increments from the first breach reported by the lab.

If the fourth block costs an illustrative $200 per month, bringing it forward two months adds $400 over the same planning window. Compare that incremental cost with the consequences of a delayed launch. Include staffing and reservation commitments in a real estimate.

## Hands-on lab — verify the thresholds

Run the [standard-library lab](../labs/chapter-114/lab.py) from the repository root with the tested CPython 3.13.15.

```console
python -B labs/chapter-114/lab.py
```

The script prints forecast errors, seven rows per scenario, first breach and start pairs, then eight test results. Look for these lines among the output.

```text
growth, MAE, worst underforecast 0 60 70
growth, MAE, worst underforecast 10 159/80 2
breach, start (2, 0) (6, 5)
breach, start (2, 0) (4, 3)
```

1. Inspect backtest. The first and third observations form the first two-month comparison. The fraction 159/80 equals 1.9875.
2. Follow the retained cohorts in model. With zero growth the first four retained totals are 270, 290, 300 and 300 GiB. Old cohorts leave the window even when demand stays flat.
3. Check test_threshold. At flat demand, a launch of 80 requests/s fits five workers. Adding one more request/s needs six. [Python's Fraction type](https://docs.python.org/3.13/library/fractions.html) keeps calculations exact until display.
4. Review test_minimality. It checks seven months for each integer growth rate from 0% through 20%. In every row the chosen capacity suffices and one fewer unit violates the corresponding constraint.

The model uses in-memory lists. It issues no provisioning requests and needs no cleanup. A negative start month signals an overdue action. None means there was no breach within the modeled horizon.

## Operate the plan

The product owner maintains launch dates and volume estimates. The service team measures throughput at the required latency and failure conditions. Storage owners verify compression, retention and reclamation. The platform team tracks quotas, delivery dates and actual readiness. Limit planning inputs to aggregated operational data and restrict changes to approved owners.

At each review, compare actual demand with the forecast saved at the original decision date. Track signed error, absolute error and missed readiness dates by resource. Update installed inventory only after acceptance testing. Record committed orders separately to avoid duplicate purchases.

| Symptom | Investigate | Response |
|---|---|---|
| Traffic flattens while queues grow | Rejections and unsent client work | Reconstruct offered demand before revising growth downward. |
| Storage exceeds the plan | Expiry lag, changed record sizes and temporary copies | Measure actual cohort overlap and revise peak space. |
| Worker count looks sufficient but latency rises | Hot partitions, heavier operations and downstream waits | Repeat the mixed-load benchmark and revise the limiting resource. |
| Latest start is already past | Quota approval and deployment lead time | Escalate delivery, defer optional work and test bounded admission. |

Use the [Google SRE overload guidance](https://sre.google/sre-book/handling-overload/) when designing a response to delayed capacity. Decide which operations may queue, degrade or be rejected. Exercise recovery and measure backlog drain before restoring optional traffic.

## Exercises and worked answers

1. **What if provisioning takes three months?** Month 2 minus three gives month −1. The ideal start was last month. Establish interim capacity or limit commitments until readiness.
2. **What if one more 30 GiB launch cohort remains in hot storage at month 5?** Retained volume rises to about 560.56 GiB. Four blocks cover 600 logical GiB under the stated assumptions, so the block count stays four.
3. **Why not size from the monthly average?** An average can fit while a coincident peak exceeds the capacity of surviving workers. Use the demand window that matches the service objective and test shorter bursts separately.

**Knowledge check.** Does the first worker trigger distinguish the two scenarios? Both need six workers in month 2. The next expansion differs, so retain the full schedule.

## Validation and references

[Execution evidence](../labs/chapter-114/VALIDATION.txt) records the local run. The linked sources were consulted on 2026-12-29 UTC. The lab verifies arithmetic and assumptions on synthetic inputs. Real demand accuracy, hardware throughput, failure recovery, procurement timing and independent technical review remain unverified.

Next — Chapter 115, MongoDB sizing.
