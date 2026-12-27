# Chapter 109 — Semantic layers and data products

**Draft · 45 minutes including the lab**  
[Chapter 108](108-freshness-and-partial-failures.md) · [Master outline](../MASTER-TOC.md) · [Progress](../PROGRESS.md)

Two teams open the same order snapshot. Finance says 50% of orders are settled. Collections says 75%. The difference comes down to a single customer credit. Before anyone rebuilds the pipeline, ask each team what action it takes when an order has a negative balance.

## Learning objectives

You will translate a business question into a metric contract, calculate a rate across unequal groups, design a version migration and decide what a team must operate when it publishes a reusable data product.

Prerequisites include grouping, fractions, basic Python and the order, authorization and freshness concepts from Chapters 106–108.

## Start with the decision

Finance needs to identify orders whose balance has reached exactly zero. A credit still requires accounting attention. Collections needs to know which orders require no further payment from the customer. A credit qualifies under that definition. The two teams have legitimate reasons to count different orders.

A **semantic layer** maps business concepts to executable rules. It defines entities such as orders, dimensions such as sales channel, measures such as order count and metrics such as the fraction of orders with zero balance. It also determines which joins and groupings preserve meaning. A glossary explains a term to a reader. An executable definition lets a report and an API apply the same rule.

A **data product** gives a defined audience a supported way to use those results. For our retailer, the order team publishes a balance snapshot, a metric query interface, access rules, quality evidence and a change policy. Consumers need to know who handles a discrepancy, how old the results are and which revision they used.

### Write the contract before the query

| Decision | Order settlement product |
|---|---|
| Population | All orders in one approved tenant snapshot, including credits |
| Grain | One record per tenant and order ID within a release |
| Unit and sign | Integer USD cents. Positive means owed by the customer. Negative means credit. |
| Time | Balance at the release cutoff. Each query selects one snapshot. |
| Grouping | Original sales channel, exactly one of store or web per order |
| Denominator | Count of eligible orders after tenant and optional channel selection |
| Version 1.0.0 | Count balances equal to zero and divide by the denominator |
| Version 2.0.0 | Count balances less than or equal to zero and divide by the denominator |
| Empty population | Return both counts as zero and leave the rate undefined |
| Invalid input | Reject duplicate keys, mixed releases, unknown channels and invalid amounts |

In a catalog, use explicit display names such as **zero-balance share** and **no-payment-due share**. The lab versions a single interface to illustrate a breaking change. When the two questions remain useful indefinitely, publish separately named metrics so each can evolve independently.

## Worked example — why the totals disagree

Release r8 contains four synthetic orders for tenant A. Tenant B also uses order ID x. Its records stay outside A's population.

| Order | Channel | Balance in cents | Zero balance | No payment due |
|---|---|---:|---|---|
| x | store | 0 | yes | yes |
| y | web | 0 | yes | yes |
| z | web | 500 | no | no |
| w | web | −25 | no | yes |

Under version 1, the store rate is 1/1 and the web rate is 1/3. Averaging these two rates gives 2/3. That calculation assigns the same weight to a one-order store and a three-order website. It answers a question about the average channel. For the average across orders, combine the counts first.

**Zero-balance share = (1 + 1) / (1 + 3) = 50%.**

Version 2 adds order w to the numerator and leaves the denominator fixed. The result is 3/4, or 75%. The 25 percentage point increase equals the share of orders in credit. This gives the release team a precise check for the migration. For any nonempty population evaluated under both definitions, the difference must equal the number of negative balances divided by the order count.

