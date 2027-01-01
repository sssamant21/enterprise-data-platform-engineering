# Chapter 128 — Regulatory requirements and control mapping

**Draft · 50 minutes including the lab**  
[Chapter 127](127-data-retention-erasure-and-legal-holds.md) · [Master outline](../MASTER-TOC.md) · [Progress](../PROGRESS.md)

A carrier publishes a weekly staffing report through an API and a CSV export. Both use the same database view. The API passed its field review this morning. The export team points to that result and asks to ship its new file format. Does the evidence cover the CSV?

The answer depends on where each control operates. A shared view can restrict the source columns. A separate export worker can add fields or select a different audience. This chapter builds a map from regulatory text to the evidence needed for each delivery channel.

## Learning objectives

Separate regulatory text from an organization's interpretation, map multiple objectives to shared controls, evaluate evidence against a specific release and explain what a coverage report can establish.

You need the classification and release concepts from Chapters 125–127 and basic Python. The example uses a fictional organization, invented evidence references and a deliberately narrow review scope.

## Start with applicability and scope

A **requirement** states an obligation from an identified authority. An **objective** describes the outcome the organization intends to achieve. A **control** is a measure designed to achieve that outcome. **Evidence** records an observation about how a particular implementation operates. A **finding** records the gap between expected and observed behavior.

Begin with the authority, jurisdiction, effective text, responsible entity, processing purpose, data categories, recipients and relevant dates. Have the legal or privacy owner document applicability, uncertainty and exclusions. Engineers need that decision before translating it into a system requirement. A missing applicability decision remains an open question.

Assume the carrier's privacy team has determined that the [EU General Data Protection Regulation](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32016R0679) applies to the personal data processed in preparing its staffing report. Article 5(1)(c) addresses data minimization relative to purpose. Article 25(2) addresses protection by default, including the amount collected, extent of processing, duration of storage and accessibility. The exercise takes two specific engineering objectives from those provisions.

| Source | Local objective | Scope left for separate review |
|---|---|---|
| Article 5(1)(c) | Justify the fields released for staffing and limit each output to the approved set. | Whether all upstream collection and intermediate processing are necessary |
| Article 25(2) | Limit the default output and its audience to the approved staffing use. | Collection defaults, storage duration and other processing paths |

These are partial mappings. A passing result for both objectives cannot establish compliance with the full provisions. The carrier's owner must also review other obligations and changes in the processing context.

## Build a map that preserves the reasoning

Keep the source citation and local decision in separate versioned records. An updated interpretation may change a control without changing the underlying text. A new delivery channel can change implementation scope without changing either.

A useful map records the following relationships.

```text
Source provision → applicability decision → local objective
                                               ↓
                                  control and implementation
                                               ↓
                         assessment procedure → observation
                                               ↓
                                 finding → owner → reassessment
```

