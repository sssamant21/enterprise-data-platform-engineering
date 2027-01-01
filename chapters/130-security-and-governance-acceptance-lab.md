# Chapter 130 — Security and governance acceptance lab

**Draft · 60 minutes including the lab**  
[Chapter 129](129-data-ownership-stewardship-and-raci.md) · [Master outline](../MASTER-TOC.md) · [Progress](../PROGRESS.md)

The carrier's CSV export is due in ten minutes. A network check failed, the access decision is sixteen minutes old and the only field assessment refers to yesterday's release. The platform team fixes the network problem. Can the release owner now sign off?

This lab brings together the nine reviews from Chapters 121–129. You will reconcile a synthetic evidence package, distinguish a failed control from missing evidence and produce a decision record that another reviewer can reproduce.

## Learning objectives

Define the scope of a release decision, identify the evidence each control must supply, evaluate evidence age and origin, and trace a blocked release through reassessment. Explain what still requires human judgment before publication.

You need basic Python, immutable release identifiers and the distinction between a control and its assessment. The lab runs independently of the preceding chapters. It consumes fictional observations and never connects to an external system.

## Define the decision before collecting evidence

The release owner asks a narrow question. Is the evidence package for tenant A's CSV export r8 complete enough for review under policy v3? Four identifiers fix the scope. A result for the same tenant's API, an older export or a previous policy revision cannot fill a missing CSV check.

A production release reference should resolve to an immutable manifest that identifies the application build, data snapshot, configuration and environment. If a deployment change creates a different target, issue a new reference and reassess the affected controls. The lab assumes the target remains fixed while reviewers supply corrected evidence.

