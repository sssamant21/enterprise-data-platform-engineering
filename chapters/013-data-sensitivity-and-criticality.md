# Chapter 013 — Data sensitivity and criticality

At 08:00 a ferry terminal loses its public departure board. At the same time, procurement loses access to a file of sealed supplier bids. The board can be read by anyone, yet the queue at the gate starts growing within minutes. The bids must stay confidential, yet procurement can use its documented fallback for several hours. Which dataset should recover first? Where may the recovery team restore each copy?

**Preparation.** Read [Chapter 012](012-structured-semi-structured-and-unstructured-data.md). Allow 30 minutes including the lab. You will separate disclosure impact from operational dependence, translate both into measurable recovery and handling requirements, and evaluate a drill against those requirements.

## Ask three different questions

For each dataset and use, ask who could be harmed by unauthorized disclosure, by an incorrect change, and by an interruption. These correspond to confidentiality, integrity and availability. FIPS 199 uses these objectives to categorize potential impacts in its federal context. Here the questions guide a synthetic enterprise assessment. The thresholds below are assumptions agreed for the exercise. [NIST FIPS 199](https://csrc.nist.gov/pubs/fips/199/final)

**Sensitivity** informs who may see, copy or disclose the information under specified conditions. **Operational criticality** depends on which decision or service needs the data, how soon harm occurs, what errors would cost and which fallback actually works. The same file can become more time-critical as a deadline approaches. A public board can need stringent write controls because an unauthorized departure change can misdirect travelers. Reading and publishing are distinct privileges.

| Decision | Disclosure boundary | Wrong or missing data | Owner’s operating requirement |
|---|---|---|---|
| Direct travelers to the current ferry | Released departures are public. Staff annotations stay internal. | A stale gate assignment sends passengers to the wrong queue. | Restore the verified board within 15 minutes with at most 2 minutes of lost updates. |
| Evaluate sealed supplier bids | Designated procurement staff may read the sealed material in its approved environment. | Disclosure compromises the bidding process. A missing amendment can change the evaluation. | During this exercise, restore within 240 minutes with at most 60 minutes of lost updates. Reconcile bid versions before use. |

Classify the object being moved. A released board contains a subset of the internal dispatch record. Copying the underlying table could expose staff notes even if the destination is a public board. A dataset formed by joining several low-sensitivity extracts may reveal a relationship absent from each input. Review the output fields, linkage possibilities, audience and purpose before approving its release.

## Turn labels into operating contracts

Document the business owner, approved audiences, permitted destinations, authorized writers, integrity checks and recovery objectives. Include caches, exports, logs, backups and drill environments in the inventory. A label in the catalog helps people find the policy. The delivery and restore paths must enforce the corresponding rules using authenticated identities, scoped permissions and auditable changes. Keep the policy version with the evidence so a reviewer can reproduce the decision.

The **recovery time objective** (RTO) sets the target duration until the required service can resume. Specify when the timer starts and what counts as resumption. The **recovery point objective** (RPO) sets the tolerable rollback in time after a disruption. Check the last contiguous, verified recovery point against the disruption time. A backup completion timestamp alone can conceal missing source transactions. These concepts are developed in [NIST SP 800-34 Rev. 1](https://csrc.nist.gov/pubs/sp/800/34/r1/final).

Suppose the interruption begins at 08:00. At 08:12 operators can serve reconciled data through 07:57. The exercise assumes updates continued until 08:00, so the outage was 12 minutes and the recovered point trails by 3 minutes. The board meets its time target and misses its loss target by one minute. If operators only reconnect the server at 08:12 and complete reconciliation at 08:19, the outage for the verified service is 19 minutes. Define the timer before the exercise.

Apply the same 12-minute and 3-minute observations to the bid file. Both durations fit the procurement contract. A copy restored to the general drill environment still violates the destination rule. A successful checksum there would establish byte consistency while leaving the disclosure issue unresolved. Use synthetic material for cross-environment drills and exercise the real authorization boundary separately under approved conditions.

## Choose protection and recovery independently

For the board, publish a narrow read model from authenticated dispatch updates, monitor its source position, and keep a tested fallback display. A replica may reduce recovery time while also propagating an erroneous gate change quickly. Versioned source history, reconciliation and operator correction address a different failure mode. Compare the cost of another replica with the cost and usability of staffed fallback signage.

For bids, restrict backup, restore and key access to designated roles. Isolate the recovery destination, log access and validate the manifest against the expected submission and amendment versions. A less frequent, well-tested restore path can meet a four-hour objective, provided identity services, decryption keys and catalog metadata are also recoverable. Test those dependencies together. Revisit the contract near bid closure when amendments may arrive frequently and the fallback window may shrink.

## Diagnose a failed drill

| Observation | First question | Follow-up |
|---|---|---|
| Service is responding but operators cannot release it | Which correctness or authorization check is outstanding? | Keep the release gate explicit and include verification time in the next RTO measurement. |
| Restore meets RTO and misses RPO | Where is the last complete source position? | Inspect capture and replication gaps. A faster restore of the same copy recovers the same point. |
| Catalog and restore policy disagree | Which approved classification and policy version apply to this copy? | Pause release, reconcile with the owner, and test the corrected route using a fixture. |

Track recovery duration, recovered point, reconciliation outcome and destination as separate fields. Record missing evidence explicitly. Review the classification after an audience change, a new join, loss of a fallback or a business deadline change. Assign the service owner responsibility for testing the fallback and the dataset owner responsibility for approving disclosure scope.

## Lab and worked questions

Run the [recovery drill lab](../labs/chapter-013/README.md). Both datasets receive identical synthetic observations. Predict which condition fails for each before running the script. The [validation record](../labs/chapter-013/VALIDATION.txt) explains the limits of the model.

1. **A public board is rebuilt in 10 minutes using updates complete through 07:52 after the 08:00 failure. Which objective fails?** The eight-minute rollback exceeds the two-minute RPO. Shortening startup alone will not recover the missing updates.
2. **A restored bid file passes its checksum. Can procurement open it for evaluation?** Verify its destination, authorized audience, completeness against the expected bid versions and the service’s release checks. A matching checksum addresses only one part of integrity.
3. **A new digest contains public schedule data and restricted staff annotations. Which team must act before distribution?** The publisher and dataset owner must inspect the actual output and approve its audience or remove the restricted fields, then verify the release path.

Both NIST references were consulted December 4, 2026. The local exercise uses owner-defined example targets and provides no certification of production controls.
