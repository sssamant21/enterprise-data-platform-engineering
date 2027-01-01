# Chapter 129 — Data ownership, stewardship and RACI

**Draft · 45 minutes including the lab**  
[Chapter 128](128-regulatory-requirements-and-control-mapping.md) · [Master outline](../MASTER-TOC.md) · [Progress](../PROGRESS.md)

A staffing report is due at 08:00. At 07:20 the engineer finishes correcting a depot mapping. The data owner is away, and the engineer is also listed as the owner's temporary replacement. The responsibility chart has a name in every box. Who can approve the corrected report?

This chapter follows the correction from business definition to publication. The lab checks both the roles on the chart and the people currently filling them.

## Learning objectives

Distinguish business ownership, stewardship and technical custody. Build a responsibility matrix around decisions, resolve assignments against a duty roster and identify which gaps require escalation before release.

You need the reporting workflow from Chapters 125–128 and basic Python. All people, assignments and times are fictional.

## Separate decision rights from operational work

A **data owner** is accountable for decisions about a defined data asset within an assigned mandate. For the staffing report, those decisions include the intended audience, permitted use and acceptable quality for publication. Ownership here describes organizational authority. The title alone conveys no database privileges or legal property rights.

A **data steward** maintains definitions, reconciles quality issues and coordinates changes with producers and consumers. When a depot code changes, the steward determines which periods and calculations are affected and records the agreed interpretation.

A **technical custodian** implements and operates the systems that store, transform and deliver data. Engineers may maintain the mapping table, rerun a pipeline and validate a replacement release. The ability to publish a file does not establish authority to accept a change in business meaning.

