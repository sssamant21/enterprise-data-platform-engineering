# Chapter 111 — Tenant models and isolation requirements

**Draft · 50 minutes including the lab**  
[Chapter 110](110-unified-patient-history-retrieval-lab.md) · [Master outline](../MASTER-TOC.md) · [Progress](../PROGRESS.md)

A logistics operator works for two carriers. Both carriers have a parcel called p1. The operator can register parcels for one carrier and only look them up for the other. Which carrier owns a new parcel when the operator clicks Save?

A login identifies the operator. The application still needs an explicit operating context, a current grant for that context and a way to carry the decision through every write. This chapter turns those requirements into checks you can run.

## Learning objectives

Define a tenant boundary, distinguish membership from ownership, specify measurable isolation requirements and test how a shared database and cache preserve tenant-local identities.

You should know composite keys, SQL transactions, Python dictionaries and the authorization model from Chapter 107.

## Start with the unit of administration

A **tenant** is the unit for which the platform enforces a set of administrative and data boundaries. Decisions about who grants access, who can export records, who authorizes recovery and whose workload consumes a quota help identify that unit. An account that pays a bill can cover several tenants. A person can work in several tenants. A deployment can host many tenants.

Suppose a logistics group acquires two carriers. Each retains its own depot directory, parcel numbering, dispatch administrators and recovery schedule. Model each carrier as a tenant and the group as a billing account. A group reporting service needs its own explicitly approved scope. A corporate hierarchy alone grants no data access.

If depots within one carrier share parcels and operate under a common administrator, model them as resources inside that tenant. If each depot independently approves disclosure and must be restorable on its own, reconsider that choice. A boundary that is too coarse complicates delegation. One that is too fine makes routine transfers and reporting into cross-tenant operations.

| Model | Suitable arrangement | Requirement to make explicit |
|---|---|---|
| Organization as tenant | One operator controls all sites | Which site restrictions apply inside the organization? |
| Workspace as tenant | One customer operates independent workspaces | How does a member select and switch workspaces? |
| Parent with child tenants | A group manages billing for subsidiaries | Which actions, if any, inherit from the parent? |
| Explicit collaboration | Two organizations exchange selected shipments | Who owns each record and when does the recipient's access end? |

