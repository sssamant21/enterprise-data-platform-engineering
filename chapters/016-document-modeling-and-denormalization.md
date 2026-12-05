# Chapter 016 — Document modeling and denormalization

A dispatcher opens a parcel card to answer two questions: where was it last scanned, and how many scans has it received? An investigator later asks for every scan in order. During a disruption, a parcel can accumulate hundreds of scans. Should the card carry the full history every time the dispatcher opens it?

**Preparation.** Read [Chapter 015](015-relational-modeling-and-normalization.md). Allow 35 minutes including the lab. You will choose an embedding boundary from read and write patterns, put an explicit bound on a growing collection, and rebuild a denormalized document from authoritative records.

## Choose the unit of change

A document groups fields and nested values under one identity. Its shape determines how much data travels together and which changes can be made in one document write. Denormalization deliberately stores a fact or a computed result in another representation to serve a particular access pattern. Each copy needs an owner, a meaning and a rule for updating or rebuilding it.

Start from three concrete requests: open the dispatch card by parcel ID, append a scan, and page through the complete audit trail. The first request is frequent and bounded. The third can return thousands of records, and the second can arrive concurrently from several devices. A single growing array ties the latency and size of the common read to the rarest, longest history.

| Fact | Placement in this design | Update rule |
|---|---|---|
| Parcel identity and promised service at acceptance | Parcel header | Preserve the accepted promise as a historical fact. Record an authorized amendment explicitly. |
| Individual scan | Authoritative history keyed by parcel and source sequence | Accept one fact per key. Reconcile conflicting values at the source. |
| Count and two most recent stations | Derived parcel card | Publish together with the highest contiguous sequence included. |
| Current station description | Station directory keyed by stable station ID | Resolve for current display. Preserve an issued description separately if historical wording matters. |

Embedding is a good fit for small, bounded children owned and read with the parent. A reference suits shared facts with an independent lifecycle or histories that require their own paging, retention or access policy. A normalized join or indexed range query can also serve the card directly. Measure that baseline before paying to maintain a projection. MongoDB describes these placement choices in its [data modeling guidance](https://www.mongodb.com/docs/manual/data-modeling/best-practices/).

## Build a bounded card

Assume one source assigns strictly increasing, gap-free sequence numbers starting at one for each parcel. Here “recent” means the last entries in that source order. An event-time display could need a different ordering rule for late scans. For parcel P7 the three authoritative stations are intake, sort and dock, in that order. The dispatch card through sequence 3 contains:

```json
{"parcel":"P7","scan_count":3,"through_sequence":3,
 "recent":[{"seq":2,"station":"sort"},{"seq":3,"station":"dock"}]}
```

The count is three even though the array length is two. Removing intake from the display window leaves it available to the investigator in the history. An identical replay of scan 2 leaves the entire card unchanged. If another payload says sequence 2 occurred at a different station, preserve the last accepted card and ask the owner to resolve the conflict. A projection cannot infer which observation was correct.

For a sizing exercise, assume 500 scans averaging 200 bytes of projected payload and a 1,000-byte header. Embedding all scans yields roughly 101,000 bytes per card; keeping two yields roughly 1,400 bytes. At 100 full-card reads per second those payloads amount to 10.1 MB/s and 0.14 MB/s respectively, before protocol overhead and compression. These are decimal units and illustrative estimates. The bounded design also pays for the authoritative history, projection writes and occasional history reads. Measure actual serialized sizes, index growth, write amplification and the fraction of requests that open history.

## Maintain copies through failure

The scanning service owns durable acceptance. It records the scan and a recoverable publication position. A projector reads committed input, validates the next sequence and updates the recent array, count and position together. For an incremental worker, compare the stored position with the expected predecessor before writing. A late rebuild must also check the target position so it cannot overwrite a newer card. A duplicate delivery can be acknowledged after verifying its identity against retained evidence. A gap requires replay from an authoritative source.

A single-document atomic update is useful for keeping the card fields coherent. It leaves a delivery interval between source acceptance and card visibility. If a caller requires immediate confirmation, return the authoritative receipt and offer a read that waits for the required position or queries the source. MongoDB documents single-document atomicity and conditional update predicates in [Atomicity and Transactions](https://www.mongodb.com/docs/manual/core/write-operations-atomicity/). Test the actual database, acknowledgement settings and failure policy before treating these as system-level guarantees.

The lab rebuilds one card in memory from its entire history. For long histories, a production rebuild can stream sorted records, validate continuity, increment a count and keep a fixed-size queue of recent entries. Consistent source cut-offs and checkpoints matter when new scans arrive during that rebuild. If retention removes history needed to reproduce a card, preserve a verified baseline plus subsequent events or revise the advertised reconstruction window.

## Operate the model

| Symptom | Evidence to inspect | Response |
|---|---|---|
| Count rises after a worker restart | Source identities and the position included in the last card write | Reconcile the parcel at a fixed cut-off, rebuild, then verify repeat delivery. |
| A parcel looks current but scans are missing | Contiguous applied sequence versus newest received sequence | Hold the incomplete projection, expose its age and fetch the missing interval. |
| Large parcels dominate read latency | Serialized sizes, array lengths, index entries and query plans by parcel | Bound the common card and page exceptional histories through a separate path. |

Index the history for parcel and sequence, and provision throughput for heavily scanned parcels. An index cannot distribute concurrent writes to one hot document across independent owners. Limit copied fields to what the dispatcher is authorized to see. Ensure retention, corrections and revoked access reach projected documents, backups and search indexes. The card owner should track lag, conflicting identities, rebuild duration and the cost of retaining parallel copies.

## Lab and worked questions

Run the [dispatch card lab](../labs/chapter-016/README.md). Predict the count, array contents and included position after repeating the inputs in reverse order. Then remove the first scan and see which guarantee prevents publication. The [execution record](../labs/chapter-016/VALIDATION.txt) identifies the checks actually run.

1. **A card shows 12 total scans and two recent stations. Does it need repair?** Compare its source cut-off and authoritative history. A two-entry window is expected even when the count is larger.
2. **A station is renamed. Should old cards change?** Resolve the directory for current names. If the product promises the wording seen at scan time, preserve that version as a historical attribute. Name the field accordingly so the two promises remain distinguishable.
3. **A parcel occasionally receives a million scans. Should the document limit determine the history retention period?** Retention follows the business and recovery requirements. Use a separate history with a suitable partitioning and paging strategy and keep the read model bounded.

The MongoDB references were consulted December 5, 2026. The lab uses Python data structures and requires no database installation.
