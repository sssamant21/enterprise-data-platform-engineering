# Chapter 052 — Constraints and business invariants

A warehouse scanner appears on two teams’ equipment lists. Both supervisors checked that the scanner was free before assigning it. Each check was accurate when it ran. The mistake was giving a read the authority to reserve equipment.

## Learning objectives

Allow 40 minutes. You should be comfortable with primary keys, joins and the transaction example in [Chapter 051](051-relational-database-fundamentals.md). By the end you can translate a business rule into a database constraint, explain which invalid histories it still admits, and recover from a failed transfer without losing the original assignment.

## Define the promise precisely

An **invariant** is a property that must hold in every committed state. A constraint gives the database a way to reject a write that would break a property. Start by writing down the scope, the unit being counted and the boundary cases.

The equipment service tracks each device by tenant and asset label. Teams can return a scanner to the pool, so zero open assignments is legal. An assignment is open when its end time is null. For each tenant and asset, the count of open rows must be at most one. The service records events immediately and does not schedule future transfers. A future start with a null end would consume the slot immediately under this definition.

| Business rule | Enforcement in the lab | Boundary |
|---|---|---|
| The device belongs to the named tenant | Composite foreign key to the device registry | Both child key columns are mandatory |
| Start time is known and nonnegative | Integer, NOT NULL and CHECK | Zero is valid |
| A closed interval has positive duration | CHECK (end_s > start_s) | Null end means open |
| At most one team holds the device | Unique partial index on tenant and asset for open rows | Closed rows retain their history |

SQLite rejects a CHECK expression that evaluates to zero. A null result passes. This is convenient for the optional end time and dangerous for a mandatory start time. A missing start could slip through a range check alone. The separate NOT NULL declaration closes that gap.

## Put the decision at the write boundary

The service authenticates the caller, derives the tenant from the authorized context and validates input for clear feedback. The registry and assignment history share a database. Every writer, including a batch importer, encounters the same unique index when it attempts to create an open row.

```sql
CREATE UNIQUE INDEX one_open ON assignment(tenant, asset)
    WHERE end_s IS NULL;
```

Only rows satisfying the predicate enter this index. Closing a row releases its key within the transaction. Reopening an old row competes for the same slot as inserting a new one. A unique key on tenant, asset and end time would allow multiple null ends in SQLite. A unique key on tenant and asset alone would prevent the second historical assignment.

For engines without partial uniqueness, keep a current-holder table keyed by tenant and asset, plus a history table. This simplifies current-holder reads and adds a second write path to reconcile. If devices can be shared by up to five teams, a single unique slot is too restrictive. Model five authorized slot identifiers per device and enforce occupancy per slot, or serialize capacity decisions against the device record.

## A transfer with a failed second write

Tenant A’s scanner 7 belongs to red starting at second 100. Times are integer seconds from a synthetic shift origin. At second 160, red hands it to blue. Treat intervals as half-open, including the start and excluding the end. Red held the scanner for 60 seconds. At second 160 only blue should hold it.

1. Start a transaction. Close the expected open assignment using its ID and tenant. Require exactly one affected row. An old request must never close a newer holder’s row.
2. Insert blue’s open assignment using the same handoff time. In the lab a deliberately invalid start of −1 simulates a failed second write.
3. Let the exception leave the transaction context so Python rolls back both changes. Red still holds the scanner. Retry with 160 and commit. A replay against the original ID now affects zero rows and returns a stale-assignment error.

The unique index allows a device with no holder. A writer that commits just the close could therefore lose the handoff while satisfying every constraint. The transaction protects the operation as a whole. In a real transfer API derive both timestamps from one validated value. The lab exposes the second value separately to inject a failure.

## Hands-on lab

Use Python 3.13.15 with SQLite 3.50.4 as tested. From the repository root run `python labs/chapter-052/lab.py`. The [self-contained lab](../labs/chapter-052/lab.py) uses only the standard library. Each test creates an isolated in-memory database, verifies foreign-key enforcement and registers connection cleanup. No files or services need resetting.

Expect six tests and a final OK. Follow the recovery test through its three states. The sole initial row survives rollback, the corrected transfer produces two rows, and a stale replay leaves both rows intact. Tenant B can independently assign scanner 7. Scanner 8 exists only in B, so assigning it in A fails.

The most revealing passing test inserts a closed interval from 110 to 150 while red’s open interval starts at 100. Both rows survive. The index enforces the open count, yet the two teams overlap for 40 seconds. If historical billing requires exclusive use, check for interval intersection under serialized writes for that device or choose a database with an appropriate interval exclusion constraint. For finite intervals the intersection test is `a.start < b.end AND b.start < a.end`. Treat each missing end as unbounded. Adjacent intervals pass safely.

## Rollout and operations

Before building the index, the equipment owner should inspect existing collisions with this read-only query.

```sql
SELECT tenant, asset, COUNT(*) AS holders
FROM assignment
WHERE end_s IS NULL
GROUP BY tenant, asset
HAVING COUNT(*) > 1;
```

Resolve each collision against handoff records. The latest imported row may describe an older event. Coordinate writers during migration and verify index creation before relying on enforcement. Budget for the history scan, temporary storage and writer delays. A small open subset keeps the index compact, while historical reporting may still require a separate access path.

Restrict schema changes to the migration role or process. A composite foreign key checks membership. Authorization still belongs at the service boundary. Monitor conflict counts by operation, transaction latency and stale retries. After an ambiguous acknowledgement, reconcile the original request ID against a durable operation record before repeating the transfer. The lab has no such record. During a database outage leave the transfer pending until the authoritative write succeeds.

## Troubleshooting

| Symptom | First check | Response |
|---|---|---|
| Duplicate open rows | Inspect the deployed index definition and run the collision query | Pause affected writes and reconcile before rebuilding |
| Import accepts an unknown device | Read PRAGMA foreign_keys on that connection | Enable enforcement before the transaction and run PRAGMA foreign_key_check |
| Duplicate request gets a uniqueness error | Compare the active assignment and request record | Return a known result or surface a competing claim |
| Device disappears after failed transfer | Trace commit boundaries and exception handling | Roll back the entire handoff and verify the prior owner |

## Exercises and worked answers

1. **Could the index enforce exactly one holder?** An empty assignment table satisfies it. A mandatory holder would need an additional rule, such as a required holder reference on each device in service.
2. **What happens if tenant is omitted from the index?** Tenant A’s open scanner 7 blocks B’s scanner 7. The key would make a local label globally exclusive.
3. **Will a historical correction ending at 100 overlap red’s initial interval?** No. The endpoint is excluded. A correction ending at 101 overlaps for one second if it began before 100.

## Sources and validation

Consulted 2026-12-16 UTC for SQLite 3.50.4 and Python 3.13. SQLite documents [CHECK and UNIQUE semantics](https://www.sqlite.org/lang_createtable.html), [unique partial indexes](https://www.sqlite.org/partialindex.html) and [foreign-key enforcement](https://www.sqlite.org/foreignkeys.html). Python documents [connection context management](https://docs.python.org/3.13/library/sqlite3.html#how-to-use-the-connection-context-manager).

The [validation record](../labs/chapter-052/VALIDATION.txt) covers the local checks. Independent review and publication approval are pending. Chapter 053 examines transactions and isolation across competing sessions.
