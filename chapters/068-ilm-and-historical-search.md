# Chapter 068 — ILM and historical search

A scanner recorded a shipment at 22:00 and uploaded it after midnight. The search service asks yesterday’s index for the last two hours of the day. It returns one shipment. The missing shipment is searchable in today’s index. Both indexes are healthy.

## Learning objectives

Allow 40 minutes. Review [partition boundaries](055-partitioning-and-data-lifecycle.md) and [shard sizing](063-index-design-and-shard-sizing.md). You will calculate lifecycle eligibility, select generations for an event-time query, and distinguish a verified empty result from an incomplete search.

## Three clocks govern one record

**Event time** describes when the shipment moved. **Ingestion time** describes when the platform accepted the event. **Rollover time** marks the handoff to a new write index. In an ordinary append-only stream, an event accepted after the handoff can belong to an earlier business period. The index name alone cannot establish the event-time coverage of its contents.

Index lifecycle management (ILM) applies a policy to an index as a unit. A rollover directs subsequent writes through the configured data stream or write alias to a new backing index. Existing documents stay in the previous generation. Rollover alone neither seals that generation against every possible write nor certifies that all earlier events have arrived.

In Elasticsearch 8.19, a rollover with several conditions requires at least one maximum and all configured minimum conditions to be satisfied. For example, a 30 GiB largest-primary threshold and a 24-hour maximum age with a 1,000-document minimum can leave a 26-hour-old index with 900 documents waiting. If a low-volume stream must roll on schedule, evaluate the minimum carefully. Empty indexes also have special rollover behavior.

After rollover, subsequent phase minimum ages are measured from the rollover time. An index created at hour 0 and rolled over at hour 24 becomes eligible for a warm phase with a 24-hour minimum at hour 48. Eligibility is the earliest permitted transition. Prior actions must complete and ILM checks periodically. Inspect the actual phase, action and step before promising that data has moved.

## Design the storage and retrieval paths together

| Phase or path | Example workload | Operational question |
|---|---|---|
| Hot | New events and recent exception searches | Can indexing and search coexist during a burst? |
| Warm | Completed shifts with frequent investigations | Can older ranges meet their latency target on less expensive capacity? |
| Cold | Infrequent reconciliations | How long does a first query take after recovery? |
| Frozen | Rare searches over extensive history | Can the repository serve concurrent cache misses? |
| Separate archive | Infrequent, scheduled retrieval | Can an isolated restore meet the agreed deadline? |

Elasticsearch can use fully mounted searchable snapshots in the cold tier and partially mounted indexes in the frozen tier. A partially mounted index uses a local cache and fetches missing data from the repository. Test both a first read and a repeated read. A fast repeat can hide the cost of fetching remote blocks. Preserve the backing snapshot for as long as a mounted index depends on it.

A single searchable stream simplifies query routing. A separate archive can reduce continuously provisioned capacity when users accept delayed retrieval. It adds a catalog, restore workflow and an explicit response for pending requests. Assign the search owner responsibility for result completeness and the storage owner responsibility for repository availability and recovery drills.

## Worked example — select by event coverage

The lab uses integer UTC hours from a common origin. The synthetic policy makes a rolled generation eligible for warm after 24 hours and cold after 72 hours. At hour 96 the catalog looks like this.

| Generation | Rolled at | Age since rollover | Eligible phase | Event coverage |
|---|---:|---:|---|---|
| g1 | 24 | 72 h | Cold | [20, 24) |
| g2 | 48 | 48 h | Warm | [22, 31) |
| g3 | Active | — | Hot | Unknown |

Tenant A requests [22, 24). Generation g1 contains A’s event b at hour 23. Generation g2 contains A’s late upload at hour 22 and a separate tenant B event at the same hour. Both generations overlap the request. The active generation might receive another delayed event, so the router includes it as well. The final result contains exactly A’s two events in time order.

For a sealed generation with verified bounds [low, high), the overlap rule is **low < end and high > start**. The exclusive upper bound in this fixture is the largest event hour plus one hour. Store bounds at the same precision as the event field. For a request beginning at hour 24, g1 can be skipped because its exclusive end equals the request start.

