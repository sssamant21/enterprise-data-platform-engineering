# Chapter 101 — API and data access service design

Support asks what invoice line 01 is worth today. Finance asks what the same line showed on the original report. A third caller works for a different tenant that also has a line 01. All three requests can succeed and return different amounts. A useful API makes the reason visible without requiring any caller to know how the archive is stored.

## Learning objectives

- Define a read contract that identifies the resource, release, units and caller scope.
- Separate API evolution from revisions to the underlying data.
- Distinguish a missing line from a temporarily unavailable release.
- Test a service boundary with synthetic identities and an in-process HTTP application.

Allow 45 minutes. Review the publication receipts in [Chapter 100](100-end-to-end-lifecycle-lab.md). The lab uses Python 3.13.15 and its standard library.

## Begin with the caller’s decision

An application programming interface (API) specifies how a caller requests an operation and interprets the result. A data access service implements that contract. It resolves identity and release, enforces policy, requests the minimum required data and translates the outcome into a stable response.

For this exercise an invoice line is unique within a tenant and a release. The tenant comes from authenticated server context. The caller selects a release and a two-digit line code. The amount is an integer number of US cents. A zero amount is a valid observation. An absent line has no amount.

| Caller | Authorized data | Request | Expected amount |
|---|---|---|---:|
| Finance | Tenant A, releases 1 and 2 | Original release, line 01 | 2,000 cents |
| Support | Tenant A, release 2 | Current release, line 01 | 2,300 cents |
| Branch analyst | Tenant B, release 1 | Current release, line 01 | 900 cents |

The word *current* means the latest approved release for that tenant. It does not guarantee that every upstream change has arrived. If consumers need a freshness guarantee, include the source cutoff and publication time in the contract and define how stale data is handled.

## Design the resource

Use a read operation with two forms of the same path.

```http
GET /v1/releases/current/lines/01 HTTP/1.1
Host: reports.example
```

```http
GET /v1/releases/1/lines/01 HTTP/1.1
Host: reports.example
```

The first path segment identifies the API contract version. The release segment identifies a dataset revision. Correcting an invoice changes the release. Changing the meaning of the amount field can require a new contract version.

For finance, the first request currently returns this representation.

```json
{"release":2,"line":"01","cents":2300,"currency":"USD"}
```

Keep the code as a string so the leading zero survives. Include the resolved release even when the caller supplied an explicit number. Allow clients to verify it against their request. The response excludes the storage key, database schema, internal approval notes and fields belonging to other consumers.

A client building a two-line report should request the first line at current, capture the returned revision and request the second line at that revision. A retry against current can legitimately return different data after publication. A retry against a pinned release should preserve the selected data while that release remains available and authorized.

## Trace the request through the service

```text
Authenticated request
        |
        v
Resolve tenant and allowed releases
        |
Validate route and resolve current once
        |
Authorize selected revision and line scope
        |
Read by (tenant, revision, line)
        |
Return approved fields or a documented problem
```

The lab gives each principal access to every line in each permitted release for one tenant. A real organization may need finer controls by account, region or purpose. Apply those restrictions in the data access path before returning values. An identity provider establishes who is calling. The application still owns the decision about which records the caller can read.

Resolve the current pointer once per operation. Pass the concrete tenant and revision through every downstream call. If the selected archive is temporarily unavailable, preserve that outcome. Substituting a different revision could silently change a financial result.

### Choose a service boundary

| Access pattern | Appropriate interface | Trade-off |
|---|---|---|
| One line needed during a support call | Synchronous resource lookup | Tight latency budget and per-call overhead |
| Thousands of lines for a close | Bounded export job pinned to a release | Completion tracking and result expiry |
| Repeated dashboard aggregates | Curated summary endpoint | Refresh lag and additional computation |
| Exploratory work by governed internal analysts | Approved analytical views | Consumers depend more directly on the analytical schema |

A service adds operational cost. For one trusted analytical team with stable views and adequate database controls, a new network service may add little value. For many applications with different storage lifecycles and access rules, a shared contract can centralize decisions that would otherwise drift across clients.

## Make failures actionable

The fixture uses the following HTTP policy. Other services can make different disclosure choices. Document them consistently.

| Status | Meaning here | Caller action |
|---|---|---|
| 200 | Requested line is available | Verify release and units |
| 400 | Unsupported query parameters | Correct the request |
| 403 | No grant in the application’s principal map | Resolve access with the service owner |
| 404 | Unknown route, unavailable-to-caller revision or missing line | Do not infer that a restricted record exists |
| 405 | Unsupported method on a recognized path | Inspect the Allow header |
| 503 | Authorized release temporarily cannot be read | Respect Retry-After within the caller’s deadline |

The fixture operates behind an assumed authentication boundary. The 403 case represents a missing application grant. A production authentication layer handling a 401 challenge must supply the applicable WWW-Authenticate header. The lab does not implement authentication.

