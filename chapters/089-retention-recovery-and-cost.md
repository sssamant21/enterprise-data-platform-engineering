# Chapter 089 — Retention, recovery and cost

A faulty transformation corrupts the regional balances on Monday morning. Finance discovers the discrepancy on Tuesday, 26 hours after the last verified state. The warehouse team can rebuild the report in 80 minutes if that state is still available. With one day of history, the team has already missed its starting point.

## Learning objectives

- Size the recovery window from the age of a verified state, detection delay and time to capture it.
- Choose between Snowflake Time Travel, a rebuild from independent inputs and escalation to support.
- Replay approved changes without double counting and reconcile the candidate before release.
- Estimate how daily change volume affects retained storage and test whether additional retention addresses the actual constraint.

Allow 50 minutes. Review the publication controls in [Chapter 088](088-security-governance-and-sharing.md). The offline exercise uses Python 3.13.15 and its standard library.

## Define what must survive

A **recovery point objective** (RPO) specifies how much recent committed work the business can tolerate losing, expressed as time. A **recovery time objective** (RTO) specifies how long restoration may take from a defined starting event. Document when each clock starts and what qualifies as restored service.

For this reporting incident the service owner starts a 90-minute restoration clock at incident declaration. Finance requires every approved adjustment through a frozen cutoff to be present. This is a zero-loss requirement for that bounded set. Track the preceding 26 hours of exposure separately. Measuring from the first incorrect publication would give a much longer incident duration.

The age of a clean snapshot alone does not determine the loss. A 26-hour-old snapshot plus complete, trusted adjustments can reconstruct the required state. A five-minute-old copy of the corrupted result can still be unusable. Identify the failure mode before selecting a recovery mechanism.

## Choose a recovery path

| Situation | First path to evaluate | Evidence required |
|---|---|---|
| Incorrect transformation within retained history | Query the earlier version and capture an isolated candidate | Verified statement boundary and source controls |
| Recently dropped object within its recovery window | Evaluate UNDROP under change control | Correct object identity, dependencies and namespace availability |
| Historical version unavailable | Rebuild from independently retained snapshots and changes | Source completeness, rule versions and replay timing |
| Serious loss after self-service options fail | Escalate eligible permanent-table recovery to Snowflake support | Object identifiers, incident timeline and support case |

For ordinary Snowflake tables, Standard Edition permits zero or one day of Time Travel. Enterprise Edition and higher support up to 90 days for permanent tables. Transient and temporary tables support at most one day. Check the effective settings on each dependency. A higher retention setting applied today cannot recreate history that is already unavailable.

Permanent tables ordinarily have a seven-day Fail-safe period after Time Travel. Snowflake handles this recovery on a best-effort basis. Exclude those days from the self-service restoration budget. Transient and temporary tables have no Fail-safe period. A transient staging table can be reasonable when independent inputs and tested rebuild times cover its loss. An irreplaceable ledger needs a stronger design.

A historical clone can initially share micro-partitions with its source. Subsequent changes and retained references affect storage. Shared storage also means that a clone alone provides limited protection against failures affecting the entire account. For regional continuity, test a separately designed failover path, including identity, compute and dependent services.

## Capture a consistent candidate

```text
Verified historical state ──> restricted candidate ──> replay approved changes
                                                              |
Independent cutoff controls ──────────────────────────> reconciliation
                                                              |
                                                authorized publication
```

1. **Contain the incident.** Pause the faulty publisher. Preserve query identifiers, affected releases and the current state for investigation. Mark stale dashboards and suspend decisions that require current figures.
2. **Find the last correct boundary.** Examine the relevant transactions and compare historical values with independent source evidence. Snowflake BEFORE with a statement identifier refers to the instant before that statement completed. Other transactions may have committed while it ran. Inspect concurrent changes before selecting the replay range.
3. **Capture a candidate.** Use an isolated namespace with restricted access. For a multi-table report, pin compatible versions of the facts, mappings and business rules. Record the last adjustment already included in the candidate. A table recovered to Monday with Tuesday’s territory rules can produce plausible but incorrect totals.
4. **Replay and verify.** Reapply only approved changes after that position through the intended cutoff. Check missing identifiers, conflicting duplicates and totals by business key. Keep new arrivals beyond the cutoff in a separate backlog.
5. **Release deliberately.** Confirm current grants, masking, sharing approvals and downstream freshness. Switch the publication pointer under the release owner’s authority. Verify what a reader sees and how the next incremental job resumes. Keep a reviewed fallback available until reconciliation completes.

The goal is a usable report at a known cutoff. Restoring old data must never silently reinstate an expired sharing approval. Give the recovery role only the access needed to read retained versions and write the candidate. Keep raw values out of incident notifications.

## Budget two independent clocks

Assume a permanent table on an edition supporting extended retention. At declaration the clean point is 1,560 minutes old. Capturing the isolated candidate takes 20 minutes. Require more than 120 minutes of unused history when capture finishes. This reserve is an engineering assumption for the example.

```text
capture margin = retention days × 1,440 − clean point age − capture time
restoration time = capture + replay + verification + publication
                 = 20 + 35 + 15 + 10 = 80 minutes
```

The model assumes that the captured candidate is independently usable for the remaining steps. If subsequent checks still query historical dependencies, budget through the last such read.

| Time Travel | Capture margin | Modeled restoration | Decision |
|---|---:|---:|---|
| 1 day | −140 min | 80 min if history existed | Clean point unavailable |
| 2 days | 1,300 min | 80 min | Passes both timing checks |
| 7 days | 8,500 min | 80 min | More detection slack |