The [UK Government data ownership model](https://www.gov.uk/government/publications/data-ownership-in-government/data-ownership-model) describes how these roles cooperate. Adapt them to the decision rights in your organization. An upstream carrier may own its depot directory while a different owner accepts responsibility for the staffing product derived from it. Record the boundary explicitly so a correction has a destination on both sides.

## Build a RACI matrix around decisions

RACI assigns four kinds of participation to a task.

| Letter | Role | Question the assignment answers |
|---|---|---|
| R | Responsible | Who performs the work and supplies the result? |
| A | Accountable | Who answers for the outcome and has authority to decide? |
| C | Consulted | Whose input is required before the decision? |
| I | Informed | Who receives the outcome afterward? |

Use verbs and concrete deliverables. A row called “staffing data” hides several decisions. Defining the staffing rule, repairing the transformation and authorizing release have different owners and evidence.

For this exercise each task has exactly one accountable role and at least one responsible role. A role appears only once per row. The release requires privacy consultation and different people for approval and execution. These are illustrative organizational rules. Where two authorities must approve separate aspects, give each a decision row and make both prerequisites for publication.

### Worked example — the weekly staffing report

| Task | Data owner | Steward | Engineer | Engineering lead | Privacy adviser | Planner |
|---|---|---|---|---|---|---|
| Define the staffing rule | A | R | I | — | C | — |
| Repair the depot mapping | I | C | R | A | — | — |
| Release the corrected report | A | C | R | — | C | I |

The steward writes the definition and records how a depot reassignment affects earlier weeks. The engineering lead accepts the technical correction against that definition. The owner decides whether the corrected report is suitable for release after consultation. The engineer executes the approved publication. The planner receives the new release reference.

The privacy adviser has a consultation duty in this example. If organizational policy gives the adviser binding approval authority, represent that as an explicit approval step. A C in a spreadsheet provides no evidence that the conversation occurred.

## Connect the matrix to a working system

Keep four records with separate lifecycles.

1. **Asset catalog.** Identify the product, owner role, steward role, upstream assets, audience and escalation route.
2. **Task policy.** Version the expected tasks, required participants and separation rules. Keep the task list independent of submitted assignments so an omitted row remains visible.
3. **Duty roster.** Resolve each role to a current person or duty assignment for the relevant product and time. Record delegation scope, effective dates and who approved the substitution.
4. **Decision history.** Attach the release reference, evidence, actual participants, consultations, decision and completion time to the specific change.

A role-based matrix stays stable when people change. A named roster lets operators find someone who can act today. Combining the two at decision time exposes situations where different roles resolve to the same person. [NIST SP 800-53 Revision 5](https://csrc.nist.gov/pubs/sp/800/53/r5/upd1/final) includes separation of duties in control AC-5. The lab applies that concept narrowly to release approval and execution.

Resolve assignments again when the release is about to occur. If a delegation has expired or the accountable person has changed, route the decision for review under the current policy. The workflow still needs the authorization checks from Chapter 122. A roster entry alone must never grant system access.

## Hands-on lab — test the duty roster

Use Python 3.13.15, the tested interpreter. The [standard-library lab](../labs/chapter-129/lab.py) uses synthetic person references p1 through p7. From the repository root run

```console
python -B labs/chapter-129/lab.py
```

Expect a version line, these four results and eight passing tests.

```text
normal []
vacancy [('define', 'vacant owner'), ('release', 'vacant owner'), ('repair', 'vacant owner')]
conflict [('release', 'separate duties')]
alternate []
```

### Step 1 — trace the vacancy

The normal roster assigns the owner to p1 and the engineer to p4. With no current owner, the checker returns three findings. Two concern accountability. The third concerns the repair notification because the owner is an informed participant on that row.

The impact differs. The engineering lead still owns the technical repair. A missing notification recipient needs routing, while a missing release approver blocks publication under the example policy. The checker reports findings without deciding their operational severity.

### Step 2 — inspect the substitution

Assigning p4 to the owner role fills the vacancy. Both owner and engineer now resolve to p4. The release row fails the separation rule even though its role names remain distinct. The alternate fixture assigns p7 instead. That clears the structural conflict, assuming the directory has verified p7's authority and availability.

The lab does not record a real approval. An empty list means only that the supplied roster satisfies the encoded checks. The supporting evidence, consultation and release decision remain separate work.

### Step 3 — verify completeness and boundaries

Read test_missing_task. It rejects both a missing task and a duplicate task. Next inspect test_grid. It combines three accountability choices, two execution choices, two privacy consultation states and four owner assignments. That yields 48 combinations. Only two satisfy every check, with p1 or p7 as owner and p4 as engineer.

The test suite also checks duplicate roles within a task, a vacant owner, reassignment and missing consultation. Everything runs in memory. No external directory, notification or release action occurs and no cleanup is required.

## Operate the handoff

Return to the 07:20 repair. The corrected report needs ten minutes of quality review, eight minutes of privacy consultation, five minutes of owner review and seven minutes of publication and reconciliation. Assume the first two steps can run concurrently. The critical path is 10 + 5 + 7 = 22 minutes. The team has 18 minutes for any additional delay before 08:00.

If locating an authorized alternate takes 25 minutes starting at 07:20, the early reviews can finish while the team waits. Approval starts at 07:45 and publication finishes at 07:57. If the search starts only after quality review, completion slips to 08:07. The incident coordinator should begin escalation as soon as the vacancy is known.

When no alternate is available, follow the product's documented late-release policy. A previously approved report may remain visible with its original date if it is still suitable for that use. Otherwise withhold the affected view and notify planners of the delay. Never treat a missed deadline as approval.

### Production guardrails and trade-offs

- **Quality.** The steward tracks affected releases, repeated defects and consumer impact. The [Government Data Quality Framework](https://www.gov.uk/government/publications/the-government-data-quality-framework/the-government-data-quality-framework) provides guidance on assessing quality against intended use. Preserve the agreed acceptance criteria with the decision.
- **Reliability.** Monitor overdue decisions, unresolved vacancies and time to acknowledge assignments. When the directory is unavailable, distinguish an unknown assignment from a confirmed vacancy. Escalate through an approved continuity process.
- **Security.** Restrict roster changes, preserve historical assignments and record who authorized a delegation. Keep personal contact details in the protected directory. Give downstream consumers the appropriate support route.
- **Cost.** At 60 changes per month, adding a mandatory 15-minute consultation with two advisers consumes 30 adviser-hours. Reserve specialized review for decisions that need it. Do not silently omit a required review to reduce delay.

| Observation | Inspect | Corrective action |
|---|---|---|
| Two teams claim final authority | Scope of the decision | Separate technical acceptance from business release. |
| A role is staffed but nobody responds | Duty schedule and acknowledgment history | Activate the approved escalation route. |
| Approval and execution resolve to one person | Effective assignments and delegations | Obtain an independent authorized participant. |
| A completed change has no evidence of consultation | Decision history and release reference | Reopen the evidence review before claiming completion. |

## Exercises and worked answers

1. **Who should decide whether a new depot category changes the staffing rule?** The steward prepares the definition and impact assessment. The data owner decides within the assigned mandate. The engineer implements the approved rule.
2. **Can a planner be responsible for notifying other planners?** Yes. Create a notification task with a responsible planner and an accountable role. The existing I designation only makes the planner a recipient.
3. **What if p7's delegation expires before publication?** Resolve the current roster again and follow the release policy for a changed approval context. Preserve the earlier decision and its timestamp.

**Knowledge check.** Why does a missing owner produce three findings when the owner is accountable for only two tasks? The repair row also needs an informed recipient. A complete review considers every assigned duty.

## Validation and references

[Execution evidence](../labs/chapter-129/VALIDATION.txt) records the offline checks. The linked UK government guidance and NIST SP 800-53 Revision 5 were consulted on 2027-01-01 UTC. The lab assumes a trusted roster. Live delegation, directory availability, actual consultation, access enforcement and independent technical review remain unverified.

Next — Chapter 130, Security and governance acceptance lab.
