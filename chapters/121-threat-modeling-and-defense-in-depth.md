# Chapter 121 — Threat modeling and defense in depth

**Draft · 50 minutes including the lab**  
[Chapter 120](120-multi-tenant-capacity-calculator-lab.md) · [Master outline](../MASTER-TOC.md) · [Progress](../PROGRESS.md)

A carrier requests a daily parcel report. The request service checks the carrier's permissions, and the delivery worker repeats the check. Both use the same tenant directory. If the directory contains a mistaken assignment, what protects the report?

The team needs to know what each check establishes, where it gets its facts and what happens when those facts are wrong. This chapter follows one fictional export from request to delivery and builds a review record that exposes shared dependencies.

## Learning objectives

Identify assets and trust boundaries in a data flow, describe a harmful outcome precisely, select controls with complementary responsibilities and assess whether the evidence for those controls is current.

You should understand tenant scope, asynchronous jobs and basic Python. The lab evaluates synthetic control records entirely in memory.

## Start with an outcome worth protecting

A **threat model** describes what the system must protect, which undesirable outcomes matter and how the design addresses them. A **trust boundary** is a point where the basis for trusting a request, identity or piece of data changes. A **control** is a safeguard intended to prevent, detect or limit harm. **Residual risk** is what remains after the safeguards operate.

