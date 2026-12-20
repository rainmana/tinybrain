# Tinybrain v4 architecture proposal

Status: **proposed for architectural review**. HelixDB is the sole authoritative application database and graph engine. Rust is the recommended language. Embedded Helix is the preferred profile, contingent on removing telemetry code from the distributed dependency graph, resolving licensing metadata, and completing durability/platform validation. No v4 application scaffolding or storage migration has been introduced by phase zero.

## Product boundary

Tinybrain stores security engagement evidence, observations, research, intelligence datasets, provenance and persistent context for people and AI clients. It supports authorized security workflows without becoming an agent executor, autonomous exploit engine, sensor system or generic personal-memory service. PocketBase and SQLite are legacy migration inputs only. Graffy owns graph execution and its canonical execution journals.

## Runtime and modules

Use a modular Rust monolith with shared typed application services. CLI, MCP, REST, GraphQL and the optional local dashboard invoke those services rather than duplicating authorization or storage logic.

```mermaid
flowchart TB
    CLI[Terminal CLI] --> S[Application services and authorization]
    MCP[MCP stdio / optional HTTP] --> S
    WEB[Optional REST, GraphQL and local dashboard] --> S
    G[Graffy memory adapter] --> S
    S --> H[HelixDB records, graph, indexes, audit and checkpoints]
    S --> B[Engagement-scoped content-addressed evidence files]
    S --> P[Bounded local parsers and explicit analysis adapters]
    S --> O[Explicit export and synchronization worker]
    O --> D[Selected Foundry / private Helix / cloud destinations]
```

Suggested modules: `domain`, `application`, `authorization`, `storage-helix`, `artifacts`, `datasets`, `analysis`, `migration`, `interfaces`, `graffy-contract`, and `integrations`. These are responsibility boundaries, not a mandate for ten services or prematurely separate crates. Final crate layout follows the first tested slice.

Helix current writer fencing requires **one writer owner per engagement database**, not one embedded writer for every simultaneous CLI/MCP process. The proposed executable supports a local owner process using a restricted Unix socket (Windows named pipe) for concurrent CLI/MCP clients. A single-use CLI can own the database exclusively when no owner is active. A startup lock prevents competing writers; losing ownership is an explicit error with potentially unknown commit outcome and reconciliation by operation ID. This is a single distributable binary that may run in multiple local processes; Helix itself is embedded in the owner, with no Helix TCP listener. Read-only handles can lag and must not be used for read-after-write acknowledgments without a proven barrier.

The current local CLI and stdio MCP server take the engagement lock for each operation. [Opening a writer](../../v4/src/store.rs) uses Helix's embedded defaults with three SlateDB polling intervals set to 50 ms. When level zero fills, the final flush may wait for compaction scheduling, worker pickup and a fresh manifest. This reduces time spent waiting for background work at the cost of more frequent wakeups during an open write, especially on long imports. Readers retain their defaults. The lock covers the final close. There is no idle writer between requests. Keep the normal write-ahead log, flush, compaction limits and error handling when revisiting these settings.

The [SlateDB patch](../../v4/patches/slatedb-local-worker.patch) adds a programmatic `exclusive_local_worker` flag. It defaults to false and the configuration file cannot enable it. TinyBrain sets it only for an embedded worker under the exclusive notebook lock or in a private creation directory. At startup SlateDB first fences the old coordinator. This gives the new coordinator sole authority to publish changes. Before starting the worker, the coordinator changes inherited `Running` jobs to `Scheduled` and clears their worker IDs. This is the same transition that SlateDB uses on heartbeat expiry. It preserves job IDs, input tables and resume context. The update uses the existing version conflict and retry path. Workers still validate sources after claiming a job.

The flag has no effect on normal polling or on a coordinator without an embedded worker. Active workers retain the ten-second heartbeat and 30-second timeout. The [restart test](../../v4/src/store/compaction_tests.rs) forks an in-memory store during real compaction output. It compares the startup records for exclusive, shared and coordinator-only configurations before another worker can change them.

