# Chapter 134 — Backup strategy and recovery validation

**Draft · 55 minutes including the lab**  
[Chapter 133](133-database-replication-and-failover.md) · [Master outline](../MASTER-TOC.md) · [Progress](../PROGRESS.md)

A carrier billing job applies the wrong rate to thousands of shipments. Both standbys replay the update before anyone notices. The backup dashboard is green. Can the team recover the correct charges without billing a customer twice?

## Learning objectives and prerequisites

By the end you should be able to select a backup method for a specific incident, calculate a recovery budget, identify every dependency needed to reach a chosen point and demonstrate that the recovered application has the right records.

Review recovery point and recovery time objectives (RPO and RTO) in Chapter 132 and log replay in Chapter 133. The lab assumes basic Python and SQL.

## What a backup must preserve

A backup captures state that can be recovered independently of the current writer. Its value depends on the incident. A recent replica helps when a host fails. A historical copy lets us recover values that every healthy replica has already replaced.

Point-in-time recovery (PITR) starts with a usable base copy and applies recorded changes up to a selected boundary. Imagine a line of commits. A base already containing the bad transaction cannot be repaired by replaying forward. A base from yesterday can work if the intervening log is complete and the recovery engine can reach the desired commit on the correct history.

Track two boundaries for each service. The **oldest recoverable point** must cover the time it might take someone to discover a mistake. The **latest recoverable point** determines exposure during a sudden failure. A recent object in the archive proves little about either boundary if a required earlier segment is absent. Record which boundaries have actually been demonstrated in drills.

## Choosing an architecture

| Method | Useful for | Constraint to plan around |
|---|---|---|
| Logical export | Moving selected tables or rebuilding a small database | Loading data and rebuilding indexes can dominate recovery time |
| Full physical base plus archived logs | Large databases needing fine-grained recovery | Compatible engine, complete log history and adequate replay throughput |
| Incremental physical copies | Reducing repeated transfers of unchanged blocks | More dependencies, reconstruction time and temporary storage |
| Coordinated storage snapshot | Fast creation of a recovery volume | Consistency across volumes and exposure to the same storage administration failures |

