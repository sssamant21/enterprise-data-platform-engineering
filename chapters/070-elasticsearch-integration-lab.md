# Chapter 070 — Elasticsearch integration lab

A supplier reports that a pump kit has sold out. A delayed catalog message arrives a moment later saying two units are available. The buyer’s portal must keep the kit out of search, remove its warehouse from the filter panel and continue serving other tenants. This lab follows that contract from bulk ingestion through an updated search response.

**Draft status.** Five offline checks passed. The live run stopped before container creation because the Docker engine was unavailable. The Elasticsearch results below are expected outcomes awaiting verification.

## Learning objectives

Allow 45 minutes plus image download time. Review [aggregation scope](065-filters-sorting-and-aggregations.md) and [source versions](067-mutable-records-and-versioned-indexing.md). You will construct a strict mapping, check item-level bulk results, distinguish acknowledgement from search visibility and verify that search hits and warehouse counts change together.

## Define the read model

The authoritative inventory system publishes a complete offer with a tenant, title, warehouse zone, integer quantity and monotonically increasing source revision. A stable document ID incorporates the tenant. The catalog publisher writes the projection. The search API derives the permitted tenant, retrieves matching in-stock offers and computes zone counts over that same population.

Each hit represents one offer. Each bucket counts offers in one zone. Available units determine eligibility and ordering. The authoritative inventory service must still confirm availability when accepting a purchase because another buyer can reserve stock after a search completes.

| Document | Tenant | Title | Zone | Units | Source version |
|---|---|---|---|---:|---:|
| A-1 | A | pump kit | north | 2 | 2 |
| A-2 | A | pump motor | south | 3 | 2 |
| A-3 | A | pump seal | west | 0 | 2 |
| B-1 | B | pump kit | east | 9 | 2 |

The title uses text analysis so a search for pump finds several products. Tenant and zone use keyword fields for equality and grouping. Units uses an integer so numeric range and sort operations have the intended semantics. Strict dynamic mapping rejects unexpected fields. The publisher still needs to validate required fields, allowed values and quantity bounds.

The fixture has one primary shard and zero replicas to run on one isolated node. This removes replica placement from the exercise. A production design must budget for failure domains, recovery bandwidth and spare capacity as discussed in [Chapter 063](063-index-design-and-shard-sizing.md).

## Run the lab

The [Python harness](../labs/chapter-070/lab.py) uses the standard library. Python 3.13.15 was used for the offline run. The integration target is the official Elasticsearch 8.19.26 Linux image. From the repository root run the offline checks first.

```sh
python labs/chapter-070/lab.py
```

Expect five passing checks. They exercise newline-delimited JSON framing, rejection of an item failure, the tenant and stock predicates, a failed-shard response and an unexpected aggregation bucket. These tests use constructed messages. The server must still parse the requests and execute the search.

For the live exercise use a local Docker Linux engine with room for a 2 GiB container and the image. The engine needs registry access for the first pull. The harness starts a disposable container with networking disabled except for loopback, no published ports and no host data mount. It runs curl inside that container. Authentication is disabled solely inside this isolated fixture. Keep the network isolation in place.

```sh
python labs/chapter-070/lab.py --live
```

The harness prints the container ID, waits for readiness, checks the server version and creates a fresh index. The expected final line is `Elasticsearch 8.19.26 checks passed and container stopped`. The harness stops its own container in a finally block and Docker removes it on exit. If the process is forcibly interrupted, inspect the printed ID with `docker inspect <container-id>` and stop that specific lab container with `docker stop <container-id>` if still running. Each rerun starts with an empty data directory.

## Trace the requests

### 1. Load four offers

The bulk body contains eight JSON lines. Each action line specifies the document ID, version 2 and external versioning. A full source document follows each action. A final newline terminates the body. The harness sends bytes with the NDJSON media type to preserve framing.