All local writers run through [`with_writer`](../../v4/src/store.rs) under the exclusive lock or in a private creation directory. The [writer store](../../v4/src/store/writer.rs) uses the same local filesystem, file and directory syncs, disk defaults and disabled GC boundary files as the Helix disk source. It shares the first local mutation failure with background tasks on that handle. Subsequent mutations check that failure before starting. Outstanding operations may already have published a file. The caller awaits close before returning an error, even if the higher layer would otherwise report success or a closed handle. A new open starts with independent error state.

The local writer, compactor and garbage collector each set SlateDB's object store retry count to zero. A retry of an already published file can return `AlreadyExists` after its directory sync failed. Upper layers may interpret that as a version conflict and start over. The writer leaves genuine conflicts and unsupported attributes to the existing protocol. Readers use two retries for temporary object store errors. The [Helix patch](../../v4/patches/helix-embedded.patch) passes that setting to reader options. No timeout cuts short a pending system call or releases the lock under a live worker.

An inline observation is immutable. A fresh reader under the exclusive lock can confirm an existing observation only after the engagement identity and schema match and the original graph link, size, digest, bytes and source pass validation. A match is an existing receipt, never an acknowledgment of a new write. A miss must be rechecked with the writer before insertion. This rule does not generalize to mutable records.

[Inline observation batches](../../v4/src/store/ingest.rs) share that check and lock. The CLI bounds stdin and MCP bounds the full transport line at 2 MiB. Validation requires 1–32 distinct IDs and at most 1 MiB of decoded originals across the request, including retries. If the reader misses any item, the writer rechecks the whole request. Tinybrain uses internal positions for query variables and submits one Helix write batch for all missing observations, artifacts and `CAPTURED_AS` links. A conflict discards the unsent batch. A successful response follows link-count checks and engine close. After a lost response the caller can resubmit the same request. Each request commits independently, and each stored original retains the existing single-observation representation.

