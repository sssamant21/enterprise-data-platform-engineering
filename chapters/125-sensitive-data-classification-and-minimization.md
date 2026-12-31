# Chapter 125 — Sensitive data classification and minimization

**Draft · 50 minutes including the lab**  
[Chapter 124](124-network-isolation-and-private-connectivity.md) · [Master outline](../MASTER-TOC.md) · [Progress](../PROGRESS.md)

A depot manager needs to decide whether to schedule an extra shift next week. The existing report sends a row for every parcel, including its account reference and delivery notes. Which of those fields does the manager need to make the decision?

This chapter replaces the row-level report with a weekly staffing recommendation. The calculation still needs some sensitive inputs. The engineering task is to limit where those inputs travel, how long they survive and what the recipient can learn from the result.

## Learning objectives

Classify fields in context, translate a business purpose into an output contract, distinguish an internal processing requirement from a disclosure requirement and test how a derived report behaves when the input schema changes.

You need basic Python, tenant scoping and the idea of a frozen reporting period. The lab uses invented account labels and synthetic parcel records.

## Classify the use as well as the field

**Classification** assigns handling requirements according to what a dataset contains, how people can combine it with other information and the consequences of inappropriate use. **Minimization** limits collection, processing, disclosure and retention to what the stated purpose needs.