Choose the logical boundary before placing workloads. [Microsoft's tenancy model guidance](https://learn.microsoft.com/en-us/azure/architecture/guide/multitenant/considerations/tenancy-models) discusses how customer requirements shape that choice. Chapter 112 develops infrastructure placement.

## Make isolation measurable

An isolation requirement names the protected resource, the prohibited or bounded effect, the evidence and the team responsible. For the synthetic carriers, a review might produce the following acceptance criteria. The numerical targets are example design choices.

| Boundary | Acceptance criterion | Evidence and owner |
|---|---|---|
| Read access | Every response belongs to the selected authorized carrier, including cache hits | Interleaved requests and revocation tests, service team |
| Write integrity | Each parcel references a depot registered to its owner | Composite constraint and transaction tests, data team |
| Performance | At 50 lookups/s for A, keep A's p95 below 200 ms while B submits 200 lookups/s for 15 minutes | Mixed-load trace and saturation metrics, platform team |
| Recovery | Restore A within 60 minutes with at most 15 minutes of data loss while B continues serving | Timed restore drill with independent reconciliation, operations |
| Administration | Every support grant has a tenant, approved purpose and expiry | Grant inventory and access records, identity team |

Under the stated load, the test generator schedules 45,000 requests for A and 180,000 for B. Measure latency and errors separately per tenant. Dropping slow requests from a percentile calculation can make overload look like improvement. Record offered requests, completed requests, errors and timeouts together. The local lab below covers only application behavior and relational integrity.

## Carry the tenant through the architecture

**Control plane.** Assign a stable internal identifier, record lifecycle state and maintain grants of the form (subject, tenant, action). Keep display names and billing relationships separate. A suspended tenant needs an explicit policy for background processing, support access and exports. Avoid reusing identifiers while old backups, messages or caches can still reference them.

**Request path.** A trusted identity adapter establishes the subject. The application checks the selected tenant and action against current grants before reading a cache or issuing SQL. Recheck when a user switches tenants. Follow [OWASP authorization guidance](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html) on checking each request. A job submitted by a user should carry the intended tenant and an auditable delegation reference. The worker verifies current authority at execution.

**Storage.** Make (tenant, parcel reference) the primary key. Make (tenant, depot code) the depot key and include both components in the parcel's foreign key. The database can now reject a reference to a depot that exists exclusively in another tenant. A foreign key enforces relationships. The read path still needs an authorized predicate.

For PostgreSQL 17, [row security policies](https://www.postgresql.org/docs/17/ddl-rowsecurity.html) can add database enforcement. Test with the deployed application role because table owners normally bypass these policies and superusers and BYPASSRLS roles bypass them. With pooled connections, establish the correct request scope for each transaction and test cleanup after both success and rollback.

**Derived data.** Carry tenant identity into indexes, cache keys, aggregate tables and export destinations. A key of (tenant, reference) works in the lab because every authorized reader sees the same two fields and rows are immutable. If permissions change the projection, include the permitted view in cache selection or enforce the projection after lookup. For mutable parcels, version or invalidate cached values after commit.

## Worked example — two carriers, one reference

Tenant A owns depot north and parcel p1 containing three units. Tenant B owns depot south and parcel p1 containing eight units. The subject ops can read both and add parcels only in A. The subject viewer can read A.

1. Reading A/p1 and B/p1 must produce (north, 3) and (south, 8), even on repeated visits. The two cache entries have different owners.
2. The operator submits a batch for A containing p2 at north with two units and p3 at south with four units. South exists only in B. The second insert fails and the entire transaction rolls back. A still has three units.
3. After correcting p3 to north, the operator retries the batch. A now holds 3 + 2 + 4 = **9 units**. B still holds **8 units**. A second submission of an existing reference must leave the original parcel intact.

## Hands-on lab — verify each boundary

Use the tested CPython 3.13.15 with SQLite 3.50.4. The [lab](../labs/chapter-111/lab.py) uses the standard library and a fresh in-memory database per test. From the repository root run

```console
python -B labs/chapter-111/lab.py
```

Expect the version line `3.13.15 3.50.4`, six tests and a final `OK`. The script enables and verifies foreign key enforcement on its connection before running the cases. See [SQLite foreign key support](https://sqlite.org/foreignkeys.html) for connection settings and composite parent keys.

- **Trace interleaving.** test_interleaved checks 100 reads in an ABBA sequence. It verifies the value on every call and expects exactly two cache entries.
- **Trace revocation.** test_revoked warms the cache, removes the reader's grant and repeats the request. The permission check runs before cache lookup. test_scope covers a missing, unknown or unauthorized selection.
- **Trace writes.** test_read_only checks that read access to B cannot create a parcel. In test_atomic_recovery, inspect the transaction context around the entire batch. Confirm that neither row remains after failure and that the corrected pair is readable after retry.
- **Trace replay.** test_replay checks that the original quantity survives a duplicate reference. The service returns an error for a duplicate. An API promising idempotent success would additionally need a scoped request key and a way to compare the original payload.

The test framework closes every connection. The in-memory fixtures disappear when the run ends. No external systems or credentials are needed.

## Production operation and troubleshooting

Start with per-tenant concurrency limits and a separate budget for background work. Track queue wait, database time and completion rates. Dedicated capacity may reduce interference but brings idle resource cost. Shared capacity needs enough headroom for bursts and recovery jobs. Compare both against the same workload and isolation targets.

For a restore rehearsal, recover a snapshot into an isolated environment. Identify all dependent records for A, reconcile counts and relationships, and verify that B's records are excluded from the proposed import. Measure recovery time through validation and readiness for service. A full database recovery time alone cannot establish the single-tenant objective.

| Symptom | Inspect | Response |
|---|---|---|
| Value changes after a tenant switch | Cache namespace and request scope | Suspend the affected path, isolate cached entries and review exposure. |
| Batch fails despite a known depot code | Depot ownership in the selected tenant | Correct the mapping with the owner and retry the complete batch. |
| A slows down during B's imports | Queue depth, connection use and database contention | Limit import concurrency and repeat the mixed-load test. |
| Restored totals differ from live records | Snapshot time, change coverage and dependent tables | Keep recovery isolated until discrepancies are explained. |

## Exercises and worked answers

1. **Should a billing administrator see every parcel in the group?** Only an explicit parcel-access grant permits that action. Billing totals may be served through a separate aggregate view.
2. **Both carriers introduce a depot named north. What changes?** The two composite depot keys remain distinct. A parcel assigned to A/north now passes the relationship check. A routing decision requiring a particular physical location needs an additional business rule.
3. **A restore takes 40 minutes to load and 25 minutes to reconcile. Does it meet the example objective?** Sequential work takes 65 minutes, five minutes over budget. Measure data loss independently against the 15-minute target.

**Knowledge check.** Why include the tenant in a cache key when the same operator can read both records? The operator has two valid answers for p1. The selected tenant determines which one the request means.

## Validation and references

[Execution evidence](../labs/chapter-111/VALIDATION.txt) records the local checks. The linked primary materials were accessed on 2026-12-28. SQLite 3.50.4 was exercised locally. PostgreSQL 17 is an architectural reference. The fixture trusts its subject adapter and uses a single process. Live identity, pooled connections, database row policies, load isolation, restore drills and independent technical review remain pending.

Next — Chapter 112, Shared versus dedicated infrastructure.
