# Master table of contents

Version 0.1 — planned 180 chapters. Only Chapter 001 is drafted. All remaining chapters are planned, not completed.

## Part 01 — Enterprise platform fundamentals

- 001 — [What is an enterprise data platform?](chapters/001-enterprise-data-platform.md) — Draft
- 002 — Business requirements and data-driven applications
- 003 — Data, information, metadata and semantics
- 004 — Operational, transactional and analytical workloads
- 005 — Search, caching and archival workloads
- 006 — Data lifecycle from generation to destruction
- 007 — Platform components and interfaces
- 008 — Distributed systems fundamentals
- 009 — Cloud and on-premises deployment models
- 010 — Requirements, constraints and architecture trade-offs

## Part 02 — Data classification and modeling

- 011 — Business domains and dataset ownership
- 012 — Structured, semi-structured and unstructured data
- 013 — Data sensitivity and criticality
- 014 — Entities, identifiers and master data
- 015 — Relational modeling and normalization
- 016 — Document modeling and denormalization
- 017 — Events, schemas and contracts
- 018 — Time, versions and historical corrections
- 019 — Data quality, lineage and cataloging
- 020 — Workload and dataset classification lab

## Part 03 — Architecture and database selection

- 021 — Reference architecture and system boundaries
- 022 — Authoritative systems and derived representations
- 023 — Relational database selection
- 024 — Document and key-value database selection
- 025 — Search engine selection
- 026 — Analytical warehouse and lakehouse selection
- 027 — Object storage and file formats
- 028 — Consistency, availability and latency trade-offs
- 029 — Polyglot persistence versus consolidation
- 030 — Architecture decision records and selection lab

## Part 04 — Ingestion, streaming and CDC

- 031 — Batch ingestion and file delivery
- 032 — Streaming and event-driven integration
- 033 — Kafka topics, partitions and consumer groups
- 034 — Source-native CDC and Debezium
- 035 — Snowflake change publication patterns
- 036 — Schema evolution and compatibility
- 037 — Ordering, idempotency and duplicate delivery
- 038 — Replay, dead letters and reconciliation
- 039 — Pipeline security and observability
- 040 — End-to-end ingestion lab

## Part 05 — Operational data — MongoDB

- 041 — Document database fundamentals
- 042 — Workload-driven schema design
- 043 — Indexing and query plans
- 044 — Replication and read/write guarantees
- 045 — Sharding and tenant-aware routing
- 046 — Bulk ingestion and change streams
- 047 — Operational data lifecycle and archive catalog
- 048 — Historical updates and online retrieval
- 049 — Performance, HA and monitoring
- 050 — MongoDB production integration lab

## Part 06 — Transactional data — PostgreSQL

- 051 — Relational database fundamentals
- 052 — Constraints and business invariants
- 053 — Transactions and isolation
- 054 — Indexing and query optimization
- 055 — Partitioning and data lifecycle
- 056 — WAL, replication and CDC
- 057 — Connection pooling and concurrency
- 058 — Historical transactions and archival
- 059 — Backup, recovery and HA
- 060 — PostgreSQL transactional integration lab

## Part 07 — Search architecture — Elasticsearch

- 061 — Search engine fundamentals
- 062 — Mappings, analyzers and keywords
- 063 — Index design and shard sizing
- 064 — Full-text search and relevance
- 065 — Filters, sorting and aggregations
- 066 — Routing, aliases and multi-tenancy
- 067 — Mutable records and versioned indexing
- 068 — ILM and historical search
- 069 — Performance, recovery and rebuildability
- 070 — Elasticsearch integration lab

## Part 08 — Caching architecture — Redis

- 071 — Caching fundamentals and data structures
- 072 — Cache-aside and read-through patterns
- 073 — Cache keys, TTL and eviction
- 074 — Hot data identification and prewarming
- 075 — Event-driven invalidation and versioning
- 076 — Cache stampede and failure protection
- 077 — Tenant isolation and PHI-aware caching
- 078 — Redis capacity, replication and availability
- 079 — Cache observability and benchmarking
- 080 — Redis caching integration lab

## Part 09 — Analytical data — Snowflake

- 081 — Warehouse architecture and OLAP
- 082 — Storage, compute and virtual warehouses
- 083 — Data loading and staging
- 084 — Data modeling for analytics
- 085 — Streams, tasks and change propagation
- 086 — Query performance and optimization
- 087 — Authoritative client data and reconciliation
- 088 — Security, governance and sharing
- 089 — Retention, recovery and cost
- 090 — Snowflake analytical integration lab