Use the [OWASP threat modeling guidance](https://owasp.org/www-community/Threat_Modeling) to structure a design review. Start with a concrete workflow and include the people who operate it. A diagram of service names alone rarely shows who can approve a destination, how long a queued request remains valid or who reconciles deliveries.

For the parcel report, agree on the following properties.

- **Confidentiality.** A report for carrier A goes only to a destination currently approved for A.
- **Integrity.** The published report represents the approved release, with the expected fields and row count.
- **Availability.** A delay is visible to operations, and a held job can resume without producing duplicate deliveries.
- **Accountability.** Operators can reconcile each authorized job with a delivery or an explicit terminal disposition without copying report contents into logs.

## Draw the data flow and decision points

```text
Carrier request
    |
    v
Request service ---- current grants
    |
    v
Job queue --------- job ID, tenant, release, report type
    |
    v
Report worker ----- scoped snapshot and field policy
    |
    v
Delivery service -- approved destination registry
    |
    v
Carrier endpoint -- delivery receipt
    |
    v
Reconciliation ---- expected jobs, receipts and holds
```

At the request boundary, derive the caller's identity from a trusted adapter and check the requested action. At the queue boundary, remember that time passes. A queued job can outlive a grant. Recheck current authority before the worker reads the release and again before delivery when the job is long-lived.

At the delivery boundary, resolve a destination through an approved registry. Bind the release and tenant to the staged output. Compare its tenant with the registered destination owner. At the reconciliation boundary, compare expected jobs with actual receipts. Protect the receipt ledger separately from the export payload.

[NIST SP 800-207](https://csrc.nist.gov/pubs/sp/800/207/final) describes why network location alone is insufficient grounds for trust. Apply that idea to internal workers as well as the public interface. Sharing a cluster does not give every workload a business reason to read every carrier's report.

## Turn the diagram into a risk register

Write each entry as a condition, an outcome and a consequence. Assign an accountable owner and specify evidence that could change the decision.

| Condition and consequence | Preventive safeguard | Detection and recovery | Owner |
|---|---|---|---|
| A destination assignment changes while a report waits. Another carrier could receive it. | Recheck scope and compare the staged tenant with a separately approved registry. | Reconcile destination ownership, hold uncertain deliveries and initiate incident review if already sent. | Delivery lead |
| A snapshot is incomplete. The report could understate parcel volume. | Require a complete release manifest and approved projection. | Compare counts with source controls and rebuild from a verified release. | Data product lead |
| A receipt is delayed. An automatic retry could deliver the same report twice. | Use a stable delivery ID and a destination that supports duplicate suppression. | Resolve the previous delivery state before retrying. | Operations lead |
| A long queue outlives the caller's grant. Processing could continue after authorization ends. | Reauthorize at execution and delivery. | Record the denied transition and require fresh approval. | Identity lead |

Prioritize decisions by consequence, exposure, recoverability and confidence in existing controls. In this example, a delayed report can be regenerated. An externally disclosed file may already have been copied. That asymmetry justifies holding a report when its destination is uncertain, even if the delay misses the normal delivery target.

## Defense in depth — examine common dependencies

Two checks against one directory are useful when permissions change between request and execution. Both can still accept the same incorrect assignment. Give the destination registry a distinct approval process and verify what the two checks have in common. If the registry is regenerated from the same directory without independent review, two database names overstate the protection.

Ask who can change each rule, which records supply it, how changes propagate and whether the same outage affects detection. Shared administrators, deployment pipelines and identity sources can create dependencies that a component diagram omits. A separate registry adds operational costs and can lag legitimate changes. Define ownership, reconciliation frequency and what happens during disagreement before relying on it.

The [NIST Cybersecurity Framework 2.0](https://www.nist.gov/publications/nist-cybersecurity-framework-csf-20) connects governance and protection with detection, response and recovery. A report hold can stop pending dispatches. It cannot recall an already delivered file. Document that residual risk and name the person authorized to accept it.

### Worked example — the daily reconciliation

At the review cutoff, the ledger lists 1,000 distinct scheduled job IDs. There are 980 distinct matching delivery receipts and 15 explicitly held jobs. Assume the sets are disjoint, all IDs belong to the schedule and each receipt identifies its destination and release.

Five jobs remain unexplained. Compare the ID sets to identify them. A raw receipt count could include duplicate receipts or IDs from another day. Confirm receipt timing with the destination owner before authorizing any retry. A missing receipt establishes uncertainty about delivery.

The team chooses an illustrative evidence rule for the destination risk. It requires two preventive controls with distinct declared dependencies, one detection control and one recovery control. Every listed control needs an owner and a passing check no more than 30 days old. These thresholds are local exercise assumptions. The linked frameworks do not prescribe these counts.

## Hands-on lab — inspect the control register

Use the tested Python 3.13.15 interpreter. The [lab](../labs/chapter-121/lab.py) uses the standard library, a fictional review clock and four synthetic control records. Run from the repository root.

```console
python -B labs/chapter-121/lab.py
```

Expect the version line, the results below and eight passing tests.

```text
baseline ()
shared ('gap prevent',)
expired ('gap detect', 'refresh receipt')
```

| Control | Function | Declared dependency | Checked day | Age on day 100 |
|---|---|---|---:|---:|
| scope | Prevent | policy | 92 | 8 days |
| destination | Prevent | registry | 96 | 4 days |
| receipt | Detect | ledger | 98 | 2 days |
| hold | Recover | dispatch | 85 | 15 days |

1. Follow review through the baseline. It counts distinct qualifying dependencies within each function. An empty result means the supplied records meet the example rule.
2. Inspect test_shared_dependency. The two preventive records now name the same dependency. Both have recent passing results, yet the rule reports a gap.
3. Inspect test_age. Evidence from day 70 is exactly 30 days old and qualifies. Evidence from day 69 is 31 days old. The result identifies the record to refresh and the uncovered function.
4. Read test_recheck. A failed recovery check no longer qualifies. A simulated new passing result restores coverage. In a real review the owner must supply evidence from a new check before updating the record.
5. Trace test_grid. Four pass/fail flags produce sixteen combinations. Evaluating each with separate and shared preventive dependencies yields 32 cases.

All records disappear on exit. No credentials, endpoints or external services are involved. The program trusts the supplied labels and results. It cannot determine whether two systems truly operate independently or whether a receiver actually suppressed a duplicate.

## Production review and troubleshooting

Maintain a versioned flow diagram, risk register and evidence references with the service. Record the tested release, date, scope, reviewer, outcome, exceptions and next review date. Restrict access to these records and keep raw reports out of review artifacts. Revisit the model when an owner, identity source, destination, data classification or retention rule changes.

Budget for the operational consequences of a hold. At 40 scheduled jobs per minute, a 15-minute pause adds 600 pending jobs. If the service resumes at 60 per minute while 40 continue to arrive, draining the backlog takes 30 minutes. Confirm that staging capacity and grant lifetimes can tolerate the delay. Recheck eligibility before releasing queued work.

| Observation | Review first | Response |
|---|---|---|
| Every record passes but reviewers suspect shared control | Approval lineage and upstream data sources | Document the common dependency and reassess coverage. |
| Receipt totals match but jobs remain unresolved | Distinct IDs, reporting window and duplicate receipts | Reconcile by job, release and destination. |
| Policy service is unavailable | Operation-specific failure policy | Hold affected exports and record the reason. |
| Evidence repeatedly expires | Named owner, review schedule and evidence collection cost | Schedule a real check and escalate overdue decisions. |

## Exercises and worked answers

1. **The registry is a nightly copy of the policy directory. How should the preventive records be described?** Record the shared upstream dependency. The copy may help availability but cannot independently verify the original assignment.
2. **On day 116, which baseline record first needs attention?** The hold check from day 85 is 31 days old. Refresh the recovery evidence. The other three checks remain within 30 days.
3. **What if the delivery service resumes at 40 jobs per minute?** New work consumes all capacity. The 600-job backlog remains until demand falls or effective throughput rises.

**Knowledge check.** Can a passing register justify publication by itself? The register verifies declared coverage. Reviewers still need to inspect actual controls, confirm the evidence and decide whether the remaining risk is acceptable.

## Validation and references

[Execution evidence](../labs/chapter-121/VALIDATION.txt) records the offline run. OWASP guidance, NIST SP 800-207 and NIST CSF 2.0 were consulted on 2026-12-29 UTC. The tests validate register logic. Live enforcement, incident response, independent review and publication approval remain pending.

Next — Chapter 122, Identity, authentication and authorization.
