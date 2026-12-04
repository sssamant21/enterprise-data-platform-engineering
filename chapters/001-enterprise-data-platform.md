# Chapter 001 — What is an enterprise data platform?

Part I — Enterprise platform fundamentals | Draft v0.1 | 60 minutes

## 1. Learning objectives

After this chapter, readers should be able to define an enterprise data platform, distinguish major workload categories, identify authoritative ownership, sketch a reference architecture and explain why platform complexity must be justified. Prerequisites: basic familiarity with databases and applications; no infrastructure is needed.

## 2. Definition

An enterprise data platform is the coordinated set of technologies, interfaces, engineering practices and governance controls through which an organization collects, stores, processes, serves, protects and manages data throughout its lifecycle.

A database is a component of a platform. A platform is not necessarily a single database, a data warehouse or a collection of all available products. It is a set of capabilities operated to meet measurable business requirements.

For example, a healthcare organization may need a clinician to retrieve a patient profile, a billing service to settle a payment, an analyst to calculate population-level trends and an authorized user to retrieve a historical medical document. These requests have different access patterns and correctness requirements.

## 3. Workload categories

| Category | Purpose | Healthcare example | Candidate implementation |
|---|---|---|---|
| Operational | Serve business processes | Patient profile and clinical timeline | MongoDB or PostgreSQL |
| Transactional | Preserve business invariants during changes | Appointment booking or payment settlement | PostgreSQL |
| Analytical | Analyze populations and trends | Annual claims expenditure | Snowflake |
| Search | Find records by text, filters or relevance | Clinical note search | Elasticsearch |
| Archival | Retain accessible history at appropriate cost | Historical clinical documents | S3 |

Caching accelerates suitable requests; Redis is a candidate. Event streaming transports changes; Kafka is a candidate. Neither category requires its own product in every architecture. Transactional workloads overlap with operational workloads. Historical data can still be operationally important. These categories describe usage, not mutually exclusive data types.

## 4. Logical platform architecture

```mermaid
flowchart TD
  Sources[Client systems and files] --> Ingestion[Ingestion and quality checks]
  Ingestion --> Warehouse[Authoritative client-supplied records / analytics]
  Warehouse --> Events[Versioned change publication]
  App[Applications] --> API[Authorized API / data access]
  API --> Tx[Transactional owner]
  Tx --> Events
  Events --> Serving[Operational projection]
  Events --> Search[Search projection]
  Events --> Archive[Historical object storage]
  API --> Serving
  API --> Search
  API --> Archive
  API --> Cache[Optional disposable cache]
  Events -. Invalidate after serving update .-> Cache
```

The diagram illustrates logical ownership and integration, not a mandatory network topology. Transaction updates originate at their authoritative service; client-supplied data is mastered separately. Cache and search representations are not the only durable copies. Warehouse change publication may use scheduled extraction or source-supported mechanisms rather than assuming a universal log-based CDC API. Cross-cutting security, monitoring, lineage, recovery and lifecycle controls apply to all components.

## 5. Ownership and correctness

An authoritative owner defines the accepted business state and resolves conflicting updates. One logical owner per dataset does not require a single physical database for the enterprise. Replicas, archives and derived representations can contain the same information for justified purposes.

| Dataset | Authoritative owner in the case study | Derived serving copies |
|---|---|---|
| Client-supplied clinical result | Snowflake canonical dataset | MongoDB, optional search index, S3 archive |
| Application appointment | PostgreSQL appointment service | Analytics, optional cache |
| Medical image | Governed object store and authoritative metadata service | Authorized retrieval metadata |

When a lab result is corrected, a versioned change must update the relevant serving representations. Events may be duplicated, delayed or arrive out of order. Consumers must be idempotent and reject older versions. Define an acceptable synchronization delay and a direct authoritative read or other approved mechanism for requests requiring fresher data.

## 6. Data lifecycle and economics

A lifecycle covers ingestion, validation, storage, use, correction, tiering and eventual disposition. Retention defines how long data must or may be kept. Tiering defines where data is stored during that period. Backups support recovery and are not a substitute for a queryable archive.