The [NIST SP 800-53 Revision 5 catalog](https://csrc.nist.gov/pubs/sp/800/53/r5/upd1/final) supplies organized security and privacy controls. [NIST SP 800-53A Revision 5](https://csrc.nist.gov/pubs/sp/800/53/a/r5/final) provides assessment procedures that organizations can tailor. An internal team may use these materials to describe safeguards and tests while retaining the original regulatory references. A catalog identifier alone does not explain how a particular implementation satisfies an obligation.

### Define the tests before collecting results

For the staffing release, the data owner has approved week, depot and staffing band. The delivery owner has approved access only within the selected tenant's planning group. Use three local control identifiers.

| Control | Test for each channel | Evidence to retain | Owner |
|---|---|---|---|
| purpose | Review the business justification for every proposed output field. | Approved field list, purpose, reviewer and revision | Data owner |
| fields | Compare the actual response keys or CSV headers and values with the approved projection using synthetic fixtures. | Test run, expected schema, release and outcome | Application team |
| scope | Verify the default audience and tenant binding for the response or delivered file. | Access decision reference and delivery policy revision | Delivery team |

The **minimum** objective requires purpose and fields. The **defaults** objective requires fields and scope. The fields observation supports both objectives for the same release and channel. A CSV header check alone would miss a permitted column containing the wrong data. Include representative values and empty cases in the underlying assessment.

## Worked example — one release, two decisions

The release board reviews r8. The inventory lists two channels independently of the evidence collector. This matters because a collector outage could otherwise make a channel disappear from the denominator.

| Channel | Purpose | Fields | Scope |
|---|---|---|---|
| API | r8 pass | r8 pass | r8 pass |
| CSV | r8 pass | r7 pass only | r8 fail |

Six distinct observations are expected for r8. Four pass, one is missing and one fails. The r7 field result remains useful history. The new CSV format needs its own r8 assessment.

Now count the relationships. Two objectives × two channels × two required controls gives eight required links. The missing CSV fields observation leaves two links unsupported. The failed scope assessment leaves a third. Five of eight links have passing evidence. At the objective level, both API objectives have full coverage and neither CSV objective does.

**Hold the CSV release.** Obtain a current projection assessment and correct the audience configuration. The API can proceed to its remaining checks if it is independently deployable and unaffected by the CSV finding. If the same delivery policy serves both channels, reopen the API assessment as well.

An executive report should distinguish the two underlying issues from the three affected links. Counting each link as a separate remediation task would assign the same field assessment twice. Reporting only a percentage would obscure the failed audience control.

## Hands-on lab — reconcile a control map

Run the [standard-library lab](../labs/chapter-128/lab.py) with the tested Python 3.13.15 interpreter from the repository root.

```console
python -B labs/chapter-128/lab.py
```

Expect the version line followed by four decisions and eight passing tests.

```text
minimum api covered
minimum csv (('fields', 'missing'),)
defaults api covered
defaults csv (('fields', 'missing'), ('scope', 'failed'))
```

1. **Inspect the denominator.** CHANNELS and NEEDS define the expected relationships before review reads any evidence. With an empty evidence list, test_empty still finds eight gaps.
2. **Check release identity.** The lookup key combines channel, control and release. test_release moves the requested release to r9. All eight links now lack evidence.
3. **Distinguish repetition from disagreement.** An identical record may appear twice. Two different observations for the same lookup key stop the review. The fixture expects one accepted assessment per key. In production, retain assessment history and explicitly select the reviewed revision.
4. **Follow reassessment.** test_reassessment first supplies passing field evidence while leaving scope failed. One link remains open. The final fictional snapshot supplies passing evidence for every required observation.
5. **Check combinations.** Six observations can each pass, fail or be missing. The grid evaluates 3⁶ = 729 combinations. It independently counts each field gap twice and each other gap once.

The program evaluates supplied metadata. It never fetches an artifact or tests a live API. Its in-memory fixtures disappear on exit. A successful test run means the calculator correctly reports the illustrated gaps, including the failed CSV control.

## Operate the review process

**Evidence quality.** Record the application build, environment, configuration revision, population, assessment period, procedure, performer and reviewer. A single release test may demonstrate configuration at a point in time. To evaluate ongoing operation, specify a period, sampling method and treatment of missed runs. Track source updates and reassess evidence after changes to shared dependencies.

**Storage and access.** Keep a small searchable index of evidence references and restrict detailed artifacts separately. Prefer synthetic examples and minimized summaries. If a reference stops resolving, flag the evidence for review. The [NIST OSCAL assessment layer](https://pages.nist.gov/OSCAL/learn/concepts/layer/assessment/) provides models for assessment plans, results and remediation tracking when teams need structured exchange.

**Reliability and cost.** Suppose 40 services have two channels and three checks per release. That gives 240 observations. At 2 MiB per artifact, one release consumes 480 MiB before replication. Storing the same artifact separately for every mapped link would create 320 copies and consume 640 MiB. Reuse references where the assessment scope really matches. Verify that access controls and retention apply to the shared evidence.

**Exceptions.** Preserve a failed or missing observation even if an authorized owner accepts temporary operational risk. Record the rationale, affected scope, compensating measures, expiry and reassessment date. An internal exception cannot change the governing law. Escalate unresolved obligations to the accountable legal and business owners.

| Observation | Investigate | Response |
|---|---|---|
| Coverage improves when a collector stops | Whether expected controls come from received events | Reconcile with an independent inventory. |
| One change opens many findings | Shared implementation and affected links | Assign the underlying issue once and retest every affected scope. |
| A current report cites a prior build | Release key and configuration lineage | Obtain matching evidence or a reviewed equivalence decision. |
| Reviewers disagree on a result | Procedure, population and assessment period | Preserve both observations and resolve the conflict before sign-off. |

## Exercises and worked answers

1. **A third delivery channel is added with no observations. How does the denominator change?** The new channel adds three distinct observations and four required links. The totals become nine observations and twelve links.
2. **The CSV scope check passes after correction, but the fields check is still missing. How many CSV objectives are covered?** Neither. Both depend on fields. Two links still lack evidence.
3. **The current API evidence is complete, but the underlying source starts collecting a new free-text field. What should reopen?** Review the upstream collection purpose, classification and processing scope. The output checks do not assess the need for the new input.

**Knowledge check.** Why keep the source provision and assessment procedure separate? The provision supplies the governing obligation. The procedure documents one way to assess a specific implementation, and it can change as the system evolves.

## Validation and references

[Execution evidence](../labs/chapter-128/VALIDATION.txt) records the offline results. The linked EU regulation, NIST publications and OSCAL documentation were consulted on 2026-12-31 UTC. The exercise verifies mapping logic only. Legal applicability, artifact authenticity, live control effectiveness and independent technical review remain unverified.

Next — Chapter 129, Data ownership, stewardship and RACI.