For PostgreSQL 17, [logical dumps](https://www.postgresql.org/docs/17/backup-dump.html) can generally move to newer versions. A single database dump leaves cluster-wide roles and tablespaces to be captured separately. [Continuous archiving](https://www.postgresql.org/docs/17/continuous-archiving.html) requires a continuous WAL sequence reaching back at least to the start of the base backup. Plan for the whole cluster and preserve configuration separately. With incremental backups, [pg_combinebackup](https://www.postgresql.org/docs/17/app-pgcombinebackup.html) reconstructs a full copy from the required inputs. Include this step in timed rehearsals.

Imagine a 30-day recovery window with a weekly full backup. The base supporting the oldest promised point could be nearly 37 days old. Retain its dependencies, including required logs, until another complete chain covers that point. Model retention by tracing dependencies from promised targets. An age rule applied independently to each object can break the chain.

For a small derived reporting database, a reproducible rebuild may be cheaper. Demonstrate that source history, transformation versions and compute capacity will still be available within the RTO. Keep backups for original records that cannot be reproduced.

## Worked example — a rate change at noon

Assume UTC, synchronized clocks and a synthetic ledger. The last correct charge commits at 11:59:58. The faulty batch commits at 12:00:00. Valid orders continue until writes pause at 12:12. The operator identifies the first bad transaction from an audit trail and chooses an exclusive boundary before it. Confirm the engine's target semantics in isolation. A rounded timestamp alone may group multiple commits.

A full rollback would discard 12 minutes of subsequent activity. Instead, restore an isolated copy to the clean boundary. Compare affected shipment IDs with the current ledger and authoritative order receipts. The billing owner approves compensating entries for incorrect charges, preserving legitimate later adjustments. Match already issued invoices by stable ID before releasing any outbound work.

For a separate **complete storage loss** scenario, suppose the newest recoverable commit is 11:58 and the outage starts at 12:00. The two-minute gap fits a five-minute RPO if the chain and keys are usable. Estimate the RTO from the following sequential stages.

| Stage | Assumption | Minutes |
|---|---|---:|
| Declare incident and provision recovery environment | Measured separately in a real drill | 8 |
| Materialize base | 600 GiB at 400 MiB/s, including writes | 25.6 |
| Replay logs | 36 GiB at 60 MiB/s | 10.24 |
| Validate, route and confirm application service | Assumed | 12 |

The total is 55.84 minutes. Only 4.16 minutes remain against a 60-minute RTO. At 200 MiB/s the base alone takes 51.2 minutes and the total reaches 81.44 minutes. Measure cold retrieval delays and decryption throughput before committing to the target. These estimates exclude the separate billing repair workflow.

## Hands-on lab — restore and reconcile

Use Python 3.13.15 with SQLite 3.50.4 as tested. No external packages or database server are required. From the repository root run the [lab](../labs/chapter-134/lab.py).

```text
python -B labs/chapter-134/lab.py
```

Expect the following lines, eight test dots and a final OK. Elapsed time varies.

```text
Python 3.13.15 SQLite 3.50.4
Recovered rows and cents (4, 3000)
```

1. Inspect BASE. Two settled charges total 2,000 cents. The program uses [Python's SQLite backup API](https://docs.python.org/3.13/library/sqlite3.html#sqlite3.Connection.backup) to copy them before the source changes.
2. Follow the next three inserts on the source. The first two add 300 and 700 cents. Event 5 adds an erroneous 90,000 cents. A second backup operation copies the saved database into a fresh destination.
3. The teaching log uses consecutive IDs and one charge per event. Replay stops after event 4, inclusive. A gap, duplicate within the required prefix or premature end prevents acceptance. This is application replay over a real SQLite copy. Database WAL recovery has different ordering and consistency rules.
4. Inspect the wrong-carrier test. The total remains 3,000 cents and the database passes its [structural check](https://www.sqlite.org/pragma.html#pragma_integrity_check). Only the comparison with expected receipts catches the misallocation. SQLite also requires a separate foreign key check for schemas with those relationships.

To repeat that failure directly, run this from the lab directory. The expected result is a ValueError mentioning receipts and a nonzero exit.

```text
python -B -c "import lab; lab.drill(((3, 'B', 300), lab.LOG[1]))"
```

All databases live in private memory and close on success or exception. No files need cleanup. The fixed receipt fixture stands in for an independently maintained record.

## Production recovery drill

1. **Define acceptance before starting.** The service owner selects a target, tolerable loss, deadline and business checks. Include a known record just before the boundary and one that must be absent. Schedule drills across recent and older storage tiers and repeat after major upgrades.
2. **Retrieve through the recovery identity.** Separate backup writing, retention administration and recovery access. Encrypt copies, restrict key use and test access to historical key versions. Maintain a protected copy outside the writer's administrative failure domain. Monitor archive gaps, job failures and storage costs.
3. **Inspect the chain.** Record base identifiers, parent copies, history, log coverage, engine build and extensions. For PostgreSQL 17 use [pg_verifybackup](https://www.postgresql.org/docs/17/app-pgverifybackup.html) with the appropriate manifest and matching tools. Its checks cannot establish that the server will start or reach a later target.
4. **Restore under containment.** Start the clock at simulated service loss. Provision isolated storage and restrict inbound access. Block external deliveries, payment calls, scheduled jobs and production replication connections. Apply production data handling controls to every restored copy.
5. **Reconcile before release.** Verify engine recovery status, constraints, per-carrier totals, unique invoice IDs and application reads. Exercise a synthetic transaction against a test endpoint. If any check fails, keep the destination isolated and preserve evidence. A live cutover additionally requires fencing, routing approval and a fallback plan.
6. **Record and close.** Capture stage timings, target and actual recovered positions, mismatches and responsible owners. Stop timing when users could complete the agreed workflow. Submit temporary resources for controlled retirement under the approved retention policy and verify closure.

## Troubleshooting

| Symptom | Next check |
|---|---|
| Restore stops at a missing segment | Trace the requested history and archive inventory. Seek another complete chain before revising the target |
| Older copies cannot be opened | Check recovery identity permissions and historical key availability |
| Server starts but totals disagree | Verify boundary inclusivity, time zone and receipt scope. Compare by charge ID |
| Rehearsal exceeds budget | Separate retrieval queue time, transfer, reconstruction and replay before buying capacity |

## Exercises and worked answers

1. At 90 GiB of archived logs per day, what does 37 days require? Allow 3,330 GiB per copy before compression, growth, base images and overhead.
2. A restore reaches the correct row count but includes event 5 in place of event 4. Which check detects it? Compare IDs and values with receipts at the agreed boundary. A count hides substitutions.
3. A base finishes after the intended recovery target. What should the operator do? Select an earlier usable base that can reach consistency by the target and verify its entire log chain.

**Knowledge check.** Does an hourly full backup guarantee a five-minute RPO? No. Without another recovery mechanism, a failure just before the next copy could lose nearly an hour even under ideal scheduling.

## References and validation

The linked PostgreSQL 17 manuals, Python 3.13 library documentation and SQLite PRAGMA reference were consulted on 2027-01-02 UTC. [Execution evidence](../labs/chapter-134/VALIDATION.txt) covers local SQLite copying, replay and reconciliation. PostgreSQL PITR, durable storage loss, key recovery, service timings and independent technical review remain unverified.

Next — Chapter 135, Cross-region recovery design.