Keep the required inventory independent of the collector. Otherwise, a collector that stops reporting one control can silently shrink the list of expected checks. [NIST SP 800-53A Revision 5](https://csrc.nist.gov/pubs/sp/800/53/a/r5/final) describes tailoring control assessments to their context. The inventory and time limits below are local design choices for this exercise.

## Build the acceptance matrix

Each row describes one question, its expected source and the maximum permitted age of a passing observation. The age is inclusive and measured in synthetic minutes.

| Chapter | Control | Evidence the reviewer expects | Source | Age limit |
|---|---|---|---|---:|
| 121 | threat | Reviewed export flow, destination risks and outstanding findings | security | 1,440 |
| 122 | identity | Current requester authority and worker delegation | access | 15 |
| 123 | encryption | Successful authorized read of a protected synthetic fixture | storage | 60 |
| 124 | network | Approved private delivery path and current endpoint policy | platform | 15 |
| 125 | fields | Actual CSV projection matches the approved staffing purpose | product | 60 |
| 126 | lineage | Committed output resolves to the intended input versions | catalog | 60 |
| 127 | retention | Current disposition and preservation decisions for the release | records | 15 |
| 128 | mapping | Required objectives have reviewed evidence for this channel | governance | 1,440 |
| 129 | duties | Current approver and executor assignments satisfy separation rules | directory | 15 |

A record carries the target, control, reporting source, observation minute, Boolean result and an evidence reference. The reference lets the reviewer locate a restricted artifact. In a real system, verify the producer identity, artifact availability and scope before trusting its result. The lab compares labels supplied by a trusted fixture.

### Why nine records do not imply nine independent safeguards

The governance team may rely on the same projection test that the product team supplies. A directory outage can affect both delegation and duty assignment checks. Keep these dependencies visible. If a projection changes, the owner of the mapping assessment must decide whether its earlier conclusion still applies.

Use a central inventory to keep the acceptance rules consistent across teams. Let the source teams retain detailed artifacts under their own access controls. This arrangement avoids copying sensitive material into a central dashboard but makes artifact availability a dependency. The [NIST OSCAL assessment layer](https://pages.nist.gov/OSCAL/learn/concepts/layer/assessment/) provides models for assessment results and remediation records when teams need structured exchange.

## Decide what stops the release

The local policy returns three outcomes. Neither an incomplete package nor a known failed check can proceed to sign-off.

| Outcome | Condition | Next action |
|---|---|---|
| block | At least one recognized, correctly scoped source reports a failure at or before the review time. | Assign remediation and retain the finding. |
| hold | No such failure is present, but required evidence is missing, stale or unverified. | Obtain current evidence or resolve its origin. |
| ready_for_review | Every required check has an eligible passing record. | Present the package to the accountable reviewer. |

A failure takes precedence over gaps. The report still lists the gaps so teams can work in parallel. An old failure cannot become a pass through the passage of time. A future timestamp or an unexpected source requires investigation. Contradictory observations for one control in a single snapshot stop evaluation with an error. The caller must keep the release closed on that error.

For each review, supply a snapshot containing the accepted observation for each control, plus any records belonging to other targets. The lab treats exact duplicate deliveries as one observation. It does not select a winner from a history of conflicting results. In production, retain prior findings and require an explicit link between the remediation, reassessment and authorized closure.

## Hands-on lab — follow the release through three reviews

Use the tested Python 3.13.15 interpreter and the [standard-library lab](../labs/chapter-130/lab.py). Run from the repository root.

```console
python --version
python -B labs/chapter-130/lab.py
```

Expect the version line, three decisions and eight passing tests.

```text
100 ('block', ('network',), (('identity', 'stale'), ('fields', 'missing')))
101 ('hold', (), (('identity', 'stale'), ('fields', 'missing')))
102 ('ready_for_review', (), ())
```

Each tuple contains the decision, the failed controls and the evidence gaps. Every fixture is in memory. The process exits without changing files, permissions, holds or deployments.

### Review 1 — explain the block

Read CASE and compare it with BASE. At minute 100 the access observation from minute 84 is sixteen minutes old. It exceeds the fifteen-minute limit by one minute. The field assessment belongs to r7, so r8 lacks a field result. The network observation from the expected platform source explicitly failed.

Reconcile all nine rows. Six pass, one fails and two have gaps. The platform team owns the network finding. The access team refreshes the delegation decision. The product team assesses the current CSV projection. A single overall score would hide the distinction between remediation and evidence collection.

### Review 2 — verify the transition to hold

FIXED supplies the approved network reassessment at minute 101. The earlier CASE remains unchanged. The two outstanding gaps still prevent review. Inspect test_reassessment to confirm that evaluating the original snapshot again still returns block.

The exercise represents reassessment by constructing another immutable snapshot. An operational workflow must also verify who performed the new assessment, what changed and why the original target and remaining evidence remain applicable.

### Review 3 — calculate the remaining review window

At minute 102, FRESH supplies the current access and field evidence. All nine observations now qualify. The duties and retention observations are still from minute 95. At minute 110 they reach their fifteen-minute age limit. At minute 111 both are stale. The current package therefore has only eight minutes before it reaches the first expiry boundary.

Recheck at execution. An owner reviewing the package at minute 102 cannot grant the worker permanent authority. The [OWASP authorization guidance](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html) recommends validating permissions on every request. Continue to enforce the relevant access decisions when reading and delivering the report.

### Inspect the tests

- **Scope.** Changing any one of tenant, channel, release or policy leaves all nine observations unmatched.
- **Time and origin.** A passing record qualifies at the exact age limit. A future timestamp or unexpected producer yields an unverified finding.
- **Conflicts.** Identical replays are harmless. A conflicting observation or malformed required field stops evaluation.
- **Completeness.** Nine records can each be present or absent, producing 2⁹ = 512 subsets. Only the full set of passing records reaches review. Separate tests exercise failures, stale observations and reassessment.

The subset count measures coverage of the presence rule. It provides no estimate of failure probability or live control effectiveness.

## Production operations and recovery

**Release ownership.** The product owner records the final decision. The release engineer executes the approved change. Bind the decision to the evidence snapshot, policy revision and expiration time. If either the target or applicable policy changes, obtain a fresh review.

**Audit and privacy.** Store the decision time, reviewer, target, finding references and outcome in restricted history. Keep raw exports, credentials and personal contact details out of ordinary logs. The [OWASP logging guidance](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html) discusses sensitive values and access to log records.

**Availability and cost.** At 200 release candidates per hour, nine checks per candidate produce 1,800 observations per hour. A twenty-minute collector outage accumulates 600 observations at a steady arrival rate. A recovering collector processing 60 observations per minute while 30 new observations arrive per minute needs another twenty minutes to catch up. Short-lived results can expire in the queue. Schedule fresh checks for time-sensitive controls while preserving earlier records for audit.

**Recovery.** Keep an affected export unavailable while resolving the findings. An independently approved previous report may remain visible within its own freshness and access limits. After recovery, reconcile the expected release inventory with recorded outcomes. A return to normal collector throughput alone does not establish that every release was reviewed.

| Observation | Inspect | Response |
|---|---|---|
| Review stays on hold after a successful rerun | Target tuple and evidence age | Obtain the assessment for the exact release and policy. |
| Conflicting outcomes arrive | Producer identity and assessment history | Preserve both records and resolve which assessment is authoritative. |
| A ready package expires before sign-off | Earliest control expiry and reviewer queue | Refresh affected checks and recalculate the decision. |
| The status is ready but an artifact cannot be retrieved | Reference resolution and reviewer access | Pause approval until the underlying evidence is available. |

## Exercises and worked answers

1. **What happens to FRESH at minute 111?** Duties and retention are sixteen minutes old. The network result is ten minutes old and identity is nine minutes old. The two stale checks produce hold.
2. **The CSV projection passes but its assessment references policy v2. Can it cover v3?** The fixture requires an exact target match. Obtain a v3 assessment. Any production process for recognizing equivalent evidence needs an explicit reviewed decision.
3. **A new release adds a tenth mandatory check. How many presence subsets are possible?** There are 1,024. Update the independent inventory, expected test counts and baseline evidence together.

**Knowledge check.** Why can eight passing tests coexist with a blocked release? The tests establish that the decision logic recognizes the supplied failure. The release itself still requires remediation and review.

## Validation and references

[Execution evidence](../labs/chapter-130/VALIDATION.txt) records the local run. NIST SP 800-53A Revision 5, OSCAL documentation and OWASP guidance were consulted on 2027-01-01 UTC. The program evaluates synthetic metadata. It does not execute the preceding nine labs, authenticate evidence producers, assess a live deployment or provide regulatory approval. Independent technical review and publication approval remain pending.

Next — Chapter 131, Failure domains and availability targets.