Coverage is a conservative envelope. Generation g2 overlaps [24, 30) even though its actual event hours are 22 and 30. The exact event filter rejects both. This extra read costs time. A falsely narrow envelope can silently omit data.

## Hands-on lab — test the completeness contract

Run `python labs/chapter-068/lab.py` from the repository root. The [lab](../labs/chapter-068/lab.py) uses Python 3.13.15 and the standard library. It models immutable catalog entries in memory, performs no cluster operations and needs no cleanup. Expect six passing tests.

1. Trace the rollover clock at hours 95 and 96. Generation g1 changes from warm eligibility to cold eligibility. The active generation stays hot.
2. Inspect the late-event test. The router visits all three generations and returns the two authorized events. The range test visits g2 and g3 for [24, 30) and returns an empty list.
3. Remove the known bounds in the test fixture by using the provided replacement object. The router includes the uncertain generation even for a distant interval. Invalid bounds raise an error.
4. Follow the outage test. When g1 becomes unavailable, the request for [22, 24) fails explicitly. A search for [54, 56) can still return event d because the verified envelope proves g1 cannot contribute. Restoring the original catalog recovers both earlier events.

The model assumes complete catalog membership, reliable bounds on sealed generations and unique append-only events. It cannot detect a generation missing from the catalog. Compare catalog membership with the authoritative stream inventory at a fixed revision. If a sealed generation receives a correction, invalidate its bounds before making the correction visible or route the correction into a separately searched generation.

## Production controls and troubleshooting

For a historical report, pin the catalog revision and a consistent search view. Record the event interval, source ingestion watermark, requested generations and failed shards. The watermark tells readers how far arrival reconciliation has progressed. Even a successful search of every generation cannot include a scanner upload that has yet to arrive. For mutable documents, resolve competing revisions under the rules in [Chapter 067](067-mutable-records-and-versioned-indexing.md).

Keep the tenant predicate mandatory across live and restored history. Grant lifecycle administration separately from search access. Test the recovery identity against repository and encryption-key permissions. Before approving any retention action, have the records owner review holds, late-arrival windows and restoration evidence. Age alone cannot establish that every record in an index is eligible for disposal.

Bound the number of concurrent broad searches and measure bytes fetched, repository errors, shard fan-out and latency by tier. A 90-day search touching four primary groups per day can reach 360 groups before pruning. If volume causes two generations per day at four groups each, the same interval can reach 720. Compare actual query cost with the storage savings from earlier rollover.

| Symptom | Investigation and response |
|---|---|
| Generation stays hot past the expected time | Inspect lifecycle explain output, rollover minimums and the current action. Resolve the blocking step before retrying. |
| Search misses a late shipment | Check event and ingestion times, target membership and stale bounds. Repeat against the full authorized stream at the same cutoff. |
| First historical query is slow | Compare cache misses, repository throughput and shard count with a repeat query. Budget for the cold path. |
| Matching generation is unavailable | Mark the report incomplete, restore access and rerun against the intended cutoff. Keep partial totals out of reconciliation. |

## Exercises and worked answers

1. **When does g2 become eligible for cold?** At hour 120, calculated from rollover at 48 plus 72 hours.
2. **Why retain g3 in a query for hour 22?** Its active write path can still receive a late upload, and its event bounds are unknown.
3. **Can g1 be offline during a complete search for [24, 30)?** Yes under the fixture’s verified bounds. Its events end strictly before hour 24. Every other possible contributor must still respond.

## Sources and validation

Consulted 2026-12-21 UTC. Elasticsearch 8.19 documents [lifecycle phase timing](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/ilm-index-lifecycle.html), [rollover conditions](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/ilm-rollover.html), [searchable snapshots](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/searchable-snapshots.html) and [lifecycle diagnostics](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/ilm-explain-lifecycle.html).

The [validation record](../labs/chapter-068/VALIDATION.txt) covers the local policy and routing model. Live ILM transitions, snapshot recovery, authorization and production latency remain unverified. Independent technical review and publication approval are pending.
