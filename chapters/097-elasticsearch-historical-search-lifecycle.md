# Chapter 097 — Elasticsearch historical search lifecycle

A support analyst asks for all events from days 4 and 5. The historical index answers successfully and returns one event. A second event from day 4 arrived weeks late and landed in the current write index. The team has a complete archive and an incomplete search.

## Learning objectives

- Separate event time, ingestion time, rollover age and source completeness.
- Choose between regular indices, searchable snapshots and an isolated restore.
- Verify the scope of a historical search before reporting an empty result.
- Rehearse a late arrival, a missing generation and a failed search using synthetic events.

Allow 50 minutes. Review the snapshot boundaries in [Chapter 096](096-postgresql-transactional-archival.md). Product examples target Elasticsearch 8.19 on a deployment using index lifecycle management (ILM). The offline lab uses Python 3.13.15.

## Define what a complete answer means

A historical search needs a population, a time interval and a statement about freshness. In this example, the caller is authorized for tenant A and wants every unique event whose UTC event day falls in [4, 6). Day 4 is included and day 6 is excluded. The source owner has reconciled all events before day 40 for the selected release.

That last assertion is a **watermark**. It comes from source reconciliation. The newest event observed in Elasticsearch cannot establish it. A day-42 record proves that one recent event arrived. It says nothing about a missing day-4 event.

| Clock | Meaning | Decision it supports |
|---|---|---|
| Event time | When the business event occurred | Whether a record belongs in the answer |
| Ingestion time | When the pipeline accepted the event | How late the record arrived |
| Rollover time | When a new backing index became the write target | When the previous generation becomes eligible for later ILM phases |
| Reconciled watermark | Exclusive end of the interval verified by the source owner | Whether the service can claim completeness |

A report can be complete relative to an approved release and later need restatement. Preserve the release identifier and watermark with the result. Route later corrections through a new reconciliation cycle.

## Follow an event through the system

```text
Source events → ingest and validate → ordinary append-only data stream
                                        ├── current write index
                                        ├── older regular indices
                                        └── mounted historical indices
                                                     |
Source controls → coverage inventory → scoped search → result checks
```

For an ordinary Elasticsearch data stream, new documents go to the current write index. A rollover establishes a new write index. Older backing indices remain searchable through the stream. This example uses ordinary data streams. Time series data streams have different routing rules.

Start by querying the approved logical stream with a tenant and event-time filter. Let Elasticsearch determine which shards can be skipped. If an application must also search separate restored collections, maintain an inventory that maps each approved release to its live and historical targets. Record stable index identities, event-time bounds, mapping version, readiness and the source checkpoint. Do not infer event coverage from backing index names.

### Set lifecycle objectives

For a rolled-over index in this example, the warm phase becomes eligible seven days after rollover and cold at thirty days. The current write index remains hot. Elasticsearch ILM evaluates phase conditions periodically and must finish prior actions. A calculated age is a target for planning. Inspect actual phase, action, step and allocation before claiming that a transition completed.

| Serving path | Useful when | Operational consequence |
|---|---|---|
| Hot or warm regular index | Recent events receive frequent searches | Local capacity must support indexing or interactive reads |
| Cold regular index | Older searches still need predictable local access | Local shard copies consume storage |
| Fully mounted searchable snapshot | Read-only history is queried occasionally | Recovery depends on the snapshot repository |
| Partially mounted frozen index | A large archive receives sparse searches | Cache misses can fetch data from the repository and increase latency |
| Isolated restore on request | An investigation can wait for preparation | Budget for restore capacity, validation and approved access |

Confirm feature availability and repository compatibility for the deployment. Keep repository-backed data accessible to Elasticsearch for as long as a mounted index depends on it. An independent object lifecycle rule that moves repository files into a class requiring manual restoration can interrupt search. Manage repository contents through supported Elasticsearch operations.

If users need only a daily aggregate, a validated summary can reduce search cost. Preserve a separately verified path to individual events when investigations require original detail.

## Worked example — two events on day 4

At day 43, the synthetic inventory contains three generations. Bounds are conservative half-open intervals. They may include days without any events.

| Generation | Rollover day | Target | Event-day bounds | Stored events |
|---|---:|---|---|---|
| g1 | 10 | Cold | [1, 10) | A/e1 day 4, B/e2 day 5 |
| g2 | 35 | Warm | [10, 35) | A/e3 day 15 |
| g3 | Still writing | Hot | [4, 43) | A/e4 day 4, A/e5 day 42 |

An index can contribute if its lower bound is less than the request end and its exclusive upper bound exceeds the request start. For [4, 6), g1 and g3 overlap. Filtering by tenant and time returns e1 and e4. Searching g1 alone misses half the answer.

The current generation’s lower bound must move backward when an older event arrives. If the ingestion process cannot guarantee that bound updates precede search visibility, always include the active write target. A wider bound costs work. A falsely narrow one loses results. The offline model validates bounds by reading every fixture row. A production system needs ingestion controls and reconciliation to establish the same property.

### Make incomplete results explicit

The following illustrative request assumes a synthetic stream named `lab-events`, a keyword field called `tenant`, a date field called `@timestamp` and a UTC day-zero of December 1, 2026. The application derives tenant scope from trusted authorization context.

