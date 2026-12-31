# Chapter 123 — Encryption and key management

**Draft · 55 minutes including the lab**  
[Chapter 122](122-identity-authentication-and-authorization.md) · [Master outline](../MASTER-TOC.md) · [Progress](../PROGRESS.md)

The export team rotates its encryption key on Monday. Friday's parcel reports still open. An engineer asks whether rotation worked. A second engineer asks whether the reports will still open after a disaster recovery exercise six months from now.

Both questions depend on which key changed and which key references the team preserved. This chapter follows one synthetic report through encryption, rotation, rewrapping and recovery.

## Learning objectives

Identify where plaintext exists, distinguish data encryption from key wrapping, bind a report to its expected context and design a rotation plan that preserves authorized access to historical records.

You need Chapter 122's distinction between a requester and a workload identity, basic JavaScript and familiarity with asynchronous functions. The lab uses Node.js built-in Web Crypto and a disposable in-memory key collection.

## Locate the protection boundary

Start with a data flow. A worker reads approved rows, serializes a report, stores it and later delivers it to an authorized reader. At each step, ask which process can see plaintext and which identities can ask for decryption.

| Layer | What it protects | Remaining responsibility |
|---|---|---|
| Transport encryption | Data crossing a protected connection | Verify the intended peer and review every point where the connection terminates. |
| Storage encryption | Stored bytes within the provider's documented boundary | Restrict access through the service that transparently decrypts reads. |
| Application encryption | The report remains encrypted through storage and copying | Protect the process handling plaintext and control who can request key operations. |

