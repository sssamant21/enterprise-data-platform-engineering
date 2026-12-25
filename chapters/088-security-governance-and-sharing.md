# Chapter 088 — Security, governance and sharing

A partner asks for the number of accounts in its monthly release. The source table contains client codes, subscription plans and account status. The partner needs two fields, the release identifier and a count. Which objects should its analysts be able to query, and what should happen at the instant the agreement expires?

## Learning objectives

- Translate a business approval into an enforceable data contract.
- Separate object access, tenant filtering, masking and output selection.
- Design a Snowflake share with a narrow, testable consumer interface.
- Verify expiry, revocation and recovery when policy inputs are missing.

Allow 45 minutes. Review [Chapter 087](087-authoritative-client-data-and-reconciliation.md) and basic SQL aggregation. The lab uses Python 3.13.15 and the standard library. All accounts and approvals are fictional.

## Define the decision before granting access

Reconciliation establishes whether a dataset represents its sources. Authorization decides who may use a particular representation of it. Governance assigns responsibility for that decision, records the conditions and specifies how it ends.

Suppose the partner agreement covers one tenant, one release and one fixed report. The report counts distinct registered accounts, including closed accounts. The source has one row per tenant and client code. The owner requires at least three accounts for this classroom example. The partner cannot choose filters or request a breakdown.

| Decision | Responsible party | Evidence |
|---|---|---|
| Which population and measure are covered? | Data owner | Approved definition and release manifest |
| Which consumer account may receive it? | Sharing administrator | Verified account identifier and tenant mapping |
| How long does access last? | Agreement owner | UTC start, exclusive end and revocation status |
| Which fields may cross the boundary? | Report owner | Versioned output schema and example result |
| Who verifies removal? | Independent reviewer | Recorded consumer-context check after withdrawal |

A threshold of three illustrates a policy branch. It provides no general anonymity guarantee. Even a single published count can be sensitive in a small population. Review related releases together, including what the recipient already knows. If the aggregate itself is inappropriate, withhold the product or redesign it with a privacy specialist.

## Design the provider boundary

```text
Restricted client snapshot ──> validate keys ──> totals by tenant and release
                                                          |
Approved account mappings ──> check scope and time ───────┤
                                                          v
                                               provider secure view
                                                          |
                                                   read-only share
                                                          |
                                               consumer reporting role
```

The provider computes disjoint tenant totals from an approved snapshot. The secure view selects the permitted tenant and release, applies the minimum population rule and projects only the two approved fields. Keep the mapping table and detailed source outside the share. A consumer with direct access to a broader table would no longer depend on the published view for its result.

**Object privileges** determine which objects a role can use. Inspect inherited grants and active secondary roles when reviewing effective access. Separate the roles that maintain the source, approve mappings and publish the report. A publisher should not be able to approve its own expansion of scope.

**Row access policies** can restrict which records are visible. **Dynamic masking** changes the representation of a column at query time. A masked client code still leaves a row in the result. If a partner needs only a count, omit the client code and every other detail column from its interface. Snowflake documents row access policies and dynamic masking as Enterprise Edition features or higher. Confirm edition and configuration before adopting either.

**Secure Data Sharing** makes shared objects read-only to the consumer. The consumer controls which of its own roles can query the imported database. A provider can use trusted account context, such as CURRENT_ACCOUNT() in Snowflake’s secure-view sharing example, to select an approved mapping. Verify the identifier format in the target environment. A partner-supplied tenant string cannot establish account identity.

The consumer account and the individual using that account are different principals. An account-level decision cannot establish who is sitting at a dashboard. Agree on consumer-side role administration and evidence requirements before granting access. Withdrawing the share cannot recall results already copied into another system.

### Choose a delivery pattern

| Pattern | Useful when | Operational cost or limitation |
|---|---|---|
| Separate secure view per agreement | Few consumers with materially different schemas | Each definition and grant needs review |
| Shared secure view with account mapping | Many consumers use one fixed contract | A mapping error can affect multiple recipients |
| Precomputed tenant totals behind a secure view | Repeated scans of detailed history are expensive | Refresh completeness and freshness require monitoring |
| No external publication | The approved purpose can be met internally | Provider staff must handle requests |

Precompute the measure when helpful. Evaluate the current authorization at read time. A cached report with yesterday’s approval embedded in it can outlive a revocation. Include the release and policy version in internal cache metadata and make withdrawal invalidate dependent access paths.

## Work through two approvals

The synthetic snapshot R7 contains three accounts for tenant A and two for tenant B. Both tenants use code 01. Account identity is the pair of tenant and code. Each partner has exactly one approval effective from hour 8 through the instant before hour 16, measured in UTC hours from a fixed origin.

| Request | Internal outcome | Released data |
|---|---|---|
| Partner A at hour 8 | Allowed | R7 and 3 accounts |
| Partner B at hour 8 | Suppressed | None |
| Partner A at hour 16 | Expired | None |
| Partner A with two active mappings | Ambiguous | None |
| Partner A with an R7 approval requesting R8 | Release mismatch | None |

Use the half-open interval `start <= now < end`. Adjacent agreements can meet at the boundary without overlapping. Check for exactly one active, unrevoked mapping before using it. If the approval store is unavailable, withhold the result and raise an internal availability incident. Substituting a zero count would misstate the population.