## Part 10 — Object storage and data lifecycle

- 091 — Object storage fundamentals
- 092 — JSON, BSON, Parquet and table formats
- 093 — Object layout and retrieval indexes
- 094 — Storage tiers and lifecycle policies
- 095 — MongoDB to S3 archival
- 096 — PostgreSQL transactional archival
- 097 — Elasticsearch historical search lifecycle
- 098 — Historical corrections and object versions
- 099 — Archive verification, legal holds and deletion
- 100 — End-to-end lifecycle lab

## Part 11 — Unified data access and federation

- 101 — API and data access service design
- 102 — Query routing and storage abstraction
- 103 — Federated queries versus materialized views
- 104 — Recent and historical data retrieval
- 105 — Pagination, sorting and deduplication
- 106 — Cross-store joins and aggregation
- 107 — Authorization and access policy enforcement
- 108 — Freshness and partial failures
- 109 — Semantic layers and data products
- 110 — Unified patient history retrieval lab

## Part 12 — Multi-tenancy and infrastructure sizing

- 111 — Tenant models and isolation requirements
- 112 — Shared versus dedicated infrastructure
- 113 — Workload characterization and benchmarks
- 114 — Growth forecasting and capacity models
- 115 — MongoDB sizing
- 116 — PostgreSQL sizing
- 117 — Elasticsearch sizing
- 118 — Redis sizing
- 119 — Snowflake, S3 and Kafka sizing
- 120 — Multi-tenant capacity calculator lab

## Part 13 — Security, governance and compliance

- 121 — Threat modeling and defense in depth
- 122 — Identity, authentication and authorization
- 123 — Encryption and key management
- 124 — Network isolation and private connectivity
- 125 — Sensitive data classification and minimization
- 126 — Auditability and lineage
- 127 — Data retention, erasure and legal holds
- 128 — Regulatory requirements and control mapping
- 129 — Data ownership, stewardship and RACI
- 130 — Security and governance acceptance lab

## Part 14 — High availability and disaster recovery

- 131 — Failure domains and availability targets
- 132 — RPO, RTO and recovery dependencies
- 133 — Database replication and failover
- 134 — Backup strategy and recovery validation
- 135 — Cross-region recovery design
- 136 — Consistency and split-brain protection
- 137 — Pipeline replay and reconciliation
- 138 — Application degraded-mode behavior
- 139 — Disaster recovery exercises and evidence
- 140 — End-to-end recovery lab

## Part 15 — Observability and performance

- 141 — Service-level indicators and objectives
- 142 — Metrics, logs and traces
- 143 — Prometheus instrumentation
- 144 — Grafana dashboards and alerting
- 145 — Database latency and throughput
- 146 — CPU, memory, storage and network bottlenecks
- 147 — Workload profiling and query analysis
- 148 — Capacity and lifecycle monitoring
- 149 — Load testing and performance regression
- 150 — Observability and performance lab

## Part 16 — DBRE/SRE operations and automation

- 151 — Operational ownership and service catalog
- 152 — Infrastructure as code and Terraform
- 153 — Kubernetes and OpenShift deployment
- 154 — Configuration and secrets management
- 155 — Safe upgrades and maintenance
- 156 — Incident response and escalation
- 157 — Production runbooks and rollback
- 158 — Automated archival guardrails
- 159 — Change management and acceptance gates
- 160 — Operational readiness exercise

## Part 17 — FinOps and cost engineering

- 161 — Cost allocation and unit economics
- 162 — Cloud infrastructure pricing assumptions
- 163 — Compute and memory right-sizing
- 164 — Storage growth and tiering economics
- 165 — Replication, backup and network costs
- 166 — Query and warehouse cost optimization
- 167 — Tenant-level chargeback and showback
- 168 — Cost-performance benchmarking
- 169 — Scenario and sensitivity analysis
- 170 — Enterprise cost calculator lab

## Part 18 — Enterprise healthcare capstone

- 171 — Healthcare domains, standards and requirements
- 172 — Patient identity and dataset ownership
- 173 — Clinical and transactional reference architecture
- 174 — Initial ingestion and historical backfill
- 175 — Patient 360 operational and search serving
- 176 — Cache warming and clinical freshness
- 177 — Two-year tiering and historical correction workflow
- 178 — Tenant sizing, security and recovery
- 179 — Observability, runbooks and operational acceptance
- 180 — Capstone deployment, validation and architecture review

