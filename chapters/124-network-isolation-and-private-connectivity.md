# Chapter 124 — Network isolation and private connectivity

**Draft · 50 minutes including the lab**  
[Chapter 123](123-encryption-and-key-management.md) · [Master outline](../MASTER-TOC.md) · [Progress](../PROGRESS.md)

A carrier moves its report workers into two availability zones. Each zone has a private endpoint for the report store. During maintenance on a shared DNS resolver, both groups of workers stop opening new connections. The network diagram showed two paths. Why did one maintenance window interrupt both?

The answer lies in the dependencies behind each line on the diagram. This chapter follows a single authorized report read from the worker to the storage service and builds an offline review of the evidence needed before a rollout.

## Learning objectives

Distinguish private reachability from service authorization, document an intended network flow, identify shared dependencies in a redundant design and decide when the evidence supports a deployment change.

You need the identity and encryption concepts from Chapters 122–123, basic DNS terminology and Python. The exercise uses invented labels and makes no network requests.

## Define the permitted flow

**Network isolation** limits which workloads can communicate with which services. **Private connectivity** provides a path through a private network or provider-managed connection. A **private endpoint** represents a particular service within the consumer's network. The exact routing, addressing and access controls depend on the provider and service.

Start with a business operation. An export worker needs to read the approved report for its assigned carrier and release. It has no business reason to administer the storage service. Give the flow a named owner, an intended destination and an explicit failure policy.

| Question | Parcel report example | Evidence owner |
|---|---|---|
| Who initiates the connection? | Export workload in the east or west zone | Application team |
| Which destination is approved? | Regional report store through the assigned private endpoint | Network team |
| What must the client verify? | The expected service identity over TLS | Client platform team |
| Which operation is allowed? | Read one authorized tenant release | Data owner |
| What happens if a required dependency fails? | Hold affected work and retain its deadline | Operations team |