An account reference may look like an ordinary code. A team with access to a directory can use it to retrieve an account profile. A depot and a week may also identify a small group in a sparsely served area. [NIST SP 800-122](https://csrc.nist.gov/pubs/sp/800/122/final) describes a context-based approach to assessing the confidentiality impact of personally identifiable information.

For this exercise, the carrier uses three internal labels. **Restricted** data stays inside the approved processing boundary. **Operational** data is available to the teams performing the named task. **Derived** output requires a separate review of what it reveals. These are local policy choices. A derived value can still require restricted handling.

| Field | Classification for this workflow | Legitimate use | Staffing output |
|---|---|---|---|
| Tenant | Restricted routing context | Select the authorized carrier | Keep in the access boundary |
| Week | Operational | Select one closed period | Include |
| Parcel reference | Restricted | Detect duplicated observations | Omit |
| Account reference | Restricted | Check whether enough distinct accounts contributed | Omit |
| Depot | Operational within the carrier | Group work by approved location | Include |
| Delivery note | Restricted free text | No staffing purpose | Exclude from the production source projection |
| Staffing band | Derived | Select a staffing action | Include after review |

The key distinction is between needing a value briefly to calculate a result and needing to disclose that value. The calculation uses account references to distinguish many parcels from one account from parcels contributed by several accounts. A planner can use the final recommendation without seeing those references.

## Design the smallest useful product

Ask the owner which decision changes at each boundary. The carrier uses the following illustrative rule for one tenant, depot and closed week.

1. Count each parcel once. A duplicate makes the input release ineligible until reconciled.
2. If fewer than five distinct accounts contributed, return **withheld**. An empty group gets the same label.
3. Otherwise return **standard** for fewer than ten parcels and **extra** for ten or more.

The plan has a fixed two-depot roster. Return one row per approved depot so the absence of a row does not distinguish an empty depot from a withheld one. A planner receiving withheld must use an approved fallback schedule. Treating it as zero demand could leave a site understaffed.

These thresholds demonstrate a release policy. They provide no guarantee of anonymity. An account can represent multiple people, and one person can have more than one account. Even a coarse band reveals something about a group. Repeated overlapping releases, other reports and local knowledge can change what an audience learns. [NIST SP 800-188](https://csrc.nist.gov/pubs/sp/800/188/final) discusses de-identification techniques and governance. Review the combined release history before widening access.

### Choose the processing boundary

| Architecture | Advantage | Cost or limitation |
|---|---|---|
| Aggregate at the source | Fewest row-level copies leave the source | Grouping and duplicate detection compete with operational workloads. |
| Restricted transformation job | Isolates expensive work and supports reproducible releases | Staging, spill files and retries need explicit handling controls. |
| Published weekly view | Many planners can reuse one reviewed result | Corrections and replacement releases need coordinated publication. |

For this example, run a restricted transformation over a tenant-scoped snapshot and publish a small view. Apply the tenant and reporting-period filter before grouping. Bind the published artifact to the same tenant in its storage namespace and authorization policy. Because the output omits tenant identity, combining artifacts in an unscoped cache would lose the boundary.

The producer should project only the fields used by the calculation. The lab deliberately accepts the old six-field fixture to test that changing notes cannot change the result. In production, remove notes from the reader's approved schema and update the validator together. A downstream filter alone still leaves the original values in transport and worker memory.

## Worked example — eleven observations, two decisions

The fixture includes five east parcels from five accounts, four west parcels from four accounts, one parcel for another tenant and one from a previous week. The authorized scope selects tenant A, week 12. The exercise uses a single synthetic year. A production period identifier must also distinguish years and define the business time zone.

| Stage | Result |
|---|---|
| Input | 11 observations |
| Authorized tenant and week | 9 observations |
| East | 5 distinct accounts, 5 parcels, standard |
| West | 4 distinct accounts, 4 parcels, withheld |
| Planner view | 2 rows, each with week, depot and staffing band |

Suppose west receives six additional parcels from its existing four accounts. It now has ten parcels. The recommendation remains withheld because the distinct-account rule takes priority. If a fifth account contributes another parcel, the eleven-parcel group qualifies for extra staffing.

The two rows reveal less detail than nine source records. The reduction in row count alone cannot measure privacy risk. The important result is that the output contains no account references, parcel references, notes or precise counts while still supporting the agreed staffing decision.

## Hands-on lab — verify the output contract

Use Python 3.13.15, the tested interpreter. Run the [standard-library lab](../labs/chapter-125/lab.py) from the repository root.

```console
python -B labs/chapter-125/lab.py
```

Expect the version line, the following view and eight passing tests.

```text
[{'week': 12, 'depot': 'east', 'staffing': 'standard'}, {'week': 12, 'depot': 'west', 'staffing': 'withheld'}]
```

1. **Inspect the projection.** The function builds each output dictionary from three approved fields. The exact comparison in test_projection catches unexpected output fields as well as incorrect decisions.
2. **Follow the scope.** test_other_scope verifies that the two unrelated observations do not affect the view. test_purpose rejects missing scope and a different purpose. The lab trusts the supplied scope object. A production service must obtain it from the authorization layer.
3. **Compare two kinds of change.** test_notes changes the synthetic notes and reverses input order. The result stays the same. test_schema_recovery introduces an unclassified field. The job stops, then succeeds with the approved fixture.
4. **Trace the distinct-account check.** The set for each depot stops growing after five unique labels. The threshold decision needs no additional account identities. The separate set of parcel references grows with the number of eligible parcels because duplicate detection still covers the entire week.
5. **Check the boundaries.** test_grid covers every combination of one through twenty parcels and one through the corresponding number of distinct accounts. That gives 1 + 2 + … + 20 = 210 combinations plus a separate empty case.

All fixtures live in memory. The script requires no network, persistent storage or cleanup. Its tests establish the behavior of this particular transformation on synthetic inputs.

## Production reliability and cost

**Schema ownership.** The source team owns field definitions and change notices. The data owner approves the audience, purpose and release rule. The platform team enforces the projection and delivery boundary. Give each classification an owner and a review date. Revisit it when a new join, export audience or delivery channel changes the context.

**Failure handling.** The lab rejects an unexpected field anywhere in its incoming batch. In a shared pipeline, validate each producer's schema at ingestion and isolate failures by release where practical. A failed job should produce a restricted status record with a reason code and version. Keep the previous release visibly dated if policy allows reuse. Never substitute an unrestricted source extract for an unavailable view.

**Copies and retention.** Inventory staging files, checkpoints, diagnostic samples, caches, saved dashboards and backups. Give each copy a purpose, access policy and retention schedule. Include temporary spill storage in that review. Follow [OWASP logging guidance](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html) when selecting diagnostic fields. Prefer a release reference and aggregate failure count over raw source records.

**Capacity.** Ten million parcel references at an assumed 64 bytes per entry would require about 610 MiB for the duplicate-tracking set alone. Actual memory depends on representation and runtime. Measure it before deployment. At larger volumes, enforce uniqueness at ingestion or partition by tenant, period and parcel reference so all observations for one parcel meet at the same check. A depot-only partition can miss a duplicated parcel assigned to two depots.

| Observation | First check | Response |
|---|---|---|
| A busy depot is withheld | Distinct accounts and dominant contributors | Apply the fallback schedule and review utility with the owner. |
| A new field interrupts publication | Producer schema version and approved projection | Classify the change and update the contract before resuming. |
| A report changes after a retry | Snapshot identity and duplicate checks | Reconcile against the same closed release. |
| A planner requests exact counts | The decision that requires more precision | Review the new purpose and audience separately. |

## Exercises and worked answers

1. **A depot has twelve parcels from three accounts. Which band applies?** Withheld. The minimum distinct-account condition is evaluated first.
2. **Could the job discard all account labels after counting five distinct values?** Yes, if it retains a separate flag recording that the threshold was reached. The lab instead keeps at most five labels per depot until the call ends.
3. **Would replacing parcel references with stable aliases make them necessary in the planner view?** No. They would still link rows across releases, and the staffing decision uses no parcel-level identifier.

**Knowledge check.** Why test both notes and schema changes? A changed value in an already classified, excluded field should leave the result stable. A new field needs an explicit handling decision before the pipeline accepts it.

## Validation and references

[Execution evidence](../labs/chapter-125/VALIDATION.txt) records the local run. The linked NIST publications and OWASP guidance were consulted on 2026-12-31 UTC. The exercise does not establish anonymity, regulatory compliance, live authorization or retention enforcement. Independent technical review and publication approval remain pending.

Next — Chapter 126, Auditability and lineage.