Two days is the shortest passing whole-day option for these assumptions. A weekend detection gap could change the choice. Increasing replay time to 50 minutes makes restoration take 95 minutes even with seven days of history. In that case, test a more recent verified baseline or faster replay before purchasing additional retention.

## Estimate storage before changing policy

Assume 500 GiB of stable active data and 12 GiB of newly superseded compressed storage per day. Each day’s superseded bytes remain distinct throughout a simplified steady-state lifecycle. Exclude clone retention, other services and temporary recovery compute.

```text
estimated GiB = active GiB + daily superseded GiB × (Time Travel days + 7)
```

One, two and seven days yield 596, 608 and 668 GiB respectively. Extending two days to seven adds 60 GiB under this model. For an estimate over a full month at steady state, convert that difference to the storage unit in the provider contract and multiply by the contracted monthly rate. Add the cost of drills, independent copies and replay compute separately.

Measure physical change volume. A small logical correction distributed across many micro-partitions can retain more historical storage than the changed field sizes suggest. In Snowflake TABLE_STORAGE_METRICS, inspect ACTIVE_BYTES, TIME_TRAVEL_BYTES, FAILSAFE_BYTES and RETAINED_FOR_CLONE_BYTES by table identifier. Track clone groups and dropped objects before attributing costs to a current table name. Compare repeated observations with account-level billing. A single reading cannot establish a monthly average.

## Hands-on lab — recover regional balances

Run the [offline drill](../labs/chapter-089/lab.py) from the repository root.

```sh
python --version
python -B labs/chapter-089/lab.py
```

The script prints retention days followed by a tuple containing margin in minutes, modeled restoration minutes, timing eligibility and estimated GiB. Expect the following output and nine passing tests.

```text
1 (-140, 80, False, 596)
2 (1300, 80, True, 608)
7 (8500, 80, True, 668)
candidate {'East': 2300, 'West': 2300}
```

The opening balances are 2,000 cents in East and 2,500 in West. Adjustment 1 adds 300 cents to East. Adjustment 2 subtracts 200 from West. The independent control is 2,300 cents per region.

- The retry test presents the adjustments in reverse order and repeats them. Identical identifiers and payloads contribute once. Reordering works here because the adjustments are additive. State transitions may require strict order.
- The gap test withholds adjustment 2, then retries from the untouched baseline with the complete set. The model assumes consecutive identifiers supplied by the producer. For sparse identifiers, compare against a manifest of expected events.
- The allocation test uses +400 and −300 cents. The combined balance still reaches 4,600 cents, but East holds 2,400 and West 2,200. Regional controls reject the candidate.

Run two sensitivity checks from the lab directory.

```sh
cd labs/chapter-089
python -B -c "from lab import Plan, assess; print(assess(Plan(days=7,replay=50))); print(assess(Plan(churn_gib=24)))"
```

The slower seven-day plan returns `(8500, 95, False, 668)`. Doubling daily churn under the two-day policy returns `(1300, 80, True, 716)`. These are calculations from supplied inputs. The script does not measure warehouse restoration speed.

Return with `cd ../..`. The drill uses only in-memory objects. No cloud tables, historical clones or persistent files are created.

## Operate and troubleshoot the recovery plan

The data owner approves the cutoff and business controls. The platform team measures capture and replay times. The release owner authorizes publication. Record actual phase durations, last verified source position, policy checks and unresolved exceptions during each drill.

| Symptom | Investigate | Response |
|---|---|---|
| Historical query fails despite a long account default | Table type, effective retention, object creation time and historical availability | Use verified independent inputs if the required version is absent |
| Global total agrees but regions differ | Mapping versions and adjustment assignments | Keep the candidate isolated and reconcile individual keys |
| First refresh repeats changes | Consumer position relative to the recovered cutoff | Align the checkpoint with verified applied events before resuming |
| Storage stays high after shortening retention | Fail-safe bytes, clone references and sustained churn | Attribute retained bytes before revising another policy |

Set alerts when the oldest required clean point approaches the usable history limit. Include delays for diagnosis and approvals in drills. Document the owner and review date for each recovery copy so temporary work does not become unmanaged storage.

## Exercises and worked answers

1. **The clean point is 2,740 minutes old. Does two-day retention pass?** No. After 20 minutes of capture the remaining margin is exactly 120 minutes. The example requires strictly more.
2. **How much replay time fits the 90-minute objective?** At most 45 minutes with the other phases fixed at 20, 15 and 10 minutes.
3. **Can a transient table satisfy the modeled 26-hour lookback through Time Travel alone?** No. It needs an independent rebuild path or a different storage design.

## Sources and validation

Snowflake documentation consulted 2026-12-25 for standard permanent, transient and temporary tables. See [Time Travel limits](https://docs.snowflake.com/en/user-guide/data-time-travel), [Fail-safe recovery](https://docs.snowflake.com/en/user-guide/data-failsafe), [table types and clone storage](https://docs.snowflake.com/en/user-guide/tables-temp-transient), [storage metrics](https://docs.snowflake.com/en/sql-reference/account-usage/table_storage_metrics) and [AT and BEFORE semantics](https://docs.snowflake.com/en/sql-reference/constructs/at-before).

The [validation record](../labs/chapter-089/VALIDATION.txt) covers the local model. Live Snowflake recovery, actual charges, access controls and independent review remain unverified. Publication approval is pending. Chapter 090 brings the warehouse topics together in the Snowflake analytical integration lab.
