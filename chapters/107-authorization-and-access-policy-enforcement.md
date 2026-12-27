# Chapter 107 — Authorization and access policy enforcement

**Draft · 45 minutes including the lab**  
[Chapter 106](106-cross-store-joins-and-aggregation.md) · [Master outline](../MASTER-TOC.md) · [Progress](../PROGRESS.md)

A support representative needs to tell a customer whether an order is open. A finance analyst needs the amount outstanding. Both use the same order service. If the service sends a full order to the browser and the support screen hides the balance, the service has already disclosed it. Where should the decision take effect?

## Learning objectives

You will translate an access requirement into a decision table, enforce row and field restrictions before aggregation, and test the effects of expiry, revocation and dependency failures.

Prerequisites include Python dictionaries, basic SQL and the tenant-scoped order balances from Chapter 106.

## Define the decision

Authentication establishes who is calling. Authorization determines which operation that caller may perform on which resources under the current conditions. A **subject** can be a person or a workload. A **resource** can be a collection, an individual record, a field or a derived report. Reading a summary, listing records and exporting a file are separate actions.

Role-based access control groups permissions by job function. Attribute-based access control evaluates properties of the subject, resource, operation and environment. [NIST SP 800-162](https://csrc.nist.gov/pubs/sp/800/162/upd2/final) describes this model. Combining the two lets a company maintain one finance role across many tenants while checking each assignment's scope and validity.

In this chapter, a permit carries a tenant and an explicit field list. The service must be able to enforce both. A Boolean permit alone leaves the query builder to guess which columns are safe. An absent rule produces a denial. A directory timeout leaves the decision unknown. Both outcomes stop the read, but the distinction matters for recovery.

## Worked example — one order service, two audiences

All records are synthetic. Tenant A has open orders x and y with balances of 100 and 500 USD cents. Tenant B has its own closed order x with a credit of 25 cents, represented as −25. Both stores use tenant-local identifiers. Each record also contains an internal note.

The example assumes that support staff may see all order states within their assigned tenant. Finance staff may additionally see balances and request a tenant total. Nobody may export records or read notes through this service.

| Role | Action | Result within the assigned tenant |
|---|---|---|
| Support | list | Order ID and state |
| Support | sum | Denied |
| Finance | list | Order ID, state and balance |
| Finance | sum | One signed total in USD cents |
| Any | export or unknown action | Denied |

All grants expire at minute 60 on the lab clock. At minute 59, finance subject f can request A's total of **600 cents**. At minute 60 the same request must stop before reading orders. A request for B by f is always denied. A finance member assigned to B sees −25 cents.

The combined total of 575 cents makes a useful test signal. If the service aggregates the entire collection first, the single resulting number has lost its tenant labels. A later filter cannot recover A's value. Apply the scope before computing the measure. A summary also deserves its own policy because a total over a single order reveals that order's balance.

## From decision to enforcement

Follow a request through four boundaries.

1. **Identity adapter.** Obtain a verified subject and a trusted clock. Treat the requested tenant as a selection to check against current grants. Never derive authority from a role supplied by the caller.
2. **Policy decision point.** Resolve the grant, match tenant, check expiry and look up the role and action. Return a bounded scope, a denial or an unavailable result. Record which policy revision produced the decision.
3. **Policy enforcement point.** Convert the scope into a constrained read. Bind the authorized tenant as a query parameter and choose columns from a fixed mapping. For a cross-store report, enforce the scope in each source before the join. If a connector cannot implement a required restriction, stop that path.
4. **Response and audit.** Serialize only the approved result. Record decision and delivery separately. A successful decision followed by a database timeout is a permitted request with failed delivery.

The [OWASP Authorization Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html) recommends default denial and checking permissions on every request. Apply that rule to subsequent pages, cached responses and background work. A continuation handle identifies a position. Recheck the caller before resuming it. If the permitted scope has changed, restart under the new scope so the old boundary cannot silently change the meaning of the report.

### Choose the enforcement layer

| Placement | Useful when | Operational trade-off |
|---|---|---|
| Central decision service | Many applications share policies | A network dependency adds latency and requires an outage plan. |
| Local evaluator with versioned policies | Requests have a tight latency budget | Distribution lag must stay within the revocation target. |
| Database row policies and column privileges | Multiple clients query a shared relational table | Each connection must carry the correct execution identity and scope. |
| Precomputed restricted reports | Many users need identical approved projections | Every copy introduces refresh, retention and access management work. |

Use a service check for the business action and a storage control for the data it accesses. In [PostgreSQL 17](https://www.postgresql.org/docs/17/ddl-rowsecurity.html), enabling row security without an applicable policy gives ordinary roles a default denial for covered row operations. Owners normally bypass row security, as do superusers and roles with BYPASSRLS. Exercise integration tests under the actual restricted application role. Row policies alone do not select which fields a support user can receive.

## Hands-on lab — test the policy as a contract

Use CPython 3.13.15, the tested version. The [lab](../labs/chapter-107/lab.py) uses the standard library, synthetic grants and in-memory records. From the repository root run

```console
python --version
python -B labs/chapter-107/lab.py
```

Expect two demonstration results followed by eight passing tests.

```text
[{'order': 'x', 'state': 'open'}, {'order': 'y', 'state': 'open'}]
600
```

Trace the support call through Directory.decide and Service.request. The directory returns the tenant from the grant and the two permitted fields. The service first checks each row's tenant, then builds a new dictionary from that field list. Exact dictionary equality in the test makes an unexpected field a test failure.

Next, read test_matrix. Four subjects, three tenants and three actions yield 36 combinations. The expected set is written independently of the rule table. Only five combinations should reach the data path. The other 31 must raise a permission error. The read counter counts entry into that path once per permitted request, independent of row count.

Finally, compare test_revocation with test_timeout_recovery. Removing a grant changes the very next decision, even within the same minute. A simulated outage records an unavailable outcome with zero reads. Restoring the directory permits a fresh evaluation. No files or services need cleanup. The fixtures vanish when Python exits.

The adapter and clock are simulated. The process holds every record, and the audit list contains only decision labels. This exercise tests policy and projection logic. It cannot establish isolation between real processes or prove that a database enforces the same policy.

## Production operation and troubleshooting

**Revocation and caching.** Suppose the business requires withdrawal within 60 seconds. If a directory replica can lag by 20 seconds and a stale grant can then be cached for 50 seconds, access may persist for 70 seconds. Reserve time for propagation, clock uncertainty and in-flight work. Bound any cache entry by grant expiry. Include subject, tenant, action, resource scope and policy revision in decision keys. A revision in the key helps only when the reader knows the current revision.

**Availability and cost.** Set a decision deadline within the request budget. For this report, return a temporary failure when required attributes are unavailable. Avoid serving a previous permit indefinitely. Measure tail latency, directory calls per request, policy age and failed decisions. A single scoped query can replace thousands of per-row decisions when the policy is uniform and the store can enforce the full predicate.

**Ownership.** The business owner approves the permission matrix. The identity team owns grant accuracy and revocation delivery. The platform team owns enforcement, audit availability and rollout. Compare candidate and active decisions on approved synthetic cases before promotion. Protect audit records and retain only necessary identifiers, action, revision, outcome and correlation information. [NIST SP 800-207](https://csrc.nist.gov/pubs/sp/800/207/final) provides broader architectural context for evaluating access across service boundaries.

| Symptom | First check | Response |
|---|---|---|
| New denials after deployment | Compare policy revisions and attribute schema versions | Restore a compatible reviewed policy while preserving revocations. |
| Former member still receives reports | Measure replica lag, cache lifetime and queued jobs | Invalidate affected decisions and recheck access at delivery. |
| Finance sees 575 cents for A | Inspect where tenant selection occurs | Withhold the result and rebuild from scoped inputs. |
| Support response includes a new column | Compare serialized fields with the approved list | Stop the affected response path and restore explicit projection. |

## Exercises and worked answers

1. **A support lead needs export privileges for one week. Should every support user inherit export?** Create a separately approved action grant scoped to that lead, tenant, fields and expiry. Recheck at job execution and download.
2. **A reporting replica can lag 15 seconds. The withdrawal target is 45 seconds. What cache lifetime fits if 5 seconds are reserved for other delays?** At most 25 seconds under those bounds. Shorten it further when the underlying grant expires sooner.
3. **A new column arrives in the order feed. What should existing clients see?** Their approved fields remain unchanged. Add a fixture with the new field and verify the exact output for each role before considering an expansion.

**Knowledge check.** Why distinguish a denied request from an unavailable decision if both return no data? A denial follows the policy. An unavailable decision needs operational recovery. Tracking them separately helps responders distinguish grant changes from directory incidents.

## Validation and references

[Execution evidence](../labs/chapter-107/VALIDATION.txt) records local results and limitations. The linked NIST publications, OWASP guidance and PostgreSQL 17 documentation were consulted on 2026-12-27. Live identity, database enforcement, distributed cache behavior, audit durability and independent technical review remain pending.

Next — Chapter 108, Freshness and partial failures.