[Batch retrieval](../../v4/README.md#read-observations-in-batches) resolves 1–32 distinct inline IDs under a single engagement lock and managed Helix reader. Each lookup checks the observation, its evidence edge, byte count and SHA-256. The server accumulates verified records in request order with a 1 MiB combined limit on decoded originals. It releases no part of a failed request. It closes the reader before replying and rechecks the launch identity on the next request. No handle or cached result is shared across calls.

The [inspection helper](../../v4/src/store.rs) reads the engagement header and dependent metadata together while its caller holds the directory lock or owns a private restore stage. Backup reads the import binding and original-file references before closing the reader and copying the quiescent tree. It compares those references against the hashed copy before publication. Restore checks both file inventories against the supplied manifest before opening the staged database. Import verification after a write still opens a fresh reader. The engine manages all checkpoint lifetimes and reclamation.

The [reader object store](../../v4/src/store/reader.rs) lets Helix use its normal managed snapshot, embedded disk settings and WAL replay. The SDK patch wraps an already opened embedded handle. SlateDB discovers the latest manifest on disk and creates its next numbered manifest for the reader checkpoint. Only create operations on the pinned engine’s numbered manifest paths can succeed, and only in that reader’s memory. An existing first version on disk triggers the engine’s normal conflict handling. From the first private version onward, reads, range requests and listings use private manifest versions even if a concurrent older TinyBrain reader publishes later checkpoints on disk. Earlier manifests, tables, WAL and GC boundaries remain on disk. The store rejects other mutations.

The lock excludes TinyBrain writers and their collectors for the full read. Private restore staging provides the same isolation before publication. Closing or losing the process drops the private state. No future request reuses it. Recheck manifest naming, version sequencing and garbage collection before changing the pinned engine or allowing background maintenance.

The [backup and restore path](../../v4/src/backup.rs) keeps path validation, opening, copying and hashing on a single thread. Four scoped workers receive already-written file handles to sync. Each has one pending slot, so a slow device applies backpressure. Every worker must finish successfully before the second inventory and staged publication. No worker receives an untrusted path. Read-only backup verification requires no workers.

## Storage and isolation

- Each engagement gets a separate Helix disk database and separate content-addressed artifact directory, owned by the local principal with directory/file modes 0700/0600 or platform ACL equivalents. A small local configuration manifest maps engagement IDs to paths; it contains no alternative database or graph state.
- A Helix control database records identities, grants, registered engagements and explicitly shared public dataset snapshots. Application authorization validates grants before opening an engagement handle. A process opened for one engagement has no ambient cross-engagement query API. If the control store is unavailable or a capability has expired, access fails closed.
- Independent public reference datasets can be read-only shared stores. Engagement-specific references point to immutable publisher/version/ID/hash identities; private observations never migrate into the shared corpus by deduplication. Queries join authorized reference results in the application with source references. Do not pretend separate stores have a distributed transaction or one atomic native cross-database traversal.
- Default ingestion can instead import the selected public dataset subset into an engagement graph when native single-graph traversal is required. Copies retain source identities, hashes and license. This tradeoff must be benchmarked before enabling a shared-corpus default.
- Every stored node/edge also carries engagement/scope identity as defense in depth. Capability checks apply before lookup and during traversal, count/aggregate, export, backup and artifact retrieval. Random identifiers are not access control.
- Never expose raw arbitrary Helix queries to untrusted clients. Only validated operations compiled by application services may reach storage.

## Observable-first model

All records have a stable Tinybrain ID distinct from Helix internal IDs, schema version, created/observed/ingested timestamps where known, producer, source references and engagement identity. Missing timestamps remain unknown. Preserve source timezone/precision in the original envelope.

| Layer | Representation and invariant |
|---|---|
| Original artifact | Immutable bytes with SHA-256, media type, byte length, acquisition event and storage reference. Never replaced by a summary. |
| Observation | Captured fact about an acquisition/output, not a confidence judgment. Can reference byte ranges, packet/frame numbers, function offsets or source lines. |
| Mechanical extraction | New derived record with input artifact hashes, parser/tool version, parameters and deterministic transformation receipt. |
| Source statement | Publisher's claim stored with original text, identifier, location, dates and attribution. |
| Analyst annotation / assessment | Named principal's interpretation, priority, severity, confidence, classification or decision, with rationale and supporting/contradicting evidence. |
| AI interpretation | Model/provider/version/settings and prompt/input references, explicitly AI-authored; not automatically a finding. |
| Hypothesis / finding / decision | Separate types and review events; a finding's confirmation is an explicit attributed action supported by evidence. Causality is not inferred from a graph edge. |
| Snapshot / report | Immutable manifest and generated artifact referring to exact source revisions; truncation and selection recorded. |

The versioned ontology includes Engagement, Scope, Session, Task, Milestone, Artifact, Acquisition, Observation, Transformation, SourceDocument, Statement, Assessment, Hypothesis, Finding, Mitigation, Retest and Report; security entities for Host/IP/Domain/URL/Certificate, Application/Service/API/Endpoint, Component/Version/Dependency, File/Binary/Hash/Function/Symbol, PacketCapture/Communication, Vulnerability/Weakness/AttackPattern/Control/Policy, Actor/Campaign/Indicator and public ATT&CK/CVE/CWE/CAPEC/D3FEND references. Extensions use namespaced type identifiers and schema versions.

Relationships carry provenance, timestamps, engagement and a kind (`observed`, `source_asserted`, `analyst_asserted`, `computed`). Reify a relation as a record when it needs multiple conflicting assessments or versions. `derived_from`, `observed_in`, `supports`, `contradicts`, `references`, `mitigated_by`, `retested_by` and identity-alias edges have explicit semantics. A legacy `causes` edge becomes an attributed assertion. Identity resolution uses exact scoped identifiers; proposed aliases require human review and never destroy old IDs or evidence.

In the development CLI, an engagement owns a `TimelineRevisionV1` node per edit via `HAS_TIMELINE_REVISION`. Each node cites one native original via `CITES_ORIGINAL` and optionally the exact finding event via `DESCRIBES_DECISION`. The engagement lock serializes sequence allocation. A single Helix write batch appends the record and edges and sets the preceding revision's exclusive `valid_until` sequence. The serialized revision remains unchanged. Snapshot queries select active revisions where `sequence <= as_of < valid_until`, then filter by occurrence. The list cursor binds the engagement, snapshot, filters and last sort key. It provides consistency only. A local reader can still inspect the entire history. Result pages are bounded, but queries may scan and sort the engagement's revisions. Large-case throughput remains unmeasured. [Timeline semantics](../../v4/README.md#reconstruct-an-evidence-timeline)

An engagement owns each immutable `TimelineReportV1` through `HAS_TIMELINE_REPORT`. A single write batch stores the deterministic JSON, its SHA-256 and `PINS_TIMELINE_REVISION` edges to every selected revision. A report references 2–16 active events at an explicit timeline sequence. The graph holds the bounded derived artifact inline. Original file bytes remain in the engagement's native artifact store. Reproduction resolves the historical selection, verifies each distinct acquisition and any finding references, then applies `tinybrain.timeline.pairs.v1`. It compares the full output bytes with the saved record before export. The current method and format are versioned together. A different method needs its own reader and reproduction tests. [Report format and example](../../v4/README.md#reproduce-a-timeline-report)

Each engagement owns `ReportTemplateV1` headers. One Helix write batch advances the header and appends a `ReportTemplateRevisionV1` record through `HAS_TEMPLATE_REVISION`. Each record stores the complete definition, canonical definition digest and local revision metadata. Portable JSON contains only the definition. Import creates local attribution and history. Reusing an ID with a different edit at the same base fails.

A templated report adds a `PINS_REPORT_TEMPLATE` edge to the exact revision in the report write batch. The v2 document includes the full template revision in the hashed inputs, plus the rendered text and its digest. `tinybrain.timeline.text.v1` renders selected fields in the existing order after the pairwise analysis. Verification checks the graph link and rebuilds from the captured revision and original evidence. Unstyled reports retain the v1 document format and have no template link. [Definition and field reference](../../v4/README.md#definition-and-field-reference)

## Transaction and artifact protocol

Helix is authoritative for graph metadata, references, indexes, migration versions, import/sync checkpoints and audit events. Filesystem CAS stores only large original/derived bytes. Scope CAS paths per engagement to avoid existence side channels and accidental deduplication across clients.

1. Open input without following untrusted symlinks; stream to a bounded staging file while hashing; validate media/parser limits without executing it.
2. Flush/fsync the file and parent directory, atomically rename to a digest-based path, then commit Helix artifact metadata, provenance links, operation ID and local audit event in one write batch.
3. A crash before the Helix commit leaves an unreferenced blob, not a visible partial record. A reconciler inventories stale staging/unreferenced files; deletion requires the retention policy and never races active imports/backups.
4. A retry uses operation and source-record identity; hash mismatch at an existing identity is a conflict. A committed reference to missing/corrupt bytes fails integrity checks and is never presented as intact evidence.

Schema migrations are explicit, monotonic, checksum-identified steps with exclusive writer ownership, preflight/dry-run and a verified backup. Small changes commit atomically; large graph conversions use staged generations and an atomic published-generation pointer. Cross-file/cross-store operations use recoverable manifests, not fictional distributed transactions. Refuse unknown future schemas. Never open a v3 database in place as Helix data.

## Retrieval and models

Exact equality, native Helix full-text, metadata/time filtering and bounded graph traversal are core. Query operators and stable `(sort_key, stable_id)` pagination must have contracts. Search returns record/revision IDs, result method, source attribution, original-artifact access and explicit truncation information. Search must not rank raw observations by invented epistemic confidence.

Fuzzy/wildcard/Boolean behavior is specified and tested separately from basic full-text. Optional semantic search requires a user-selected, locally available model with license, model/version/tokenizer/dimension manifest and artifact hash. Enabling semantic search does not download a model silently. Embeddings are derived indexes, not original evidence. Reindex into a new generation, validate it, then switch; retain source bytes. Hybrid retrieval declares its ranking method and corpus. No model or LLM is required for core operation.

## Dataset lifecycle and CLI proposal

The [KEV adapter](../../v4/README.md#search-a-local-cisa-kev-snapshot) accepts a local JSON edition through the CLI. It validates the complete file and its expected digest before taking the exclusive lock. The same buffer passes through the native original protocol. The Helix acquisition stores a `dataset_parser` property in the transaction that attaches the original to the engagement. A plain artifact with matching bytes keeps its own identity. A later edition needs a new ID.

CLI and MCP readers use the engagement’s existing shared lock. Each request checks the parser marker and size, hashes the bounded original, checks the recorded digest and parses those bytes. Sorting by unique CVE ID gives a stable order. The continuation checksum covers the edition manifest, filters and last returned ID. This approach bounds storage overhead to the original and its acquisition metadata. The CPU cost includes verifying and parsing the whole edition for every page.

Proposed additional importer interfaces accept explicit local files/directories and JSON/JSONL, CSV/TSV, XML, STIX 2.x; TAXII is an opt-in network adapter. Add source-specific parsers only with real pinned fixtures and licensing review. [DATASET_CATALOG.md](DATASET_CATALOG.md) records candidates and unresolved rights.

Proposed command forms (not yet executable): `tinybrain init`, `doctor`, `engagement create/open/archive`, `record put/get/history`, `search`, `graph traverse`, `datasets list/inspect/import/fetch/update/verify/export/remove`, `backup create/verify`, `restore --into`, `migrate inspect/plan/apply/verify`, and `integrations list/preview/sync/history/disable`. Every mutating command supports machine-readable receipts; destructive operations expose exact scope and require a destructive capability. Final syntax is frozen by CLI contract tests.

Each import retains publisher/source/version, content hash, license/attribution, original IDs, parser version, timestamps, input and committed counts, rejected-record locations and checkpoint. Never substitute missing records or mappings. Chunk visibility and completion are explicit; checkpoints and committed chunk data share a transaction. Reimport deduplicates on publisher/version/native-ID/content-hash, while modified source versions coexist. Fetch must display/record the actual destination and purpose; updates are off by default.

## Interface contracts

One command/query model supplies CLI, MCP and HTTP schemas. MCP stdio is first class, with discovery, validated input/output schemas, resources for immutable artifact references, optional prompts, cancellation, annotations and cursor pagination. Destructive annotations inform clients but never replace authorization. Errors distinguish invalid input, denied scope, absent resource, unsupported capability, conflict, retryable storage failure and unknown commit outcome. Never return success for unimplemented operations.

REST and GraphQL remain in scope. Both are explicitly enabled, loopback by default, with shared auth, request limits and stable schema/version negotiation. Streamable HTTP MCP is separately enabled. Non-loopback connections require TLS and authentication; no listener starts merely because an agent launches stdio. Dashboard assets ship locally and render untrusted content inertly. No external scripts, fonts, analytics, CDN or remote image fetch is needed.

Legacy tools retain documented names/prefix aliases where behavior can be honest; incompatible semantics get a versioned adapter and migration notes. Fake semantic results and fabricated CVE mappings are removed, not emulated for compatibility. Scope may be bound to the connection/launch configuration so safe legacy calls need not gain extra arguments. Unbound global/destructive calls fail explicitly.

## Graffy contract proposal

Expose `tinybrain.memory.v1` through versioned JSON/MCP contracts, with an optional Rust client after wire tests. Operations: capabilities, import execution frames, put/get artifact, append attributed record, recall, traverse, create/get snapshot and enumerate session references. Requests include producer, engagement, principal capability, idempotency key and contract version. Responses include operation ID, committed version, original reference/hash, pagination and conflicts.

Preserve length-delimited `graffy.journal.v1.RunEvent` bytes and unknown fields; index `(producer, run_id, seq)` with original frame hash. Same identity+hash is idempotent; different bytes conflict and are never overwritten. A checkpoint advances only through committed contiguous frames. Partial final frames remain pending/quarantined. `journal://run/seq` references remain resolvable. Store IUs, evidence artifacts, failure/repair events and source-provided support labels verbatim; do not conflate `SupportLevel` with MCW `McwEvidenceLayer` or compute either for raw observations. Context selection records omissions and references original evidence. Tinybrain failure never rewrites Graffy's canonical journal or re-executes its graph.

## Optional remote profiles

**A, embedded:** candidate default; source-pinned Rust SDK/engine, persistent local disk, no Helix listener, owner lifecycle, explicit schema/backup/permissions. Actual diagnostic results and blockers are in [HELIX_CAPABILITY_VALIDATION.md](HELIX_CAPABILITY_VALIDATION.md).

**B, private self-hosted:** explicitly configured endpoint and database identity, health/readiness and schema handshake. Current standalone source router does not establish a tenant authorization/TLS boundary; require a validated authenticated TLS gateway or equivalent supported deployment for non-loopback operation. A client API-key setter alone proves nothing about server enforcement. No silent embedded/server switching.

**C, Helix Cloud:** entirely optional explicit profile with destination, credentials and selected dataset/engagement scope. Existing local data stays local until an explicit previewed transfer. Disabling it leaves local configuration intact. Account-required tests are Blocked until a dedicated target is available; no account or deployment is created by phase zero.

**Foundry:** optional analytical projection. Local source confirms connectors/documents/ontology/graph MCP but excludes API event sources. Prefer a supported file/document or local connector route after format/provenance round-trip validation. Foundry's own databases are external to Tinybrain and never become hidden Tinybrain storage. Do not bundle its telemetry-bearing stack. A Tinybrain outbox stores destination+scope+record revision+hash, attempts, checkpoint and confirmation receipts. Remote conflict preserves both revisions or pauses for review; timestamps alone do not resolve it. Read-only analytical access uses a scoped token. No direct writes to Foundry internals, guessed replication API or default synchronization.

## Backup, encryption and release gates

First support offline/quiesced backups: stop writes, finish/checkpoint imports, close Helix, copy the entire storage tree plus referenced CAS files and manifests, verify hashes, then resume. Restore to a new destination; independently compare graph integrity and original bytes before activation. Do not claim a safe hot backup API until proven. Evaluate crash recovery and interrupted migration separately from graceful restart.

Use verified OS full-volume encryption for deployment guidance until an actual Helix encryption-at-rest capability is established. Application-level blob encryption may be evaluated with key-recovery and index-leakage limitations; it cannot establish encrypted graph metadata by itself. No secure-erasure promise.

Release gates include a telemetry-free compiled dependency graph, license resolution, actual disk/crash/backup/migration tests, cross-engagement isolation, malformed input, no-network operation and real interface/client/adapter contracts. [DECISIONS.md](DECISIONS.md) records what is fixed by the request and what still requires review. Source-inspected support is not release verification.

## Local artifact storage and compatibility

The current executable has two original-byte paths. An observation up to 1 MiB lives inline in Helix with its acquisition source. For PocketBase memory-entry attachments, the importer builds a bounded, disk-backed inventory, hashes files in 64 KiB blocks, checks file attributes and stores their names, sizes and hashes in the entry manifest. It writes a private staging file, flushes it, publishes the digest name exclusively and verifies the installed bytes. The engagement graph binds a digest of the expected set. Backup v1 covers the closed engine tree. Portable v2 adds those attachment bytes and checks the set on backup and restoration. Offline backup verification checks the archive's manifest and hashes. [Attachment implementation](../../v4/src/migration/files.rs) · [Backup implementation](../../v4/src/backup.rs)

That binding describes one historical import. Adding arbitrary native blobs to the same directory today would make a valid backup fail its set check. Preserve the v1/v2 readers and exact import binding. The first native writer uses a separate versioned local blob namespace and keeps the historical storage layout readable in place. The v3 portable backup includes each referenced native and migrated blob. Cross-namespace deduplication can follow a verified migration. Keep deduplication within one engagement.

| Boundary | Proposed first native contract |
| --- | --- |
| Identity | Helix owns an immutable acquisition ID, engagement UUID, source, media type, byte count, digest and logical references. Evaluate `tinybrain://engagement/<uuid>/artifact/<id>` as a transport spelling with a round-trip test. Moving bytes preserves the ID. Digest equality can share storage while separate acquisitions retain their own provenance. |
| Byte provider | A versioned local provider accepts a bounded stream into private staging, publishes a verified digest exclusively, opens a checked stream and inventories staging/committed objects. Paths are derived internally. Callers resolve a scoped logical ID through Helix. Keep inline v1 observations readable. |
| Commit and retry | Under the engagement writer lock, stream to staging and hash, check any expected size/digest, sync file and directory, publish durably, then commit metadata, ownership and retry key in one Helix batch. Replaying the same request reconciles the commit or reuses verified bytes. Reusing a key with different input fails. A crash before the graph commit can leave an orphan. |
| Reconciliation and retention | Under exclusive ownership, compare graph references, staged operations and blob inventory. Report incomplete, unreferenced, corrupt and missing data distinctly. Preserve bytes on ambiguity. Deletion needs an explicit retention decision, reference check and audit event. Storage migration copies, verifies, switches the backend generation, then reconciles the old objects. |
| Backup and restore | A portable backup includes verified bytes and the graph. Restore into a fresh directory and validate the complete reference set before publication. A future reference-only export must declare external dependencies and missing bytes, and cannot receive a portable-backup success receipt. Existing backups are plaintext. |

SlateDB 0.17.0 and `object_store` 0.14.2 occur in the pinned Helix dependency graph. The crate has filesystem support and optional AWS, Azure and GCP features. Its provider API merits evaluation for future remote adapters. A provider's upload completion alone does not prove local no-follow opens, private permissions, no-replace publication or durable directory sync. Keep the platform-specific checks for local evidence, with Helix database persistence configured independently. Evaluate S3, R2 and MinIO through an S3-compatible adapter, and Azure Blob and Google Cloud Storage separately. Gate each on scoped authorization, credential isolation, explicit transfers, checksum/readback and real provider fault tests. The current local build needs no cloud credentials or new provider dependency. [Pinned dependencies](../../v4/Cargo.lock) · [Native platform primitives](../../v4/src/platform.rs)

The first reusable read operation verifies a legacy attachment against its graph-owned entry manifest and returns an attributable JSON receipt. The post-beta.1 development CLI implements local streaming ingestion in `originals-v1/`, acquisition IDs under the owning graph node, read-only reconciliation and mixed portable v3 backups. Its first committed native acquisition advances the engagement header to schema 2 in the same graph transaction. Older readers reject it. Stable URI resolution, provider migration, reference-only export and remote backends remain planned. [CLI and limits](../../v4/README.md#verify-an-imported-attachment)

### Engine compression and backup accounting

The [writer](../../v4/src/store.rs) can select Zstandard for new sorted tables, including compaction output and write-ahead logs. Each table describes its own encoding, so readers can open mixed notebooks without an environment setting. The default remains uncompressed. The codec is a process setting and does not change the engagement schema, retention policy, original file layout or backup format.

[Backup verification](../../v4/src/backup.rs) can group logical bytes by component as it hashes the closed copy. It checks the complete manifest before emitting totals. The portable backup includes all engine files. A table in `compacted/` may contain live records or serve a checkpoint. Only the engine decides when it can reclaim storage. [Operator guide](../../v4/README.md#measure-backup-storage-and-try-compression)