A worker can reach a service and still lack permission to read a report. A valid permission can coexist with an unavailable path. [NIST SP 800-207](https://csrc.nist.gov/pubs/sp/800/207/final) explains why network location alone cannot establish trust. Keep the two decisions distinct in instrumentation and incident reports.

## Trace a read through the architecture

```text
East worker → east resolver → approved service name binding
East worker → east endpoint ─┐
                             ├→ report service → resource policy → report
West worker → west endpoint ─┘
West worker → west resolver → approved service name binding
```

The resolver supplies an address to the worker. Report bytes travel over the service connection. A cached answer or an existing connection can keep some requests working through a resolver interruption. Observe new connections separately from reused ones when evaluating availability.

1. **Resolve the intended name.** The service owner publishes a supported name. The network team records which private endpoints that name should select from each workload environment. A central forwarding service can be a common dependency even when local resolvers have distinct names.
2. **Constrain reachability.** Document the permitted source, destination, transport and purpose. Keep application traffic separate from administrative access. Account for supporting services such as identity, key management and telemetry, each with its own approved path.
3. **Verify the peer.** Use the client's supported TLS configuration and expected service identity. [RFC 9525](https://www.rfc-editor.org/rfc/rfc9525.html) explains how the client matches its reference identity to the identity presented by the service. A private address does not identify the application at the other end.
4. **Authorize the operation.** Check the workload's current grant and resource scope. A successful read of one report establishes no entitlement to another tenant's records.
5. **Record the outcome.** Correlate the release, policy decision and delivery result using restricted references. Avoid putting report contents, credentials or customer identifiers into network diagnostics.

### Provider behavior and design choices

For an AWS interface VPC endpoint, [AWS PrivateLink documentation](https://docs.aws.amazon.com/vpc/latest/privatelink/privatelink-access-aws-services.html) describes how private DNS can keep the usual service hostname while resolving to private endpoint interfaces. Where a service supports an [endpoint policy](https://docs.aws.amazon.com/vpc/latest/privatelink/vpc-endpoints-access.html), that policy complements identity and resource policies. Review each separately.

[Azure Private Endpoint documentation](https://learn.microsoft.com/en-us/azure/private-link/private-endpoint-overview) explains that private endpoint creation does not necessarily restrict the service's public network access. Track the public access setting as a separate decision. The exercise requires evidence that public access is disabled for the report store. This is a local requirement for the synthetic service.

| Approach | Good fit | Trade-off to evaluate |
|---|---|---|
| Service-specific private endpoint | A small set of supported managed services | Endpoint placement, DNS ownership and per-service cost |
| Routed private network connection | Several approved services across enterprise networks | Route coordination, address planning and the scope of reachable destinations |
| Shared connectivity hub | Many teams need centrally operated connectivity | Shared failure domains, inspection capacity and change coordination |

A hub can reduce duplicated infrastructure. If both zones depend on one hub, budget for its failure and maintenance. If a regional service is itself unavailable, adding another local endpoint cannot restore that service.

## Worked example — decide whether to proceed

The fictional release board requires evidence from two zones. East uses store-e and west uses store-w. Each zone must have the expected endpoint, an approved private DNS binding, a ready route, a verified service identity and a current access decision. Evidence may be at most 15 minutes old. The board also requires distinct declared resolver dependencies and confirmation that the store's public access is disabled.

| Review state | Meaning | Operational response |
|---|---|---|
| ready | Both eligible zones have different declared resolver dependencies and the public setting is confirmed. | Continue to the remaining deployment checks. |
| degraded | One eligible path remains, or both rely on the same resolver. | Defer the change and review redundancy. |
| hold | No path qualifies or the public setting is unconfirmed. | Stop the rollout and obtain current evidence. |

These outcomes govern change readiness. They never authorize a data read. A 15-minute review window is an illustrative evidence policy. The actual service must evaluate current permissions for each operation.

At 10:00 the east evidence was collected at 09:45 and the west evidence at 09:56. Both qualify. At 10:01 the east evidence is 16 minutes old. The review moves to degraded even if the network has continued working normally. This distinction lets the operator ask for fresh evidence before diagnosing a service outage.

## Hands-on lab — evaluate a synthetic inventory

Use the tested Python 3.13.15 interpreter and the [standard-library lab](../labs/chapter-124/lab.py). From the repository root run

```console
python -B labs/chapter-124/lab.py
```

Expect the version line followed by these decisions and eight passing tests.

```text
baseline ready
shared resolver degraded
unknown public policy hold
```

1. Read the Path records. The endpoint and resolver fields are symbolic labels. The four Boolean fields represent evidence supplied by trusted reviewers. The program never resolves names or opens connections.
2. Follow review through test_freshness. Evidence at exactly 15 minutes qualifies. A stale record leaves only the other zone eligible.
3. Compare test_shared_resolver with test_public_policy. The first preserves an eligible path with a known shared dependency. The second lacks a mandatory policy confirmation. The two outcomes call for different owners.
4. Inspect test_recovery. The synthetic inventory progresses from no usable evidence to one eligible zone and finally two. Each decision is recalculated from the supplied inventory.
5. Reconcile test_matrix. Four Boolean checks per zone plus one public-access flag yield 2⁹ = 512 combinations. With the public setting confirmed, exactly one combination passes all eight path checks. Exactly one zone qualifies in 2 × 15 = 30 combinations. The remaining 481 yield hold.

Each combination has equal weight in the test. These counts measure logic coverage and say nothing about real failure probabilities. The program exits with no external state or files to clean up.

## Production reliability, ownership and cost

Map resolver forwarding, routing, endpoint placement, identity services and regional dependencies to their actual operating teams. Two labels might point to a single upstream service. A release review should examine the dependency map and results from approved continuity exercises. The lab cannot establish physical independence.

Suppose the service receives 120 report requests per second, normally split evenly. Each zone can serve 90 requests per second within its latency target. One surviving zone falls short by 30 requests per second. A five-minute interruption adds 9,000 queued requests. When both zones recover, the combined spare capacity is 60 requests per second. Draining takes another 150 seconds if demand stays constant and all work remains eligible.

Decide which requests can wait, recheck expired grants and bound retry traffic. Never silently redirect a private-only workflow to an unapproved path. Compare the cost of additional endpoint hours, traffic processing, inter-zone transfer and redundant DNS infrastructure with the cost of missing delivery deadlines. Use measured traffic volume and the applicable provider rates.

| Observation | Evidence to review | Response |
|---|---|---|
| New connections fail while existing sessions continue | Resolver availability and recent binding changes | Engage the DNS owner and refresh the evidence after recovery. |
| Both zones report the same outage | Common forwarding, hub and regional service dependencies | Coordinate recovery with the shared dependency owner. |
| Transport succeeds but report access is denied | Workload identity, tenant grant and resource policy | Route the decision to the data owner without expanding network access. |
| Deployment remains degraded after repair | Evidence timestamps and declared resolver dependencies | Reconcile the inventory and obtain current validation results. |

## Exercises and worked answers

1. **Both zones have current evidence but the public access setting is unknown. What should the board do?** Hold the change. The required service policy has no current confirmation.
2. **How much additional capacity must each zone provide to absorb the entire steady load?** Each needs at least 30 more requests per second to reach 120. Add a separately justified margin if the service must also drain queued work during a single-zone outage.
3. **Two local DNS teams use different resolver labels but share a central forwarding service. What evidence is missing?** Record the common upstream dependency and its continuity arrangements. Distinct labels alone cannot establish independent operation.

**Knowledge check.** Can a ready result replace the application's authorization check? The result describes deployment evidence. Only a current access decision can establish whether a given worker may read a particular report.

## Validation and references

[Execution evidence](../labs/chapter-124/VALIDATION.txt) records the offline run. NIST SP 800-207, RFC 9525 and the linked AWS and Azure documentation were consulted on 2026-12-31 UTC. The lab validates only the review logic. Live DNS, routing, TLS, provider controls, failover capacity and independent technical review remain unverified.

Next — Chapter 125, Sensitive data classification and minimization.
