# Chapter 087 — Authoritative client data and reconciliation

The registry contains four client accounts. The reporting warehouse also contains four. Each tenant has two accounts in both systems. Yet one account is missing, another is unexpected and two have incorrect attributes. Only one expected account matches completely.

[Chapter 086](086-query-performance-and-optimization.md) compared two queries against the same input. Here we must first decide which inputs deserve to be treated as authoritative.

## Learning objectives

- Assign responsibility for client identity, account status and subscription plan.
- Establish a common reporting cutoff across independently updated systems.
- Detect missing, extra, duplicated and mismatched records without losing nulls.
- Separate a failed comparison from a release that cannot yet be compared.

Allow 50 minutes. Review SQL joins, composite keys and snapshot publication. The lab uses Python 3.13.15 and SQLite 3.50.4 through the standard library.

## Define authority at the field level

An **authoritative source** is the system whose approved value governs a specified decision. A **candidate** is a derived dataset awaiting verification. **Reconciliation** compares that candidate with an independently constructed expectation under documented rules.

Consider a subscription business. The registry manages client accounts. Billing assigns service plans. A reporting model combines them for monthly operations. The reporting model may receive a newer timestamp when a job retries, even though the underlying values are older. Using the latest warehouse write to resolve conflicts would give the retry process authority over the business decision.

| Decision | Authority | Contract for this exercise |
|---|---|---|
| Which accounts belong in the release? | Registry | Include open and closed accounts in the approved population |
| Which identity is this? | Registry | One row per tenant and client code, preserving leading zeros |
| Is the account open? | Registry | Use the status effective at the cutoff |
| Which plan applies? | Billing | Exactly one record per registered account, with an explicitly nullable plan |
| Is the candidate eligible? | Reporting owner | Require complete inputs and no unresolved differences |

A billing row with a null plan means the account has no assigned plan. A missing billing row means the loader cannot establish that fact. A blank string is a distinct value under this contract. Converting all three states to a common default would hide a source failure.

A client code is unique only within a tenant. If billing uses another identifier, introduce a mapping owned by the identity team. Validate that precisely one mapping is effective for each relevant record. Keep ambiguous matches out of the release. A shared display name is insufficient evidence to merge accounts.

## Establish the comparison boundary

Suppose the registry closes an account at 09:58 UTC. The warehouse receives the update at 10:07. A report labeled 10:00 could mean either the state effective at 10:00 or the state known to the warehouse at 10:00. The first interpretation may require a later correction. The second preserves the original observation.

For this example the release describes business state effective at a defined cutoff. The coordinator waits for each owner to attest that its export covers the cutoff. It records the immutable source versions, expected population, rule version and candidate build identifier under release R7. A subsequent correction creates a revised release with its own evidence.

```text
Registry snapshot ──┐
                    ├── scope and coverage checks ──> expected client rows
Billing snapshot ───┘                                         |
                                                              | compare by tenant and code
Warehouse candidate ──────────────────────────────────────────┘
                                     |
                           exception report and release decision
```

Build the expectation from approved source extracts. Reusing the candidate pipeline’s intermediate join could reproduce its defect on both sides. Maintain an independent population control as well. If both extracts silently omit the same tenant, matching records alone cannot establish completeness.

Snowflake Time Travel can read a supported table at a historical point using AT or BEFORE while the required history remains available. This can reproduce a warehouse observation. It cannot recover a business event that had not yet arrived or prove that several upstream exports were synchronized. Retain the release manifest and approved evidence for the required review period.

## Compare in the right order

1. **Check readiness.** Verify snapshot versions, coverage and expected population. Mark an incomplete release as blocked. A missing source file should not generate thousands of apparent account closures.
2. **Check identity.** Reject null keys, duplicates and invalid scope before joining. Two copies on one side and three on the other can create six matches. Snowflake standard tables do not enforce primary key or unique constraints. Run explicit uniqueness checks even when the schema declares a key.
3. **Build expected rows.** Check registry and billing coverage in both directions. Only then use an inner join to combine their fields. A premature inner join would silently discard clients with missing billing data.
4. **Compare the full key population.** A full outer join keeps expected-only and candidate-only rows. Check presence with a non-null key column. Compare nullable attributes with IS DISTINCT FROM, which treats two nulls as equal and one null versus a known value as different.
5. **Decide and record.** An exception places the candidate on hold. A clean comparison makes it eligible for the next release step. Neither outcome authorizes edits to the source systems.

Here is the core comparison after the coverage and uniqueness checks. The lab combines the flags into a single reason per key.

```sql
SELECT COALESCE(e.tenant,c.tenant) AS tenant,
       COALESCE(e.client,c.client) AS client,
       CASE WHEN e.client IS NULL THEN 'extra'
            WHEN c.client IS NULL THEN 'missing'
            WHEN e.status IS DISTINCT FROM c.status
              OR e.plan IS DISTINCT FROM c.plan THEN 'different'
            ELSE 'match' END AS outcome
FROM expected e FULL OUTER JOIN candidate c
  ON e.tenant = c.tenant AND e.client = c.client;
```

If the warehouse applies row access policies or masking, verify that the comparison role sees the intended population and representation on both sides. Comparing two masked values may establish only that the masks agree. Use an approved restricted process and expose aggregate results to broader audiences.

## Work through release R7

