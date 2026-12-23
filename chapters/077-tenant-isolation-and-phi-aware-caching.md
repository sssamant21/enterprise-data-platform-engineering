# Chapter 077 — Tenant isolation and PHI-aware caching

Two organizations use the same portal. Each calls its blank intake template form 7. North expects a blue form and South expects a green one. A worker moves from North to South while a request for the blue form is still loading. Which copy may the portal store, and which response may it return?

## Learning objectives

Allow 40 minutes. Review [cache keys](073-cache-keys-ttl-and-eviction.md), [invalidation](075-event-driven-invalidation-and-versioning.md) and [failure protection](076-cache-stampede-and-failure-protection.md). You will classify cacheable content, trace authorization through hits and misses, and test how a portal responds to a permission change during a load.

## Start with the information boundary

Protected health information (PHI) is a term in the US HIPAA framework covering individually identifiable health information within the rule’s scope. Electronic PHI is commonly abbreviated ePHI. HHS describes access and audit controls among the Security Rule’s technical safeguards. Whether a particular organization and data flow fall within that framework depends on their circumstances.

A cache creates another place where information can be read, copied and retained. Consider the complete representation. A blank template may contain generic instructions. A rendered page can combine the same instructions with a person’s answers, appointment details and a worker’s permissions. Even a key, a search suggestion or a count can reveal an association when linked to other records. Replacing a name with an opaque identifier alone does not establish de-identification under HIPAA.

The example portal makes a conservative engineering choice. It admits only approved, unpopulated templates into its application cache. It bypasses that cache for person-specific responses. The lab represents restricted content with a constant synthetic string and creates no health records.

| Resource | Reuse boundary | Decision in this design |
|---|---|---|
| Reviewed blank template | One tenant and policy generation | Cache the approved template after authorization |
| Rendered, person-specific page | Current authorized request | Assemble on demand and bypass shared storage |
| Access decision | Current worker, resource and purpose | Resolve through the policy service on every request |
| Operational counters | Fixed categories such as hit or bypass | Exclude raw keys, worker identifiers and response bodies |

If a template itself reveals a sensitive association or contains personalized defaults, remove it from the allowlist until the owner can establish a safe reuse boundary. A small performance gain rarely justifies guessing which fields are safe to share.

## Trace the request through every copy

1. **Authenticate and authorize.** Resolve the active organization and permitted operation from trusted context. For a person-specific request, verify access to that individual resource and the requested purpose. The lab models only tenant and resource-class permission.
2. **Classify before lookup.** Send restricted responses directly through the authorized source path. Apply the same decision to background loaders, shared pending requests and negative entries. A cached absence can also reveal what a previous caller could see.
3. **Construct a scoped key.** The fixture uses tenant, policy epoch, resource kind and local ID. An epoch is a version of the applicable policy. Advance it when a change alters which representation a group may share. If two authorized roles see different fields, use separately approved representations or bypass sharing.
4. **Check the source boundary.** A miss must fetch using the authorized tenant and resource together. For a long-running load, revalidate the grant before publication and return. Reject a result captured under a superseded grant.
5. **Control downstream storage.** The example portal requests Cache-Control: no-store on its HTTP responses. RFC 9111 defines this directive for HTTP caches. Application dictionaries, tracing systems, crash dumps and exports require separate controls.

A policy epoch changes which entries are reachable. Old bytes can remain in memory, replicas and snapshots. Apply the data owner’s retention and disposal procedures independently. Authorization on every request also protects against a revoked worker attempting to reuse an otherwise valid group entry.

## Worked example — one identifier, two tenants

Assume two synthetic workers, one grant per worker and one approved form per tenant. Both grants start at epoch 1. The cache begins empty.

| Request | Resolved scope | Outcome |
|---|---|---|
| Worker 1 reads form 7 | North, epoch 1 | Load blue form |
| Worker 1 reads again | North, epoch 1 | Hit blue form |
| Worker 2 reads form 7 | South, epoch 1 | Load green form |
| Worker 2 reads again | South, epoch 1 | Hit green form |

Four authorized reads yield two source loads and two hits. A cache keyed only by form number could report three hits while returning the wrong organization’s form. Measure correctness by the authorized result for each request before interpreting hit rate.

