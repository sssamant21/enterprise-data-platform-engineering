# Chapter 122 — Identity, authentication and authorization

**Draft · 50 minutes including the lab**  
[Chapter 121](121-threat-modeling-and-defense-in-depth.md) · [Master outline](../MASTER-TOC.md) · [Progress](../PROGRESS.md)

At 09:10 a dispatcher requests a report for carrier A. The export waits in a queue. At 09:18 the dispatcher transfers to a different team and loses export access. At 09:22 a supervisor approves a new assignment that happens to include the same report. Should the old job run at 09:23?

The answer depends on what approval the job represents. In this chapter, a new assignment requires a new approval. We will build a decision function that preserves the distinction even when both assignments grant identical permissions.

## Learning objectives

Distinguish identity proofing, authentication and authorization. Design a queued operation that records both the requester and the executing workload. Specify how expiry, withdrawal of permission and unavailable policy records affect delivery.

You need basic Python, tenant-scoped resources and the export workflow from Chapter 121. All identities and assignments below are fictitious.

## Separate the decisions

| Question | Decision | Evidence in the export service |
|---|---|---|
| Which person does this account represent? | Identity proofing and enrollment | An identity provider's enrollment process and account binding |
| Who is making this request now? | Authentication | A verified principal and the context of the authentication event |
| May this principal export this report? | Authorization | A current assignment for the tenant, report and action |
| Who may carry out the queued operation? | Delegation | An approved job binding the requester, worker, destination and validity window |