A ratio is a non-additive measure. The [Kimball Group's guidance on additive facts](https://www.kimballgroup.com/data-warehouse-business-intelligence-resources/kimball-techniques/dimensional-modeling-techniques/additive-semi-additive-non-additive-fact/) recommends retaining components that can be summed before calculating the result. Here the counts add across disjoint channels within a release. Summing them across daily snapshots counts the same order repeatedly. To answer a month-end question, select the approved month-end snapshot. To answer a question about orders first settled during the month, model transitions and their dates.

## Architecture and alternatives

1. **Prepare the order facts.** Reconcile lines and payments at order grain as in Chapter 106. Enforce uniqueness before channel filtering. A duplicate assigned to two channels could otherwise pass each channel's local checks.
2. **Bind dimensions.** Keep the channel observed at sale. A current customer preference may change and would rewrite historical results. Require each dimension lookup to produce one applicable value per fact. [Microsoft's Power BI star schema guidance](https://learn.microsoft.com/en-us/power-bi/guidance/star-schema) describes the respective roles of fact and dimension tables.
3. **Resolve the request.** Verify the caller's grants, bind a tenant, resolve an explicit definition version and select an approved release. Reject unsupported dimensions. Apply authorized filters before grouping. Compute the two counts and divide once, rounding only for display.
4. **Deliver evidence with the value.** Include the counts, definition version, release, cutoff, filter scope and quality status when the caller is authorized to receive them. The service can then reproduce a result from a support ticket without collecting raw order details.
5. **Publish discovery metadata.** Describe the dataset, downloadable distributions and query service separately. [W3C DCAT 3](https://www.w3.org/TR/vocab-dcat-3/) provides vocabulary for these resources. Add the business owner, support route, contract and latest validation record to the catalog.

| Implementation | Where it fits | Cost to consider |
|---|---|---|
| Reviewed SQL view | A small team shares one warehouse | Each consumer still needs a consistent rule for ratios and filters. |
| Shared query service | Several tools need the same definitions and access checks | The service becomes a runtime dependency with latency and availability targets. |
| Materialized counts | Frequent queries use a small set of dimensions | Every additional dimension can multiply storage and refresh work. |
| Report-local calculation | An analyst is testing an unpublished hypothesis | Copying it into operational reports creates separate definitions to maintain. |

For a materialization estimate, 200 tenants × 2 channels × 365 daily releases gives 146,000 possible groups per definition. Adding 1,000 product categories raises the upper bound to 146 million. More importantly, a single order can contain several categories. Group counts would overlap. Resolve the attribution question before paying for a larger table.

## Hands-on lab — compare definitions on frozen data

Use Python 3.13.15, the tested version. The [lab](../labs/chapter-109/lab.py) uses the standard library and in-memory synthetic records. Run from the repository root.

```console
python --version
python -B labs/chapter-109/lab.py
```

Expect six results followed by eight passing tests.

```text
1.0.0 store Measure(hits=1, orders=1) 1
1.0.0 web Measure(hits=1, orders=3) 1/3
1.0.0 all Measure(hits=2, orders=4) 1/2
2.0.0 store Measure(hits=1, orders=1) 1
2.0.0 web Measure(hits=2, orders=3) 2/3
2.0.0 all Measure(hits=3, orders=4) 3/4
```

Trace the channel filter in query. Every in-scope order enters the uniqueness check before that filter. Then compare test_rollup with test_empty_vs_zero. Tenant B has one order with money owed and no web orders. Its overall rate is zero. Its web rate is undefined.

Finally, inspect test_change_equals_credit_share. The test varies x from −100 to 100 cents inclusive. Order w always contributes one credit. Only a negative x adds a second credit. The test checks the exact difference for all 201 inputs using rational arithmetic. The fixtures disappear on exit. No external services or cleanup commands are needed.

## Release and operate the product

Treat a change in business meaning as potentially breaking even if the response fields keep their types. This example adopts the major-version convention from [Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html) for its public contract. The definition version identifies the rule. The release ID identifies the data. Correcting an erroneous order can require a new release without changing the rule.

Run both definitions over the same approved releases. Compare denominators, explain every difference using credit counts and have each consumer choose the metric that fits its decision. Pin scheduled reports to their chosen version. Keep the previous definition available during the announced migration window. If results diverge unexpectedly, pause promotion and retain the validated version for existing consumers.

- **Ownership.** Finance approves the zero-balance definition. Collections approves the no-payment-due definition. The order team owns snapshot completeness, query reliability and incident response.
- **Access.** Authorize each request and restrict cached results by permitted scope, version, release and filters. A one-order group can reveal an individual outcome. Review whether the audience may see small groups and underlying counts before exposing drill-downs.
- **Reliability.** Apply Chapter 108's freshness rules. A missing release must not appear as an empty population. Track rejected snapshots, age, missing dimension matches and differences between stored counts and direct queries.
- **Cost.** Monitor bytes scanned, group counts and tail latency by query shape. Materialize frequent combinations after checking that their groups are disjoint and that the saved query work justifies refresh costs.

## Troubleshooting

| Symptom | First check | Corrective action |
|---|---|---|
| Dashboard shows 66.7% instead of 50% | Inspect the total row formula | Divide summed hits by summed orders. |
| Historical rates change after a profile edit | Check the channel lookup date | Restore the sale-time attribute and recompute affected releases. |
| Version difference exceeds credit share | Compare populations, filters and release IDs | Repeat with identical inputs and reconcile order identities. |
| A quiet channel displays 0% | Inspect the denominator | Preserve an undefined rate when the count is zero. |

## Exercises and worked answers

1. **A fifth order arrives with a 200-cent credit. What changes?** The zero-balance share becomes 2/5. The no-payment-due share becomes 4/5. The gap is two credits out of five orders.
2. **Can a tenant's monthly order count be obtained by adding daily open-order counts?** A persistent order contributes once per day. Count distinct order identities over the intended interval or use one closing snapshot, depending on the question.
3. **A report must reproduce last week's published percentage. Is the definition version sufficient?** Retrieve the original release, authorized population, filters and rounding convention as well. A revised snapshot can produce a different percentage under the same definition.

**Knowledge check.** Why preserve hits and orders if the API already returns the rate? The pair supports weighted rollups and distinguishes an empty population from a measured zero. A rounded percentage loses both properties.

## Validation and references

[Execution evidence](../labs/chapter-109/VALIDATION.txt) records local results. The primary references linked above were accessed on 2026-12-27. DCAT 3 and Semantic Versioning 2.0.0 inform design choices. The lab trusts the supplied tenant scope and snapshot coverage. Live warehouse, catalog, BI client, identity and performance validation remain pending, along with independent technical review.

Next — Chapter 110, Unified patient history retrieval lab.