In a secure view the provider can return no rows for withheld reports. Keep detailed reasons in protected operational records. The lab prints internal outcomes to make the decision branches visible. A production consumer should receive only the response permitted by its contract.

## Hands-on lab — verify the release policy

Run the [offline policy model](../labs/chapter-088/lab.py) from the repository root.

```sh
python --version
python -B labs/chapter-088/lab.py
```

Expect the following three examples and nine passing tests.

```text
partner-a 8 ('allowed', {'release': 'R7', 'accounts': 3})
partner-b 8 ('suppressed', None)
partner-a 16 ('denied', None)
```

Read the decision function in order. It validates context availability, resolves a unique active approval, checks the release, restricts the population and checks its keys. Only then does it evaluate the threshold and construct the output.

1. Inspect the projection test. It compares the entire result dictionary. Adding an unapproved detail field would break the test even if the count remained three.
2. Inspect the duplicate test. A repeated B account would produce three physical rows but only two identities. The model reports invalid input and releases nothing. The upstream owner must repair the duplicate.
3. Follow the revocation test. A revoked approval produces no payload. A newly authorized interval permits a later request. The model does not perform administrative actions.
4. Give B a third distinct account in a new release. Run the same request first with the old approval, then with an R8 approval.

```sh
cd labs/chapter-088
python -B -c "import lab as m; s=('R8',m.ROWS+(('B','03','open',None),)); print(m.report('partner-b',9,snapshot=s)); print(m.report('partner-b',9,[m.replace(m.OTHER,release='R8')],s))"
```

The first result is denied. The second returns R8 and three accounts. Meeting the population threshold and receiving approval for the new version are independent conditions.

Return with `cd ../..`. The lab holds data in memory and creates no roles, grants, shares or persistent files. The supplied account, clock and release are trusted test inputs. In production, obtain identity and time from trusted execution context and bind release identifiers to immutable snapshots. The model cannot verify that a label still denotes the same contents.

## Operate and retire the share

Before rollout, compare the candidate schema with the approved field list. Test allowed, expired, unknown, ambiguous and revoked contexts in an isolated environment using synthetic data. Snowflake documents SIMULATED_DATA_SHARING_CONSUMER for testing secure views. Follow that check with an authorized consumer-side verification of imported privileges and visible results. A simulation alone cannot establish the recipient’s effective role grants.

Record the policy version, release, decision time, reviewer and outcome in restricted evidence. Keep identifiers and payloads out of broad alerts. Snowflake Access History, available with Enterprise Edition or higher, can help investigate object use. Check its coverage and latency for the environment. Keep the approval record separately because a query log cannot explain the business purpose.

| Symptom | Evidence to examine | Response |
|---|---|---|
| An expected report is absent | Approval window, consumer identifier, release and population check | Resolve the specific condition before restoring access |
| Counts rise after a refresh | Tenant-level unique keys and source cutoff | Hold the candidate and reconcile it against the approved snapshot |
| Policy data is unavailable | Mapping service health and last successful evaluation | Withhold results, restore the dependency and repeat the decision tests |
| A withdrawn report remains visible | Effective grants, downstream materializations and cached results | Suspend affected delivery, involve the consumer owner and verify each dependent path |

At expiry or early termination, close the relevant mapping and withdraw obsolete access grants under change control. Verify that new queries no longer return the retired product and unaffected agreements still work. Obtain the required disposition evidence for downstream copies. If a release must be rolled back, recheck the old release against today’s approvals before serving it.

Track time from revocation request to verified withdrawal, policy lookup errors, publication lag and compute per successful report. A high suppression rate can be correct for a small population. Investigate it separately from infrastructure failures. Budget for both secure-view execution and any precomputation needed to meet the latency target.

## Exercises and worked answers

1. **Why include closed accounts?** The approved measure counts registered accounts. Filtering to open accounts would change the contract and could alter suppression.
2. **Can an R7 approval follow a rolling latest-release view?** Only if the agreement explicitly permits that scope. The exercise binds approvals to one version, so R8 requires a new decision.
3. **What evidence closes a revocation incident?** Record the approved withdrawal, effective grant and mapping changes, a consumer-context check, verification of unaffected consumers and the agreed handling of existing copies.

## Sources and validation

Snowflake documentation consulted 2026-12-25. See [role inheritance and active roles](https://docs.snowflake.com/en/user-guide/security-access-control-overview), [row access policies](https://docs.snowflake.com/en/user-guide/security-row-intro), [dynamic masking](https://docs.snowflake.com/en/user-guide/security-column-ddm-intro), [Secure Data Sharing](https://docs.snowflake.com/en/user-guide/data-sharing-intro), [secure views for shared data](https://docs.snowflake.com/en/user-guide/data-sharing-secure-views) and [Access History](https://docs.snowflake.com/en/user-guide/access-history).

The [validation record](../labs/chapter-088/VALIDATION.txt) covers the synthetic decision model. Live Snowflake enforcement, consumer permissions, audit coverage, revocation timing and independent technical review remain unverified. Publication approval is pending. Chapter 089 examines retention, recovery and cost.