[TLS 1.3, RFC 8446](https://www.rfc-editor.org/rfc/rfc8446.html) defines transport protections. A TLS connection ends at its peer. If a gateway forwards a report to a worker, review the second connection separately. Also inventory temporary files, caches, logs and backup exports. A system can protect its main object store and still retain an unintended plaintext copy elsewhere.

Provider-managed storage encryption may satisfy a requirement to protect underlying media. Application encryption can add a separate decision about who may open an exported object. It also limits which operations a storage service can perform on the content. If a warehouse must filter millions of rows, encrypting an entire table into one application object would prevent ordinary server-side filtering. Choose the boundary that matches the intended use.

## Envelope encryption

A **data encryption key** (DEK) encrypts the payload. A **key encryption key** (KEK) protects the DEK. Wrapping means protecting the DEK so the wrapped value can travel alongside the encrypted payload. A key management service (KMS) can keep the KEK inside a managed boundary. See the [AWS KMS concepts guide](https://docs.aws.amazon.com/kms/latest/developerguide/concepts.html) for one implementation.

For a report written by an authorized worker, use a maintained library or provider SDK with an approved encryption format. A typical sequence is as follows.

1. Resolve the approved key reference from trusted tenant policy. Obtain a fresh data key for the report and its wrapped representation.
2. Encrypt the report with authenticated encryption. Supply the expected tenant, report type and immutable release as additional authenticated data.
3. Persist the ciphertext, authentication tag, initialization vector, wrapped key, key reference and format version as one consistent record. Keep plaintext key material out of persistent records and diagnostics.
4. On read, check the caller's current authorization. Resolve the expected context from trusted records and restrict key selection to the approved key set. Unwrap the data key and release plaintext only after successful authentication.

Additional authenticated data binds context to the protected bytes. It is visible to anyone who can read it when stored alongside the object. Use non-sensitive references. For example, [AWS KMS encryption context](https://docs.aws.amazon.com/kms/latest/developerguide/encrypt_context.html) can appear in audit logs. The application context supplied to a local encryption library and the context supplied to a KMS operation are separate inputs. Document both if your system uses both.

The lab encodes an ordered array of strings as UTF-8 JSON. The format label, field order and encoding must remain reproducible for older records. In production include a stable object ID if the same tenant, report and release can describe several distinct documents. If freshness matters, separately verify that the release is the one currently authorized for delivery.

## Worked example — three different key changes

A carrier publishes 12,000 reports per day. Each report contains 2 MiB of synthetic data and uses its own DEK. Ninety days of reports represent 1,080,000 envelopes and 2,160,000 MiB of payload before overhead.

| Change | What happens to existing reports | When to consider it |
|---|---|---|
| Switch new writes to a new KEK | Old envelopes continue to reference the previous key. | Routine transition where historical reads remain authorized |
| Rewrap existing DEKs | Wrapped keys and references change. Payload ciphertext stays intact. | Moving retained reports to a different wrapping key |
| Re-encrypt payloads with fresh DEKs | New ciphertext and new envelopes replace the old representations through a controlled migration. | Changing the data format or responding to suspected DEK exposure |

For AWS KMS, [rotation of key material](https://docs.aws.amazon.com/kms/latest/developerguide/rotate-keys.html) retains the logical KMS key and does not rewrite existing data or data keys. The lab models an explicit switch between two named wrapping keys. Operations teams should record which of these behaviors their platform implements.

Suppose a migration completes 50 envelopes per second after throttling. Rewrapping the 90-day population takes 21,600 seconds, or six hours, before retries and verification. If each envelope requires two separately metered provider calls, plan for 2,160,000 calls. Check the provider's actual operation and pricing model. A separate envelope store can reduce payload I/O. Embedding the envelope inside a large immutable object may still require rewriting that object.

Rewrapping retains the original DEK. If that key may have been exposed, changing its wrapper alone leaves the affected data under the same DEK. Follow the incident plan, assess the affected records and determine whether fresh data encryption and additional containment are required.

## Hands-on lab — keep historical reports readable

The [lab](../labs/chapter-123/lab.cjs) uses Node.js 24.24.0 with OpenSSL 3.5.10 as reported by the tested runtime. No packages, cloud accounts or credentials are required. Run from the repository root.

```console
node -p "process.version + ' ' + process.versions.openssl"
node --check labs/chapter-123/lab.cjs
node --test --test-reporter=tap labs/chapter-123/lab.cjs
```

A successful syntax check is silent. The test runner reports eight tests, eight passes and zero failures. Durations vary. No keys or report content are printed.

### 1. Follow a write

LocalRing.activate generates an in-memory, non-extractable 256-bit AES-KW wrapping key. The seal method generates a new 256-bit AES-GCM data key for one payload and obtains a random 12-byte initialization vector from the runtime. AES-GCM requires a unique IV for each encryption under the same key. This fixture uses each DEK for a single encryption. See the [AES-GCM parameter reference](https://developer.mozilla.org/en-US/docs/Web/API/AesGcmParams) and [Node.js Web Crypto API](https://nodejs.org/api/webcrypto.html).

The data key is extractable during wrapping because the library's wrapKey operation requires it. The ordinary read path unwraps it as a non-extractable decryption key. The wrapping operation, data encryption and decryption all use library implementations.

### 2. Check the expected context

Read the round-trip and context tests. The first verifies the exact synthetic message after decryption. The second checks each of the three context fields independently. An inconsistent context produces an operation error. A missing field fails validation. The lab assumes authorization has already occurred and does not implement an identity provider.

### 3. Rotate and rewrap

Follow the tests that activate k2 after a report was sealed under k1. New writes use k2. The earlier report remains readable because the original key is still available. The rewrap test checks that a new envelope refers to k2, preserves the body and IV and leaves the original readable.

The local method handles an extractable DEK during rewrapping. Prefer a supported managed rewrap operation when the design requires the DEK to stay inside the provider boundary. The example is single-process and sequential. It supplies no durable storage, concurrent rotation protocol or external key custody.

### 4. Inspect failure behavior

A new empty ring cannot read a report created by the original ring. The test verifies that the original still reads it. Duplicate key references and writes with no active key also fail. No test recovers a lost key. All fixture objects disappear when the process exits. The lab makes no guarantee of immediate memory erasure.

## Production lifecycle and recovery

Use [NIST SP 800-57 Part 1 Revision 5](https://csrc.nist.gov/pubs/sp/800/57/pt1/r5/final) as a key management reference. Keep an inventory of owner, purpose, environment, key reference, permitted operations, activation date, affected data classes and restoration dependencies. Separate key administration from routine data access. Restrict the export worker to its approved operations and record the decision, key reference and result without logging sensitive values.

For a migration, enumerate eligible envelopes and record a dry-run count. Write each candidate as a separate version, check the original version has not changed, verify an authorized read and publish the new reference conditionally. Reconcile completed, skipped and failed records. Preserve a controlled rollback path while the old key remains approved. On an interrupted run, resume from verified progress and hold unresolved records.

The live catalog can show zero old references while an older backup still depends on them. Before approving retirement, test representative restores in the intended recovery environment, including identity permissions, regional availability and historical format readers. Record the oldest recoverable release and measured restoration time. A key incident may require restricting access sooner and escalating the resulting availability risk.

| Symptom | First check | Safe response |
|---|---|---|
| New reports work, archived reports fail | Historical key references and recovery permissions | Hold affected deliveries and restore the approved access path. |
| One release fails context validation | Authoritative release metadata and format version | Reconcile the discrepancy before allowing a read. |
| Export backlog grows during rotation | Provider latency, throttling and retry volume | Bound concurrency and prioritize foreground reads. |
| Backup restore cannot open reports | Recovery identity and historical key availability | Keep restoration incomplete until authorized reads succeed. |

## Exercises and worked answers

1. **The migration rate drops to 25 envelopes per second. How long does the original backlog take?** At that rate 1,080,000 envelopes take 43,200 seconds, or twelve hours, excluding verification and retries.
2. **Does a successful k2 write prove a k1 backup is recoverable?** It exercises a different key path. Restore a representative k1 record with the intended recovery identity and verify the expected content.
3. **The team renames a report type. How can earlier reports remain readable?** Retain the original authenticated identifier in trusted versioned metadata. Change the display label independently. A change to the authenticated bytes requires a controlled migration.

**Knowledge check.** Which part of the report changes when the lab rewraps a DEK? The wrapped key and its reference change. The encrypted payload, tag, IV and expected context stay the same.

## Validation and references

[Execution evidence](../labs/chapter-123/VALIDATION.txt) records the local run. The linked standards and documentation were consulted on 2026-12-30 UTC. The tests cover functional behavior of the local Web Crypto example. Managed KMS integration, durable recovery, concurrent operation, access controls and independent review remain unverified.

Next — Chapter 124, Network isolation and private connectivity.