```http
GET /lab-events/_search?allow_partial_search_results=false
{
  "size": 0,
  "track_total_hits": true,
  "query": {
    "bool": {
      "filter": [
        {"term": {"tenant": "A"}},
        {"range": {"@timestamp": {
          "gte": "2026-12-05T00:00:00Z",
          "lt": "2026-12-07T00:00:00Z"
        }}}
      ]
    }
  }
}
```

This request counts documents. It does not return event identifiers or detect duplicates. With the fixture loaded exactly once, expect an exact count of two. Check for request errors, a timeout, failed shards and an exact total relation of `eq`. Verify the expected backing inventory separately. A successful request to the wrong target can still return an exact count of one.

For detailed exports, use a consistent search view and stable pagination, then reconcile the actual tenant and event identifiers against the approved source inventory. Keep a failed or incomplete result distinct from a verified zero. A user-facing message can say that historical coverage is temporarily unavailable without exposing internal index names.

## Hands-on lab — test search coverage

Run the [offline exercise](../labs/chapter-097/lab.py) from the repository root.

```sh
python --version
python -B labs/chapter-097/lab.py
```

Expect the following output and eight passing tests.

```text
[('g1', 'cold'), ('g2', 'warm'), ('g3', 'hot')]
(['g1', 'g3'], ['e1', 'e4'])
```

1. Inspect the phase-boundary test. For g1, day 17 is seven days after rollover and day 40 is thirty days after rollover. The model does not wait for a real ILM scheduler.
2. Follow the missing-generation test. The expected inventory is independent of the supplied search targets. Omitting g3 blocks the answer even though g1 remains healthy.
3. Follow the partial-search test. An unavailable generation, failed shard or timeout blocks the result. Retrying against the complete healthy fixture returns two events.
4. Compare an authorized tenant change with a different time window. Run these additional queries from the lab directory.

```sh
cd labs/chapter-097
python -B -c "import lab as m; print(m.search(m.CATALOG,'B',4,6)); print(m.search(m.CATALOG,'A',10,16))"
```

The first query selects g1 and g3 but returns only e2 for B. The second selects g2 and g3 and returns only e3 for A. The broad bounds on g3 admit a harmless extra candidate. The exact event filter removes its irrelevant rows.

Return with `cd ../..`. The program uses in-memory objects and leaves no cluster resources or persistent event data. It models a fixed inventory with a supplied watermark. It does not implement authentication, ILM, repository access or distributed execution.

## Recovery and operation

Before moving a historical cohort to a less expensive tier, capture a reference set of tenant-scoped questions and expected IDs. Include known empty windows, late arrivals and a boundary event. Record the release, mappings, source checkpoint and expected per-tenant counts. Repeat those searches after the move with both cold and warm caches.

Elasticsearch snapshots capture shard states at points between the snapshot start and end. They do not guarantee one simultaneous business cutoff across shards. For a strict close, use a sealed generation or another coordinated boundary and reconcile the restored data. A successful snapshot alone does not prove complete business coverage.

For a restore drill, use isolated names, restrict access and keep restored copies outside the normal reporting target until validation passes. Compare mappings, representative searches, key sets and totals. Avoid selecting the original and restored copies together. Record the elapsed time from request through verified delivery. Retire temporary access under the approved procedure only after retaining evidence and checking dependencies.

| Symptom | First check | Response |
|---|---|---|
| A historical query loses a late event | Active write target and minimum event time | Broaden routing and reconcile against the source |
| ILM remains in an earlier phase | Current step, allocation and tier capacity | Resolve the blocking condition and recheck actual progress |
| First frozen searches are slow | Repository latency and cache misses | Test representative cold reads and move the busiest cohort if justified |
| Counts double after restoration | Overlap between live and restored targets | Isolate the candidate and compare unique identities |
| Search returns zero during an incident | Inventory, watermark, timeout and shard failures | Withhold a definitive answer until coverage is verified |

The search team owns query correctness and tenant boundaries. The platform team owns tier capacity, repository health and recovery drills. Track query latency by requested age, failed searches, lag behind the source watermark, local storage, repository reads and restore compute. Compare cost per complete search at the agreed latency target. Restrict repository administration separately from search privileges and keep raw event contents out of routine alerts.

## Exercises and worked answers

1. **Can a search ending at day 41 be called complete?** No. The watermark only covers days before 40. Wait for reconciliation or label the answer provisional.
2. **Why does g3 participate in a day-15 search when it contains no day-15 events?** The bounds span days 4 through 42. They are a safe candidate filter. Only the event predicate establishes a match.
3. **Can a newer rollover prove that every older event is searchable?** No. Rollover changes the write target. Check source coverage, index availability and late arrivals independently.

## Sources and validation

Elasticsearch 8.19 documentation consulted 2026-12-26. See [data streams](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/data-streams.html), [ILM phase timing](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/ilm-index-lifecycle.html), [data tiers](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/data-tiers.html), [searchable snapshots](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/searchable-snapshots.html), [snapshot consistency](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/snapshot-restore.html) and [search request options](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/search-search.html).

The [validation record](../labs/chapter-097/VALIDATION.txt) covers the offline model. Live Elasticsearch requests, lifecycle transitions, repository recovery, access controls and independent review remain unverified. Publication approval is pending. Chapter 098 examines historical corrections and object versions.
