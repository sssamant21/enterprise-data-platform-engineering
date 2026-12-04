# Chapter 003 — Data, information, metadata and semantics

The north warehouse reports 4 and the south warehouse reports 25. A dashboard adds them and displays 29. Both feeds passed their integer schema checks. Yet the warehouse supervisor counts 73 items. Which question did each system answer?

**Prerequisite:** [Chapter 002](002-business-requirements-and-data-driven-applications.md). Allow 30 minutes, including the lab. By the end you should be able to state the grain of an observation, identify the metadata needed to interpret it, and decide which observations can be added together.

## Give the number a meaning

The integer 4 is **data**, a recorded representation. “North held four cases of item A at 09:00 UTC” conveys **information** to someone deciding where to replenish stock. The item identifier, observation time, count unit and packaging definition supply context. When used to describe the observation or its interpretation, those facts serve as **metadata**. The packaging definition can itself be the primary data in a packaging engineer’s application.

**Semantics** are the agreed rules connecting the record to the world. Does “on hand” include reserved stock? Does a case always hold the same number of items? Can a missing report be read as zero? A field type settles none of these questions. Write down the meaning, the person authorized to change it, and the action a consumer should take when it cannot establish that meaning.

## Design the inventory measure

For this example, the grain is one observation per **site, SKU and snapshot instant**. The inventory owner defines on-hand quantity as physically present stock, including reserved units. The snapshot covers two disjoint sites and one SKU. Each site counts whole units using a declared packaging definition. Inventory in transit is outside this measure. Both sites must report before the network total is available.

| Site | Snapshot (UTC) | Reported count | Definition | Normalized items |
|---|---|---:|---|---:|
| North | 09:00 | 4 | case-v1, 12 items per case | 48 |
| South | 09:00 | 25 | each-v1, 1 item per unit | 25 |

Now the addition has an interpretation: 73 items on hand across these sites at 09:00. It does not answer how many are available to promise. That decision needs the reservation policy and additional inputs. The same 73 items still present at 10:00 would be a second observation of the stock. Adding the two snapshots would count the same physical inventory twice.

This design separates dimensions that identify an observation, the measured quantity, and attributes such as its unit. The distinctions also appear in the [W3C Data Cube vocabulary](https://www.w3.org/TR/vocab-data-cube/), which offers a shared model for multidimensional observations.

## Carry meaning through the platform

At ingestion, retain the original count, definition identifier, business instant, and source record identity. Record arrival time separately. A late 09:00 report belongs to the 09:00 snapshot even when it arrives after 10:00. Validate the expected site roster for that instant, resolve the exact packaging version for that SKU, then normalize quantities. Publish the total together with its instant, scope and completeness. A last-known total can stay visible during a feed outage if its timestamp and stale status travel with it.

The packaging owner may introduce a ten-item case. Assign a new definition, case-v2. If the historical North observation is reinterpreted using the latest case size, the dashboard will quietly change 73 to 65. Retaining the original definition enables reproducible replay. If the original observation was actually wrong, retain a correction linked to it, identify who approved it, and rebuild affected snapshots. A conflicting observation requires a resolution rule before it can contribute to a published total.

A small team can ship a versioned mapping with its consumer, as the lab does. This is inexpensive and permits offline replay, but each new definition requires deploying a reader that recognizes it. Several independently deployed producers may justify a shared registry and locally cached immutable definitions. That adds a dependency and an owner. Cache by version and SKU, and hold unfamiliar observations for later replay on a cache miss. For high-volume reads, materializing normalized quantities avoids repeated joins at the cost of storage and selective recomputation after corrections.

## Diagnose production discrepancies

If the total drops without a shipment, compare source counts and definition versions before looking for lost records. If a site disappears, check its reporting roster and watermark before treating its quantity as zero. If totals double after a replay, inspect whether the aggregation is appending snapshots or adding redelivered records. Reconcile at the observation grain before comparing the grand totals. Two offsetting errors can produce a convincing grand total.

Record which input records, mapping versions and transformation run produced each publication. The [W3C provenance model](https://www.w3.org/TR/prov-dm/) provides vocabulary for entities, activities and responsible agents. Grant mapping changes to designated stewards and audit them. Restrict detailed site-level records to authorized roles. Track unknown definitions, conflicts and incomplete snapshots by source, along with age of the last complete publication. These measurements help an operator identify who can repair the problem.

## Lab and knowledge checks

Run the [snapshot lab](../labs/chapter-003/README.md). Predict the result when South sends a duplicate and when South sends no observation. One preserves the evidence already available. The other leaves the scope incomplete.

1. **A renamed field passes the schema check. Can its consumers upgrade safely?** Compare its grain, unit, scope and null rules against the old definition. A rename may be harmless to the meaning while still breaking a reader that expects the old field name.
2. **Both sites report at 09:00 local time. Can we report their sum at 09:00 UTC?** Establish each instant from its date, zone and offset. If the instants differ, obtain aligned observations or explicitly define a different measure such as each site’s local opening stock.
3. **How should a correction of North from four cases to five affect the total?** Under case-v1 the corrected result is 85. Preserve the earlier 73 as a traceable publication, reconcile the 12-item difference and identify downstream consumers needing the revision.

## Sources and validation

The two W3C references above are Recommendations for Data Cube (2014) and PROV-DM (2013), consulted December 3, 2026. The lab implements the inventory example in Python. It requires no RDF implementation. The [validation record](../labs/chapter-003/VALIDATION.txt) documents execution, failure cases and remaining review.