The book's healthcare case study proposes two years of recent clinical payload in MongoDB with older eligible payload in S3, plus an online archive catalog. Active diagnoses, current medications and other clinically important data may remain online regardless of age. Historical corrections are supported. The policy is illustrative; clinical, business, legal and compliance approval and measured retrieval latency determine actual placement. No automatic deletion is permitted until archive completeness, recoverability, version integrity and eligibility are demonstrated.

### Worked sizing example

Suppose a synthetic customer has 50 TB of unique logical structured clinical data accumulated uniformly over ten years. If all data older than two years is eligible for tiering, the recent logical payload is 10 TB and the historical payload is 40 TB. Snowflake may independently retain the full client-supplied history. These are decimal TB of logical data, not billed storage or physical disk estimates. Indexes, compression, replicas, growth trends, active-record exceptions and backup overhead are excluded. See the chapter lab for a sensitivity calculation.

## 7. Business requirements before technology

Specify request types, throughput, latency percentiles, maximum staleness, transaction boundaries, data volumes and growth, access controls, residency, retention, recovery objectives and operating budget. Avoid treating hypothetical targets as measured outcomes. Define SLOs for user-visible behavior, RPO for tolerated recovery-point loss and RTO for recovery duration. Test end-to-end dependencies, not only individual databases.

A simple application may need only PostgreSQL and object storage. Add a document store, dedicated search engine, cache or warehouse only when the measured workload and business constraints justify the cost and operational complexity. Document the alternatives and the decision in an architecture decision record (ADR).

## 8. Production failure scenarios

| Failure | Expected design response |
|---|---|
| Cache unavailable | Bounded backend fallback; do not overload the database |
| Search index delayed | Expose freshness or use approved authoritative retrieval |
| Duplicate change event | Idempotent application based on stable identifier and version |
| Archive upload failed | Retain source data and retry safely |
| Historical correction arrives | Update the authoritative record, archive version and affected projections |
| Unauthorized cross-tenant request | Deny access, audit the event, avoid exposing data |

Design responsibilities explicitly: business and clinical owners define requirements, the data team governs data contracts and quality, application teams implement safe access and workflows, DBRE/SRE teams operate infrastructure and reliability controls, and security/compliance teams review protection requirements. Actual ownership is organization-specific and should be recorded in a RACI.

## 9. Hands-on lab (15 minutes)

Complete [the local capacity and classification lab](../labs/chapter-001/README.md). It uses only Python standard library and synthetic numbers. No network or database access is required. Record the outputs and discuss the consequences of changing the active storage window.

## 10. Knowledge checks and worked answers

1. Is a data warehouse a complete enterprise data platform? **No.** It is one capability; application serving, integration, governance and operations may also be needed.
2. Is a seven-year-old medical record always archival-only? **No.** A clinician may need it for operational care. Age and access purpose are different dimensions.
3. Should Elasticsearch be the only durable copy of client clinical records in this case study? **No.** It serves a rebuildable search representation. The authoritative record resides in the governed source.
4. Why not use Redis for every patient? **Caching the whole population may cost more than the performance benefit.** Measure the working set, freshness needs and backend costs.
5. Can source records be deleted after an S3 upload succeeds? **Not on upload success alone.** Validate counts, identifiers, versions, checksums, retrieval, approved eligibility and concurrent changes before controlled removal.

## 11. References and further reading

Accessed 2026-12-03:
- [Azure Architecture Center — Understand data models](https://learn.microsoft.com/azure/architecture/data-guide/technology-choices/data-store-overview): workload-oriented data store choices.
- [AWS Well-Architected — Define scalable data lifecycle management](https://docs.aws.amazon.com/wellarchitected/latest/framework/sec07-bp04.html): classification and lifecycle controls.
- [AWS Well-Architected — Data Analytics Lens](https://docs.aws.amazon.com/wellarchitected/latest/analytics-lens/): analytics architecture considerations.
- [Snowflake — Key concepts and architecture](https://docs.snowflake.com/en/user-guide/intro-key-concepts): storage and compute architecture.

## 12. Validation status

Draft; local lab execution is recorded separately. The conceptual design is not independently reviewed and no live platform integration, clinical security, performance or production recovery tests have been performed. Product-specific configuration is intentionally deferred to later chapters.

Next: Chapter 002 — Business requirements and data-driven applications (planned).