Both inputs have four rows. The comparison produces five distinct keys because only three are shared.

| Tenant and code | Expected status / plan | Candidate status / plan | Outcome |
|---|---|---|---|
| A 01 | open / plus | closed / plus | Status differs |
| A 02 | closed / null | closed / blank | Plan differs |
| B 01 | open / basic | open / basic | Match |
| B 03 | open / plus | Absent | Missing |
| B 04 | Absent | open / plus | Extra |

**Coverage** is three present expected keys divided by four expected keys, or 75%. **Complete agreement** is one fully matching key divided by four expected keys, or 25%. Report the one extra key separately. With unique inputs, four expected plus four candidate minus three shared equals five comparison rows. This identity helps detect mistakes in the exception report itself.

Status and plan can disagree on the same key. Count that key once for release eligibility and separately in each affected field’s diagnostic count. Adding field counts to missing and extra counts can otherwise overstate the number of affected clients.

## Hands-on lab — investigate an apparently balanced release

Run the [reconciliation exercise](../labs/chapter-087/lab.py) from the repository root.

```sh
python -c "import sys, sqlite3; print(sys.version, sqlite3.sqlite_version)"
python -B labs/chapter-087/lab.py
```

The program creates isolated in-memory databases. It prints the initial comparison with a **hold** decision, then a corrected synthetic fixture with four matches and an **eligible** decision. Expect nine passing tests.

- Follow the missing-authority test. A billing record disappears. The run stops before constructing the expected rows.
- Inspect the release test. Registry R7 and billing R6 cannot be compared under this contract. The lab checks supplied labels only. A real coordinator must verify what those labels cover.
- Follow the duplicate test. SQLite rejects a repeated composite key. The harness creates a new database for each comparison, so a failed load cannot contaminate a retry.

Now swap the billing plans for the two accounts with code 01 while keeping the original candidate unchanged.

```sh
cd labs/chapter-087
python -B -c "import lab as m; print(m.reconcile(m.GOOD,billing=[('A','01','basic'),m.BILLING[1],('B','01','plus'),m.BILLING[3]]))"
```

Both A 01 and B 01 show plan differences. The global number of basic and plus subscriptions remains unchanged. This experiment demonstrates why a plan histogram can pass even when assignments are wrong. The comparison alone cannot tell whether a swapped input was an approved billing correction or a faulty export. Inspect the source release evidence before rebuilding.

Return with `cd ../..`. Each connection closes after comparison. No external tables, accounts or files need cleanup.

## Production decisions and troubleshooting

A full comparison gives direct evidence for every key but reads both populations. For large daily releases, compare changed keys from **both** sides, including withdrawals and identity remaps. Run periodic full comparisons to detect silent omissions. A change feed from the candidate alone cannot identify a source account the candidate never received. When scope or normalization rules change, recheck all affected partitions.

Track elapsed time from cutoff to decision, input readiness, missing and extra counts, field disagreements and the age of the oldest unresolved exception. Compare compute consumption per million examined keys under the same coverage policy. A cheaper run that silently skips a tenant has reduced assurance.

| Symptom | First check | Response |
|---|---|---|
| All accounts for one tenant appear missing | Export inventory and role visibility | Block publication and verify scope before treating records as withdrawn |
| Plan differences spike after a loader change | Null, blank and whitespace handling | Replay a small approved fixture through the changed parser |
| One client appears under two codes | Effective identity mapping and merge history | Route ambiguity to the registry steward |
| Every check passes but users report old values | Business cutoff, release pointer and downstream cache | Trace the served release and refresh the affected projection |

Keep the last accepted release available with its cutoff displayed. If it exceeds the freshness limit for a decision, suspend that use. Preserve failed candidate evidence, correct the responsible process, rebuild in isolation and repeat every check before switching readers. Never infer a source deletion from an extra candidate row alone.

Limit raw exception access to designated stewards. Store release identifiers, rule versions, counts and reason codes in operational telemetry. Avoid placing client identifiers or raw before-and-after values in broad alerts. The lab displays invented codes for teaching.

## Exercises and worked answers

1. **Does an empty comparison prove agreement?** Only if an independently confirmed empty population is allowed. This lab blocks empty authority data because R7 expects four accounts.
2. **Why is ordinary inequality unsafe for the plan field?** A comparison involving null can evaluate to unknown. A filter may omit the mismatch between null and blank. Use a null-safe comparison.
3. **An account appears closed in the registry and open in billing. Which status should finance use?** The registry governs account status under this contract. Investigate any billing inconsistency separately. Billing still owns the plan.

## Sources and validation

Consulted 2026-12-25. Snowflake documents [null-safe comparisons](https://docs.snowflake.com/en/sql-reference/functions/is-distinct-from), [constraint enforcement](https://docs.snowflake.com/en/sql-reference/constraints-overview) and [historical reads](https://docs.snowflake.com/en/sql-reference/constructs/at-before). The local exercise uses SQLite [outer joins](https://www.sqlite.org/lang_select.html) and [comparison expressions](https://www.sqlite.org/lang_expr.html).

The [validation record](../labs/chapter-087/VALIDATION.txt) covers synthetic comparisons and the plan-swap experiment. Live Snowflake roles, export completeness, production identity mappings and release switching remain unverified. Independent technical review and publication approval are pending. Chapter 088 covers security, governance and sharing.