For a temporary failure the service returns `application/problem+json` with a Retry-After value of five seconds.

```json
{"type":"about:blank","status":503,"title":"Service Unavailable"}
```

The response contains no amount. Treating a storage timeout as zero would turn an availability problem into a silent accounting error. The example uses Cache-Control with the no-store directive on both successes and failures. This directs HTTP caches to avoid storing the response. Authorization, transport protection and log handling require their own controls.

## Hands-on lab — run the contract in process

The [lab application](../labs/chapter-101/lab.py) implements the Python Web Server Gateway Interface (WSGI). A test client constructs a request environment and captures the response status, headers and JSON body without opening a listening socket.

From the repository root run the following commands.

```sh
python --version
python -B labs/chapter-101/lab.py
```

Expect four examples and nine passing tests.

| Example | Expected result |
|---|---|
| Finance reads current | 200, release 2, 2,300 cents |
| Finance reads release 1 | 200, release 1, 2,000 cents |
| Support requests release 1 | 404, no invoice fields |
| Selected storage is unavailable | 503, no invoice fields |

Inspect the tenant test. The branch principal receives 900 cents for code 01. Its request for 02 returns 404 even though tenant A has a line with that code. The history test checks that a restricted revision and an absent line have the same external response. The recovery test repeats an explicit revision request after a simulated outage.

Now model an operator temporarily directing new reads back to release 1. Run this experiment from the lab directory.

```sh
cd labs/chapter-101
python -B -c "import lab; a=lab.request()[2]; lab.HEAD['A']=1; print(a['release'],lab.request()[2]['release'],lab.request(selector=str(a['release']))[2]['cents'])"
```

Expect `2 1 2300`. The first call resolved release 2. After changing the in-memory pointer, the next current call selected release 1. A pinned read of the original selection still returned 2,300 cents. The experiment changes only the fixture in that Python process. Return with `cd ../..`. No server, files or remote resources require cleanup.

The fixture’s principal and outage fields are test inputs. In production, derive identity from trusted middleware, enforce request limits at the entry point and keep failure simulation outside the public interface. The dictionary backend models release selection without real storage latency or concurrent writes.

## Operate the contract

Suppose a support request has a 300 ms end-to-end budget. Reserve 40 ms for identity and policy checks, 30 ms for release resolution, 170 ms for storage and 60 ms for networking and response processing. These illustrative budgets total 300 ms. Pass the remaining deadline downstream and cancel abandoned reads where supported. A five-second retry delay exceeds this interactive budget. Surface the temporary failure and let a longer-lived workflow decide whether to retry.

At 200 reports per minute and 500 lines per report, one call per line generates 100,000 requests per minute before retries. A bounded export can amortize authorization and lookup overhead. Pin its release when the job begins and recheck access before delivering the result. Limit export size and concurrency to protect interactive readers.

The API owner maintains field definitions and compatibility tests. The data owner governs releases and freshness. The platform team monitors latency, saturation and dependency failures. Track status counts by route template, latency percentiles, response sizes and release resolution failures. Keep individual line codes, raw payloads and private identity details out of routine telemetry.

| Symptom | Evidence to inspect | Recovery |
|---|---|---|
| One report mixes two balances | Revision returned by each call | Repeat the report against one authorized revision |
| Missing-line responses rise after deployment | Route parsing, scope rules and source coverage | Compare known fixtures and roll back the faulty change |
| Temporary failures cause a traffic spike | Retry count and remaining deadline | Bound attempts and coordinate retry ownership |
| A prior release works for finance but fails for support | Current historical access grant | Verify the business decision before changing permissions |

## Exercises and worked answers

1. **Can a GET be safe to repeat and still return a different amount?** Yes. The current pointer can change between reads. Pin the revision when reproducibility matters.
2. **What should happen if the current release is outside the caller’s allowed set?** Apply the documented disclosure policy. The lab returns 404 and does not silently select an older release.
3. **Can a client interpret a missing cents field as zero?** No. Check the status and validate the successful representation. Only an explicit zero in a valid result represents a zero amount.

## Sources and validation

Consulted 2026-12-26. See [HTTP semantics, RFC 9110](https://www.rfc-editor.org/rfc/rfc9110.html), [HTTP caching, RFC 9111](https://www.rfc-editor.org/rfc/rfc9111.html), [Problem Details, RFC 9457](https://www.rfc-editor.org/rfc/rfc9457.html), [Python 3.13 WSGI reference utilities](https://docs.python.org/3.13/library/wsgiref.html) and [OWASP object-level authorization guidance](https://owasp.org/API-Security/editions/2023/en/0xa1-broken-object-level-authorization/).

The [validation record](../labs/chapter-101/VALIDATION.txt) covers the in-process contract and release-switch experiment. Live HTTP transport, authentication, backend integration, concurrency, performance and independent review remain unverified. Publication approval is pending. Chapter 102 addresses query routing and storage abstraction.
