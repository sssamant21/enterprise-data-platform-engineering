# Chapter 007 — Platform components and interfaces

The loading-dock supervisor closes dock D4 for maintenance. Her console confirms the change, but a dispatcher across the building still sees an open dock. Both screens are online. To decide whether a truck may enter, the team needs to know who owns dock status, what the confirmation promises, and how the dispatcher’s board receives updates.

**Preparation.** Read [Chapter 006](006-data-lifecycle-from-generation-to-destruction.md). Allow 35 minutes including the lab. By the end you should be able to trace a command across components, specify the observable behavior of an interface, and choose a recovery rule for a consumer that misses a message.

## Draw boundaries around decisions

A component owns a coherent responsibility. An interface specifies what another component can request or observe, including error and timing behavior. The boundary can sit between two modules in one process, across a network, or at a published dataset. Choose independent deployment when ownership, change cadence, load or failure isolation justifies the operational cost.

| Component | State or decision it owns | Interface offered to the next component |
|---|---|---|
| Dock service and operational store | Authorized status transitions and a monotonically increasing revision per dock | Command outcome carrying the committed revision, plus a current-state lookup |
| Publisher and transport | Capture and delivery of committed changes | Replayable status snapshots with documented retention and redelivery behavior |
| Board consumer and read store | Last accepted revision and displayed status per dock | Board lookup with revision and freshness information |
| Monitoring and configuration | Contract versions, consumer health and alert routing | Observable lag, rejected records and ownership information |

The confirmation displayed to the supervisor means the authoritative change committed. The board may still be processing an earlier revision. A decision that directs a truck into a dock must check the current authority and enforce any reservation or physical safety controls required by operations. The board alone can support planning.

## Specify the handoff

For this example, one trusted dock service assigns revisions within one facility. It emits a complete current status after each transition. The application message contains a type, dock identifier, positive integer revision and state. Version 1 permits two states, open and closed. An optional display note can appear later. The board ignores fields outside its contract. In a shared platform, qualify dock identity by facility or tenant and validate the producer’s authority over that scope.

Three identifiers have different jobs. A command ID lets the supervisor retry a request with an unknown outcome. A message ID identifies a delivery’s underlying event across retries. A dock revision orders facts about the same dock. Sorting globally by message ID or comparing revisions across different docks gives no ordering guarantee. The lab uses a single producer and needs only the dock and revision to decide the board state.

Describe HTTP operations, inputs and responses in a machine-readable API description. Also specify in prose when the response is sent, what a timeout leaves unknown, and how a caller can recover its outcome. OpenAPI describes HTTP API surfaces. CloudEvents defines common event attributes including source, ID and type. Either standard still leaves the application team responsible for the meaning of “closed” and the lifetime of a dock revision. The lab uses a small application payload. [OpenAPI 3.1.1](https://spec.openapis.org/oas/v3.1.1.html) · [CloudEvents 1.0.2](https://github.com/cloudevents/spec/blob/v1.0.2/cloudevents/spec.md)

## Follow a failed delivery

Commit the dock change and a publishable record in the same transaction, or capture the change from a supported committed change stream. A separate publisher can now retry a failed send. If it sends successfully but crashes before recording progress, the board can receive the same revision twice. Persist the consumer’s revision and state together. Acknowledge delivery after the durable write. Multiple consumer workers need a conditional update or equivalent serialization per dock.

Suppose the board receives revisions 1, 1, 3 and 2 for D4. It applies the first snapshot, recognizes the retry, accepts the newer complete snapshot and ignores the late one. Its final status is the value from revision 3. Two different authoritative states for the *same* revision indicate a producer or identity error. Retain the last accepted value, surface the conflict and reconcile against the authority.

Skipping revision 2 works for a display of current state. It would lose information for a consumer calculating how long D4 stayed closed. That consumer needs the transitions and their effective times, a way to detect gaps, and a replay or backfill source. Document the distinction before adding it as a subscriber.

## Select an interface that fits the operation

A synchronous lookup makes the authoritative answer available immediately when the service is reachable. It couples the caller’s latency and availability to that service. An event-fed read model absorbs repeated board reads and permits the board to display its last known state during a source outage. It introduces lag, replay storage and another production owner. A periodic file with a manifest, complete facility scope and a source cut-off can be simpler for a daily utilization report. Even an inexpensive daily export cannot meet a dispatcher's ten-second freshness requirement.

Assume a peak of 20 messages per second and a five-minute consumer outage. That creates 6,000 queued messages. If recovery processes 50 messages per second while 20 new ones arrive, the net drain is 30 per second and catch-up takes about 200 seconds. This estimate assumes constant rates and no hot partition. Measure oldest unprocessed age as well as queue depth. A single blocked dock can matter while the fleet-wide average looks healthy.

## Operate and evolve the contract

Give the command service write authority over dock status. Give the board a scoped subscription and read-model write access. Authenticate the publishing identity and enforce authorization before exposing facility data. Keep access tokens and private payloads out of diagnostic logs. Trace a change using the command identity, dock, revision and processing timestamps.

| Observation | Diagnostic question | Response |
|---|---|---|
| Console confirms a change but board stays old | Does the committed revision exist in the publish record, transport and consumer checkpoint? | Repair the first missing handoff, replay, and verify the displayed revision. |
| Rejections start during a rollout | Did the producer introduce a new state, change units, or reuse a field with new meaning? | Isolate rejected records, restore compatibility and replay using the corrected consumer. |
| Consumer restarts beyond retention | Is a consistent source snapshot available with a corresponding stream position? | Rebuild from that snapshot and resume after its cut-off. Reconcile the result by dock. |

Use recorded, synthetic examples in producer and consumer tests. Test a new optional field with the old reader. Treat a new enum value as a potential breaking change. Deploy a reader that can handle it before producers emit it, or introduce a separate contract version with an explicit migration period.

## Lab and worked questions

Run the [dock status lab](../labs/chapter-007/README.md). Predict the final board revision before running the program. Then examine the conflicting-revision test and identify which component has enough authority to resolve it.

1. **The board receives revision 10 before 9. Is that a failure?** For complete current-state snapshots it can apply 10 and count the late 9 for diagnostics. A transition-history consumer must recover the gap to describe what happened.
2. **Can the producer change “open” to include docks under inspection?** That changes business meaning even if the payload remains valid. Negotiate a distinct state and rollout with dispatch before publishing it.
3. **Which component should answer “did my close request commit?” after a timeout?** The command owner should return the recorded outcome for the same authorized request identity. A lagging board cannot distinguish a failed command from a successful command awaiting delivery.

The linked specifications were consulted December 4, 2026. The [validation record](../labs/chapter-007/VALIDATION.txt) identifies tested interface behavior and the distributed-system checks that remain open.