A successful HTTP response can contain failed items. The harness checks the error flag, item count, order, IDs, creation status and versions. A new fixture expects four creates with status 201. In an ongoing pipeline, distinguish successful updates from creates, inspect failures individually and preserve original versions when retrying. Quarantine mapping errors for correction. Back off on capacity rejections and limit concurrent retries.

### 2. Verify the searchable baseline

The harness uses refresh=wait_for on the bulk request. This waits for a refresh that makes the changes visible to search. A write acknowledgement alone can arrive before that visibility boundary. Waiting on a batch keeps the verification deterministic without forcing a refresh for each document.

The Boolean query matches pump in the title and filters on tenant A and units greater than zero. It sorts by descending units and then ascending zone. The expected IDs are A-2 and A-1, in that order. The north and south buckets each count one offer. A-3 is out of stock. B-1 has more units than either result but belongs to a different tenant.

Zone suffices as a secondary key for this fixture. For production pagination, add a stable unique sortable key for ties. The small terms aggregation covers all fixture zones. Verify bucket coverage separately for high-cardinality distributed data.

### 3. Reject an obsolete write

The harness submits version 1 for A-1 while version 2 is stored. Strict external versioning should return HTTP 409 with version_conflict_engine_exception. The test checks the error type so an unrelated failure cannot masquerade as correct conflict handling.

The fixture deliberately sends the stale revision before the stock change to isolate the conflict from the later update. In the opening incident, version 1 would also lose to version 3. If an acknowledgement is lost, an equal-version retry can also conflict. Reconcile the source identity, revision and payload before deciding whether a conflict is harmless.

### 4. Publish the stock change

Version 3 replaces A-1 with the same product at zero units. After the visibility wait, A’s query should return only A-2 and the south bucket with count one. Tenant B should still see B-1 and one east offer. The harness rejects timed-out responses and failed shards. A partial result could otherwise look like a legitimate stock withdrawal.

## Production operation and troubleshooting

The search team owns query behavior and mapping versions. Inventory owns source revisions and stock decisions. Keep write privileges separate from read access, authenticate production traffic and derive tenant scope from authorization. The local filter test checks application predicates. It cannot establish server-side access control.

Monitor per-item bulk errors, ingest-to-search delay, rejected requests, incomplete searches and source-versus-index drift. If search is unavailable, offer a bounded authoritative lookup where capacity permits. Treat an unavailable search as a service failure so a buyer can distinguish it from an empty catalog.

| Observation | Investigation and response |
|---|---|
| Docker reports a missing engine pipe | Confirm the local Linux engine is running with docker info. Retry the live command once it responds. |
| Container never becomes ready | Check Docker memory, image availability and the host’s Elasticsearch prerequisites. Capture the container logs during startup. |
| A bulk item fails with a mapping error | Compare the failing source field and type with the deployed mapping. Correct and replay that item under the source version contract. |
| Hit disappears but its zone remains | Check whether the stock predicate is applied only after aggregation. Keep it in the common query filter. |
| Documents remain stale after retries | Inspect rejected items, source revision and refresh progress before replaying a bounded batch. |

## Exercises and worked answers

1. **Why does north count one when the kit has two units?** The terms bucket counts matching documents. A sum over units answers the quantity question.
2. **What if version 4 restocks A-1 with five units?** After refresh, A-1 should lead A-2 and north should return. B’s result stays the same.
3. **Would a successful single-node run prove high availability?** The fixture has one copy. A separate multi-node drill must exercise replica loss, client retries and recovery under load.

## Sources and validation

Consulted 2026-12-22 UTC. Elasticsearch 8.19 documents [Docker installation](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/docker.html), [bulk framing and results](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/docs-bulk.html), [external version checks](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/docs-index_.html) and [refresh behavior](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/indices-refresh.html). Docker documents [network isolation](https://docs.docker.com/engine/network/drivers/none/).

The [validation record](../labs/chapter-070/VALIDATION.txt) distinguishes the offline checks from the pending live run. Independent technical review and publication approval are pending.