[NIST SP 800-63A-4](https://pages.nist.gov/800-63-4/sp800-63a.html) addresses identity proofing and enrollment. [NIST SP 800-63B-4](https://pages.nist.gov/800-63-4/sp800-63b.html) describes authentication and assurance levels. An organization might require stronger authentication before approving an external export than before viewing an internal summary. Even a high-assurance authentication event leaves the resource permission question open.

A workload also needs an identity. A delivery worker can have permission to deliver approved reports without being eligible to request them. Keeping the identities separate lets operators distinguish a human decision from the service that performed it.

### Choose stable identifiers

For an OpenID Connect relying party, use the issuer and subject together to identify an account within the relevant context. The [OpenID Connect Core specification](https://openid.net/specs/openid-connect-core-1_0.html) explains the stability of this pair and the scope of pairwise identifiers. A display name can change. An email address can be reassigned. Two issuers can independently assign the same subject value.

In the lab, (staff, 17) and (partner, 17) identify different accounts. The labels stand in for verified identities. Production adapters should use established identity libraries, verify that the authentication result is intended for the service and supply a normalized principal to application code. Keep any mapping between identities from different providers explicit and reviewable.

## Architecture — preserve the requester through the queue

The request service checks the user's authority and creates a protected job record. A queue message carries an opaque job reference. At execution, the worker authenticates with its own workload identity and retrieves the approved record. The job store controls who can create and change approvals. A queue entry alone confers no authority.

[OAuth 2.0 Token Exchange, RFC 8693](https://www.rfc-editor.org/rfc/rfc8693.html) distinguishes delegation from impersonation. The lab borrows the distinction between subject and actor. It implements a local policy exercise and performs no protocol exchange.

| Job attribute | Example | Reason to retain it |
|---|---|---|
| Requester | staff / 17 | Resolve the human assignment at execution |
| Actor | jobs / exporter | Restrict execution to the designated workload |
| Resource | A / daily | Bind the tenant and report together |
| Destination | inbox-A | Limit delivery to the approved route |
| Assignment ID | g1 | Distinguish the original approval from a later assignment |
| Validity | Minutes [10, 40) | Set an exclusive end time independent of queue delay |

In the example the approval service issues a distinct assignment ID on each grant. IDs are stable for the life of that assignment and never recycled. Grant IDs serve as references. The service must still verify the actor and current permissions. A production record also needs a unique job ID, the approved data release, field scope and a delivery record.

### Choose when to reauthorize

Some tasks are personal requests. The organization wants them to stop if the requester loses access. Other tasks are recurring business processes that continue after the original administrator changes roles. Give those processes a separately governed service identity, a responsible owner and a review schedule. Decide which model applies when the job is created.

For the personal export, the worker checks before reading the report and again before releasing it. The [OWASP Authorization Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html) recommends checking access on each request. For a long-running job, identify every point that can disclose data or create an irreversible effect.

Rechecking narrows the interval in which a change can go unnoticed. A check at 09:23:00 cannot guarantee permission at 09:23:05. Where feasible, enforce the policy at the destination operation itself. Otherwise bound the delay, document the remaining exposure and record the decision associated with delivery.

## Worked example — revocation followed by a new grant

Use a synthetic clock measured in whole minutes after 09:00. The approved worker has a delivery route for A throughout this example.

| Time | Current export assignment | Job under review | Decision |
|---|---|---|---|
| 09:10 | g1 | Original job, g1 | Permit |
| 09:18 | None | Original job, g1 | Deny |
| 09:22 | g2 | Original job, g1 | Deny |
| 09:23 | g2 | Newly approved job, g2 | Permit |
| 09:40 | g2 | Job with end minute 40 | Expired |

A check that only asks whether the requester currently has export permission would return true at 09:22. Comparing assignment IDs preserves the supervisor's decision to require a new request. The application should create a fresh approval record for the new job and retain the old disposition for audit.

An unavailable directory is a different case. The service has insufficient evidence to deliver. It holds the job, observes its original deadline and evaluates again when the directory recovers. A confirmed denial ends the attempt. Neither outcome sends data.

## Hands-on lab — inspect delegated decisions

Use the tested Python 3.13.15 interpreter. The [lab](../labs/chapter-122/lab.py) requires only the standard library. From the repository root run

```console
python -B labs/chapter-122/lab.py
```

Expect the version line, five decisions and eight passing tests.

```text
original permit
unavailable hold
revoked deny_grant
old job after regrant deny_grant
new approval permit
```

1. Follow decide from the actor comparison to the time check. Minute 10 qualifies and minute 40 does not. The trusted caller supplies the clock and authenticated workload principal.
2. Compare None with an empty grant dictionary. None represents an unavailable source. An empty dictionary represents a completed lookup with no matching assignment. The diagnostic result distinguishes these cases.
3. Inspect test_regrant. The new assignment has the same subject, tenant, report and action. Only the assignment ID changes. The test constructs a separate immutable job value to represent fresh approval.
4. Read test_delivery_recheck. A permitted job loses its route between two decisions. The later check blocks delivery even while the human's grant remains current.
5. Reconcile test_matrix. Three actor states, four times, three grant states and three route states produce 108 combinations. Exactly two permit execution. Both have the expected worker and current records, at minute 10 or 39.

The script uses in-memory fixtures. It handles no credentials, opens no connections and leaves no persistent records. Its diagnostic labels are for internal testing. An external response should disclose only the information appropriate for the caller.

## Operate the policy

**Availability and cost.** At 50 jobs per second, two checks per job and two directory lookups per check, the worker path generates 200 lookups per second before retries. Budget for recovery traffic separately. If a directory outage holds 50 jobs per second for two minutes, 6,000 jobs accumulate. At 75 completed jobs per second with 50 new arrivals, the queue drains in 240 seconds if all jobs remain eligible. Recheck expiry before expensive work and bound retry rates.

**Consistency.** A central policy service simplifies rule distribution but adds a runtime dependency. Local snapshots reduce latency but require a measured freshness limit. If a stale source can return g1 after withdrawal, matching IDs alone cannot enforce prompt revocation. Measure propagation from the administrative change to the last enforcement point. Invalidate cached decisions on relevant changes and hold high-impact operations when required evidence is too old.

**Ownership and audit.** The identity team maintains account lifecycle and workload identities. The data owner approves export rights. The delivery team controls routes and reconciles receipts. Record job reference, requester and actor references, policy revision, decision time and delivery outcome in restricted audit storage. Keep raw authentication material and report contents out of diagnostics.

| Observation | Inspect | Response |
|---|---|---|
| A valid account has no report access | Issuer, assignment scope and action | Have the owner confirm the intended grant. |
| A newly authorized user sees an old job denied | Assignment ID and original approval | Submit a fresh job if the export is still required. |
| Holds rise across many tenants | Directory availability and policy snapshot age | Restore the dependency and drain within capacity limits. |
| Read succeeds but delivery stops | Route ownership and the decision at release time | Keep the staged output restricted until disposition is resolved. |

## Exercises and worked answers

1. **Two partners both identify an employee as subject 17. Can the platform combine their grants?** Keep issuer-scoped identities separate unless an approved linking process establishes the relationship and applicable permissions.
2. **A job enters a hold at minute 38. The directory returns at minute 41. Can it run?** The original window ended at minute 40. Record expiry and require a new approval if still needed.
3. **A nightly corporate report must continue when its creator leaves. Which authority should own it?** Use an explicitly approved recurring process with a scoped workload identity, accountable business owner and periodic review.

**Knowledge check.** Why record both requester and actor? The requester explains whose assignment justified the export. The actor identifies the workload that executed it. Investigating either decision requires the corresponding identity.

## Validation and references

[Execution evidence](../labs/chapter-122/VALIDATION.txt) records the local run. The linked NIST 800-63 Revision 4 publications, OpenID Connect Core 1.0, RFC 8693 and OWASP guidance were consulted on 2026-12-30 UTC. The lab assumes trusted inputs. Live authentication, policy propagation, durable job integrity, delivery enforcement and independent review remain unverified.

Next — Chapter 123, Encryption and key management.
