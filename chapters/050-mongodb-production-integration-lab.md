# Chapter 050 — MongoDB production integration lab

**Draft · 45 minutes including setup**  
Prerequisites — A disposable Docker environment, basic mongosh syntax and [replica read/write guarantees](044-replication-and-read-write-guarantees.md).

## Learning objectives

Carry a tenant-scoped order through a MongoDB write, retry a conditional transition and verify the complete destination state. Distinguish evidence from a single-member integration run from evidence needed to approve a production replica set.

## Acceptance contract

Two distributors each have order 17. Both begin open at revision 1. Dispatch receives permission to ship west's order, submits the transition twice and expects one accepted edit. West must finish shipped at revision 2. East must finish open at revision 1. Checking only that one order shipped would also accept an accidental update to east.

| Boundary | Contract | Evidence |
|---|---|---|
| Identity | Tenant and order number identify one order | Compound unique index |
| Write | Only an open record at the expected revision can ship | Matched counts of one and zero |
| Publication | State and revision advance together | One conditional document update |
| Reconciliation | Both tenant-scoped records agree with independent expectations | Exact identities, states, revisions and record count |

MongoDB can test a predicate and modify multiple fields atomically within a single document. Put the expected revision in the write filter so a stale caller cannot apply the same transition twice. An unconditional update after a separate read leaves time for another writer to change the order. [MongoDB 8.0 atomicity](https://www.mongodb.com/docs/v8.0/core/write-operations-atomicity/)

## Run the integration

Start a private single-member replica set and execute the supplied script. It checks the replica-set name and writable-primary status, prints the new lab database name and seeds synthetic orders. Each invocation chooses a fresh database. Inspect the matched counts in claim() and the expected records in verify(). [Setup, commands and cleanup](../labs/chapter-050/README.md) · [Executable script](../labs/chapter-050/integration.js)

The first write matches west, number 17, state open and revision 1. It sets state to shipped and increments revision. The second write uses exactly the same filter. A zero match establishes that its precondition failed. To resolve a lost reply in production, read an authorized durable receipt for the original intent. Another actor could have advanced the revision for a different reason. The lab verifies final state for a known pair of attempts.

Keep ownership checks on the server side. Derive tenant from authenticated scope and bind it to every lookup and mutation. The fixture supplies trusted tenant constants. The local container has no published host port and the commands run the client inside it. For deployment, use authenticated workload identities, TLS, scoped collection permissions and protected backups. A compound index enforces key uniqueness but grants no authority.

## Transactions and external effects

One order document suffices for this state transition. A second collection containing durable shipping intents introduces a consistency boundary. If both records must appear together, commit the order edit and the intent in one supported transaction and handle uncertain commit outcomes through stable request IDs. A carrier call belongs after commit through a replayable outbox with destination receipts. Holding a database transaction open during the carrier call adds latency and leaves the carrier effect outside rollback. [MongoDB 8.0 transactions](https://www.mongodb.com/docs/v8.0/core/transactions/)

## Production acceptance trial

Seed a larger synthetic corpus with repeated order numbers across tenants. Record the server build, driver version, topology, index definitions, read preference and write concern. Compare exact destination identities and revisions with a client-side intent ledger. Exercise accepted edits, stale edits, uncertain replies and a controlled primary transition using distinct failure domains.

At 300 logical requests/s for 20 minutes, the trial covers 360,000 intents. If 2% retry once, expect 367,200 attempts. Count user outcomes by intent and database load by attempt. Record time to the first durable confirmation and p99 end-to-end latency including retries. Test the busiest tenant separately. Retain admission headroom for failover traffic and compare compute, replication and index cost per confirmed intent.

A one-member majority requires one member. Its acknowledgment demonstrates the code path while a multi-member election requires an independent topology. Test majority durability across a member loss, then restore a backup into an isolated environment and reconcile receipts. Platform operators own replica recovery. Fulfillment owns state transitions and reconciliation. The service team owns idempotent carrier dispatch.

| Symptom | Inspect | Response |
|---|---|---|
| Script cannot start the fixture | Container engine availability and local image access | Restore the local runtime and rerun the setup |
| No writable primary | Set name and hello response | Wait for election and verify replica configuration |
| First claim matches zero | Tenant, order, revision and seed outcome | Reconcile the fixture before retrying |
| Two records remain but the wrong tenant shipped | Actual IDs, tenant fields and write filter | Stop rollout and repair the tenant-scoped predicate |

## Exercises and worked answers

1. **Why does the unique index include tenant?** Both distributors use number 17. Their pair of tenant and number is unique.
2. **If the second write returns zero, can the caller safely tell the carrier to ship?** Resolve the durable operation identity first. A failed precondition alone cannot establish which actor shipped the order.
3. **How can the test pass a count check and still fail business reconciliation?** Shipping east instead of west produces the same total number of shipped orders. Checking both scoped records finds the substitution.
4. **What would justify moving the lines to separate documents?** Independent line lifecycles or large unbounded orders can warrant separate storage. Define how the order-level transition observes a consistent set of lines before changing the boundary.

## Validation

On 2026-12-13 the script passed Node syntax checking and four offline reconciliation cases. The Docker client could not reach the local engine, and neither mongod nor mongosh was available on PATH. The live MongoDB branch, multi-member failover, load testing and independent review remain pending. [Validation record](../labs/chapter-050/VALIDATION.txt)

[Master outline](../MASTER-TOC.md) · Next — Chapter 051, Relational database fundamentals
