# Chapter 014 — Entities, identifiers and master data

On July 2, a late shipment record arrives carrying dispatch destination `007`. The shipment left on June 30. Yesterday the dispatcher reassigned that code from the west depot to the new east depot. Billing also uses `007`, for an entirely different facility. Which depot gets the shipment in the monthly report?

**Preparation.** Read [Chapter 013](013-data-sensitivity-and-criticality.md). Allow 35 minutes including the Python lab. By the end you can define the entity behind a key, scope an identifier to its issuer, and resolve historical aliases without silently moving transactions between entities.

## Decide what stays the same

An **entity** is something the business needs to recognize across observations. Define its grain and continuity rule before choosing an identifier. Here a facility means one physical operating site. Renaming the west depot leaves its facility identity intact. Opening a second depot creates another entity. If the business also tracks the operating company, model a company and its relationship to each facility. One company can run multiple depots, and the operator of a depot can change.

An **identifier** is a value assigned within a namespace. A natural or business key has meaning in an existing workflow, such as a dispatch code. An enterprise surrogate is issued for the platform’s own identification purpose. It can remain stable through renames and code changes. An identifier format supplies neither a business definition nor evidence that two independently registered records describe the same facility. For example, UUIDs provide standardized 128-bit identifiers, while a GS1 Global Location Number is specifically assigned within rules for identifying parties and locations. Establish which kind of entity an external key denotes before accepting it. [RFC 9562](https://www.rfc-editor.org/rfc/rfc9562) · [GS1 Global Location Number](https://www.gs1.org/standards/id-keys/gln)

**Master data** describes shared entities such as facilities, suppliers or products. A shipment is a transaction involving a facility. A controlled list of country codes is reference data used to describe facilities. Each needs a different update path. A new shipment should reference an established facility or enter a resolution queue. Creating a new facility on every unfamiliar spelling would turn data-entry variation into extra sites.

## Resolve a key in its original context

A crosswalk maps source identities to enterprise identities. This fixture treats codes as exact strings. Its validity intervals include the start date and exclude the end date. The relevant date is the shipment’s business date under the dispatch contract.

| Issuer and code | Effective dates | Enterprise facility |
|---|---|---|
| dispatch / 007 | January 1 through June 30 | F-A |
| dispatch / 007 | July 1 onward | F-B |
| billing / 007 | January 1 onward | F-C |
| carrier / W9 | January 1 onward | F-A |

For 2026, ten cartons shipped to dispatch/007 on June 30 belong to F-A, even if the event arrives on July 2. Six cartons shipped to dispatch/007 on July 1 belong to F-B. A join to the current mapping would assign all 16 cartons to F-B. The enterprise total would still balance. Reconcile totals by facility and effective date to reveal the misallocation.

The same entity can have several aliases, and the same literal can be issued by different systems. At any business instant, the example permits at most one facility per issuer and code. Reject overlapping assignments before publishing a crosswalk revision. A gap means unresolved for that date. Preserve the original string, including leading zeros, unless the issuer explicitly defines a canonicalization rule. If a source key identifies a region containing several depots, model that relationship explicitly instead of selecting an arbitrary depot.

## Operate a master-data service

A registry can maintain enterprise identities and mappings while local systems continue to author their records. This supports incremental adoption but requires clear authority over each shared attribute. A centrally authored facility directory can simplify onboarding and validation when workflows already depend on it. It also makes availability of registration a business dependency. Choose based on who can establish identity, who can correct a fact and which operations must continue offline.

Assign stewardship by attribute. Facilities management may attest physical address, dispatch may own operating hours and finance may own billing relationships. A consolidated record should preserve source, effective date, verification status and conflict rules. Choosing the latest arriving value for every attribute would let a late stale export overwrite a verified correction. Preserve the evidence that justified each recorded match.

When two records appear to describe one site, compare issuer evidence, address history and the entity definition. A shared address alone could identify a campus with several facilities. Route ambiguous cases to a steward and keep them unresolved while evidence is collected. For an approved merge, preserve prior IDs and record the decision, effective period and affected consumers. A mistaken merge needs a reversible correction, downstream replay and a way to identify reports produced using the earlier mapping. For reproducible reporting store the raw source key, event date, resolved enterprise ID and crosswalk revision. Effective dates answer “which site applied then?” A recorded publication revision answers “which mapping did we know when this report ran?”

## Production checks

| Symptom | Check | Response |
|---|---|---|
| Unknown keys spike after a supplier feed change | Issuer namespace, leading zeros, code type and timestamp conventions | Retain unresolved shipments and the raw keys. Repair the contract or mapping and replay. |
| One shipment joins twice | Overlapping validity intervals or a join missing the issuer predicate | Block the mapping release, repair ambiguous intervals, and reconcile per-entity quantities. |
| Historical totals move after a directory refresh | Use of current lookups, backdated corrections and crosswalk revision | Reproduce the earlier result and decide with the owner whether a restatement is warranted. |

Limit mapping publication to authorized stewards and audit changes with before-and-after revisions. Crosswalks can link records across audiences, so scope read access and exports to the intended use. Publish complete validated revisions atomically; consumers can pin one revision for a batch. Keep the last approved revision available and surface its age when publication stalls. Index by issuer, code and effective date. Measure unresolved volume, age of the review queue, false matches found in samples and affected downstream volume. Those measures help decide where automation is worth the cost of manual correction.

## Lab and worked questions

Run the [facility crosswalk lab](../labs/chapter-014/README.md). Predict the facility for each side of midnight on July 1, then see how the answer changes when only the issuer changes. The model uses whole business dates and a single mapping publication.

1. **Can one enterprise UUID per source record solve duplicate registration?** It gives each record an identifier. Determining whether two records represent one entity requires evidence and a match decision.
2. **A new mapping leaves June 30 uncovered. Should a June 30 event use July’s assignment?** Preserve it as unresolved and ask the issuer to confirm coverage. A forward lookup could silently reroute the shipment.
3. **A steward corrects a June assignment in August. How can the team reproduce both report versions?** Retain the June effective dates and both mapping publications. Recompute using the selected publication and disclose the restatement.

The sources above were consulted December 5, 2026. The [validation record](../labs/chapter-014/VALIDATION.txt) describes executed checks and production controls outside the fixture.