Now start a fresh North load and change Worker 1’s grant to South at epoch 2 before the source returns. The second authorization resolves a different grant. The service rejects the pending response and publishes nothing. A fresh request loads the green form. In a distributed implementation, define the point at which authorization must hold. A second check still leaves a race if a grant can change between that check and publication. Use coordinated policy versions and conditional publication where the contract requires that stronger guarantee.

## Choose the isolation boundary

A shared cache with tenant-scoped keys uses capacity efficiently. A service identity with broad access can still cross those namespaces if the application constructs an incorrect key. Restrict cache commands and accessible key patterns where the backend supports them. Keep administrative access separate from ordinary service reads. Use encrypted transport and apply access controls to replicas, backups and diagnostic tools.

A dedicated cache per tenant can separate credentials, memory pressure and maintenance windows. It adds idle capacity, monitoring and recovery work. For example, 40 dedicated instances reserving 256 MiB each require 10 GiB of reserved capacity before replicas. Choose that boundary when the isolation requirement and operating model justify the cost. A shared gateway, process-local cache or response log can still mix tenants upstream of dedicated instances.

## Hands-on lab — revoke a warm grant

Run `python labs/chapter-077/lab.py` from the repository root using Python 3.13.15 as tested. The [lab](../labs/chapter-077/lab.py) uses only the standard library. Each test creates new in-memory grants, templates and counters. No service, credentials or persistent cleanup are required. Expect six passing tests.

- **Same local ID.** Verify that each worker gets the correct form twice. Inspect the two loads and two hits.
- **Revoked grant.** Warm North’s entry and remove the synthetic grant. The next request raises PermissionError before incrementing the hit counter.
- **Policy outage.** Make authorization unavailable while the value is warm. The request fails closed. After policy recovery the authorized worker can read again.
- **Mid-load change.** The after-load callback changes the tenant before publication. Verify the empty cache after rejection and the correct result on retry.
- **Restricted bypass.** Read the restricted placeholder twice. Both responses carry the no-store marker. The cache stays empty and the only counter is bypass with value two.
- **Cache outage.** With authorization available, bypass the unavailable cache and retrieve the approved template. Recovery causes a fresh load because the fallback did not populate the cache.

The fixture passes a worker label directly to a synthetic grant directory. A real service must obtain identity from a verified session. The returned directive is a string in this exercise. Verify actual HTTP headers at the application, gateway and browser boundaries in a deployment test.

## Production operations and troubleshooting

The data owner approves cacheable representations. The identity team owns revocation propagation. The platform team measures cache health and source capacity. Keep access audit records in a protected audit system with appropriate identifiers and retention. Aggregate cache counters alone cannot reconstruct who accessed a resource.

| Symptom | Investigation and response |
|---|---|
| Wrong organization’s template appears | Suspend the affected reuse path. Preserve restricted audit evidence and inspect pending loads, response caches and key construction. Follow the incident response process. |
| Revoked worker still sees content | Trace policy propagation, stale fallback and downstream copies. Verify denial with both warm and cold entries. |
| Cache outage saturates the source | Bound authorized fallback traffic and shed excess work. Preserve the policy check even under pressure. |
| Policy service fails during a load | Discard the pending result and return an unavailable response under the portal contract. Reauthorize on retry. |

## Exercises and worked answers

1. **Can a five-second TTL guarantee immediate revocation?** A valid entry can outlive the grant. Check current authorization before reuse and define how revocation reaches every serving path.
2. **Can two roles share a tenant key if one sees additional fields?** Only the common approved representation can be shared safely. Assemble role-specific fields after authorization or use separate scopes.
3. **Why can a cache outage allow fallback while a policy outage prevents it?** The source can still supply an authorized template when the cache fails. Without a current grant, this portal cannot establish permission to return the content.

## Sources and validation

Consulted 2026-12-23 UTC. HHS describes [Security Rule safeguards](https://www.hhs.gov/hipaa/for-professionals/security/laws-regulations/index.html) and [de-identification of health information](https://www.hhs.gov/hipaa/for-professionals/special-topics/de-identification/). See also [RFC 9111 §5.2.2.5](https://www.rfc-editor.org/rfc/rfc9111.html#section-5.2.2.5) and [Redis access control lists](https://redis.io/docs/latest/operate/oss_and_stack/management/security/acl/).

The [validation record](../labs/chapter-077/VALIDATION.txt) covers synthetic policy behavior. Production authentication, HTTP cache enforcement, live Redis, distributed revocation and compliance assessment remain outside the lab. Independent technical review and publication approval are pending.
