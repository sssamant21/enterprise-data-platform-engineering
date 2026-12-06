# Chapter 021 — Reference architecture and system boundaries

The quality supervisor releases lot L7. A receipt appears immediately, but the loading board still has an empty row. The dispatcher asks whether to submit the release again. The architecture should tell both people what has already happened, what remains pending and who can recover it.

**Preparation.** Complete the [classification lab](020-workload-and-dataset-classification-lab.md). Allow 35 minutes with Python and basic SQL. You will draw the system boundary around one business decision, identify which writes must succeed together and test what survives a failed handoff.

## Start from the people outside the system

A reference architecture describes recurring responsibilities and the contracts connecting them. Use it to reason about a particular deployment before assigning products or machines. Start with the system in its environment. Name the people who make decisions and the external systems that supply evidence or consume results. Then open the system and identify the internal state required for each promise. The [C4 system context diagram](https://c4model.com/diagrams/system-context) describes the first of these views.

Here the system under design is the release service. Its inputs are an authorized decision and a reference to inspection evidence. Its outputs are a committed receipt and a release event. Inspection evidence, identity services and the dispatch board have their own owners and failure modes. They are outside the release service even if they share a deployment.

```text
Quality supervisor ── release request ──► Release service
                                              │
                                   one local transaction
                                    ┌─────────┴─────────┐
                                    ▼                   ▼
                              Release ledger        Outbox
                                                        │
                                                  relay retries
                                                        ▼
Dispatcher ◄── status lookup ── Loading board ◄── release event
```

The service returns a receipt after the local commit. The board displays the event after a separate delivery. A control plane configures identities, permissions and schema policy. The data path carries requests and events. When reviewing availability, identify which control-plane calls the data path makes synchronously. A policy lookup required on every request can make its outage visible to every supervisor.

## Give each boundary a test

| Boundary | Promise | Evidence |
|---|---|---|
| Authority | Quality owns the decision. Dispatch can observe it. | A scoped supervisor can submit a release and a dispatcher cannot. |
| Transaction | Each accepted release creates a corresponding publication obligation. | Interrupt the write halfway and verify that neither row commits. |
| Delivery | A committed obligation can be retried until the consumer acknowledges it. | Disconnect the board, reconnect it and reconcile outstanding IDs. |
| Disclosure | Dispatch receives the lot identity and approved state. Inspection notes remain restricted. | Inspect the emitted contract and test access to both interfaces. |
| Recovery | Restoring service includes unfinished handoffs. | Compare recovered receipts, pending events and board state at a common cut-off. |

Ownership, transaction scope and deployment can differ. Two separately owned modules may run in one process. Two tables may participate in one local transaction while a consumer stores its view elsewhere. If a diagram draws only boxes for database products, reviewers still need to ask which operation the caller may safely retry.

## Walk the commit and the handoff

Suppose a handler commits the ledger and then calls the board. A crash between those steps leaves L7 released with no durable reminder to update dispatch. Reversing the order can expose a release that later rolls back. A transactional outbox stores the fact and a pending message in one commit. The relay reads committed messages and marks each one sent after acknowledgement. This pattern introduces a queue to operate and a window in which the board trails the ledger. [AWS transactional outbox guidance](https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/transactional-outbox.html)

In the [boundary lab](../labs/chapter-021/README.md), an in-memory SQLite transaction commits one release and one outbox row. The board initially contains zero lots. The relay delivers L7 and the board contains one. Now lose the acknowledgement after the board accepts L7. The next relay attempt delivers it again. Set membership makes repeated delivery have one visible effect because the fixture permits exactly one irreversible release per lot.

That last assumption determines the identity scheme. If a lot can be recalled and released again, retain a unique event ID and an ordered decision revision per lot. Apply each transition under the consumer's consistency rules. Persist the deduplication record and its visible effect together before acknowledging. A set of lot IDs alone would hide the second release. A supervisor retry also needs its own command receipt if the client can lose the original response.

## Choose the simplest viable topology

When one store can serve both workloads, an authorized read view over the ledger avoids a separate relay and the cost of reconciliation. Benchmark the shared store during dispatch peaks and verify that the view exposes only permitted fields. Use a separate read model when dispatch needs independent scaling, a different availability profile or a controlled publication interface. Budget for replay, lag and operator time. A committed change stream can replace polling when it captures the required business semantics and offers a recoverable source position.

Assume peak intake is 25 releases per second and the board is unavailable for four minutes. The outbox accumulates 6,000 messages. At 75 successful deliveries per second after recovery, continuing intake consumes 25 of those slots. Draining the backlog takes about 120 seconds, assuming steady throughput and no retries. Track oldest pending age, retry volume and the last applied position alongside queue depth. Alert early enough to act before local queue storage fills.

## Diagnose the empty row

- **No authoritative receipt.** Check the command identity and committed ledger before allowing a repeat submission. A timeout leaves the outcome unresolved.
- **Receipt and pending outbox row.** The release committed. Inspect relay health, consumer availability and backlog age. Resume delivery from the pending obligation.
- **Receipt and acknowledged row, but no display.** Inspect the consumer's durable state, facility filter and cache. Reconcile at the recorded revision before replay. An acknowledgement defined as mere network receipt can mask a lost consumer write.

Use separate identities for service writes, relay delivery and board reads. Keep sensitive evidence out of event bodies and diagnostic logs. During restore drills, isolate the restored board until retained events and current access policies are reconciled. The [validation record](../labs/chapter-021/VALIDATION.txt) defines the local test scope.

## Worked questions

1. **Which outage can the supervisor tolerate in this design?** A board outage can leave releases available while the outbox has capacity and required policy and evidence checks still work. A ledger failure prevents a durable receipt.
2. **Why can the board receive L7 twice?** Acceptance and acknowledgement are separate steps. A failure between them leaves a pending message that the relay will retry.
3. **What change would force a new architectural decision?** If dispatch must observe the committed result immediately, evaluate a synchronous authorized ledger lookup or a bounded wait for the exact revision, including the failure response when the deadline expires.

Both design references were consulted December 6, 2026. The next chapter examines which representations can settle a disputed fact.
