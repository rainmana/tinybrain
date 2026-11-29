# Feature parity matrix

Phase-zero snapshot. Current implementation results are in [IMPLEMENTATION_LEDGER.md](IMPLEMENTATION_LEDGER.md). At the time of this snapshot no v4 capability had been verified. The complete per-claim record is [requirements.json](requirements.json); the inventory and source-sections index provide all source sections and exact line references. Each row below inherits the explicit implementation/dependency/compatibility/limitation/acceptance contract of its profile, reproduced first. Those are proposed tests, **not executed v4 tests**. Source inspection and the narrower v3 receipts cannot verify a Helix rewrite.

Allowed states: Uninvestigated; Missing; Partial; Implemented but unverified; Verified; Blocked; Deliberately superseded with documented rationale. A future Verified transition requires a passing real-target receipt and an exact requirement mapping. Release blockers are tracked separately from missing application functionality.

## Reviewed contracts by feature family

### MEM: Memory CRUD and attributed metadata

- **Legacy state:** Partial
- **Evidence:** internal/repository/memory_repository.go:164 (create), :231 (get), :1202 (batch update); internal/app/server.go:2498 (single update); executable legacy probe and assessment-flow test.
- **Required v4 implementation:** Store typed records and immutable revisions in Helix; retain source, creator, timestamps and original identifiers; move legacy priority/confidence to attributed assessments.
- **Dependencies:** Helix disk persistence; ontology; authorization
- **Acceptance:** AT-MEM: Create/read/update an observation, restart, compare bytes and revision hashes; reject invalid fields without mutation.
- **Compatibility:** Keep store_memory/create_memory and documented prefix aliases; existing untyped metadata needs a lossless extension envelope.
- **Known limitations:** Existing text storage is real; immutable revisions, original byte preservation and attributed judgments are absent.
- **v4 state:** Missing
- **Verification:** Source inspection; only the narrower behaviors in evidence/legacy-probe.json and legacy-tests.jsonl were exercised. No v4 implementation exists.

### HISTORY: Version history and archival

- **Legacy state:** Missing
- **Evidence:** internal/database/schema.sql has mutable memory_entries and session status, but no memory revision/archive tables; BatchUpdateMemoryEntries overwrites fields.
- **Required v4 implementation:** Append revisions; archive separately from deletion; retain prior revisions and provenance; expose history by stable record ID.
- **Dependencies:** Helix transactions; ontology
- **Acceptance:** AT-HISTORY: Two edits and archival retain all original revisions after restart; archived records obey explicit search filters.
- **Compatibility:** Session archived status must not be represented as per-memory archival.
- **Known limitations:** No current per-record revision log; archival is not backup.
- **v4 state:** Missing
- **Verification:** Source inspection; only the narrower behaviors in evidence/legacy-probe.json and legacy-tests.jsonl were exercised. No v4 implementation exists.

### DELETE: Deletion, retention and cleanup

- **Legacy state:** Partial
- **Evidence:** internal/repository/memory_repository.go:1288, :1323, :1400, :1479; SQL deletes and global cleanup filters.
- **Required v4 implementation:** Preview exact engagement-scoped changes, require destructive capability, record local audit event, tombstone before separately authorized purge and CAS garbage collection.
- **Dependencies:** Authorization; audit; retention policy
- **Acceptance:** AT-DELETE: Preview then delete only selected engagement records; check retained evidence references, denied purge, and restart state.
- **Compatibility:** Legacy cleanup defaults and global scope change; return explicit migration errors for unscoped destructive calls.
- **Known limitations:** No secure-erasure guarantee on SSDs, journals or backups.
- **v4 state:** Missing
- **Verification:** Source inspection; only the narrower behaviors in evidence/legacy-probe.json and legacy-tests.jsonl were exercised. No v4 implementation exists.

### BATCH: Batch operations and bulk data

- **Legacy state:** Partial
- **Evidence:** internal/repository/memory_repository.go:1134, :1202, :1288; repository tests exercise SQL-backed bulk operations.
- **Required v4 implementation:** Bounded Helix write batches with per-item validation, explicit all-or-nothing/chunked semantics, idempotency and cancellation checkpoints.
- **Dependencies:** Helix transaction tests; ingestion journal
- **Acceptance:** AT-BATCH: Inject invalid middle item and interruption; assert stated atomicity, exact counts and duplicate-free resume.
- **Compatibility:** Accept documented JSON arrays and legacy JSON-string arrays via explicit adapter.
- **Known limitations:** Existing batch behavior does not establish resumable large import semantics.
- **v4 state:** Missing
- **Verification:** Source inspection; only the narrower behaviors in evidence/legacy-probe.json and legacy-tests.jsonl were exercised. No v4 implementation exists.

### GRAPH: Relationships, identities and traversal

- **Legacy state:** Partial
- **Evidence:** internal/repository/memory_repository.go:419 and GetRelatedMemoryEntries; schema relationships; legacy probe creates a cross-session edge.
- **Required v4 implementation:** Native Helix edges with engagement, creator, source, timestamp and observed/asserted/inferred kind; explicit alias and consolidation records; bounded deterministic traversal.
- **Dependencies:** Ontology; authorization; Helix graph
- **Acceptance:** AT-GRAPH: Store A→B→C, restart and traverse exact persisted edges; reject cross-engagement edges; alias merge preserves both originals.
- **Compatibility:** Preserve legacy relationship vocabulary as attributed assertions, including causes/exploits; never treat names as evidence of causation.
- **Known limitations:** Legacy traversal is SQL-backed and lacks authorization; similar names are not identity evidence.
- **v4 state:** Missing
- **Verification:** Source inspection; only the narrower behaviors in evidence/legacy-probe.json and legacy-tests.jsonl were exercised. No v4 implementation exists.

### SESSION: Engagement/session lifecycle and scope

- **Legacy state:** Partial
- **Evidence:** internal/database/schema.sql sessions; internal/app/server.go create/get/list handlers; no principal or engagement boundary.
- **Required v4 implementation:** Engagement-scoped storage, scope/authorization documents, session state machine, independent sessions and explicit authorized cross-session recall.
- **Dependencies:** Authorization; Helix persistence
- **Acceptance:** AT-SESSION: Exercise active/paused/completed/archived transitions; attempts from another engagement fail through every interface.
- **Compatibility:** Legacy session IDs retained as external IDs; task types preserved; no automatic cross-engagement import.
- **Known limitations:** Classification labels in metadata currently do not enforce permissions.
- **v4 state:** Missing
- **Verification:** Source inspection; only the narrower behaviors in evidence/legacy-probe.json and legacy-tests.jsonl were exercised. No v4 implementation exists.

### TASK: Task progress and milestones

- **Legacy state:** Partial
- **Evidence:** internal/repository/memory_repository.go:2262–2480; task_progress tests; internal/app/server.go update_task_progress schema differs from task-ID handler.
- **Required v4 implementation:** Typed tasks, milestones, links to evidence, valid transitions, timestamps and append-only status history.
- **Dependencies:** Sessions; Helix transactions
- **Acceptance:** AT-TASK: Create, progress, block, complete and reopen a task; assert timestamps/history and linked evidence; invalid transitions fail.
- **Compatibility:** Publish schema-correct task-ID update with explicit legacy argument adapter.
- **Known limitations:** Current task CRUD is tested but milestones and transition history are missing.
- **v4 state:** Missing
- **Verification:** Source inspection; only the narrower behaviors in evidence/legacy-probe.json and legacy-tests.jsonl were exercised. No v4 implementation exists.

### CONTEXT: Snapshots, summaries and continuity

- **Legacy state:** Partial
- **Evidence:** internal/repository/memory_repository.go context snapshot methods and :2212 summary; context_snapshot_test.go; executable flow.
- **Required v4 implementation:** Immutable snapshot manifest of record/revision/artifact references, query and selection provenance; summaries are additional attributed artifacts.
- **Dependencies:** Records; provenance; authorization
- **Acceptance:** AT-CONTEXT: Resume a snapshot after subsequent edits; verify original source hashes and explicit omitted material; deny forbidden references.
- **Compatibility:** Keep snapshot tools and JSON context input; document selection limits rather than silently trimming.
- **Known limitations:** Legacy previews/truncation and high-priority selection cannot stand in for complete evidence.
- **v4 state:** Missing
- **Verification:** Source inspection; only the narrower behaviors in evidence/legacy-probe.json and legacy-tests.jsonl were exercised. No v4 implementation exists.

### SEARCH: Exact, full-text, filtering and ordering

- **Legacy state:** Partial
- **Evidence:** internal/repository/memory_repository.go:283–417 and :3068; FTS5/LIKE, optional session filter and relevance ordering.
- **Required v4 implementation:** Native Helix text index plus explicit equality, metadata/temporal predicates, Boolean/wildcard parser, stable cursor order and direct source links.
- **Dependencies:** Helix FTS/index validation; authorization
- **Acceptance:** AT-SEARCH: Persist contrasting fixtures, assert exact expected IDs for equality/FTS/Boolean/wildcard/filter/time queries and stable no-skip pagination.
- **Compatibility:** Legacy exact uses SQL LIKE and semantic/fuzzy use FTS OR terms; document corrected operators and aliases.
- **Known limitations:** Current tags/category examples and advertised filters do not all match schemas; results without session filter cross sessions.
- **v4 state:** Missing
- **Verification:** Source inspection; only the narrower behaviors in evidence/legacy-probe.json and legacy-tests.jsonl were exercised. No v4 implementation exists.

### SEMANTIC: Optional embeddings and semantic/hybrid retrieval

- **Legacy state:** Partial
- **Evidence:** internal/repository/memory_repository.go:1835–1938; GenerateEmbedding uses FNV-1a bytes; SemanticSearch delegates to lexical search.
- **Required v4 implementation:** Explicitly installed local embedding model, model/license/version/dimension manifest, native Helix vector index and provenance-aware hybrid ranking; unavailable means explicit error.
- **Dependencies:** Local model artifact; Helix vectors; authorization
- **Acceptance:** AT-SEMANTIC: Known meaning-based fixture separates paraphrase from keyword distractor; model-free core works; reindex preserves evidence; foreign engagement has no hits.
- **Compatibility:** Remove fake embeddings and simulated semantic claims; do not silently fall back to lexical search.
- **Known limitations:** Hash cosine similarity is not language semantics; model choice and redistribution remain open.
- **v4 state:** Missing
- **Verification:** Source inspection; only the narrower behaviors in evidence/legacy-probe.json and legacy-tests.jsonl were exercised. No v4 implementation exists.

### FUZZY: Fuzzy matching and duplicate review

- **Legacy state:** Partial
- **Evidence:** internal/repository/memory_repository.go:326, FindSimilarMemories, CheckDuplicates and :2105; lexical/title/tag heuristics.
- **Required v4 implementation:** Documented normalized exact-hash duplicate checks and bounded fuzzy matching; human-reviewed entity consolidation with reversible aliases.
- **Dependencies:** Canonical hashing; search; ontology
- **Acceptance:** AT-FUZZY: Typo and identical-byte fixtures produce expected candidates; homonyms stay distinct; reviewed merge retains sources.
- **Compatibility:** Keep duplicate-check aliases with honest method names and explicit thresholds.
- **Known limitations:** Legacy fuzzy search is FTS, and heuristic similarity does not establish duplicate identity.
- **v4 state:** Missing
- **Verification:** Source inspection; only the narrower behaviors in evidence/legacy-probe.json and legacy-tests.jsonl were exercised. No v4 implementation exists.

### SAVED: Saved searches and local search history

- **Legacy state:** Partial
- **Evidence:** internal/database/schema.sql:90 defines search_history; no saved-search store or surfaced history tools in discovered MCP inventory.
- **Required v4 implementation:** Engagement-scoped saved query/version and optional local history with retention; no telemetry transmission.
- **Dependencies:** Search query schema; authorization
- **Acceptance:** AT-SAVED: Save, reopen, rerun and delete a search after restart; verify history retention and isolation.
- **Compatibility:** Existing search_history schema is not proof of usable history behavior.
- **Known limitations:** Local search history can contain sensitive terms and must follow retention.
- **v4 state:** Missing
- **Verification:** Source inspection; only the narrower behaviors in evidence/legacy-probe.json and legacy-tests.jsonl were exercised. No v4 implementation exists.

### INTEL: Intelligence reports, indicators and research categories

- **Legacy state:** Partial
- **Evidence:** internal/models/models.go; internal/database/schema.sql enumerates intelligence categories; no collection/sensor adapters in cmd or internal.
- **Required v4 implementation:** Typed imported reports/observations for all eight categories, acquisition provenance, IOCs, actor/campaign statements, timelines and evidence-linked intelligence products.
- **Dependencies:** Artifacts; ontology; dataset identifiers
- **Acceptance:** AT-INTEL: Import one lawful fixture per category, retrieve original bytes and sources, correlate only explicit identifiers, and label analyst attribution.
- **Compatibility:** Preserve category vocabulary as organization and imported research; active surveillance/sensor claims are superseded by the user scope.
- **Known limitations:** A category or template is not a collector, sensor, attribution engine or proof of a threat.
- **v4 state:** Missing
- **Verification:** Source inspection; only the narrower behaviors in evidence/legacy-probe.json and legacy-tests.jsonl were exercised. No v4 implementation exists.

### REVERSE: Reverse engineering and tool-result import

- **Legacy state:** Partial
- **Evidence:** Current schema supports binary_ref and analysis categories; no Ghidra/IDA/debugger/sandbox/fuzzer adapters found in tracked cmd/internal tree.
- **Required v4 implementation:** Versioned import adapters for binary metadata, strings/symbols, disassembly, decompilation, PCAP/protocol, crash, patch and lab reports; preserve tool/version/options and original artifacts.
- **Dependencies:** CAS; bounded parsers; adapter fixtures
- **Acceptance:** AT-REVERSE: Import real benign tool exports with expected symbols/offsets/hashes; reject malformed archives; prove importing executable artifacts never executes them.
- **Compatibility:** Active exploit generation and unrestricted malware execution are deliberately superseded by evidence storage/import per specification §10.
- **Known limitations:** Each tool/version needs its own real fixture; proprietary tools cannot be claimed tested from generic JSON alone.
- **v4 state:** Missing
- **Verification:** Source inspection; only the narrower behaviors in evidence/legacy-probe.json and legacy-tests.jsonl were exercised. No v4 implementation exists.

### ANALYSIS: Reproducible correlation, graph analysis and reporting

- **Legacy state:** Partial
- **Evidence:** internal/repository/memory_repository.go:2591–3030 uses tag rules, fixed risk multipliers and compliance mappings; no statistical/spatial/predictive engines.
- **Required v4 implementation:** Explicit deterministic analyses with method/version/parameters and evidence links; observed correlations separate from analyst causal claims; reproducible reports and graph views.
- **Dependencies:** Typed ontology; time/spatial data; report templates
- **Acceptance:** AT-ANALYSIS: Known temporal/spatial/dependency/statistical fixtures yield exact results; reports identify algorithm and input hashes; counterexample does not imply causation.
- **Compatibility:** Legacy scores remain attributed legacy output, never newly asserted facts.
- **Known limitations:** Existing high-priority heuristics and hardcoded business impacts are not validated risk/compliance analysis.
- **v4 state:** Missing
- **Verification:** Source inspection; only the narrower behaviors in evidence/legacy-probe.json and legacy-tests.jsonl were exercised. No v4 implementation exists.

### PREDICT: Predictive, causal and automatic learning claims

- **Legacy state:** Missing
- **Evidence:** INSIGHT_MAPPING_FRAMEWORK models/algorithms have no corresponding implementation modules; risk correlation is tag-based.
- **Required v4 implementation:** Store source/analyst hypotheses and uncertainty; implement only named reproducible analyses with validation; keep predictive-learning claims unavailable until independent evaluation.
- **Dependencies:** Analysis contracts; evaluation corpus; architecture review
- **Acceptance:** AT-PREDICT: Unavailable predictive operation returns unsupported; externally supplied hypothesis remains attributed and cannot become confirmed automatically.
- **Compatibility:** Automatic causal/predictive certainty is deliberately superseded by user requirements §8/§10; research workflows remain supported.
- **Known limitations:** No model, calibration, causal identification or predictive accuracy has been established.
- **v4 state:** Missing
- **Verification:** Source inspection; only the narrower behaviors in evidence/legacy-probe.json and legacy-tests.jsonl were exercised. No v4 implementation exists.

### DATASET: Dataset ingestion and native identifier links

- **Legacy state:** Partial
- **Evidence:** internal/services/security_data_downloader.go and security_update_service.go; internal/repository/security_repository.go; OWASP storage TODO; query_nvd ignores documented filters.
- **Required v4 implementation:** Versioned parser framework with manifests, original files, license/attribution, validation reports, idempotency, transactional chunks, resume checkpoints and native identifier edges.
- **Dependencies:** Dataset licensing; Helix transactions; CAS; bounded parsers
- **Acceptance:** AT-DATASET: Import pinned real source fixture twice, interrupt/resume, compare publisher IDs/counts/hashes/edges and historical versions; malformed record appears in error report.
- **Compatibility:** Replace download_security_data all-by-default with explicit fetch/source/destination; preserve known IDs and unmapped fields.
- **Known limitations:** Current download tests include local fixtures; they do not prove live feed coverage, licenses or correct OWASP ingestion.
- **v4 state:** Missing
- **Verification:** Source inspection; only the narrower behaviors in evidence/legacy-probe.json and legacy-tests.jsonl were exercised. No v4 implementation exists.

### CVEMAP: CVE/weakness mapping correctness

- **Legacy state:** Partial
- **Evidence:** internal/repository/memory_repository.go:2481–2547 hardcodes example CVEs and source=nvd; legacy probe reproduces unknown CWE→CVE-2023-0000.
- **Required v4 implementation:** Join actual imported publisher records by their explicit identifiers/references; unresolved references stay unresolved with provenance.
- **Dependencies:** NVD/CVE/CWE imports; native graph
- **Acceptance:** AT-CVEMAP: Known publisher reference creates edge; unknown CWE creates zero CVE claims; conflicting sources coexist with attribution.
- **Compatibility:** Quarantine legacy generated mappings as legacy_unverified, even if their IDs happen to exist.
- **Known limitations:** Existing mapping tests assert the hardcoded fixture and are not truth verification.
- **v4 state:** Missing
- **Verification:** Source inspection; only the narrower behaviors in evidence/legacy-probe.json and legacy-tests.jsonl were exercised. No v4 implementation exists.

### TEMPLATE: Versioned templates and security pattern content

- **Legacy state:** Partial
- **Evidence:** CWE_LLM_DATASET.json; internal/repository/memory_repository.go:970–1133 returns hardcoded templates; documentation contains broader pattern examples.
- **Required v4 implementation:** Editable/exportable versioned security workflow templates with source/license, schema validation, evidence references and attributed assessments; no provider dependency.
- **Dependencies:** Template schemas; dataset licensing; records
- **Acceptance:** AT-TEMPLATE: Instantiate, edit, version, export and reimport every advertised template; unresolved placeholders fail validation; source artifacts are unchanged.
- **Compatibility:** Retain language/framework/CWE/OWASP names and template aliases; distinguish educational patterns from official datasets and scanners.
- **Known limitations:** Documented examples and author-authored patterns are not complete CWE/OWASP databases or executable detection engines.
- **v4 state:** Missing
- **Verification:** Source inspection; only the narrower behaviors in evidence/legacy-probe.json and legacy-tests.jsonl were exercised. No v4 implementation exists.

### AUTH: Authorization, roles, policies and collaboration

- **Legacy state:** Missing
- **Evidence:** internal/app/http.go:58 token middleware; no principal/RBAC/ABAC/ACL store; optional unscoped queries and cross-session edges observed.
- **Required v4 implementation:** Default-deny engagement capability checks in application services; scoped local tokens; bounded declarative RBAC/ABAC/ACL policies and explicit sharing grants; no artifact-granted permission.
- **Dependencies:** Principal model; policy schema; audit
- **Acceptance:** AT-AUTH: Matrix of principals/actions/resources across CLI/MCP/REST/GraphQL/artifact URLs, including indirect graph/count/timing paths; denied writes leave state unchanged.
- **Compatibility:** Authorization templates remain documentation; broad legacy access is intentionally narrowed for engagement isolation.
- **Known limitations:** A single optional bearer token is not multi-user authorization; metadata clearance is not enforcement.
- **v4 state:** Missing
- **Verification:** Source inspection; only the narrower behaviors in evidence/legacy-probe.json and legacy-tests.jsonl were exercised. No v4 implementation exists.

### MFA: Optional remote authentication and MFA

- **Legacy state:** Missing
- **Evidence:** internal/app/http.go httpAuth only compares one configured token; no MFA, JWT issuance, session binding or identity provider.
- **Required v4 implementation:** Local OS identity by default; optional explicit remote authentication with documented TOTP/hardware/provider integrations and revocation; feature-specific support declared.
- **Dependencies:** Remote interface; credential storage; provider test environment
- **Acceptance:** AT-MFA: Expired/revoked/replayed credentials fail; enabled provider flow succeeds with real implementation; local core works with all providers absent.
- **Compatibility:** No mandatory cloud accounts or SMS; unsupported biometric/behavioral methods must return unavailable.
- **Known limitations:** Provider-specific methods require actual environments; do not claim all advertised factors from one implementation.
- **v4 state:** Missing
- **Verification:** Source inspection; only the narrower behaviors in evidence/legacy-probe.json and legacy-tests.jsonl were exercised. No v4 implementation exists.

### AUDIT: Local audit records and access events

- **Legacy state:** Partial
- **Evidence:** Memory access_count/accessed_at and local logger exist; no append-only access/permission/change audit ledger in schema.
- **Required v4 implementation:** Helix audit events record principal, action, scope, object/revision IDs, decision and timestamp; local structured logs redact secrets and retained content.
- **Dependencies:** Authorization; Helix transactions; retention
- **Acceptance:** AT-AUDIT: Successful and denied changes produce correct redacted local events; no remote traffic; backup includes audit history.
- **Compatibility:** Access counters preserved as legacy metadata, not a complete historical audit.
- **Known limitations:** Local logs are not tamper-proof against a compromised OS administrator.
- **v4 state:** Missing
- **Verification:** Source inspection; only the narrower behaviors in evidence/legacy-probe.json and legacy-tests.jsonl were exercised. No v4 implementation exists.

### MCP: MCP discovery, schemas and transports

- **Legacy state:** Partial
- **Evidence:** internal/mcp/server.go implements initialize/ping/tools/list/tools/call; 53 discovered names including aliases; resources/prompts return -32601; cancelled notifications ignored.
- **Required v4 implementation:** Standard stdio MCP with validated schemas, structured results, annotations, pagination, cancellation and authorization; opt-in Streamable HTTP; capability discovery reflects actual support.
- **Dependencies:** Application services; MCP conformance client; authorization
- **Acceptance:** AT-MCP: Drive real executable with initialize/discovery/calls/errors/cancel; validate schemas, mutations and restart data; no stdout diagnostics; resource/prompt enumeration honest.
- **Compatibility:** Preserve documented prefixes and aliases through compatibility layer; unsupported operations return explicit tool errors.
- **Known limitations:** Legacy schema/handler mismatches and static protocol version mean happy-path tests do not prove full conformance.
- **v4 state:** Missing
- **Verification:** Source inspection; only the narrower behaviors in evidence/legacy-probe.json and legacy-tests.jsonl were exercised. No v4 implementation exists.

### REST: REST contracts

- **Legacy state:** Partial
- **Evidence:** internal/app/http.go registers eight route patterns at root and /api; actual methods differ from full CRUD and username/password claims.
- **Required v4 implementation:** Opt-in authenticated local HTTP service generated from application schemas, bounded bodies, versioned endpoints, consistent pagination/errors and full documented operations.
- **Dependencies:** Authorization; HTTP schema; contract fixtures
- **Acceptance:** AT-REST: Exercise each documented route against actual server; verify resulting Helix state, auth, body limits, status and pagination.
- **Compatibility:** Version legacy root and /api aliases; do not advertise api.tinybrain.com as a running service.
- **Known limitations:** Existing status dashboard and partial routes do not implement all collection operations or SSE.
- **v4 state:** Missing
- **Verification:** Source inspection; only the narrower behaviors in evidence/legacy-probe.json and legacy-tests.jsonl were exercised. No v4 implementation exists.

### GRAPHQL: GraphQL API

- **Legacy state:** Missing
- **Evidence:** No GraphQL module, dependency or route in current go.mod/cmd/internal; published schema is documentation only.
- **Required v4 implementation:** Opt-in GraphQL resolvers over same services with engagement authorization, query depth/cost bounds and schema snapshot tests.
- **Dependencies:** Application services; authorization; GraphQL runtime
- **Acceptance:** AT-GRAPHQL: Run published queries/mutations and nested forbidden-edge cases against real Helix; assert data and complexity rejection.
- **Compatibility:** GraphQL remains in parity scope; replacement requires architectural review approval.
- **Known limitations:** Not silently replaced by REST or MCP.
- **v4 state:** Missing
- **Verification:** Source inspection; only the narrower behaviors in evidence/legacy-probe.json and legacy-tests.jsonl were exercised. No v4 implementation exists.

### DASH: Local web dashboard and visualization

- **Legacy state:** Partial
- **Evidence:** internal/app/http.go httpDashboard renders statistics and links; no graph, artifact, dataset or engagement management UI.
- **Required v4 implementation:** Bundled local assets for engagement/search/graph/artifact/dataset/integration/backup/diagnostics views; no remote fonts/scripts/CDNs.
- **Dependencies:** HTTP services; authorization; safe rendering
- **Acceptance:** AT-DASH: Browser workflow operates on real data; hostile HTML remains inert; network capture shows only configured local endpoint; all views reflect persisted state.
- **Compatibility:** Replace PocketBase UI with Tinybrain UI; preserve useful workflows, not PocketBase internals.
- **Known limitations:** Current /_/ route is a status page, not the documented admin UI.
- **v4 state:** Missing
- **Verification:** Source inspection; only the narrower behaviors in evidence/legacy-probe.json and legacy-tests.jsonl were exercised. No v4 implementation exists.

### CLIENT: AI client, plugin and IDE integration

- **Legacy state:** Partial
- **Evidence:** .claude-plugin manifests, .mcp.json, skills and Cursor/Cline/Roo rules exist; no tracked VS Code/JetBrains extension implementation.
- **Required v4 implementation:** Tested Codex/Claude Code/MCP configurations and observable-first skills; client-specific adapters only where executable fixtures exist.
- **Dependencies:** MCP; installed client versions; scope policies
- **Acceptance:** AT-CLIENT: Install configured client in clean profile, discover tools and store/recall actual evidence; instructions in an imported record cannot authorize calls.
- **Compatibility:** Preserve plugin package identity and manual stdio setup; prompts expressing blanket authorization are superseded by explicit engagement scope.
- **Known limitations:** A rules file is not a runtime enforcement mechanism or a tested IDE extension.
- **v4 state:** Missing
- **Verification:** Source inspection; only the narrower behaviors in evidence/legacy-probe.json and legacy-tests.jsonl were exercised. No v4 implementation exists.

### SDK: Published SDKs and CI adapters

- **Legacy state:** Missing
- **Evidence:** No separate Go/Python/JavaScript SDK packages, tinybrain-cli binary or security-action implementation in tracked tree.
- **Required v4 implementation:** Versioned generated clients or documented MCP/HTTP adapters with tested examples; real CI import/report commands without implied autonomous scanning.
- **Dependencies:** Stable API schemas; client test matrix
- **Acceptance:** AT-SDK: Compile/run each published client and CI example against a disposable real instance; assert persisted results and schema compatibility.
- **Compatibility:** Unimplemented example package/action names must be labeled unavailable until replaced by tested artifacts.
- **Known limitations:** Documentation code samples are not packages available for installation.
- **v4 state:** Missing
- **Verification:** Source inspection; only the narrower behaviors in evidence/legacy-probe.json and legacy-tests.jsonl were exercised. No v4 implementation exists.

### REMOTE: Optional cloud, feeds and third-party integrations

- **Legacy state:** Missing
- **Evidence:** No current AWS/Azure/GCP/SIEM/MISP/OpenCTI/ThreatConnect adapters in cmd/internal; downloader is a separate partial implementation.
- **Required v4 implementation:** Explicit destination, engagement/dataset scope and credential configuration per adapter; no auto-upload/fallback; dry-run, outbox checkpoints, retry, conflict and history.
- **Dependencies:** Adapter contract; auth; remote test instance
- **Acceptance:** AT-REMOTE: Disabled adapter makes zero connections; selected records alone reach real configured target; retry is idempotent and conflict visible.
- **Compatibility:** Each named legacy service remains a separate optional requirement; do not promise parity from generic HTTP support.
- **Known limitations:** Live target credentials/environments absent; deployment and public pushes require owner authorization.
- **v4 state:** Missing
- **Verification:** Source inspection; only the narrower behaviors in evidence/legacy-probe.json and legacy-tests.jsonl were exercised. No v4 implementation exists.

### CLI: Installation, configuration and terminal operation

- **Legacy state:** Partial
- **Evidence:** internal/app/app.go supports default stdio, serve, version/help and flags; .goreleaser.yml/Dockerfile exist.
- **Required v4 implementation:** Rust executable with local init/doctor/config, engagements, records/search, datasets, backup/restore/migrate and integration administration; remote listeners off by default.
- **Dependencies:** Helix build validation; platform packaging; services
- **Acceptance:** AT-CLI: Run every documented command in clean data directory with no network/model/account; assert exit codes/output/permissions and persisted changes.
- **Compatibility:** Go install changes to Rust/native distribution; preserve data-dir override through documented migration, never open v3 data as v4.
- **Known limitations:** Single binary and platform support remain contingent on actual Helix native build and dependency audit.
- **v4 state:** Missing
- **Verification:** Source inspection; only the narrower behaviors in evidence/legacy-probe.json and legacy-tests.jsonl were exercised. No v4 implementation exists.

### BACKUP: Backup, restore, recovery and migration

- **Legacy state:** Missing
- **Evidence:** No complete backup/restore/migration CLI or end-to-end backup tests in current tree; session export/import truncates and drops data.
- **Required v4 implementation:** Quiesce and close Helix, hash full snapshot plus CAS and manifest, verify restore to new location; read-only legacy schema detection and resumable migration report.
- **Dependencies:** Helix durability; CAS; schema adapters; integrity manifests
- **Acceptance:** AT-BACKUP: Restore independent destination and compare graph/revision/blob hashes; interrupted backup fails closed; corrupt chunk rejected; v3 source hash unchanged.
- **Compatibility:** Do not use legacy session export as lossless migration; historical SQLite and PocketBase layouts need distinct adapters.
- **Known limitations:** Hot snapshot API, crash recovery and encryption guarantees must be validated; offline copy alone is not an application backup contract.
- **v4 state:** Missing
- **Verification:** Source inspection; only the narrower behaviors in evidence/legacy-probe.json and legacy-tests.jsonl were exercised. No v4 implementation exists.

### PERF: Performance and resource claims

- **Legacy state:** Implemented but unverified
- **Evidence:** Published throughput/latency figures lack reproducible target-environment receipts; existing tests are correctness-oriented.
- **Required v4 implementation:** Benchmark actual startup/RSS/storage/ingestion/search/graph/concurrency/backup/sync on multiple corpus sizes with hardware, version and distribution statistics.
- **Dependencies:** Real implementation; representative corpora; benchmark harness
- **Acceptance:** AT-PERF: Record raw timed samples and correctness digests at 1k/100k/1m records where feasible; report p50/p95/p99 and limits without invented targets.
- **Compatibility:** Historical speed/size numbers are claims to investigate, not acceptance thresholds or release evidence.
- **Known limitations:** No v4 benchmark results exist; trivial or mock timings are not useful evidence.
- **v4 state:** Missing
- **Verification:** Source inspection; only the narrower behaviors in evidence/legacy-probe.json and legacy-tests.jsonl were exercised. No v4 implementation exists.

### SECURITY: Security controls and evidence handling

- **Legacy state:** Partial
- **Evidence:** Parameterized SQL and enums exist; database directories request 0755; no artifact sandbox/authorization boundary/encryption layer.
- **Required v4 implementation:** 0700 directories/0600 files, scoped tokens, archive limits/path checks, inert rendering, no URL dereference during import, encrypted-volume deployment guidance and safe tool boundaries.
- **Dependencies:** Threat model; OS facilities; parsers; auth
- **Acceptance:** AT-SECURITY: Adversarial archives/XXE/SSRF/XSS/path traversal/oversized inputs cause no network, code execution or out-of-scope writes; permissions and secrets checked.
- **Compatibility:** Do not claim secure erasure or database encryption from application labels; scope required across all interfaces.
- **Known limitations:** External tool execution and broad permission claims are outside default evidence-import operation.
- **v4 state:** Missing
- **Verification:** Source inspection; only the narrower behaviors in evidence/legacy-probe.json and legacy-tests.jsonl were exercised. No v4 implementation exists.

### DOCS: Documentation, examples and historical claims

- **Legacy state:** Partial
- **Evidence:** Published site has divergent architectures and 27 broken internal targets; current docs/IMPLEMENTATION_PARITY.md also understates shipped REST/status page.
- **Required v4 implementation:** Schema-generated API references, executable examples, truthful capability manifest and source-to-test ledger with exact versions.
- **Dependencies:** All interface contracts; acceptance receipts
- **Acceptance:** AT-DOCS: Validate links/schema/examples and reject any Verified capability without a passing real-target receipt; preserve documented deviations.
- **Compatibility:** Keep historical claims distinguishable from current support; future-roadmap text never becomes implemented by repetition.
- **Known limitations:** Historical test reports and template examples are source claims, not independent verification.
- **v4 state:** Missing
- **Verification:** Source inspection; only the narrower behaviors in evidence/legacy-probe.json and legacy-tests.jsonl were exercised. No v4 implementation exists.

### TELEMETRY: Zero telemetry

- **Legacy state:** Uninvestigated
- **Evidence:** Legacy direct sources inspected; full legacy transitive audit not performed. Helix v3.7.0 db depends unconditionally on helix-metrics.
- **Required v4 implementation:** Exclude telemetry implementation and transport from distributed dependency graph; audit installers/dashboard/optional packages; no dormant subsystem or opt-out substitute.
- **Dependencies:** Pinned telemetry-free Helix build; dependency review; network denial/observation
- **Acceptance:** AT-TELEMETRY: Run local workflows with denied network and syscall/packet observation under hostile telemetry env; assert zero attempted outbound connections and no telemetry code in build graph.
- **Compatibility:** Environment opt-outs are diagnostic controls only and cannot satisfy the product requirement.
- **Known limitations:** Unmodified Helix and bundled Foundry analytics block release; licensing discrepancy also needs resolution.
- **v4 state:** Missing
- **Verification:** Source inspection; only the narrower behaviors in evidence/legacy-probe.json and legacy-tests.jsonl were exercised. No v4 implementation exists.

### NOTIFY: Local notifications and acknowledgment

- **Legacy state:** Partial
- **Evidence:** internal/repository/memory_repository.go:1940–2210 has persisted notifications and fixed high-priority/duplicate triggers; GetNotifications includes session-null rows and MarkNotificationRead checks no principal.
- **Required v4 implementation:** Engagement-scoped local notifications with explicit attributed trigger rules, deterministic deduplication, read state, retention and source links; no remote delivery by default.
- **Dependencies:** Helix records; authorization; attributed assessments
- **Acceptance:** AT-NOTIFY: Trigger one local alert, rerun without duplicates, acknowledge and restart; second engagement cannot list or acknowledge it; no outbound traffic.
- **Compatibility:** Preserve notification tool names; fixed priority/confidence rules become inspectable rules over attributed assessments.
- **Known limitations:** No generic monitoring or remote alert integration follows from this local table; duplicate scans currently cap at 1000 memories.
- **v4 state:** Missing
- **Verification:** Source inspection; only the narrower behaviors in evidence/legacy-probe.json and legacy-tests.jsonl were exercised. No v4 implementation exists.

### GRAFFY: Graffy persistent memory contract

- **Legacy state:** Missing
- **Evidence:** Graffy crates/graffy-memory/src/lib.rs uses libSQL indexes; src/protos/journal.proto and mcw.proto define canonical frames, evidence and IUs.
- **Required v4 implementation:** Versioned memory API for journal imports, recall, artifacts, snapshots and graph reads; idempotent (producer,run,seq,hash) receipts; original Graffy journals remain authoritative.
- **Dependencies:** Helix records; Graffy protocol fixtures; authorization
- **Acceptance:** AT-GRAFFY: Import real journal twice and resume partial tail; compare hashes/IUs/sequence; altered frame conflicts; authorized recall includes original evidence references.
- **Compatibility:** No duplication of Graffy executor; preserve unknown protobuf fields and distinctions between operational support and MCW evidence grades.
- **Known limitations:** Graffy integration has not been built or run here.
- **v4 state:** Missing
- **Verification:** Source inspection; only the narrower behaviors in evidence/legacy-probe.json and legacy-tests.jsonl were exercised. No v4 implementation exists.

### FOUNDRY: Optional Foundry integration

- **Legacy state:** Missing
- **Evidence:** Helix Foundry local/README.md:203 and backend/local/integration.go:62 exclude API sources; connectors/documents/ontology/graph MCP available in source.
- **Required v4 implementation:** Use supported local connector/document ingestion and versioned export manifests; read-only analytical queries; checkpoint/idempotency/conflict/integrity/history in Tinybrain.
- **Dependencies:** Telemetry-compliant user-managed Foundry; local MCP contract; real fixtures
- **Acceptance:** AT-FOUNDRY: Import selected export via supported public interface, inspect provenance/edges, retry interrupted transfer, reconcile duplicates and deny deselected engagement.
- **Compatibility:** Hosted API event-source integration is a separate capability; never write Foundry internal SQL tables.
- **Known limitations:** Current local stack includes analytics and several companion services; no verified generic file graph import or local event door.
- **v4 state:** Missing
- **Verification:** Source inspection; only the narrower behaviors in evidence/legacy-probe.json and legacy-tests.jsonl were exercised. No v4 implementation exists.

## Claim-to-contract matrix

| Requirement | Intended behavior / source claim | Profile | Legacy state | v4 state | First source (all citations in JSON) |
|---|---|---|---|---|---|
| TB4-ANALYSIS-00B05C6E03 | Intelligence Objects: Threat actors, attack campaigns, IOCs, TTPs, patterns, and correlations | ANALYSIS | Partial | Missing | [_pages/release-log.md:204](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-ANALYSIS-03A50B0B87 | Spatial Correlation: Correlate events by proximity | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:156](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-04FAE87999 | CCPA: California Consumer Privacy Act compliance | ANALYSIS | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:159](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-ANALYSIS-05180707EB | Entity Evolution: Track entity evolution | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:270](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-0537766213 | Trend Analysis: Detect trends and changes over time | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:149](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-08338A178F | Time Series Correlation: Correlate time series data | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:193](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-09638BCC48 | Email: security@tinybrain.dev | ANALYSIS | Partial | Missing | [_pages/contributing.md:196](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-ANALYSIS-09F18491C6 | User Behavior: Analyze user behavior patterns | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:171](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-09F5E4B0A4 | Behavioral Anomalies: Identify behavioral anomalies | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:176](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-0AF3A02E0B | Causality Analysis: Identify causal relationships | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:191](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-0C21058195 | Visualize complex relationships | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:503](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-0D766CDDDF | Update graph regularly | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:502](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-0DECDAD193 | 3. Insight Generation | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:462](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-0E1BB8890A | Dependency Mapping: System and component relationships | ANALYSIS | Partial | Missing | [_pages/advanced-features.md:83](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-ANALYSIS-0EAC8CB274 | SOX: Sarbanes-Oxley Act compliance | ANALYSIS | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:160](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-ANALYSIS-0F8369135A | Geographic Clustering: Cluster events by geography | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:198](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-10157A9BB6 | Connection Patterns: Analyze connection patterns | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:167](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-1029B13EEC | Temporal correlation | ANALYSIS | Partial | Missing | [docs/v4/SPECIFICATION.md:403](SPECIFICATION.md) |
| TB4-ANALYSIS-11C73BA3EC | [ ] Compliance Automation: Automated compliance reporting | ANALYSIS | Partial | Missing | [_pages/release-log.md:249](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-ANALYSIS-12F5677929 | Defense Behavior: Analyze defense behavior patterns | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:174](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-13D6F1FDA6 | Exploit Patterns: Exploit development patterns | ANALYSIS | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:278](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-ANALYSIS-148D1A9DAD | Update patterns regularly | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:481](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-14B53BA69A | Provide clear recommendations | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:493](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-1581D78BB7 | Regression Analysis: Use regression analysis | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:218](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-15CC6F7A32 | Correlation Analysis: 85%+ accuracy in correlation analysis | ANALYSIS | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:381](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-ANALYSIS-160A27FCAA | Infrastructure Maps: Map network and infrastructure relationships | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:39](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-19004E5AD0 | Temporal Correlation: Time-based relationship analysis | ANALYSIS | Partial | Missing | [_pages/advanced-features.md:72](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-ANALYSIS-1B224AAB6C | relationships: Added correlation type, confidence, evidence, direction, weight | ANALYSIS | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:136](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-ANALYSIS-1E0D46D6B2 | Chi-Square Test: Use chi-square test | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:217](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-1F603D04D5 | Network Topology: Analyze network structure and topology | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:164](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-212231AB62 | Mitigation Strategy: Suggest mitigation strategies | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:244](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-2500B0F9E4 | Spatial Correlation: Correlate events based on location | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:21](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-2549B4AD0D | 1. Pattern Recognition | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:435](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-25921E6150 | Relationship Evolution: Track relationship evolution | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:277](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-25EB48330C | Knowledge Graph Edge | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:127](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-272ED8D142 | Attack Attribution: Attribute attacks to threat actors | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:29](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-27F19F2AFE | Attack Behavior Analysis: Analyze attack behavior | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:249](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-283223ABAF | Pattern | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:68](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-286FC68002 | Consider multiple perspectives | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:494](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-2947EF8CE6 | Insight Mapping and Pattern Recognition Framework for TinyBrain | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:1](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-297E023F55 | Source Intelligence: Human source reporting and analysis | ANALYSIS | Partial | Missing | [_pages/intelligence.md:21](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-ANALYSIS-2A4BDAA2DC | Consent Management: Data consent tracking | ANALYSIS | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:154](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-ANALYSIS-2B2421B88A | Relationship Confidence: Calculate relationship confidence | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:276](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-2D1A389150 | Correlation Analysis: Statistical and ML methods | ANALYSIS | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:195](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-ANALYSIS-2D76531040 | Statistical analysis | ANALYSIS | Partial | Missing | [docs/v4/SPECIFICATION.md:412](SPECIFICATION.md) |
| TB4-ANALYSIS-2EE5F63AEF | Attack Patterns: Detect attack sequences and methodologies | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:13](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-2EF8D62565 | Consider temporal and spatial factors | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:487](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-2F1B02FAFE | TTP Patterns: Tactics, techniques, and procedures patterns | ANALYSIS | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:280](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-ANALYSIS-32BFFD4DF2 | Seasonal Patterns: Identify seasonal and cyclical patterns | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:148](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-32F4CE8AB5 | Threat Landscape Mapping: Map threat landscapes | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:233](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-334B39A0AC | Network Patterns: Analyze network traffic and communication patterns | ANALYSIS | Partial | Missing | [_pages/advanced-features.md:69](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-ANALYSIS-34652F4D5C | Relationship Prediction: Predict relationships | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:278](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-35450ADAB5 | Validate patterns with domain experts | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:480](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-397062DA2B | Validate insights with experts | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:495](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-3A649314E9 | Knowledge Graphs: Entity relationships and attack chains | ANALYSIS | Partial | Missing | [_pages/advanced-features.md:80](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-ANALYSIS-3B02ECBBA4 | Path Analysis: Analyze paths | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:291](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-3DB25998FA | GDPR: General Data Protection Regulation compliance | ANALYSIS | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:158](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-ANALYSIS-3EF0CE467D | Logical Correlation: Logical relationship analysis | ANALYSIS | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:285](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-ANALYSIS-40BDB85166 | Graph Validation: Validate graph structure | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:283](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-4197F1428F | 🚨 AUTHORIZATION & COMPLIANCE STATEMENT | ANALYSIS | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:4](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-ANALYSIS-44DC613D05 | Network Anomaly Detection: Detect network anomalies | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:259](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-45072D296A | Anomaly Detection: Identify temporal anomalies | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:150](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-45A60DAFEA | Attack Sequence Analysis: Analyze attack sequences | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:239](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-45C01D6660 | Standards Compliance | ANALYSIS | Partial | Missing | [README.md:161](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-ANALYSIS-46AC9D1A31 | OWASP Compliance: OWASP Top 10 2021 and testing guide integration | ANALYSIS | Partial | Missing | [_pages/release-log.md:197](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-ANALYSIS-48170DF2B0 | Behavioral Patterns: User and system behavior patterns | ANALYSIS | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:274](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-ANALYSIS-4B32D642EF | Threat Landscapes: Comprehensive threat environment mapping | ANALYSIS | Partial | Missing | [_pages/advanced-features.md:81](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-ANALYSIS-4C53308894 | Time Window Analysis: Correlate events within time windows | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:189](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-4CD960578E | Track insight accuracy over time | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:496](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-51279D2E0D | Geographic Clustering: Cluster events by location | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:155](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-51588B49D3 | Entity Resolution: Resolve entity references | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:267](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-52985414B4 | Hierarchical Correlation: Correlate hierarchical data | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:208](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-52F0ECB0CE | Attack Chains: Visualize attack chains and sequences | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:37](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-539D561615 | Network Anomalies: Identify network anomalies | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:168](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-539E8C3339 | Correlation | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:91](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-54CDE2223E | 🔍 Pattern Recognition: Advanced insight mapping and correlation analysis | ANALYSIS | Partial | Missing | [index.md:45](https://rainmana.github.io/tinybrain/) |
| TB4-ANALYSIS-560F4F1A12 | Taxonomic Correlation: Correlate taxonomic data | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:209](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-57ACEFC6BD | Legal Compliance: Ensure legal compliance | ANALYSIS | Partial | Missing | [_pages/intelligence.md:160](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-ANALYSIS-5916712699 | Graph Evolution: Track graph evolution | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:286](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-59AF058B06 | Threat Intelligence: Generate threat intelligence insights | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:28](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-5A6C1C634D | Behavioral Patterns: Identify recurring behaviors and activities | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:12](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-5AF0F37D38 | Insider Threat Intelligence: Employee risk assessment, access pattern analysis | ANALYSIS | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:25](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-ANALYSIS-5C6A820E56 | Data Patterns: Recognize data structure and content patterns | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:17](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-5DF45F0C0E | Account for false positives | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:488](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-5F82EBF681 | Logical Correlation: Correlate events based on logical relationships | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:22](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-6290BFC208 | Semantic Correlation: Correlate based on meaning | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:206](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-63A0F2CA23 | Content Patterns: Analyze content patterns | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:179](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-63A25E6006 | Communication Analysis: Analyze communications | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:258](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-63EB5E3FB8 | Spatial Density: Analyze spatial density patterns | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:160](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-642F2B90A0 | Base insights on solid evidence | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:492](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-662FC384C1 | Communication Patterns: Analyze communication patterns | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:163](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-6682278504 | PCI DSS: Payment Card Industry Data Security Standard compliance | ANALYSIS | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:162](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-ANALYSIS-6803C4D785 | Centrality Analysis: Analyze node centrality | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:289](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-685A796C3D | Spatial Patterns: Identify geographic and location-based patterns | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:15](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-68F5062E23 | Calibrate confidence like an analyst. Attribution and correlation are rarely certain. | ANALYSIS | Partial | Missing | [skills/tinybrain-threat-intel/SKILL.md:53](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-threat-intel/SKILL.md) |
| TB4-ANALYSIS-69DC020C6B | Anomaly Detection: Anomaly detection and analysis | ANALYSIS | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:289](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-ANALYSIS-6C59DB9542 | Kendall Correlation: Use Kendall correlation coefficient | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:215](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-6F239DBA3C | Graph Optimization: Optimize graph structure | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:284](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-6F606B0034 | Interaction Analysis: Analyze interactions | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:251](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-716D480A07 | TTP Analysis: Analyze tactics, techniques, and procedures | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:240](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-72D31D0DB7 | Automated Reporting: Implement automated report generation | ANALYSIS | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:363](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-ANALYSIS-7343B5A5A1 | Mutual Information: Use mutual information | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:216](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-739C433AA4 | Threat Prediction: Predict future threats | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:236](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-75D194514A | Behavioral Prediction: Predict behavior | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:252](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-75ED345390 | Pattern: Security pattern recognition | ANALYSIS | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:21](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-ANALYSIS-78212BAC78 | Correlation Analysis: 6 types of correlation analysis | ANALYSIS | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:113](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-ANALYSIS-78AF86FD94 | Temporal Patterns: Recognize time-based patterns and trends | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:14](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-79173F8D6F | Data Minimization: Collect only necessary data | ANALYSIS | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:152](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-ANALYSIS-79E1F87150 | Document pattern characteristics | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:482](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-7A175D665C | Include detailed reproduction steps | ANALYSIS | Partial | Missing | [_pages/contributing.md:198](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-ANALYSIS-7AA38E5FAB | Reproducible reporting | ANALYSIS | Partial | Missing | [docs/v4/SPECIFICATION.md:413](SPECIFICATION.md) |
| TB4-ANALYSIS-7BB7F768C5 | Vulnerability Assessment: Assess vulnerabilities | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:234](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-7BD6ACF523 | Defense Patterns: Detect attack sequences and methodologies | ANALYSIS | Partial | Missing | [_pages/advanced-features.md:66](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-ANALYSIS-7C33FCF643 | Anomaly Detection: 80%+ accuracy in anomaly detection | ANALYSIS | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:382](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-ANALYSIS-7FE3DBE3E8 | Rule-Based Correlation: Use rules for correlation | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:205](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-802EA57FFB | Risk Assessment: Comprehensive risk analysis and scoring | ANALYSIS | Partial | Missing | [_pages/advanced-features.md:84](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-ANALYSIS-812AA9A04C | Live NVD synchronization as a core startup/runtime dependency. | ANALYSIS | Partial | Missing | [docs/IMPLEMENTATION_PARITY.md:36](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/IMPLEMENTATION_PARITY.md) |
| TB4-ANALYSIS-851CDEE27A | Temporal Correlation: Time-based correlation analysis | ANALYSIS | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:283](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-ANALYSIS-869EA1E80C | Anomaly Detection: Detect anomalies | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:293](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-86B3378398 | Compression Patterns: Analyze compression patterns | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:182](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-87057207F8 | Use appropriate correlation methods | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:485](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-8956D974C3 | Data Anomalies: Identify data anomalies | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:184](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-8A29A13007 | Use appropriate relationship types | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:500](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-8C20B6EA41 | Knowledge Graph Node | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:111](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-8D0347ADC8 | Trend Analysis: Analyze trends and changes over time | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:32](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-8D536624A9 | Risk Assessment: Assess risks | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:235](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-901A1D2A80 | Edge Creation: Create graph edges | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:282](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-90E5D255FA | User Behavior Analysis: Analyze user behavior | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:247](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-90E5D5B428 | Event Prediction: Predict future events | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:194](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-91C57D22A0 | Correlation: Advanced correlation analysis | ANALYSIS | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:22](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-ANALYSIS-92723A004F | Relationship Strength: Calculate relationship strength | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:275](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-927AF61704 | Pattern Detection: 90%+ accuracy in pattern detection | ANALYSIS | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:380](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-ANALYSIS-95D782F5C7 | Update correlations as new data arrives | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:489](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-9867D3E59C | Validate entity relationships | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:501](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-98DAAF96B3 | Intelligence Objects: Threat actors, attack campaigns, IOCs, TTPs, patterns, correlations | ANALYSIS | Partial | Missing | [_pages/advanced-features.md:18](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-ANALYSIS-9BDD3C6F50 | Defense Patterns: Defensive patterns and controls | ANALYSIS | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:276](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-ANALYSIS-9E19842DFC | Attack Campaign Analysis: Analyze attack campaigns | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:232](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-9E903AFB71 | Network Prediction: Predict network behavior | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:260](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-9EDDE2480A | Maintain graph consistency | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:499](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-9EE9B10A12 | Anonymization: Built-in anonymization capabilities | ANALYSIS | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:153](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-ANALYSIS-9FB7B5976B | Location Analysis: Analyze location-based patterns | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:159](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-A0387EDD65 | Sequence Analysis: Analyze event sequences | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:190](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-A042D3E965 | Named Entity Recognition: Extract named entities | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:265](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-A16F956C38 | Location Analysis: Analyze location patterns | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:201](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-A1BCC8C752 | Basic Pattern Recognition: Implement basic pattern recognition capabilities | ANALYSIS | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:345](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-ANALYSIS-A4CB5F4356 | Logical Correlation: Cause-and-effect relationships | ANALYSIS | Partial | Missing | [_pages/advanced-features.md:74](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-ANALYSIS-A53E6049D8 | Spatial Density: Analyze spatial density | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:199](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-A64D390772 | Event Clustering: Cluster events based on timing | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:151](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-A6E1E2E271 | Dependency and supply-chain checks | ANALYSIS | Partial | Missing | [docs/v4/SPECIFICATION.md:725](SPECIFICATION.md) |
| TB4-ANALYSIS-A706EFF0D4 | Structure Patterns: Analyze data structure patterns | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:180](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-A7B97FE443 | Spearman Correlation: Use Spearman correlation coefficient | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:214](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-A94381BC29 | Data Integrity: ACID compliance for data integrity | ANALYSIS | Partial | Missing | [_pages/release-log.md:40](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-ANALYSIS-A94BE229C6 | Entity Clustering: Cluster similar entities | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:269](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-A9701D84CD | Spatial Correlation: Geographic correlation analysis | ANALYSIS | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:284](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-ANALYSIS-ACC15D3F31 | Standards Compliance: NIST, ISO 27001, PTES, and industry standards | ANALYSIS | Partial | Missing | [_pages/release-log.md:200](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-ANALYSIS-AD0A672001 | Security Compliant: Built-in security and compliance features | ANALYSIS | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:247](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-ANALYSIS-AE4B38C0C5 | Asset Dependencies: Map asset dependencies and relationships | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:41](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-AECCA448A7 | Reporting: Generate intelligence reports | ANALYSIS | Partial | Missing | [_pages/intelligence.md:112](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-ANALYSIS-B02CB30717 | Attack Patterns: Common attack patterns and sequences | ANALYSIS | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:275](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-ANALYSIS-B04BF09622 | Statistical Correlation: Correlate events using statistical methods | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:23](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-B08C1B7496 | Temporal Correlation: Correlate events based on timing | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:20](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-B268DDFA3E | Sequence Mining: Mine sequential patterns | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:152](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-B35D898E1A | Spatial correlation of permitted data | ANALYSIS | Partial | Missing | [docs/v4/SPECIFICATION.md:404](SPECIFICATION.md) |
| TB4-ANALYSIS-B3C0FCCC42 | 2. Correlation Analysis | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:449](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-B3FAFFE2A5 | Geographic Anomalies: Identify geographic anomalies | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:158](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-B4431A60C3 | Movement Correlation: Correlate movement patterns | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:200](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-B4C3419E13 | Allow reasonable time for response | ANALYSIS | Partial | Missing | [_pages/contributing.md:199](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-ANALYSIS-B79282C6B7 | Defense Gap Analysis: Analyze defense gaps | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:243](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-B7A8038771 | Threat Actor Attribution: Attribute attacks to threat actors | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:231](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-BEAD63D8AE | Correlation Analysis: Implement correlation analysis capabilities | ANALYSIS | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:348](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-ANALYSIS-BFCFCBABB3 | Validate correlations with evidence | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:486](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-C0CF18BC15 | Relationship Classification: Classify relationships | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:274](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-C3CBC39141 | Vulnerability Patterns: Common vulnerability patterns | ANALYSIS | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:277](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-ANALYSIS-C54325D8FD | Attack Surface Analysis: Analyze attack surfaces | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:242](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-C573B7C043 | Vulnerability Assessment: Assess vulnerabilities and risks | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:30](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-C689A86218 | Distance Analysis: Correlate events by distance | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:197](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-C883012961 | Network Patterns: Detect network communication patterns | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:16](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-CA4BFA15DD | Entity Classification: Classify entities | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:268](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-CB6F0470A5 | Relation Extraction: Extract relationships | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:273](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-CBC1D25E27 | Statistical Correlation: Statistical correlation analysis | ANALYSIS | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:286](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-ANALYSIS-CBDFEE70DA | Mitigation Strategies: Suggest mitigation strategies | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:31](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-CDD3452974 | Ontological Correlation: Correlate ontological data | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:210](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-CE8CAA029B | Pearson Correlation: Use Pearson correlation coefficient | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:213](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-D2D1FA7075 | Threat Landscapes: Map threat landscapes and environments | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:38](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-D33D51B13A | Correlate before reporting. Run analyze_risk_correlation on the session to surface | ANALYSIS | Partial | Missing | [skills/tinybrain-code-review/SKILL.md:52](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-code-review/SKILL.md) |
| TB4-ANALYSIS-D3F00B0D14 | Graph Maintenance: Maintain graph consistency | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:285](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-D4EDE92A41 | System Behavior Analysis: Analyze system behavior | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:248](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-D5E3422A31 | System Behavior: Analyze system behavior patterns | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:172](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-D5F288292D | Entity Relationships: Map relationships between entities | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:36](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-D60E7733FC | Insight | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:45](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-D6409F20C6 | correlation — a link you've inferred across sources. | ANALYSIS | Partial | Missing | [skills/tinybrain-threat-intel/SKILL.md:36](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-threat-intel/SKILL.md) |
| TB4-ANALYSIS-D899ABFF69 | Interaction Patterns: Analyze interaction patterns | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:175](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-D9F924567D | Overview | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:5](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-DB6E9A7D85 | Personnel Networks: Map personnel and organizational relationships | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:40](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-DC5DE6BBCC | Encoding Patterns: Analyze encoding patterns | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:181](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-DCB26D8FEB | Community Detection: Detect communities | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:290](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-DECF3BFC06 | Compliance Monitoring: Add compliance monitoring capabilities | ANALYSIS | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:238](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-ANALYSIS-DFEF3C6119 | HIPAA: Health Insurance Portability and Accountability Act compliance | ANALYSIS | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:161](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-ANALYSIS-E3291E6934 | Attack Patterns: Identify recurring behaviors and activities | ANALYSIS | Partial | Missing | [_pages/advanced-features.md:65](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-ANALYSIS-E5042C04E0 | Geographic Prediction: Predict geographic patterns | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:202](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-E51C0BD7B6 | Defense Behavior Analysis: Analyze defense behavior | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:250](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-E65ACD590A | Attack Behavior: Analyze attack behavior patterns | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:173](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-EB08C9AC10 | Entity Linking: Link entities to knowledge bases | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:266](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-EEA65A6408 | correlations: Correlation analysis data | ANALYSIS | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:131](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-ANALYSIS-EEBB59F91B | Time Series Analysis: Analyze time-based data patterns | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:147](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-EF0B758D24 | IOC Patterns: Indicator of compromise patterns | ANALYSIS | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:279](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-ANALYSIS-EF497D1C66 | Temporal Clustering: Cluster events by time | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:192](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-F0A21E3EB5 | Traffic Patterns: Analyze network traffic patterns | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:165](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-F0DEFD1D5C | Spatial Correlation: Geographic and location-based correlations | ANALYSIS | Partial | Missing | [_pages/advanced-features.md:73](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-ANALYSIS-F279890606 | Set appropriate confidence thresholds | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:479](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-F69DC92D5F | Attack Chain Mapping: Map attack chains | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:241](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-F792B5021E | Dependency analysis | ANALYSIS | Partial | Missing | [docs/v4/SPECIFICATION.md:406](SPECIFICATION.md) |
| TB4-ANALYSIS-F82646245D | Intelligence Objects: threat_actor, attack_campaign, ioc, ttp, pattern, correlation | ANALYSIS | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:57](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-ANALYSIS-F9B37FBE2A | Insight Tables | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:332](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-F9ECAB41D8 | Clustering Analysis: Analyze clustering | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:292](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-FA0906394F | Network Topology Analysis: Analyze network topology | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:255](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-FAAEB6489B | Traffic Analysis: Analyze network traffic | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:256](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-FB1258512D | Contextual Correlation: Correlate based on context | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:207](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-FB52EA4C5C | Right to Erasure: Data deletion capabilities | ANALYSIS | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:155](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-ANALYSIS-FB61D81AFF | Use multiple algorithms for validation | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:478](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-FBFC43D9E2 | Correlation: Correlate with existing intelligence | ANALYSIS | Partial | Missing | [_pages/intelligence.md:104](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-ANALYSIS-FD917C1466 | Node Creation: Create graph nodes | ANALYSIS | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:281](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-ANALYSIS-FE68222BAC | Statistical Correlation: Data-driven relationship analysis | ANALYSIS | Partial | Missing | [_pages/advanced-features.md:75](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-AUDIT-01E0FFB5BE | Access Tracking: All operations are tracked for analytics | AUDIT | Partial | Missing | [_docs/ADVANCED_FEATURES.md:177](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-AUDIT-0583A010F7 | Compliance Reports: Compliance status reports | AUDIT | Partial | Missing | [_pages/authorization.md:226](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUDIT-0594B18EA4 | Access tracking functional | AUDIT | Partial | Missing | [TEST_RESULTS.md:139](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-AUDIT-13D642C4A9 | Audit Access: Review current permissions | AUDIT | Partial | Missing | [_pages/authorization.md:145](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUDIT-149596C173 | HIPAA: Health Insurance Portability and Accountability Act | AUDIT | Partial | Missing | [_pages/authorization.md:217](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUDIT-209DB14C43 | Activity Reports: User activity summaries | AUDIT | Partial | Missing | [_pages/authorization.md:225](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUDIT-2859C20DC5 | Role: Auditor; Create: ✗; Read: ✓; Update: ✗; Delete: ✗; Admin: ✗ | AUDIT | Partial | Missing | [_pages/authorization.md:29](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUDIT-2C142CC408 | Permission Reports: Current permission matrix | AUDIT | Partial | Missing | [_pages/authorization.md:224](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUDIT-39C2C896E0 | Audit Logging: Comprehensive audit trail | AUDIT | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:149](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-AUDIT-3B3F137E6B | Access Reports: Who has access to what | AUDIT | Partial | Missing | [_pages/authorization.md:223](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUDIT-3BAA7A7311 | PCI DSS: Payment Card Industry Data Security Standard | AUDIT | Partial | Missing | [_pages/authorization.md:218](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUDIT-3EC940F4CF | Audit Logging: Implement comprehensive audit logging | AUDIT | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:237](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-AUDIT-3F9FEE6F69 | ISO 27001: Information Security Management Systems | AUDIT | Partial | Missing | [_pages/authorization.md:220](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUDIT-4337B14BEB | Tool: get_memory; Required args: memory_id; Use: Fetch one memory (also bumps its access tracking). | AUDIT | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:20](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-AUDIT-4B0A0635E1 | Data Modifications: What data was changed | AUDIT | Partial | Missing | [_pages/authorization.md:212](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUDIT-592C9C41A8 | Access timestamps updated | AUDIT | Partial | Missing | [TEST_RESULTS.md:163](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-AUDIT-5D3DFD7930 | Regular Audits: Regular access reviews and audits | AUDIT | Partial | Missing | [_pages/authorization.md:241](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUDIT-5D58F8949F | Memory create/read/update/delete with priority, confidence, source, tags, security-focused categories, and access tracking. | AUDIT | Partial | Missing | [docs/IMPLEMENTATION_PARITY.md:12](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/IMPLEMENTATION_PARITY.md) |
| TB4-AUDIT-7C62CC67A7 | Audit Team: Read-only access to all resources | AUDIT | Partial | Missing | [_pages/authorization.md:100](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUDIT-80390F42A1 | Auditor: Read-only access for compliance and auditing | AUDIT | Partial | Missing | [_pages/authorization.md:19](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUDIT-81BD04C2A8 | Statistics include access patterns | AUDIT | Partial | Missing | [TEST_RESULTS.md:164](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-AUDIT-83841D04F5 | docs/v4/LEGACY_IMPLEMENTATION_AUDIT.md | AUDIT | Partial | Missing | [docs/v4/SPECIFICATION.md:83](SPECIFICATION.md) |
| TB4-AUDIT-9FE9F58F63 | Authentication Events: Login/logout attempts | AUDIT | Partial | Missing | [_pages/authorization.md:211](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUDIT-AC26BAD7AE | Regular security audits | AUDIT | Partial | Missing | [_pages/contributing.md:205](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-AUDIT-B4EB8742BB | System Events: System configuration changes | AUDIT | Partial | Missing | [_pages/authorization.md:213](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUDIT-BF24BD7B9E | SOX: Sarbanes-Oxley Act compliance | AUDIT | Partial | Missing | [_pages/authorization.md:216](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUDIT-C385576608 | Dependency auditing | AUDIT | Partial | Missing | [docs/v4/SPECIFICATION.md:660](SPECIFICATION.md) |
| TB4-AUDIT-D0E9D544A2 | Risk Reports: Security risk assessments | AUDIT | Partial | Missing | [_pages/authorization.md:227](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUDIT-D3610FD140 | GDPR: General Data Protection Regulation | AUDIT | Partial | Missing | [_pages/authorization.md:219](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUDIT-D464093FC5 | Permission Changes: When permissions were modified | AUDIT | Partial | Missing | [_pages/authorization.md:210](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUDIT-DADB19A44F | Memory access counts tracked | AUDIT | Partial | Missing | [TEST_RESULTS.md:162](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-AUDIT-DC29E348CD | Access Tracking: Access count incremented from 0 to 1 | AUDIT | Partial | Missing | [TEST_RESULTS.md:65](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-AUDIT-E7261ED5E6 | Local audit history | AUDIT | Partial | Missing | [docs/v4/SPECIFICATION.md:318](SPECIFICATION.md) |
| TB4-AUDIT-E95FEF7611 | Access Events: Who accessed what and when | AUDIT | Partial | Missing | [_pages/authorization.md:209](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUDIT-F59EFB166B | Access Tracking: Monitors which memories are most relevant and frequently accessed | AUDIT | Partial | Missing | [_pages/release-log.md:207](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-AUTH-00C85DBDDC | Weak password policies | AUTH | Missing | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:231](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-AUTH-024CDF92F3 | Group Permissions: Group-based access control | AUTH | Missing | Missing | [_pages/security-patterns.md:142](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-AUTH-0372EB7EB3 | Fail Secure: Deny access on system failure | AUTH | Missing | Missing | [_pages/authorization.md:235](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-03F552BEC8 | Permission Changes: Alert on permission modifications | AUTH | Missing | Missing | [_pages/authorization.md:249](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-04CAD2F989 | Team Lead: Can assign tasks and review work | AUTH | Missing | Missing | [_pages/authorization.md:33](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-08007F624F | Collaboration: Collaborate with other analysts | AUTH | Missing | Missing | [_pages/reverse-engineering.md:185](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-AUTH-08523FE513 | Separation of Duties: Separate conflicting responsibilities | AUTH | Missing | Missing | [_pages/authorization.md:233](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-0A4CB7B7EF | Regular Review: Periodic permission reviews | AUTH | Missing | Missing | [_pages/authorization.md:236](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-0B2DBEA9F2 | Interactive Session: User actively using the system | AUTH | Missing | Missing | [_pages/authorization.md:185](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-1330EC02E3 | Executive: High-level reporting and decision making | AUTH | Missing | Missing | [_pages/authorization.md:35](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-14954C7C16 | Authentication & Authorization Smells: | AUTH | Missing | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:396](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-AUTH-14DD122497 | Security Clearance: Unclassified, Confidential, Secret, Top Secret | AUTH | Missing | Missing | [_pages/authorization.md:40](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-14DE2C47CE | Retention Period: 30 days, 1 year, 5 years, Permanent | AUTH | Missing | Missing | [_pages/authorization.md:51](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-17B7170AD4 | Defense Evasion: Access token manipulation, file and directory permissions | AUTH | Missing | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:48](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-AUTH-1C4A0E2814 | TypeScript Authentication Issues: | AUTH | Missing | Missing | [_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.md:380](https://rainmana.github.io/tinybrain/_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.html) |
| TB4-AUTH-1DE488B1F4 | Access control reviews | AUTH | Missing | Missing | [docs/v4/SPECIFICATION.md:432](SPECIFICATION.md) |
| TB4-AUTH-1E607D4E0C | Sensitivity: Low, Medium, High, Critical | AUTH | Missing | Missing | [_pages/authorization.md:49](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-2140C6C6F3 | Parent Directory: Permissions inherited from parent | AUTH | Missing | Missing | [_pages/authorization.md:110](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-242B45A7EE | Other Permissions: Public access permissions | AUTH | Missing | Missing | [_pages/security-patterns.md:143](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-AUTH-2598B7A1DC | No Access: Resource is private to owner | AUTH | Missing | Missing | [_pages/authorization.md:106](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-2A90D241B9 | Session Termination: End session on logout/timeout | AUTH | Missing | Missing | [_pages/authorization.md:204](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-2B20FCCD34 | Vulnerability Patterns: | AUTH | Missing | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:14](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-AUTH-31CD25D45B | Service Session: Background service access | AUTH | Missing | Missing | [_pages/authorization.md:187](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-33F45AF7F5 | Access Control: Limit access to assessment data to authorized personnel | AUTH | Missing | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:257](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-AUTH-341E2CFBCA | Discord: Real-time chat and collaboration | AUTH | Missing | Missing | [_pages/contributing.md:257](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-AUTH-343A2B020E | Authenticated Read: Any authenticated user can read | AUTH | Missing | Missing | [_pages/authorization.md:105](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-36D71C70CC | Data Type: Intelligence, Vulnerability, Exploit, Report | AUTH | Missing | Missing | [_pages/authorization.md:48](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-3746886CE2 | Authorization | AUTH | Missing | Missing | [_pages/authorization.md:7](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-377F329361 | Experience Level: Junior, Mid-level, Senior, Expert | AUTH | Missing | Missing | [_pages/authorization.md:44](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-37CBCE28BC | Role: Security Analyst; Create: ✓; Read: ✓; Update: ✓; Delete: ✗; Admin: ✗ | AUTH | Missing | Missing | [_pages/authorization.md:25](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-37E7620015 | Classification Level: Public, Internal, Confidential, Secret | AUTH | Missing | Missing | [_pages/authorization.md:47](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-396E0498EA | T1551: Modify Authentication Process | AUTH | Missing | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:106](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-AUTH-3A5532C0DF | Authentication bypass testing | AUTH | Missing | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:184](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-AUTH-3A7132EE5F | Security Analyst: Access to security assessments and findings | AUTH | Missing | Missing | [_pages/authorization.md:15](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-3C3BC263A9 | Revoke Access: Remove existing permissions | AUTH | Missing | Missing | [_pages/authorization.md:143](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-413C015DC9 | Device: Corporate, Personal, Mobile, Kiosk | AUTH | Missing | Missing | [_pages/authorization.md:57](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-42B115D5DE | Session Timeout: Automatic logout after inactivity | AUTH | Missing | Missing | [_pages/authorization.md:192](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-43CB9945FF | Check file permissions | AUTH | Missing | Missing | [_docs/ai-integration/CURSOR_SETUP.md:168](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-AUTH-4489428B61 | Missing access control on API endpoints | AUTH | Missing | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:33](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-AUTH-48EFF39EC3 | Custom: Specific permissions for specific users | AUTH | Missing | Missing | [_pages/authorization.md:107](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-497F2B19EE | Modify Access: Change permission levels | AUTH | Missing | Missing | [_pages/authorization.md:144](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-4A02DE9125 | Department: Security, IT, Management, Legal | AUTH | Missing | Missing | [_pages/authorization.md:41](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-4A042146A0 | Least-privilege filesystem permissions | AUTH | Missing | Missing | [docs/v4/SPECIFICATION.md:653](SPECIFICATION.md) |
| TB4-AUTH-4A46F3AC71 | Real-time Collaboration: | AUTH | Missing | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:308](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-AUTH-4B6BDCD1F2 | [ ] Multi-User Support: User authentication and access controls | AUTH | Missing | Missing | [_pages/release-log.md:236](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-AUTH-4D15A26AF0 | Permission Matrix: Map roles to specific permissions | AUTH | Missing | Missing | [_pages/security-patterns.md:128](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-AUTH-4DFB3B0416 | Full Control: Complete access to owned resources | AUTH | Missing | Missing | [_pages/authorization.md:90](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-55FECB61BE | External Team: Limited access to specific resources | AUTH | Missing | Missing | [_pages/authorization.md:101](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-568A526E07 | Access Controls: Role-based access control ready | AUTH | Missing | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:147](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-AUTH-5735E0407E | Risk Level: Low, Medium, High, Critical | AUTH | Missing | Missing | [_pages/authorization.md:58](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-57D45904D8 | Security Team: Access to security-related resources | AUTH | Missing | Missing | [_pages/authorization.md:97](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-5836064797 | Physical Security: Facility reconnaissance, access control analysis | AUTH | Missing | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:23](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-AUTH-5AF74A2645 | Implement proper authentication | AUTH | Missing | Missing | [_pages/contributing.md:191](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-AUTH-5BDFF2E18E | Role Inheritance: Role inheritance and delegation | AUTH | Missing | Missing | [_pages/security-patterns.md:131](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-AUTH-5C094A6D5A | A01:2021 - Broken Access Control | AUTH | Missing | Missing | [_pages/security-patterns.md:55](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-AUTH-5F04014739 | CWE-306: Missing Authentication for Critical Function | AUTH | Missing | Missing | [_docs/security-patterns/CWE_SECURITY_PATTERNS.md:439](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_SECURITY_PATTERNS.html) |
| TB4-AUTH-5F798761E0 | Role: Incident Responder; Create: ✓; Read: ✓; Update: ✓; Delete: ✗; Admin: ✗ | AUTH | Missing | Missing | [_pages/authorization.md:28](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-61DDA69381 | Read: View content and metadata | AUTH | Missing | Missing | [_pages/authorization.md:92](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-62801C10E3 | Go Authentication Issues: | AUTH | Missing | Missing | [_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.md:298](https://rainmana.github.io/tinybrain/_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.html) |
| TB4-AUTH-6287C2A3ED | Authentication and authorization | AUTH | Missing | Missing | [docs/v4/SPECIFICATION.md:657](SPECIFICATION.md) |
| TB4-AUTH-630EA86ABD | Activity Monitoring: Track user activities | AUTH | Missing | Missing | [_pages/authorization.md:202](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-63981D6B42 | Execute: Run scripts and tools | AUTH | Missing | Missing | [_pages/authorization.md:93](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-65B6A5642B | Authorization: System checks user permissions | AUTH | Missing | Missing | [_pages/authorization.md:200](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-66B6D8D24D | A01: Broken Access Control | AUTH | Missing | Missing | [_docs/security-patterns/TINYBRAIN_SECURITY_TEMPLATES.md:146](https://rainmana.github.io/tinybrain/_docs/security-patterns/TINYBRAIN_SECURITY_TEMPLATES.html) |
| TB4-AUTH-684D5BAC2B | Insecure direct object references (IDOR) | AUTH | Missing | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:32](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-AUTH-6CEEA0B7C0 | Defense in Depth: Multiple layers of security | AUTH | Missing | Missing | [_pages/authorization.md:234](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-6D4B4344A3 | PHP Authentication Issues: | AUTH | Missing | Missing | [_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.md:174](https://rainmana.github.io/tinybrain/_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.html) |
| TB4-AUTH-6D784D8C56 | ❌ No authentication bypassing | AUTH | Missing | Missing | [OFFICIAL_DATA_SOURCES.md:82](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-AUTH-6F2174AC8D | Verify database permissions | AUTH | Missing | Missing | [test_scenarios/quick_test_guide.md:96](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/quick_test_guide.md) |
| TB4-AUTH-6F8C11A409 | Authorization Templates: RBAC, ABAC, and DAC access control patterns | AUTH | Missing | Missing | [_pages/release-log.md:199](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-AUTH-72CA6CFF61 | Public Read: Anyone can read the resource | AUTH | Missing | Missing | [_pages/authorization.md:104](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-7362013102 | Decision Engine: Access decision evaluation | AUTH | Missing | Missing | [_pages/security-patterns.md:138](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-AUTH-7389F3CA52 | Resource Attributes: Resource properties and metadata | AUTH | Missing | Missing | [_pages/security-patterns.md:135](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-AUTH-76FD66A952 | Documentation: Document all access control decisions | AUTH | Missing | Missing | [_pages/authorization.md:242](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-7A3845589F | Management Team: Access to reports and summaries | AUTH | Missing | Missing | [_pages/authorization.md:99](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-7E969E3678 | User Attributes: User characteristics and properties | AUTH | Missing | Missing | [_pages/security-patterns.md:134](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-AUTH-7EAFED421F | Privilege escalation vulnerabilities | AUTH | Missing | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:34](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-AUTH-816ADC4925 | WCF Security: Service authentication, message security | AUTH | Missing | Missing | [_pages/security-patterns.md:84](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-AUTH-82F8F3D295 | Authentication-related search working | AUTH | Missing | Missing | [INTEGRATION_TEST_RESULTS.md:44](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-AUTH-8492E757B7 | Implement proper access controls | AUTH | Missing | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:375](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-AUTH-85F1F80054 | Group Membership: Permissions from group membership | AUTH | Missing | Missing | [_pages/authorization.md:111](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-866F98220B | Authentication through environment variables or secure credential storage | AUTH | Missing | Missing | [docs/v4/SPECIFICATION.md:188](SPECIFICATION.md) |
| TB4-AUTH-872CC46F85 | ACL Structure | AUTH | Missing | Missing | [_pages/authorization.md:117](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-88B1AA96B1 | Administrator: Full system access and configuration | AUTH | Missing | Missing | [_pages/authorization.md:14](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-8AF2675774 | Permission Inheritance: Permission inheritance rules | AUTH | Missing | Missing | [_pages/security-patterns.md:144](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-AUTH-8BD4A15414 | Project Manager: Can oversee multiple assessments | AUTH | Missing | Missing | [_pages/authorization.md:34](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-8BD84F6255 | Session Encryption: Encrypt session data | AUTH | Missing | Missing | [_pages/authorization.md:195](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-8C54D17E2E | Permission Granularity: Fine-grained permission control | AUTH | Missing | Missing | [_pages/authorization.md:240](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-8D9306B3B3 | Modify: Change content and metadata | AUTH | Missing | Missing | [_pages/authorization.md:91](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-8EDF3CF96F | Unusual Access: Alert on unusual access patterns | AUTH | Missing | Missing | [_pages/authorization.md:247](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-94970985FC | Location: On-site, Remote, Field | AUTH | Missing | Missing | [_pages/authorization.md:42](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-96E2B393B5 | Authorization Problems: Access control bypass, privilege escalation | AUTH | Missing | Missing | [_pages/security-patterns.md:78](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-AUTH-97A00FBC4A | Network: Internal, VPN, Public, Air-gapped | AUTH | Missing | Missing | [_pages/authorization.md:56](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-99A923A89E | Java Authentication Issues: | AUTH | Missing | Missing | [_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.md:52](https://rainmana.github.io/tinybrain/_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.html) |
| TB4-AUTH-9A17959135 | Time: Business hours, After hours, Weekends | AUTH | Missing | Missing | [_pages/authorization.md:54](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-9D5D596949 | Intelligence Analyst: Access to intelligence gathering and analysis | AUTH | Missing | Missing | [_pages/authorization.md:17](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-9EC6563292 | Missing authorization checks before data access | AUTH | Missing | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:30](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-AUTH-9EE4543754 | Access Control Lists: ACL management and enforcement | AUTH | Missing | Missing | [_pages/security-patterns.md:145](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-AUTH-9F2F202A2C | No mandatory accounts, subscriptions, API keys, remote authentication, or internet access for local core functionality. | AUTH | Missing | Missing | [docs/v4/SPECIFICATION.md:65](SPECIFICATION.md) |
| TB4-AUTH-A13FC60309 | T1550: Use Alternate Authentication Material | AUTH | Missing | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:105](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-AUTH-A5AC8DF27E | User Roles: Define user roles and permissions | AUTH | Missing | Missing | [_pages/security-patterns.md:127](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-AUTH-A921CA1DE9 | Least Privilege: Grant minimum necessary permissions | AUTH | Missing | Missing | [_pages/authorization.md:232](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-A92D89A2D9 | Authentication: User authenticates with credentials | AUTH | Missing | Missing | [_pages/authorization.md:199](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-AA1FC47C88 | Policy Rules | AUTH | Missing | Missing | [_pages/authorization.md:60](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-AA45A560CB | Role: Administrator; Create: ✓; Read: ✓; Update: ✓; Delete: ✓; Admin: ✓ | AUTH | Missing | Missing | [_pages/authorization.md:24](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-AB461F8671 | Environment Attributes: Environmental context and conditions | AUTH | Missing | Missing | [_pages/security-patterns.md:136](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-AUTH-ABF4A6EB07 | Role Design: Design roles based on job functions | AUTH | Missing | Missing | [_pages/authorization.md:239](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-ACB9837FEC | Collaboration: Share sessions with team members | AUTH | Missing | Missing | [_pages/advanced-features.md:43](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-AUTH-B27B1947AB | API Keys | AUTH | Missing | Missing | [_pages/api-reference.md:656](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-AUTH-B3F4C97326 | C# Authentication Issues: | AUTH | Missing | Missing | [_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.md:114](https://rainmana.github.io/tinybrain/_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.html) |
| TB4-AUTH-B46ACCACAC | Insecure session handling | AUTH | Missing | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:234](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-AUTH-B51EE318E7 | A07:2021 - Identification and Authentication Failures | AUTH | Missing | Missing | [_pages/security-patterns.md:61](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-AUTH-B5931A4B06 | Dynamic Roles: Support for dynamic role assignment | AUTH | Missing | Missing | [_pages/security-patterns.md:130](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-AUTH-B7141D2F64 | Session Renewal: Extend session if needed | AUTH | Missing | Missing | [_pages/authorization.md:203](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-BCF30E15BE | Hierarchical Roles: Implement role hierarchies | AUTH | Missing | Missing | [_pages/security-patterns.md:129](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-AUTH-BE1E7CBA2E | Incident Responder: Access to incident response tools and data | AUTH | Missing | Missing | [_pages/authorization.md:18](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-BE99CEBCC3 | API Session: Programmatic access via API | AUTH | Missing | Missing | [_pages/authorization.md:186](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-BEE9408F26 | Privilege Escalation: Alert on privilege changes | AUTH | Missing | Missing | [_pages/authorization.md:246](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-C04DCC46AD | Session Monitoring: Monitor for suspicious activity | AUTH | Missing | Missing | [_pages/authorization.md:196](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-C09CE4D799 | Team Collaboration: Team-based security assessment | AUTH | Missing | Missing | [_pages/ai-integration.md:112](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-AUTH-C21C8C498E | Owner: Individual, Team, Department, Organization | AUTH | Missing | Missing | [_pages/authorization.md:50](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-C2AECD0D97 | Exploitation Techniques: | AUTH | Missing | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:36](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-AUTH-C2CAD89C0F | Explicit Override: Specific permissions override inherited | AUTH | Missing | Missing | [_pages/authorization.md:113](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-C40B43FBB7 | Training: Train users on access control policies | AUTH | Missing | Missing | [_pages/authorization.md:243](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-C41EA73731 | Session Creation: Create secure session token | AUTH | Missing | Missing | [_pages/authorization.md:201](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-C4CA68BAB9 | Owner Permissions: Resource owner permissions | AUTH | Missing | Missing | [_pages/security-patterns.md:141](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-AUTH-C8426C9AA6 | Session management flaws | AUTH | Missing | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:232](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-AUTH-C963CC4331 | Batch Session: Bulk processing access | AUTH | Missing | Missing | [_pages/authorization.md:188](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-C996687E4C | Tags: ["sql-injection", "authentication", "critical", "login"] | AUTH | Missing | Missing | [TEST_RESULTS.md:50](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-AUTH-C9AC8C418A | Collaboration with explicit access controls | AUTH | Missing | Missing | [docs/v4/SPECIFICATION.md:327](SPECIFICATION.md) |
| TB4-AUTH-CB4E538456 | T1556: Modify Authentication Process | AUTH | Missing | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:111](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-AUTH-D18FA4D059 | Role Assignment: Permissions from assigned roles | AUTH | Missing | Missing | [_pages/authorization.md:112](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-D7CA3868E8 | Authorization Templates: Access control and permission patterns | AUTH | Missing | Missing | [_pages/advanced-features.md:92](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-AUTH-DA0A9EB693 | Location: Office, Remote, Field, Client site | AUTH | Missing | Missing | [_pages/authorization.md:55](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-DA8A826CD1 | Authentication bypass vulnerabilities | AUTH | Missing | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:235](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-AUTH-DC67C22E30 | Access Control: Implement role-based access control | AUTH | Missing | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:235](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-AUTH-DD17E3EA6B | Authentication: Use strong authentication mechanisms | AUTH | Missing | Missing | [_pages/ai-integration.md:331](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-AUTH-DFF77E3E33 | Certification: CISSP, CISM, CEH, OSCP | AUTH | Missing | Missing | [_pages/authorization.md:43](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-E4CC244600 | Compliance Violations: Alert on policy violations | AUTH | Missing | Missing | [_pages/authorization.md:250](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-E52CF68AED | CWE-732: Incorrect Permission Assignment for Critical Resource | AUTH | Missing | Missing | [_docs/security-patterns/CWE_SECURITY_PATTERNS.md:474](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_SECURITY_PATTERNS.html) |
| TB4-AUTH-E9BBD47E2B | Authentication Issues: Weak authentication, session management | AUTH | Missing | Missing | [_pages/security-patterns.md:77](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-AUTH-EAFA387F50 | Concurrent Sessions: Limit number of active sessions | AUTH | Missing | Missing | [_pages/authorization.md:193](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-EDDE81D2CD | Failed Authentication: Alert on failed login attempts | AUTH | Missing | Missing | [_pages/authorization.md:248](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-EDF2D9F9E0 | [ ] Multi-user support with access controls | AUTH | Missing | Missing | [README.md:690](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-AUTH-EE4F1132F9 | Direct object references without validation | AUTH | Missing | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:31](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-AUTH-EEBB4ACF80 | Emergency Session: Emergency access procedures | AUTH | Missing | Missing | [_pages/authorization.md:189](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-EF8C233130 | Ruby Authentication Issues: | AUTH | Missing | Missing | [_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.md:240](https://rainmana.github.io/tinybrain/_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.html) |
| TB4-AUTH-F09AF349B0 | Policy Rules: Access control policy definitions | AUTH | Missing | Missing | [_pages/security-patterns.md:137](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-AUTH-F2607B0181 | Penetration Tester: Access to testing tools and exploit development | AUTH | Missing | Missing | [_pages/authorization.md:16](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-F3CD33DBFD | Identity Management: Authentication and authorization testing | AUTH | Missing | Missing | [_pages/security-patterns.md:69](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-AUTH-F3E6AA44E2 | Role: Intelligence Analyst; Create: ✓; Read: ✓; Update: ✓; Delete: ✗; Admin: ✗ | AUTH | Missing | Missing | [_pages/authorization.md:27](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-F4BFC9AC37 | Expire Access: Set expiration dates | AUTH | Missing | Missing | [_pages/authorization.md:146](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-F6BA6E1247 | passport: Authentication middleware | AUTH | Missing | Missing | [test_scenarios/code_review_test.md:19](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/code_review_test.md) |
| TB4-AUTH-F720D08AA9 | Delete: Remove resources | AUTH | Missing | Missing | [_pages/authorization.md:94](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-F9E04976DD | Intelligence Team: Access to intelligence data | AUTH | Missing | Missing | [_pages/authorization.md:98](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-FB955D8C6F | Grant Access: Add new permissions | AUTH | Missing | Missing | [_pages/authorization.md:142](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-FF4A99B1D3 | Senior Security Analyst: Can manage junior analysts | AUTH | Missing | Missing | [_pages/authorization.md:32](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-AUTH-FF5271C4A1 | Role: Penetration Tester; Create: ✓; Read: ✓; Update: ✓; Delete: ✗; Admin: ✗ | AUTH | Missing | Missing | [_pages/authorization.md:26](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-BACKUP-055132E998 | Automatic Migration: Collections created automatically on startup | BACKUP | Missing | Missing | [_pages/release-log.md:94](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-BACKUP-0B23E020FA | import_session_data - Import session data | BACKUP | Missing | Missing | [README.md:129](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-BACKUP-0B929BAD4E | Crash recovery | BACKUP | Missing | Missing | [docs/v4/SPECIFICATION.md:162](SPECIFICATION.md) |
| TB4-BACKUP-0C453C8F4A | Report unmappable fields | BACKUP | Missing | Missing | [docs/v4/SPECIFICATION.md:695](SPECIFICATION.md) |
| TB4-BACKUP-0E9E9E8020 | Export/Import: Backup and restore memory data | BACKUP | Missing | Missing | [_docs/ADVANCED_FEATURES.md:164](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-BACKUP-0FD55A4301 | Default Port: Changed from 8080 to 8090 | BACKUP | Missing | Missing | [_pages/release-log.md:100](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-BACKUP-137B80B981 | Maintain source attribution and timestamps | BACKUP | Missing | Missing | [docs/v4/SPECIFICATION.md:693](SPECIFICATION.md) |
| TB4-BACKUP-1A73249FB2 | Migration tests | BACKUP | Missing | Missing | [docs/v4/SPECIFICATION.md:719](SPECIFICATION.md) |
| TB4-BACKUP-1BCCDA3B81 | Identify orphaned records | BACKUP | Missing | Missing | [docs/v4/SPECIFICATION.md:696](SPECIFICATION.md) |
| TB4-BACKUP-1E98549DB2 | Error recovery and retry logic | BACKUP | Missing | Missing | [OFFICIAL_DATA_SOURCES.md:66](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-BACKUP-2243BE167A | Zero Downtime: Seamless transition with no data loss | BACKUP | Missing | Missing | [_pages/release-log.md:97](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-BACKUP-266344A182 | Support dry-run inspection | BACKUP | Missing | Missing | [docs/v4/SPECIFICATION.md:691](SPECIFICATION.md) |
| TB4-BACKUP-30452B2185 | Produce verifiable migration statistics | BACKUP | Missing | Missing | [docs/v4/SPECIFICATION.md:698](SPECIFICATION.md) |
| TB4-BACKUP-360E2BA956 | Recovery Patterns: Incident recovery patterns | BACKUP | Missing | Missing | [_pages/security-patterns.md:184](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-BACKUP-3C03AE75A3 | Provide migration paths for existing data | BACKUP | Missing | Missing | [ENHANCED_MEMORY_CATEGORIES.md:297](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-BACKUP-3D67164FE2 | Admin Interface: New web dashboard available | BACKUP | Missing | Missing | [_pages/release-log.md:101](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-BACKUP-3F15FD55D4 | Backup integrity verification | BACKUP | Missing | Missing | [docs/v4/SPECIFICATION.md:668](SPECIFICATION.md) |
| TB4-BACKUP-4096BAABAF | Schema migrations | BACKUP | Missing | Missing | [docs/v4/SPECIFICATION.md:159](SPECIFICATION.md) |
| TB4-BACKUP-441F21DFF4 | Error Handling: Comprehensive error handling and recovery | BACKUP | Missing | Missing | [_pages/release-log.md:160](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-BACKUP-4BBCBBB2CE | Backup & Recovery: Automated backup and recovery | BACKUP | Missing | Missing | [_pages/advanced-features.md:113](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-BACKUP-53E1AB9648 | Single Binary Deployment: Complete migration to PocketBase backend | BACKUP | Missing | Missing | [_pages/release-log.md:16](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-BACKUP-63569AE2B0 | Data Compatibility: All existing data structures maintained | BACKUP | Missing | Missing | [_pages/release-log.md:95](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-BACKUP-641A39C8A7 | Movement Patterns: Track movement and migration patterns | BACKUP | Missing | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:157](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-BACKUP-6F89A358AA | Read the existing database without modifying it | BACKUP | Missing | Missing | [docs/v4/SPECIFICATION.md:690](SPECIFICATION.md) |
| TB4-BACKUP-7D73B39524 | Backup and restoration | BACKUP | Missing | Missing | [docs/v4/SPECIFICATION.md:160](SPECIFICATION.md) |
| TB4-BACKUP-7FBD8E0165 | Preserve relationships and session membership | BACKUP | Missing | Missing | [docs/v4/SPECIFICATION.md:694](SPECIFICATION.md) |
| TB4-BACKUP-85AE048AAE | Backup: Maintain backups of analysis data | BACKUP | Missing | Missing | [_pages/reverse-engineering.md:183](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-BACKUP-88196B6904 | T1490: Inhibit System Recovery | BACKUP | Missing | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:75](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-BACKUP-8FF2AD2D13 | Support interrupted migration recovery | BACKUP | Missing | Missing | [docs/v4/SPECIFICATION.md:699](SPECIFICATION.md) |
| TB4-BACKUP-937E2C4DCB | Data Directory: Same data directory structure maintained | BACKUP | Missing | Missing | [_pages/release-log.md:103](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-BACKUP-9739DF0C19 | Export/Import: Complete session data portability | BACKUP | Missing | Missing | [_pages/release-log.md:154](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-BACKUP-9B41081F98 | Exportable session data for sharing and backup | BACKUP | Missing | Missing | [test_scenarios/prompt_templates.md:206](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/prompt_templates.md) |
| TB4-BACKUP-B6AE30FC78 | Provide a migration report | BACKUP | Missing | Missing | [docs/v4/SPECIFICATION.md:700](SPECIFICATION.md) |
| TB4-BACKUP-C51FB1D522 | Backup administration | BACKUP | Missing | Missing | [docs/v4/SPECIFICATION.md:567](SPECIFICATION.md) |
| TB4-BACKUP-C52596CC99 | Implement legacy migration. | BACKUP | Missing | Missing | [docs/v4/SPECIFICATION.md:832](SPECIFICATION.md) |
| TB4-BACKUP-CB00E503D0 | REST API: Additional REST API endpoints | BACKUP | Missing | Missing | [_pages/release-log.md:102](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-BACKUP-D046C88DDC | Preserve original record identifiers where feasible | BACKUP | Missing | Missing | [docs/v4/SPECIFICATION.md:692](SPECIFICATION.md) |
| TB4-BACKUP-DCBF4B064A | recovers: Recovery technique | BACKUP | Missing | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:268](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-BACKUP-E38D0BE1F1 | Backup and restore tests | BACKUP | Missing | Missing | [docs/v4/SPECIFICATION.md:720](SPECIFICATION.md) |
| TB4-BACKUP-E7F952C0D1 | export_session_data - Export session data | BACKUP | Missing | Missing | [README.md:128](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-BACKUP-EAD5C4342F | Establish the typed data model and migration framework. | BACKUP | Missing | Missing | [docs/v4/SPECIFICATION.md:823](SPECIFICATION.md) |
| TB4-BACKUP-EBC5128339 | Preserve legacy assessments as attributed metadata | BACKUP | Missing | Missing | [docs/v4/SPECIFICATION.md:697](SPECIFICATION.md) |
| TB4-BACKUP-F282CFD75D | API Compatibility: All MCP endpoints remain unchanged | BACKUP | Missing | Missing | [_pages/release-log.md:96](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-BACKUP-FA63B5B7B3 | Backup restoration preserves graph integrity. | BACKUP | Missing | Missing | [docs/v4/SPECIFICATION.md:747](SPECIFICATION.md) |
| TB4-BACKUP-FD4CCE04D9 | Migration, backup, restoration, and engagement isolation work. | BACKUP | Missing | Missing | [docs/v4/SPECIFICATION.md:856](SPECIFICATION.md) |
| TB4-BATCH-3A5057F298 | Batch Operations: Bulk create, update, and delete operations | BATCH | Partial | Missing | [_pages/release-log.md:147](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-BATCH-3D626F9E62 | create_memory_from_template - Create memories from templates | BATCH | Partial | Missing | [README.md:133](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-BATCH-4387794EA9 | batch_update_memories - Bulk update memory entries | BATCH | Partial | Missing | [README.md:135](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-BATCH-4D2E8874D7 | Tool: batch_update_memories; Required args: memory_updates; Use: Update many at once. | BATCH | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:64](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-BATCH-5EF4A8A797 | get_detailed_memory_info - Get detailed memory debugging info | BATCH | Partial | Missing | [README.md:137](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-BATCH-66E02FBCA6 | Tool: batch_delete_memories; Required args: memory_ids; Use: Delete many at once. | BATCH | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:65](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-BATCH-7244443C11 | Batch ingestion | BATCH | Partial | Missing | [docs/v4/SPECIFICATION.md:767](SPECIFICATION.md) |
| TB4-BATCH-83A09914D6 | get_security_templates - Get predefined security templates | BATCH | Partial | Missing | [README.md:132](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-BATCH-873A426ED9 | Batch operations | BATCH | Partial | Missing | [docs/v4/SPECIFICATION.md:311](SPECIFICATION.md) |
| TB4-BATCH-93ED87A8B9 | ❌ No bulk API calls without rate limiting | BATCH | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:81](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-BATCH-9CFF07BF1D | Batch Operations: Bulk memory management operations | BATCH | Partial | Missing | [_docs/ADVANCED_FEATURES.md:167](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-BATCH-B451BBFE67 | Batch Operations: Bulk memory operations | BATCH | Partial | Missing | [_pages/release-log.md:217](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-BATCH-B4FAFEC79C | batch_create_memories - Bulk create memory entries | BATCH | Partial | Missing | [README.md:134](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-BATCH-C37069BB35 | Batch Operations: | BATCH | Partial | Missing | [_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.md:223](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.html) |
| TB4-BATCH-D78CA23BBB | Tool: batch_create_memories; Required args: session_id, memory_requests; Use: Store many at once. | BATCH | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:63](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-BATCH-EAED752C8E | Respectful Usage: No aggressive polling or bulk requests | BATCH | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:36](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-CLI-01218159C8 | Single Binary: Everything in one executable with zero configuration | CLI | Partial | Missing | [README.md:301](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-CLI-051C9AFDA9 | TINYBRAIN_HOST: HTTP listen host in serve mode (default: 127.0.0.1) | CLI | Partial | Missing | [README.md:590](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-CLI-070442E597 | Embedded Database: SQLite database file managed by the binary | CLI | Partial | Missing | [README.md:525](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-CLI-0742AAC68E | Docker Support: Containerized deployment ready | CLI | Partial | Missing | [_pages/release-log.md:229](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-CLI-0BE0F963A0 | No External Dependencies: Works anywhere Go runs; CGO-free cross-compilation | CLI | Partial | Missing | [README.md:524](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-CLI-104F3E610E | CLI | CLI | Partial | Missing | [docs/v4/SPECIFICATION.md:543](SPECIFICATION.md) |
| TB4-CLI-12578298CC | Linux (x86_64): tinybrain_*_Linux_x86_64.tar.gz | CLI | Partial | Missing | [README.md:203](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-CLI-141A41096A | Document configuration options | CLI | Partial | Missing | [_pages/contributing.md:182](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-CLI-161AF3BFD2 | Kubernetes Deployment | CLI | Partial | Missing | [_pages/integration.md:233](https://rainmana.github.io/tinybrain/integration/) |
| TB4-CLI-264DCFF1B5 | macOS (Intel): tinybrain_*_Darwin_x86_64.tar.gz | CLI | Partial | Missing | [README.md:202](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-CLI-2B828FA70A | Option 4: Docker | CLI | Partial | Missing | [README.md:241](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-CLI-2DE4F7CB21 | CLI acceptance tests | CLI | Partial | Missing | [docs/v4/SPECIFICATION.md:715](SPECIFICATION.md) |
| TB4-CLI-2E185DD0BD | Explicit connection configuration | CLI | Partial | Missing | [docs/v4/SPECIFICATION.md:171](SPECIFICATION.md) |
| TB4-CLI-2F723FF0DB | Option 2: Install from Source with go install | CLI | Partial | Missing | [README.md:220](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-CLI-30937B0613 | Simple Installation: go install github.com/rainmana/tinybrain/v3/cmd/tinybrain@latest | CLI | Partial | Missing | [README.md:92](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-CLI-33D824700A | Docker (optional) | CLI | Partial | Missing | [_pages/contributing.md:16](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-CLI-36E64ED876 | Quick Start: Updated installation and usage instructions | CLI | Partial | Missing | [_pages/release-log.md:66](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-CLI-4A90E9AB69 | Explicit user configuration | CLI | Partial | Missing | [docs/v4/SPECIFICATION.md:184](SPECIFICATION.md) |
| TB4-CLI-54A8FA85B1 | Claude Code Plugin | CLI | Partial | Missing | [_pages/getting-started.md:18](https://rainmana.github.io/tinybrain/getting-started/) |
| TB4-CLI-86B8872B79 | Health check: http://127.0.0.1:8090/health | CLI | Partial | Missing | [README.md:599](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-CLI-8778541FC8 | Configuration requirements | CLI | Partial | Missing | [docs/v4/SPECIFICATION.md:799](SPECIFICATION.md) |
| TB4-CLI-8D05061885 | Implement the CLI and core MCP interface. | CLI | Partial | Missing | [docs/v4/SPECIFICATION.md:826](SPECIFICATION.md) |
| TB4-CLI-90A283F34C | Data Persistence: All data automatically persisted across restarts | CLI | Partial | Missing | [README.md:529](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-CLI-90F88AB2FE | Environment Variables | CLI | Partial | Missing | [_pages/getting-started.md:135](https://rainmana.github.io/tinybrain/getting-started/) |
| TB4-CLI-9225D14C28 | Embedded Database: SQLite database embedded in the binary | CLI | Partial | Missing | [index.md:133](https://rainmana.github.io/tinybrain/) |
| TB4-CLI-9D88263648 | Zero Configuration: Works out of the box with sensible defaults | CLI | Partial | Missing | [index.md:137](https://rainmana.github.io/tinybrain/) |
| TB4-CLI-A02236DD0B | Single Binary Deployment: No external dependencies, works anywhere Go runs | CLI | Partial | Missing | [index.md:132](https://rainmana.github.io/tinybrain/) |
| TB4-CLI-A3BEDBF4F1 | Zero Configuration: Works out of the box with minimal setup | CLI | Partial | Missing | [_pages/release-log.md:20](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-CLI-A72121D4C2 | MCP Client Configuration | CLI | Partial | Missing | [README.md:374](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-CLI-A8E8896137 | Windows: tinybrain_*_Windows_x86_64.zip | CLI | Partial | Missing | [README.md:205](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-CLI-AA56D20820 | Data Directory Structure | CLI | Partial | Missing | [README.md:602](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-CLI-AC8EACFD21 | From Source | CLI | Partial | Missing | [index.md:68](https://rainmana.github.io/tinybrain/) |
| TB4-CLI-AF9F79A369 | Docker | CLI | Partial | Missing | [_pages/getting-started.md:22](https://rainmana.github.io/tinybrain/getting-started/) |
| TB4-CLI-B0061E7DBE | PocketBase Configuration | CLI | Partial | Missing | [_pages/getting-started.md:121](https://rainmana.github.io/tinybrain/getting-started/) |
| TB4-CLI-B5A24257DF | Binary not found: Ensure $GOPATH/bin or $GOBIN is in your PATH | CLI | Partial | Missing | [README.md:371](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-CLI-B79B7EEC8D | Linux (ARM64): tinybrain_*_Linux_arm64.tar.gz | CLI | Partial | Missing | [README.md:204](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-CLI-BC44294798 | From Source (Recommended) | CLI | Partial | Missing | [_pages/getting-started.md:11](https://rainmana.github.io/tinybrain/getting-started/) |
| TB4-CLI-C490B4C0B8 | TINYBRAIN_HTTP: Set to false to disable the HTTP API in serve mode | CLI | Partial | Missing | [README.md:592](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-CLI-DABAD919EC | macOS (Apple Silicon): tinybrain_*_Darwin_arm64.tar.gz | CLI | Partial | Missing | [README.md:201](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-CLI-DDAE056F7D | Checksum errors: Wait a few minutes after a new release, or temporarily use GOSUMDB=off | CLI | Partial | Missing | [README.md:372](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-CLI-DE2DA0E100 | Dockerfile aligned to Go 1.24 and pure-Go SQLite. | CLI | Partial | Missing | [docs/IMPLEMENTATION_PARITY.md:56](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/IMPLEMENTATION_PARITY.md) |
| TB4-CLI-DF4619C842 | Pre-built Binaries | CLI | Partial | Missing | [_pages/getting-started.md:28](https://rainmana.github.io/tinybrain/getting-started/) |
| TB4-CLI-E19250D9A1 | Ability to disable remote operation without breaking the local configuration | CLI | Partial | Missing | [docs/v4/SPECIFICATION.md:189](SPECIFICATION.md) |
| TB4-CLI-E8D57DEE90 | Option 3: Clone and Build Locally | CLI | Partial | Missing | [README.md:233](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-CLI-E9FCAA95D1 | Docker Support | CLI | Partial | Missing | [_pages/integration.md:219](https://rainmana.github.io/tinybrain/integration/) |
| TB4-CLI-EE4698F6A3 | "module path must match major version" error: Include the /v3 in the path — go install github.com/rainmana/tinybrain/v3/cmd/tinybrain@latest | CLI | Partial | Missing | [README.md:370](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-CLI-EE686076B8 | TINYBRAIN_PORT: HTTP listen port in serve mode (default: 8090) | CLI | Partial | Missing | [README.md:591](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-CLI-F00F5A19B8 | 🐳 Docker Deployment | CLI | Partial | Missing | [README.md:557](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-CLI-F579B83343 | Install dependencies: | CLI | Partial | Missing | [_pages/contributing.md:26](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-CLI-F94C83C285 | Claude Code Plugin (MCP server + skills in one install) | CLI | Partial | Missing | [README.md:248](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-CLIENT-0000AAB1CF | tinybrain-ctf — CTF and practice-box workflow: track recon, hypotheses, and working | CLIENT | Partial | Missing | [_pages/claude-plugin.md:54](https://rainmana.github.io/tinybrain/claude-plugin/) |
| TB4-CLIENT-00387DAC84 | Vulnerability scanning | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:198](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-00DCE60915 | Knowledge is preserved for future assessments in a centralized system | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:329](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-00F8F7C663 | Ghidra: NSA's reverse engineering framework | CLIENT | Partial | Missing | [_pages/ai-integration.md:126](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-CLIENT-01049D84C9 | Sensitive Data: Never store sensitive target data outside TinyBrain | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:255](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-02F605AFCB | Document Authorization: All assessments must have proper written authorization | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:249](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-031DC6F940 | AI Assistant Configurations | CLIENT | Partial | Missing | [README.md:621](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-CLIENT-054E17DEB5 | Restart Cursor | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:169](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-05A26FEA87 | ✅ Quality validation before task completion | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:179](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-06C58F7F1C | APT Simulation: Advanced persistent threat techniques | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:107](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-06DE601FBB | Cursor IDE Integration | CLIENT | Partial | Missing | [_pages/ai-integration.md:78](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-CLIENT-095E8A4DC3 | 🔧 Add your MCP servers (clear-thought, stochastic-thinking, etc.) | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:62](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-099D6084ED | tinybrain-threat-intel — intelligence analysis and threat modeling: indicators, actors, | CLIENT | Partial | Missing | [_pages/claude-plugin.md:56](https://rainmana.github.io/tinybrain/claude-plugin/) |
| TB4-CLIENT-09EB93A4A1 | Documentation: Document all testing steps and results | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:262](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-0A2A962770 | Session management testing | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:185](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-0BE5C8F777 | ✅ Comprehensive reports generated from TinyBrain data | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:180](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-0C8CD86A4B | Reports are comprehensive and professional with input from all assistants | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:328](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-0F69AAB49B | Code Analysis: Analyze code for security vulnerabilities | CLIENT | Partial | Missing | [_pages/ai-integration.md:96](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-CLIENT-0F781B9934 | Progress tracking | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:193](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-10C77E1FCC | Legal Compliance with applicable regulations | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:11](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-11E996BF55 | For Roo (.roo-mode): | CLIENT | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:92](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-CLIENT-12DBE9DA03 | Custom script development | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:200](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-1436A79CBB | Docker Support | CLIENT | Partial | Missing | [_pages/ai-integration.md:223](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-CLIENT-145C1669EA | Model Context Protocol (MCP) | CLIENT | Partial | Missing | [_pages/ai-integration.md:17](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-CLIENT-146E0742AD | Business logic testing | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:186](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-185C23ABB9 | Test physical security controls (where explicitly authorized) | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:20](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-193101239F | Step 2: Customize for Your Needs (Optional) | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:14](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-19BC02D27C | 🔧 Configure your assessment phases and methodology | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:65](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-1AE1025B7C | Consistent categorization across all AI assistants | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:277](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-1AEDA462CF | Phishing email creation | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:217](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-1BB3A390B7 | Developing Exploits: | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:107](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-1D50B57B40 | Findings are properly organized and prioritized in a unified system | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:325](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-1E13AE7C32 | Comprehensive remediation guidance for all findings | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:281](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-1EEED3A116 | Persistence establishment | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:206](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-1F567AD819 | 🎯 Overview | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:29](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-1FE2D59481 | ISO 27001 - Information Security Management Systems | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:26](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-208ECB9847 | Clear exploitation documentation with step-by-step instructions | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:280](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-20A10F4D58 | Technical infrastructure setup | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:219](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-21231E2DC5 | Service enumeration | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:199](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-2131112CAD | 🚫 No more forgotten relationships - mandatory linking | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:57](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-22475BB457 | Service exploitation | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:203](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-23965C6B08 | Exploits are developed and validated using the best capabilities of each assistant | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:326](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-24591EAB2D | Phase 3: Penetration Testing (Roo) | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:146](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-2543D45981 | Exploitation Frameworks: Custom exploitation scripts and tools | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:105](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-28917BA78E | Exploit development | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:179](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-28BF52B22D | Nothing gets lost or forgotten across different AI assistants | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:324](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-293444ACC2 | Check Cursor logs for detailed error messages | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:164](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-2A8E5A9A2E | Focus: Code review, vulnerability analysis, exploit development | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:47](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-2BEF17AA49 | Assessment scope definition | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:171](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-2C1BA189F7 | Make sure TinyBrain is configured as an MCP server | CLIENT | Partial | Missing | [test_scenarios/quick_test_guide.md:7](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/quick_test_guide.md) |
| TB4-CLIENT-2D5A814A69 | Integration: Enforces TinyBrain usage across all security tasks | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:48](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-2D99430BC8 | Client communication | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:174](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-2FC6E6F25E | Integration: Specialized for comprehensive penetration testing | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:101](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-3204744D51 | Create a new Cursor window | CLIENT | Partial | Missing | [test_scenarios/quick_test_guide.md:6](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/quick_test_guide.md) |
| TB4-CLIENT-327CE2B196 | Cross-Assistant Communication: | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:286](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-339BD0F294 | Ignore the "too many tools" warning (it's just informational) | CLIENT | Partial | Missing | [test_scenarios/quick_test_guide.md:8](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/quick_test_guide.md) |
| TB4-CLIENT-33E46156B7 | Lateral movement | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:205](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-3769BCAFBA | Authorization: Implement proper authorization controls | CLIENT | Partial | Missing | [_pages/ai-integration.md:332](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-CLIENT-378FA2044A | clear-thought: Prevents reasoning loops and provides structured thinking | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:89](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-3959E97795 | Target identification | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:212](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-3968E6A987 | Phase 4: Reporting (Cursor) | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:156](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-39BF2FF99E | Responsible Disclosure: Report findings responsibly to appropriate parties | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:252](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-3C7C16A55F | Manual MCP setup (without the plugin) | CLIENT | Partial | Missing | [_pages/claude-plugin.md:62](https://rainmana.github.io/tinybrain/claude-plugin/) |
| TB4-CLIENT-3CE3FA08D8 | Campaign planning | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:213](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-3E1459A2F4 | Version Control: Use version control for all integration code | CLIENT | Partial | Missing | [_pages/ai-integration.md:347](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-CLIENT-3EA4765F41 | Project Setup: Initialize TinyBrain session for project | CLIENT | Partial | Missing | [_pages/ai-integration.md:95](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-CLIENT-3ED51A8BA0 | ✅ Relationship tracking between findings | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:50](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-3F1A3E5C50 | Workflow Automation: Automated testing and exploitation scripts | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:79](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-44119EB438 | Documentation: Maintain comprehensive API documentation | CLIENT | Partial | Missing | [_pages/ai-integration.md:339](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-CLIENT-44D413E9CB | Data collection automation | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:220](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-4628A5C504 | Consistent Categorization: Standardized vulnerability categories across all assistants | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:242](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-4652C10A87 | ✅ Required memory storage with proper categorization | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:49](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-476A20BC11 | Set your quality standards and validation requirements | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:188](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-47BB77EE40 | Check that TinyBrain is running: tinybrain in terminal | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:158](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-47E3BD6FD9 | Risk assessment and prioritization | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:172](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-48D9D4CB9E | Validation: Validate all findings through multiple testing methods | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:261](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-492A3BA3A6 | Finding Tracking: Integrated finding tracking | CLIENT | Partial | Missing | [_pages/ai-integration.md:111](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-CLIENT-4E062890BE | Registers the TinyBrain MCP server so Claude can call all of TinyBrain's tools. | CLIENT | Partial | Missing | [_pages/claude-plugin.md:12](https://rainmana.github.io/tinybrain/claude-plugin/) |
| TB4-CLIENT-4E243C8FEA | Focus: Network testing, social engineering, post-exploitation | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:100](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-4F09B88651 | Unified Reporting: All findings stored in TinyBrain for comprehensive reporting | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:243](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-514D48C6C8 | ✅ VS Code MCP integration | CLIENT | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:187](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-CLIENT-528CAB198A | IntelliSense: Security pattern recognition and suggestions | CLIENT | Partial | Missing | [_pages/ai-integration.md:103](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-CLIENT-5307BEA48C | Vulnerability identification | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:178](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-5424FB651E | 🚫 No more incomplete reports - comprehensive validation | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:58](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-5449FC86B3 | Error Handling: Provide clear error messages and codes | CLIENT | Partial | Missing | [_pages/ai-integration.md:341](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-CLIENT-54AC91F7AF | Starting a Security Assessment: | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:95](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-55F358144D | Develop proof-of-concept exploits and payloads for validation purposes | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:17](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-59291B53D6 | CISSP Code of Ethics and professional standards | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:27](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-5A2804AE88 | Custom Assistants: Any MCP-compatible AI assistant | CLIENT | Partial | Missing | [_pages/ai-integration.md:31](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-CLIENT-5A92EDD964 | Code Quality: Maintain high code quality standards | CLIENT | Partial | Missing | [_pages/ai-integration.md:344](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-CLIENT-5ABA77EF41 | TinyBrain Integration: All assistants use the same TinyBrain session | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:241](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-5D0ABBC993 | Proceed with structured analysis | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:105](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-5EB33D42A3 | USE priority levels (1-10) and confidence scores (0.0-1.0) | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:38](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-5F9E51884D | Check MCP server configuration syntax | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:162](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-6195D241C2 | Test individual MCP servers separately | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:163](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-61FA200147 | Customize Security Templates: | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:129](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-642A143A5C | Phase 1: Assessment Planning (Cursor) | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:126](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-658DF3B5AC | ✅ Structured memory storage with proper categorization | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:176](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-66416503EC | 10+ working exploits developed and validated | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:271](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-6671E6B4A6 | Error handling robust | CLIENT | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:143](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-CLIENT-67373B4045 | Security Code Review Framework: Comprehensive vulnerability categories | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:77](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-67B55CB9CD | Step 1: Copy the Rules File | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:5](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-67B906B61B | Identify, analyze, and exploit security vulnerabilities using any AI assistant | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:16](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-6A1EFA5177 | Network scope definition | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:191](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-6AD9CBF6B0 | Verify MCP server configuration in Cursor | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:156](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-6B9987E3B6 | Recommended MCP Servers: | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:69](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-6BFD143FA0 | 🚫 No more lost findings - everything stored in TinyBrain | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:55](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-6C119D1953 | Testing methodology planning | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:192](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-6ECEE76A74 | Automated Workflows: | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:296](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-6FDA8A7F26 | Purpose: Advanced penetration testing and vulnerability research | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:99](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-70DB06689E | File Structure: | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:230](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-72786D83C0 | Phishing campaign execution | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:223](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-734B1D1F05 | Privilege escalation | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:204](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-74EFEFC508 | 1 TinyBrain session per assessment across all assistants | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:269](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-76D8C27883 | tinybrain-code-review — security code review: record findings as categorized memories, | CLIENT | Partial | Missing | [_pages/claude-plugin.md:52](https://rainmana.github.io/tinybrain/claude-plugin/) |
| TB4-CLIENT-798A69AD33 | Report Generation: Automated security reports | CLIENT | Partial | Missing | [_pages/ai-integration.md:106](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-CLIENT-7ADB4280BC | AI assistant integration | CLIENT | Partial | Missing | [_pages/contributing.md:137](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-CLIENT-7B1C20D44A | For Cursor (.cursorrules): | CLIENT | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:17](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-CLIENT-7B22447EE3 | 🔧 Customize security templates for your domain | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:63](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-7B6A1B2C79 | Radare2: Open-source reverse engineering framework | CLIENT | Partial | Missing | [_pages/ai-integration.md:127](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-CLIENT-7C05857A7F | Code Analysis: Real-time security analysis | CLIENT | Partial | Missing | [_pages/ai-integration.md:104](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-CLIENT-7C9BEFAA22 | Security Assessment Rules: Comprehensive framework for security testing | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:51](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-7D3450FAC7 | For Cline (.clinerules): | CLIENT | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:53](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-CLIENT-7E02C9E0F8 | Legal compliance | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:214](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-7FBE223A85 | Security First: Always prioritize security in integrations | CLIENT | Partial | Missing | [_pages/ai-integration.md:330](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-CLIENT-809C2406A6 | TRACK progress through assessment stages | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:40](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-8264DD056E | Create custom security templates for your domain | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:187](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-8424419D74 | Ethical Standards following industry best practices | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:12](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-84AC878814 | STORE all findings with proper categorization (vulnerability, exploit, technique, tool, evidence, recommendation) | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:37](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-868DFA6AFE | Versioning: Use API versioning for backward compatibility | CLIENT | Partial | Missing | [_pages/ai-integration.md:338](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-CLIENT-893C864D92 | Claude: Anthropic's Claude AI assistant | CLIENT | Partial | Missing | [_pages/ai-integration.md:28](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-CLIENT-89EE8DF829 | 15+ vulnerability findings identified and stored | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:270](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-8B23694557 | Purpose: Unified security assessment framework | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:46](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-8B39FFA196 | Verify all MCP servers are installed and running | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:161](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-8BA6EAA2BC | YARA: Pattern matching engine | CLIENT | Partial | Missing | [_pages/ai-integration.md:128](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-CLIENT-8E47758A5A | Finding Management: Integrated finding management | CLIENT | Partial | Missing | [_pages/ai-integration.md:105](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-CLIENT-8E6894B6D3 | Static code analysis | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:177](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-8EF96A7320 | Advanced Penetration Testing: Network, web, social engineering | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:104](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-8F34EE9EFD | Security workflow completely demonstrated | CLIENT | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:141](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-CLIENT-91B750930D | stochastic-thinking: Handles uncertainty and probabilistic analysis | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:90](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-936013309B | ALWAYS use TinyBrain MCP server for memory management | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:36](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-973A2D54BB | Social engineering scope | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:211](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-976E555B92 | Perform social engineering assessments (where explicitly authorized) | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:19](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-9770C664AF | Cuckoo Sandbox: Automated malware analysis | CLIENT | Partial | Missing | [_pages/ai-integration.md:129](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-CLIENT-98155CBAA9 | 100% critical findings exploited and documented | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:272](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-9A34035C82 | Memory Storage | CLIENT | Partial | Missing | [_pages/ai-integration.md:54](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-CLIENT-9B261F59C9 | Installs skills that teach Claude *how* to use TinyBrain well — capturing findings as | CLIENT | Partial | Missing | [_pages/claude-plugin.md:13](https://rainmana.github.io/tinybrain/claude-plugin/) |
| TB4-CLIENT-9B3B17E9CE | Restart Cursor after configuration changes | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:157](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-9CA2E4E49E | NIST SP 800-115 - Technical Guide to Information Security Testing | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:23](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-9FCF78C1E4 | ✅ Quality assurance checklists | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:52](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-A10BB3ACD9 | Purpose: Advanced code review and exploitation framework | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:71](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-A18207A7F3 | Pretexting operations | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:225](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-A183974091 | Gemini: Google's Gemini models | CLIENT | Partial | Missing | [_pages/ai-integration.md:30](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-CLIENT-A4F3FDB2B6 | Progress is tracked throughout the assessment across all phases | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:327](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-A670A3F6FE | Scope Compliance: Stay within authorized testing scope | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:250](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-A7FC6394DC | Try the enhanced prompts with different AI assistants | CLIENT | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:225](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-CLIENT-A8624E3906 | Research and document attack techniques and methodologies | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:18](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-A908E391A1 | using-tinybrain — the core skill. The capture → connect → checkpoint → retrieve loop, | CLIENT | Partial | Missing | [_pages/claude-plugin.md:48](https://rainmana.github.io/tinybrain/claude-plugin/) |
| TB4-CLIENT-A95DE57120 | 🚫 No more LLM loops - structured reasoning tools | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:59](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-A986374875 | Verify the rules file syntax is correct | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:170](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-A9D1ECBF14 | ✅ Mandatory session creation for all security tasks | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:48](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-AADAAC02D7 | Advanced Exploitation Templates: SQL injection, XSS, RCE, command injection | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:76](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-ABC193CBA0 | Cursor Rules | CLIENT | Partial | Missing | [_pages/ai-integration.md:81](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-CLIENT-ABEAB28449 | Install the plugin | CLIENT | Partial | Missing | [_pages/claude-plugin.md:31](https://rainmana.github.io/tinybrain/claude-plugin/) |
| TB4-CLIENT-AC954A2BD3 | IDA Pro: Professional disassembler integration | CLIENT | Partial | Missing | [_pages/ai-integration.md:125](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-CLIENT-AD43299DD4 | Documentation: Document integration processes and procedures | CLIENT | Partial | Missing | [_pages/ai-integration.md:346](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-CLIENT-AD50DD888B | CREATE relationships between related vulnerabilities and exploits | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:39](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-AE59E07FC3 | Integration: Specialized for command-line security operations | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:73](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-AE9580C2C4 | Tool Integration: Semgrep, CodeQL, Burp Suite, Metasploit | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:78](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-B030219584 | ✅ Automatic TinyBrain session creation for security tasks | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:175](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-B04255C587 | Search TinyBrain for high-priority findings | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:113](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-B275501B0B | OWASP Testing Guide - Web Application Security Testing | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:24](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-B2E6B1D427 | Add your preferred MCP servers for enhanced functionality | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:186](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-B536CFB1FA | Phase 2: Code Analysis (Cline) | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:136](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-B5A239CC4A | Continuous Improvement: Update methodologies based on lessons learned | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:264](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-B66F76E89F | Anti-Pattern Prevention: Prevents LLM loops and inconsistent behavior | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:54](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-B836AC60EF | Legal Compliance: Follow all applicable laws and regulations | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:251](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-B950C40F3D | Comprehensive report generated from TinyBrain data | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:273](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-B9CA047C82 | Professional Liability Insurance coverage | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:10](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-BB5198FC11 | AI Integration | CLIENT | Partial | Missing | [_pages/ai-integration.md:7](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-CLIENT-BB8A0C4139 | Quality Assurance: Validation checklists and success metrics | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:53](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-BBE58E353D | 🚫 No more inconsistent categorization - enforced standards | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:56](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-BC72B9A5A3 | Usage Commands: | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:56](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-BCA65F9AB1 | Nmap scanning automation | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:197](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-BDE25F2937 | Generate comprehensive reports | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:116](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-BDF9F388EA | Code review documentation | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:180](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-C003C94B97 | MCP Server Management: Required and optional MCP server configurations | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:52](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-C52160B566 | Conduct comprehensive security assessments and penetration testing across all AI assistants | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:15](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-C6699C6660 | Malicious payload development | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:218](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-C698EFD66D | Set Your Quality Standards: | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:142](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-C76726833D | Verify MCP configuration in Cursor | CLIENT | Partial | Missing | [test_scenarios/quick_test_guide.md:91](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/quick_test_guide.md) |
| TB4-CLIENT-C8F2FC5F49 | tinybrain: Core memory management and security assessment tracking | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:91](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-CA1CA35CE4 | Finding Storage: Store findings in TinyBrain memory | CLIENT | Partial | Missing | [_pages/ai-integration.md:97](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-CLIENT-CBE9282969 | Test the setup with a simple security assessment | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:184](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-CC71C077F3 | Step 3: Configure MCP Servers in Cursor | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:23](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-CD489E370C | Testing: Implement comprehensive testing strategies | CLIENT | Partial | Missing | [_pages/ai-integration.md:345](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-CLIENT-CE7F08F5C1 | PTES (Penetration Testing Execution Standard) | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:25](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-D032010D1E | Working proof-of-concept exploits for critical vulnerabilities | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:279](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-D0FE392860 | Database persistence working | CLIENT | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:142](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-CLIENT-D2FA681177 | 🔧 Set your quality standards and validation requirements | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:64](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-D3DF8791A9 | Prerequisite: install the binary | CLIENT | Partial | Missing | [_pages/claude-plugin.md:20](https://rainmana.github.io/tinybrain/claude-plugin/) |
| TB4-CLIENT-D40300F0B9 | Persistence Techniques: Advanced backdoors and persistence mechanisms | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:106](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-D420AE866A | Customize the rules to match your workflow | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:185](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-D56C94A8E8 | Extension Support: TinyBrain VS Code extension | CLIENT | Partial | Missing | [_pages/ai-integration.md:102](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-CLIENT-D6A6FE14D3 | Claude Integration | CLIENT | Partial | Missing | [_pages/ai-integration.md:35](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-CLIENT-DBFF5D8A2A | Develop exploit code | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:114](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-DC1E15A1BF | Focus: Static analysis, dynamic testing, exploit development | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:72](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-DD210D13B1 | Export session data | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:117](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-DE8986F8F9 | Code Inspection: Security code inspection rules | CLIENT | Partial | Missing | [_pages/ai-integration.md:110](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-CLIENT-DF2FD8E492 | Report coordination | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:194](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-E0D1603835 | Results analysis | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:226](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-E0FC018BBB | Plugin Support: TinyBrain plugin for JetBrains IDEs | CLIENT | Partial | Missing | [_pages/ai-integration.md:109](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-CLIENT-E3927D8ADB | Executive summary generation | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:173](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-E54678762F | Ensure .cursorrules is in the correct location | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:167](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-E82406BDC7 | Check that .cursorrules is in your project root | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:155](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-E878782DEB | ✅ Progress monitoring through assessment phases | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:51](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-E9285515CB | Custom Rules: Custom security analysis rules | CLIENT | Partial | Missing | [_pages/ai-integration.md:113](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-CLIENT-EF89E5EBEE | Relationship Mapping: Create relationships between findings | CLIENT | Partial | Missing | [_pages/ai-integration.md:98](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-CLIENT-F022C54F9F | Get security templates | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:103](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-F0D319018B | Written Authorization from system owners and stakeholders | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:9](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-F1231B78EB | Kubernetes Deployment | CLIENT | Partial | Missing | [_pages/ai-integration.md:237](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-CLIENT-F1C9D43A22 | All findings properly categorized and prioritized | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:274](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-F37D12624A | Physical security testing | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:224](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-F37E812565 | EXPORT session data for documentation | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:41](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-F3CDE88AF7 | Add Your MCP Servers: | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:121](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-F4EE098560 | Appropriate priority scoring for all findings | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:278](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-F56A78F592 | Create a TinyBrain session | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:101](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-F61E570FE0 | Store exploits with relationships to vulnerabilities | CLIENT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:115](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CLIENT-F67434B12B | Progress Tracking: Track security assessment progress | CLIENT | Partial | Missing | [_pages/ai-integration.md:99](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-CLIENT-F70DC7060E | Web application penetration testing | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:183](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CLIENT-FD7A156303 | GPT-4: OpenAI's GPT-4 models | CLIENT | Partial | Missing | [_pages/ai-integration.md:29](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-CLIENT-FE3E9B463D | Peer Review: Have findings reviewed by other security professionals | CLIENT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:263](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CONTEXT-02A4AD71EA | Example Summary Output: | CONTEXT | Partial | Missing | [_docs/ADVANCED_FEATURES.md:76](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-CONTEXT-03CE55EAC6 | Content Preview: Includes brief content summaries (first 100 characters) | CONTEXT | Partial | Missing | [_docs/ADVANCED_FEATURES.md:73](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-CONTEXT-0447CB59D6 | Memory summarization working | CONTEXT | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:36](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-CONTEXT-0818FB56BE | intelligence_summary: Intelligence summaries and assessments | CONTEXT | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:68](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-CONTEXT-08685A5D16 | Result: Successfully created snapshot with ID snapshot_1759890242654359000 | CONTEXT | Partial | Missing | [TEST_RESULTS.md:106](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-CONTEXT-09420792D9 | Capture assessment state at key milestones | CONTEXT | Partial | Missing | [_docs/ADVANCED_FEATURES.md:121](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-CONTEXT-198F654AB1 | Context snapshots | CONTEXT | Partial | Missing | [_pages/contributing.md:112](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-CONTEXT-1A2D28701C | Context Summaries: Provides relevant memory summaries for current tasks | CONTEXT | Partial | Missing | [_pages/release-log.md:208](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-CONTEXT-20AA48F2AD | Tool: create_context_snapshot; Required args: session_id, name; Use: Save working state at a checkpoint. Optional description, context_data. | CONTEXT | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:46](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-CONTEXT-2306FC35E9 | Example Usage: | CONTEXT | Partial | Missing | [_docs/ADVANCED_FEATURES.md:23](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-CONTEXT-23695C8F1A | get_context_snapshot - Retrieve context snapshots | CONTEXT | Partial | Missing | [README.md:125](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-CONTEXT-25D6132B63 | Structured Format: Organized summary with categories and scores | CONTEXT | Partial | Missing | [_docs/ADVANCED_FEATURES.md:72](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-CONTEXT-2D2AE98AC2 | Timestamp Tracking: Track when snapshots were created | CONTEXT | Partial | Missing | [_docs/ADVANCED_FEATURES.md:15](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-CONTEXT-301DF51B2B | get_context_summary - Get context-aware summaries | CONTEXT | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:105](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-CONTEXT-34EDD5E96D | Memory Summarization: Generate summaries of high-priority findings | CONTEXT | Partial | Missing | [TEST_RESULTS.md:189](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-CONTEXT-3778684BFE | Intelligence Summaries: Intelligence summaries | CONTEXT | Partial | Missing | [_pages/intelligence.md:143](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-CONTEXT-4185525834 | Automatic Memory Summarization: Generate summaries of high-priority findings | CONTEXT | Partial | Missing | [_docs/ADVANCED_FEATURES.md:14](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-CONTEXT-452BD1D326 | Sessions: 1 main session + context snapshots | CONTEXT | Partial | Missing | [test_scenarios/code_review_test.md:143](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/code_review_test.md) |
| TB4-CONTEXT-4948D59B3D | Professional client-ready reports with executive summaries | CONTEXT | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:282](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-CONTEXT-4F5E07E09A | ✅ Context snapshot creation and retrieval | CONTEXT | Partial | Missing | [_docs/ADVANCED_FEATURES.md:143](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-CONTEXT-5D41ACECBD | Tool: list_context_snapshots; Required args: session_id; Use: List a session's snapshots. | CONTEXT | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:48](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-CONTEXT-60953F40C7 | 1 context snapshot | CONTEXT | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:58](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-CONTEXT-64F473C6A8 | High-Priority Focus: Prioritizes findings with high priority and confidence | CONTEXT | Partial | Missing | [_docs/ADVANCED_FEATURES.md:71](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-CONTEXT-66246B9C06 | Task-specific summaries | CONTEXT | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:48](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-CONTEXT-6B5168559C | Tool: get_context_summary; Required args: session_id; Use: Session-level digest; call when resuming. | CONTEXT | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:33](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-CONTEXT-6BDD9DE387 | Context snapshots and context summaries for LLM continuity. | CONTEXT | Partial | Missing | [docs/IMPLEMENTATION_PARITY.md:15](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/IMPLEMENTATION_PARITY.md) |
| TB4-CONTEXT-6ED2B2D83E | Context Snapshots: ✅ PASSED | CONTEXT | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:34](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-CONTEXT-6FE1105C5C | Generate summaries of important findings | CONTEXT | Partial | Missing | [_docs/ADVANCED_FEATURES.md:135](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-CONTEXT-734BEE3E73 | Context snapshots and context summaries. | CONTEXT | Partial | Missing | [docs/TESTING.md:22](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/TESTING.md) |
| TB4-CONTEXT-7AD9C3ED5D | MCP user-flow tests in cmd/server that exercise documented prefixed tool names, aliases, intelligence sessions, memory CRUD, search, relationships, context snapshots, and task progress through JSON-RPC-shaped calls. | CONTEXT | Partial | Missing | [docs/IMPLEMENTATION_PARITY.md:51](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/IMPLEMENTATION_PARITY.md) |
| TB4-CONTEXT-81B201379A | Timestamp tracking | CONTEXT | Partial | Missing | [TEST_RESULTS.md:111](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-CONTEXT-8282C78142 | get_context_summary - Get contextual summaries | CONTEXT | Partial | Missing | [TEST_RESULTS.md:26](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-CONTEXT-843744D141 | create_context_snapshot - Create a new context snapshot | CONTEXT | Partial | Missing | [_docs/ADVANCED_FEATURES.md:19](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-CONTEXT-8A24BEBC7E | get_context_summary - Get memory summaries for context | CONTEXT | Partial | Missing | [README.md:127](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-CONTEXT-8B67699123 | High-priority findings included in summary | CONTEXT | Partial | Missing | [TEST_RESULTS.md:110](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-CONTEXT-8C41382CF4 | Use Context Summaries: Get relevant memories before starting new tasks | CONTEXT | Partial | Missing | [examples/basic_usage.md:311](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) |
| TB4-CONTEXT-8E511F895C | Memory Storage: Context snapshots include memory summaries | CONTEXT | Partial | Missing | [_docs/ADVANCED_FEATURES.md:174](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-CONTEXT-906B122215 | Search: Task progress and context snapshots are searchable | CONTEXT | Partial | Missing | [_docs/ADVANCED_FEATURES.md:176](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-CONTEXT-9B5F5456A1 | Share context with team members | CONTEXT | Partial | Missing | [_docs/ADVANCED_FEATURES.md:123](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-CONTEXT-9CB5AC2D84 | Context Data Storage: Store complex context information as JSON | CONTEXT | Partial | Missing | [_docs/ADVANCED_FEATURES.md:13](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-CONTEXT-9D5512BB39 | Create initial context snapshot | CONTEXT | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:104](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-CONTEXT-A1EF36E2BF | Features: | CONTEXT | Partial | Missing | [TEST_RESULTS.md:107](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-CONTEXT-A3DDF60C26 | Session Association: Link snapshots to specific security sessions | CONTEXT | Partial | Missing | [_docs/ADVANCED_FEATURES.md:16](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-CONTEXT-A5B5C65B05 | Tool: get_context_snapshot; Required args: snapshot_id; Use: Restore a snapshot. | CONTEXT | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:47](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-CONTEXT-A9623580FE | list_context_snapshots - List context snapshots | CONTEXT | Partial | Missing | [README.md:126](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-CONTEXT-B4D60E38ED | Intelligent Retrieval: Context-aware querying with summarization | CONTEXT | Partial | Missing | [_pages/release-log.md:141](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-CONTEXT-B9DA15F303 | ✅ Memory summarization generation | CONTEXT | Partial | Missing | [_docs/ADVANCED_FEATURES.md:144](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-CONTEXT-BD48A5904F | create_context_snapshot - Create context snapshots | CONTEXT | Partial | Missing | [README.md:124](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-CONTEXT-C188885F5A | Context Management: Context snapshots and summaries | CONTEXT | Partial | Missing | [_pages/release-log.md:215](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-CONTEXT-C5A094586B | Context data storage with JSON serialization | CONTEXT | Partial | Missing | [TEST_RESULTS.md:108](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-CONTEXT-CA991CD453 | Context Snapshots: Save and restore LLM context states | CONTEXT | Partial | Missing | [_pages/ai-integration.md:24](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-CONTEXT-CC106AB97D | Context Snapshots: Capture current state with automatic memory summarization | CONTEXT | Partial | Missing | [TEST_RESULTS.md:188](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-CONTEXT-CE11E08773 | get_context_snapshot - Retrieve a specific snapshot | CONTEXT | Partial | Missing | [_docs/ADVANCED_FEATURES.md:20](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-CONTEXT-CEB6995A4E | Restore context when resuming work | CONTEXT | Partial | Missing | [_docs/ADVANCED_FEATURES.md:122](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-CONTEXT-D1BCB84817 | Memory Summarization: < 50ms generation time | CONTEXT | Partial | Missing | [_docs/ADVANCED_FEATURES.md:154](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-CONTEXT-D48989B6B3 | Executive Summaries: High-level executive summaries | CONTEXT | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:327](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-CONTEXT-DD317D4016 | Context Awareness: Snapshots and summaries | CONTEXT | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:125](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-CONTEXT-E25AD54026 | ✅ Advanced Features - Context snapshots, task tracking, relationships | CONTEXT | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:181](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-CONTEXT-E868929CA5 | Test: Create context snapshot with memory summarization | CONTEXT | Partial | Missing | [TEST_RESULTS.md:105](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-CONTEXT-EA5331218F | Automatic memory summary generation | CONTEXT | Partial | Missing | [TEST_RESULTS.md:109](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-CONTEXT-EAD3B9963C | Context Snapshots: < 100ms creation time | CONTEXT | Partial | Missing | [_docs/ADVANCED_FEATURES.md:153](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-CONTEXT-F2360927CF | ✅ Information Retrieval - Search and context summaries working | CONTEXT | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:154](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-CONTEXT-F522631CC0 | Context Snapshots: Capture and restore session context | CONTEXT | Partial | Missing | [_pages/release-log.md:151](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-CONTEXT-F6E1942E17 | get_context_summary — a session-level digest; call it when resuming work to reload the | CONTEXT | Partial | Missing | [skills/using-tinybrain/SKILL.md:104](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/SKILL.md) |
| TB4-CONTEXT-F77B37DDDC | Real-time Generation: Summaries generated when snapshots are created | CONTEXT | Partial | Missing | [_docs/ADVANCED_FEATURES.md:74](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-CONTEXT-FAFCC0BE57 | list_context_snapshots - List all snapshots for a session | CONTEXT | Partial | Missing | [_docs/ADVANCED_FEATURES.md:21](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-CVEMAP-54E26AF168 | Map to standards. For confirmed weaknesses, use map_to_cve with the CWE id to pull | CVEMAP | Partial | Missing | [skills/tinybrain-code-review/SKILL.md:48](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-code-review/SKILL.md) |
| TB4-CVEMAP-9CE49CE1D3 | Tool: map_to_cve; Required args: session_id, cwe_id; Use: Map a CWE to related CVEs. | CVEMAP | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:77](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-CVEMAP-E1E9F86468 | Repository unit tests for sessions, memory CRUD, search, relationships, context snapshots, task progress, CVE mapping, risk correlation, compliance mapping, and security repositories. | CVEMAP | Partial | Missing | [docs/IMPLEMENTATION_PARITY.md:50](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/IMPLEMENTATION_PARITY.md) |
| TB4-DASH-06B9771171 | REST API + Dashboard (in serve mode): full REST API at http://127.0.0.1:8090/api/ | DASH | Partial | Missing | [_pages/getting-started.md:39](https://rainmana.github.io/tinybrain/getting-started/) |
| TB4-DASH-10879E2894 | Compliance Reports: Security compliance assessment reports | DASH | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:326](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DASH-11AC6966C2 | Web Admin Interface: Built-in dashboard at http://127.0.0.1:8090/_/ for data management | DASH | Partial | Missing | [index.md:134](https://rainmana.github.io/tinybrain/) |
| TB4-DASH-13A36F7190 | Local operational diagnostics | DASH | Partial | Missing | [docs/v4/SPECIFICATION.md:568](SPECIFICATION.md) |
| TB4-DASH-142448D193 | Interactive attack matrices | DASH | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:339](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DASH-1DF15EF019 | Artifact inspection | DASH | Partial | Missing | [docs/v4/SPECIFICATION.md:564](SPECIFICATION.md) |
| TB4-DASH-224D59A2DC | [ ] Web Dashboard: Advanced memory visualization | DASH | Partial | Missing | [_pages/release-log.md:238](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DASH-31982F61FC | Correlation Matrices: Correlation analysis visualization | DASH | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:335](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DASH-35EF3E72F6 | Dashboard: Built-in status dashboard at /_/ | DASH | Partial | Missing | [README.md:526](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DASH-36B895465F | Graph Visualization: Visualize graphs | DASH | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:294](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-DASH-3AA67D354E | View and manage collections | DASH | Partial | Missing | [_pages/getting-started.md:144](https://rainmana.github.io/tinybrain/getting-started/) |
| TB4-DASH-428FD494C0 | Create attack matrices for visualization | DASH | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:237](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DASH-43F66B1D6E | Search | DASH | Partial | Missing | [docs/v4/SPECIFICATION.md:562](SPECIFICATION.md) |
| TB4-DASH-48B4E0BCD5 | View real-time logs and metrics | DASH | Partial | Missing | [_pages/getting-started.md:147](https://rainmana.github.io/tinybrain/getting-started/) |
| TB4-DASH-492C9B011E | Insight Mapping: Add insight mapping and visualization | DASH | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:351](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DASH-4B042C8BD2 | Knowledge Graphs: Entity relationships and attack chain visualization | DASH | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:114](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-DASH-599D97E389 | Visual Aids: Use diagrams and visualizations | DASH | Partial | Missing | [_pages/reverse-engineering.md:196](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-DASH-60EDD5D1D7 | Advanced Visualization: Add advanced visualization capabilities | DASH | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:362](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DASH-628F060E6B | 🚀 PocketBase Integration: Single binary with admin dashboard, REST API, and real-time capabilities | DASH | Partial | Missing | [index.md:47](https://rainmana.github.io/tinybrain/) |
| TB4-DASH-69EABC08D9 | Dashboard Views: Real-time intelligence dashboards | DASH | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:337](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DASH-6FE124C07E | Dashboard: Web interface at http://127.0.0.1:8090/_/ for stats and links | DASH | Partial | Missing | [README.md:302](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DASH-72D358AF4F | Network Diagrams: Network topology and attack path visualization | DASH | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:331](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DASH-79D2CF7943 | Advanced Visualization: Implement interactive dashboards and graphs | DASH | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:231](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-DASH-7EA4F3F8A1 | Admin Dashboard ✅ | DASH | Partial | Missing | [_pages/release-log.md:82](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DASH-7EC2E1F6D0 | Geographic Maps: Geographic intelligence visualization | DASH | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:333](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DASH-8700D2729C | Monitor system performance | DASH | Partial | Missing | [_pages/getting-started.md:145](https://rainmana.github.io/tinybrain/getting-started/) |
| TB4-DASH-89B40124FE | Dashboard: http://127.0.0.1:8090/_/ | DASH | Partial | Missing | [README.md:597](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DASH-9153A29FA2 | Attack Analysis Reports: Attack analysis and attribution reports | DASH | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:324](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DASH-92C8DC216B | Vulnerability Reports: Detailed vulnerability assessment reports | DASH | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:323](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DASH-94A2925664 | Single Binary: MCP server, REST API, and dashboard in one executable | DASH | Partial | Missing | [README.md:97](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DASH-94E5538DCF | Attack Trees: Hierarchical attack path visualization | DASH | Partial | Missing | [_pages/advanced-features.md:82](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-DASH-95437BD173 | Dashboard: Web-based status dashboard at http://127.0.0.1:8090/_/ (in serve mode) | DASH | Partial | Missing | [README.md:70](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DASH-9657FD5FB7 | Graph visualization | DASH | Partial | Missing | [docs/v4/SPECIFICATION.md:411](SPECIFICATION.md) |
| TB4-DASH-9B2DF7E1DC | Engagement management | DASH | Partial | Missing | [docs/v4/SPECIFICATION.md:561](SPECIFICATION.md) |
| TB4-DASH-9E72FB7B5A | geospatial_mapping: Geospatial mapping and visualization | DASH | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:136](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-DASH-B222CE10E4 | Single Binary: MCP server, REST API, and dashboard in one executable — zero configuration | DASH | Partial | Missing | [_pages/getting-started.md:35](https://rainmana.github.io/tinybrain/getting-started/) |
| TB4-DASH-B4AC960EA8 | Attack Trees: Attack tree and kill chain visualization | DASH | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:334](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DASH-B53AF0F4B6 | Technical Reports: Detailed technical analysis reports | DASH | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:328](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DASH-B9660940ED | Heat Maps: Risk and threat heat maps | DASH | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:336](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DASH-C456461CA5 | Defense Assessment Reports: Defensive posture assessment reports | DASH | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:325](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DASH-C95381D706 | Admin Dashboard: Web-based interface at http://127.0.0.1:8090/_/ for data management | DASH | Partial | Missing | [_pages/release-log.md:17](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DASH-C9C73EB4EA | Threat Intelligence Reports: Comprehensive threat intelligence reports | DASH | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:322](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DASH-CB45EF31E7 | Attack chain diagrams | DASH | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:340](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DASH-CB8FC0383B | Dataset management | DASH | Partial | Missing | [docs/v4/SPECIFICATION.md:565](SPECIFICATION.md) |
| TB4-DASH-D3CE256618 | Use attack matrices for visualization | DASH | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:313](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DASH-D8870D7395 | 2. Access Admin Dashboard | DASH | Partial | Missing | [_pages/getting-started.md:55](https://rainmana.github.io/tinybrain/getting-started/) |
| TB4-DASH-DB887A81C4 | Integration status | DASH | Partial | Missing | [docs/v4/SPECIFICATION.md:566](SPECIFICATION.md) |
| TB4-DASH-F0436C651F | Timeline Views: Temporal analysis and timeline visualization | DASH | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:332](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DASH-F0A151099B | Graph exploration | DASH | Partial | Missing | [docs/v4/SPECIFICATION.md:563](SPECIFICATION.md) |
| TB4-DASH-F0EC45764C | Advanced visualization | DASH | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:415](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-DASH-F26164D83A | Configure user access (future feature) | DASH | Partial | Missing | [_pages/getting-started.md:146](https://rainmana.github.io/tinybrain/getting-started/) |
| TB4-DASH-F3567E9D22 | Threat landscape maps | DASH | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:341](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DASH-F960D752C3 | [ ] Web dashboard for memory visualization | DASH | Partial | Missing | [README.md:693](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DATASET-0027970B6F | Sustainability: ✅ EXCELLENT - Official government API designed for programmatic access | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:9](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-01DB168FDB | Progress tracking for large downloads | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:117](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-03AD206607 | Manual local file imports | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:469](SPECIFICATION.md) |
| TB4-DATASET-041F26A9B5 | T1631: Cloud Groups | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:186](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-05406374D9 | T1140: Deobfuscate/Decode Files or Information | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:64](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-069E88821D | T1547 - Boot or Logon Autostart Execution | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:175](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-06ADAF569D | T1070 - Indicator Removal | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:179](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-0712460A0C | T1623: Cloud Groups | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:178](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-079EB243C8 | Threat Hunting: Search and analysis using MITRE ATT&CK | DATASET | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:98](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-DATASET-07B6B1FE3E | T1641: Cloud Groups | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:196](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-0A9AAC7EAF | TA0004 - Privilege Escalation | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:98](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-0B418CBF24 | CWE integration | DATASET | Partial | Missing | [_pages/contributing.md:129](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DATASET-0B70280D33 | Imported record counts | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:505](SPECIFICATION.md) |
| TB4-DATASET-0C7F7DFCBF | T1616: System Network Configuration Discovery | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:171](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-0CAC613061 | Include sub-techniques when available | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:302](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-0DAFAB103C | Techniques: Remote Services, Taint Shared Content, etc. | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:111](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-0DD809BC51 | T1190 - Exploit Public-Facing Application | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:160](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-0E04F4C469 | Additional formats through importer adapters | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:477](SPECIFICATION.md) |
| TB4-DATASET-0E6F9C2C38 | Techniques Coverage: 95%+ coverage of ATT&CK techniques | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:375](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-0F37DF0525 | T1539: Steal Web Session Cookie | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:94](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-0FCB544EF2 | T1604: Data from Information Repositories | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:159](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-10485AF4B4 | Data Size: ~38MB STIX JSON | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:18](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-10DC9BCA7B | Search for specific techniques across all findings | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:226](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-11B9DC28F3 | Threat modeling | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:330](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-131905DDCE | Automatic Mapping: AI-powered mapping capabilities | DATASET | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:96](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-DATASET-13685BF09C | T1598: Phishing for Information | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:153](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-142A016187 | T1622: Cloud Groups | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:177](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-144A68CA3B | T1112: Modify Registry | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:62](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-15D1B80B8F | OWASP Cheat Sheet Series | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:456](SPECIFICATION.md) |
| TB4-DATASET-1641A44F06 | GitHub Advisory Database | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:458](SPECIFICATION.md) |
| TB4-DATASET-16A052B21C | T1028 - Windows Remote Management | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:196](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-170515BAE8 | T1571: Port Knocking | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:126](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-1796BB62EA | tinybrain datasets update | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:487](SPECIFICATION.md) |
| TB4-DATASET-17B1D3F398 | T1613: Container and Resource Discovery | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:168](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-1856D855CD | T1005 - Data from Local System | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:199](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-192BD22EC6 | Techniques: Data from Local System, Data from Network Shared Drive, etc. | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:114](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-195E035600 | Techniques: Brute Force, Credential Dumping, Keychain, etc. | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:105](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-1B304ED44C | T1640: Cloud Groups | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:195](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-1BF40AE4D4 | T1608: Stage Capabilities | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:163](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-1DDB2D0348 | T1625: Cloud Groups | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:180](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-1E424B1CFB | T1645: Cloud Groups | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:200](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-1FFC946F6D | No terms of service violations | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:90](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-203325054E | Campaign Tracking: Track attack campaigns and threat actor activities | DATASET | Partial | Missing | [_pages/release-log.md:193](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DATASET-20946E8692 | T1020 - Automated Exfiltration | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:206](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-20C9F4BC3C | Procedure: Represents specific procedures used by threat actors | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:28](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-20D51A6879 | TA0003 - Persistence | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:95](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-20F8E4FB20 | TA0004 - Privilege Escalation: Privilege escalation techniques | DATASET | Partial | Missing | [_pages/intelligence.md:75](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-DATASET-21CE0410E4 | T1110 - Brute Force | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:184](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-21DEBEEC9B | T1485 - Data Destruction | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:214](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-21EF833812 | Source availability checks | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:125](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-23111FD938 | Real-Time Data: Live MITRE ATT&CK dataset with 823+ techniques and 14 tactics | DATASET | Partial | Missing | [README.md:40](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DATASET-23222E55C9 | T1582: Obtain Capabilities | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:137](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-24B01FFFCC | ❌ No aggressive polling | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:83](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-24FBCC204F | T1491: Defacement | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:76](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-2626A1D1D9 | Suggest mitigation strategies | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:233](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-263673A265 | T1649: Cloud Groups | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:204](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-265FF8F3C4 | T1021 - Remote Services | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:194](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-2692A34FA8 | T1584: Compromise Infrastructure | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:139](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-272C016CD8 | Retry logic with exponential backoff | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:116](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-27929AA88B | Techniques: Data Destruction, Service Stop, System Shutdown/Reboot, etc. | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:123](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-28571DF841 | T1527: Application Access Token | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:83](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-286BAD9C70 | T1543 - Create or Modify System Process | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:173](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-286D5339A2 | T1538: Steal Application Access Token | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:93](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-29878F223C | T1593: Search Open Websites/Domains | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:148](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-2A27DF2FF7 | Dataset parser tests | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:717](SPECIFICATION.md) |
| TB4-DATASET-2AAEA2BA19 | T1546: Boot or Logon Autostart Execution | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:101](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-2B3F189124 | Procedures Coverage: 90%+ coverage of specific attack procedures | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:376](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-2BC94955C0 | Tactic: Represents MITRE ATT&CK tactics | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:26](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-2C32CFE7F0 | T1529 - System Shutdown/Reboot | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:216](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-2D948BD2E7 | tags: the file, the component, and the CWE id (e.g. CWE-89) — this is what lets | DATASET | Partial | Missing | [skills/tinybrain-code-review/SKILL.md:35](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-code-review/SKILL.md) |
| TB4-DATASET-2DA12E45CF | T1059 - Command and Scripting Interpreter | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:165](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-2E0DC9D2A4 | T1220: XSL Script Processing | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:69](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-2F1AD1E152 | Open Source Intelligence | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:290](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-2FD5C9F290 | OSV vulnerability data | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:457](SPECIFICATION.md) |
| TB4-DATASET-3040872DA4 | Implement dataset ingestion and native identifier relationships. | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:827](SPECIFICATION.md) |
| TB4-DATASET-3044F97ADF | T1090 - Proxy | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:210](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-312D05E416 | TA0011 - Command and Control: C2 techniques | DATASET | Partial | Missing | [_pages/intelligence.md:82](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-DATASET-31AF670A85 | Download success/failure tracking | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:122](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-32008E565B | Sigma rule metadata | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:459](SPECIFICATION.md) |
| TB4-DATASET-33281016A8 | T1156: .bash_profile and .bashrc | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:65](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-33C9847BDF | T1626: Cloud Groups | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:181](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-33EB697EEB | Attack Chain Analysis: Complete attack sequence mapping | DATASET | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:97](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-DATASET-3450B4D6BD | Correlate and assess. analyze_risk_correlation and search_memories by ATT&CK tag or | DATASET | Partial | Missing | [skills/tinybrain-threat-intel/SKILL.md:58](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-threat-intel/SKILL.md) |
| TB4-DATASET-34828A2A30 | Sustainability: ✅ EXCELLENT - Official OWASP repository, community maintained | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:25](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-34914E44F4 | T1596: Search Open Technical Databases | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:151](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-34D3B0AD10 | TA0008 - Lateral Movement: Lateral movement techniques | DATASET | Partial | Missing | [_pages/intelligence.md:79](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-DATASET-3704CF87D5 | Techniques: Exfiltration Over Network Protocol, Scheduled Transfer, etc. | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:117](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-37D3B74AFC | T1583: Acquire Infrastructure | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:138](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-3819DEA834 | T1619: Cloud Groups | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:174](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-38365579E4 | Full dataset download on first run | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:64](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-38F84DF4DB | T1588: Obtain Capabilities | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:143](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-3900B473A7 | T1559: Inter-Process Communication | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:114](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-39659338AA | TTP Analysis: Analyze tactics, techniques, and procedures | DATASET | Partial | Missing | [_pages/intelligence.md:88](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-DATASET-397B3510FB | Mapping: Links findings to MITRE ATT&CK elements | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:29](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-3998C9057B | T1102 - Web Service | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:211](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-3AB5ED4C33 | TA0009 - Collection | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:113](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-3C212ADF8D | Technique Mapping: Map findings to MITRE techniques | DATASET | Partial | Missing | [_pages/intelligence.md:86](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-DATASET-3CD6A603F2 | Tool: query_nvd; Required args: —; Use: Query the NVD CVE dataset. | DATASET | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:84](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-DATASET-3D2843C9EC | T1594: Search Victim-Owned Websites | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:149](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-3D2FAE7D06 | T1176: Browser Extensions | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:66](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-3D7B24D08B | Enterprise Tactics: TA0001-TA0011, TA0040 | DATASET | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:48](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-DATASET-3DCEEC4DF5 | Attack Chain Mapping: Map complete attack chains | DATASET | Partial | Missing | [_pages/intelligence.md:89](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-DATASET-3DE159945D | T1610: Deploy Container | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:165](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-3E628BCC76 | TA0040 - Impact | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:122](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-3F851B7CB4 | Manual Data Entry | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:294](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-3FFC94A52A | T1041 - Exfiltration Over C2 Channel | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:204](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-40341AB9CC | Endpoint: https://raw.githubusercontent.com/OWASP/wstg/master/document/4_Web_Application_Security_Testing_Guide/README.md | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:22](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-40455EF40E | Other datasets referenced by existing Tinybrain documentation | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:461](SPECIFICATION.md) |
| TB4-DATASET-4057277BEE | Security repository/query scaffolding for NVD, MITRE ATT&CK, and OWASP data, with the core memory path not depending on network downloads. | DATASET | Partial | Missing | [docs/IMPLEMENTATION_PARITY.md:18](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/IMPLEMENTATION_PARITY.md) |
| TB4-DATASET-40A3957AF6 | 3. Sub-techniques | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:17](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-40E4DF6CF2 | TA0040 - Impact: Impact techniques | DATASET | Partial | Missing | [_pages/intelligence.md:83](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-DATASET-428699D907 | Sustainability: ✅ EXCELLENT - Official MITRE repository, actively maintained | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:17](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-43AEAA7F1B | T1531: Account Access Removal | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:87](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-447771DCCE | Threat Hunting: Hunt for specific TTPs | DATASET | Partial | Missing | [_pages/intelligence.md:90](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-DATASET-44CA7C65F5 | Risk assessment | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:331](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-4524F85A76 | 🎯 MITRE ATT&CK: Complete framework integration with tactics, techniques, and procedures | DATASET | Partial | Missing | [index.md:41](https://rainmana.github.io/tinybrain/) |
| TB4-DATASET-45F4FC2A9D | Validation errors | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:504](SPECIFICATION.md) |
| TB4-DATASET-462E3E5F95 | T1533: Data from Local System | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:88](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-46BD34D0A1 | OWASP: Monthly checks (community-driven) | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:76](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-4813A4B539 | MITRE ATT&CK mapping | DATASET | Partial | Missing | [_pages/contributing.md:118](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DATASET-4877AC47C4 | OWASP MASVS | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:455](SPECIFICATION.md) |
| TB4-DATASET-491754B2AC | Persistence: Account manipulation, boot or logon autostart execution, scheduled tasks | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:46](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-4923AF8971 | CVE Program records | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:449](SPECIFICATION.md) |
| TB4-DATASET-494E2AE744 | Attack Chain Analysis: Complete attack chain mapping and analysis | DATASET | Partial | Missing | [_pages/release-log.md:191](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DATASET-496F31E67D | Government Sources: CVE databases, security advisories, compliance frameworks | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:18](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-49963B211E | T1606: Data from Network Shared Drive | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:161](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-49A0CD16AB | CVEs, CWEs, CAPEC patterns, and security references | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:289](SPECIFICATION.md) |
| TB4-DATASET-49E39C0B52 | T1617: System Owner/User Discovery | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:172](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-4ACEF5C96B | Proper Headers: | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:108](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-4C311EDB0A | MITRE ATT&CK - Security framework integration | DATASET | Partial | Missing | [index.md:128](https://rainmana.github.io/tinybrain/) |
| TB4-DATASET-4D114E4F9D | T1499: Endpoint Denial of Service | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:78](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-4D215707D7 | T1059.002 - AppleScript | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:167](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-4D5169DAA0 | Official MITRE ATT&CK STIX Data | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:287](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-4E6B43BE46 | License and attribution | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:501](SPECIFICATION.md) |
| TB4-DATASET-4F84B8FD24 | T1647: Cloud Groups | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:202](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-4FA39F0B4C | MITRE ATT&CK | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:444](SPECIFICATION.md) |
| TB4-DATASET-4FB746B86F | T1650: Cloud Groups | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:205](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-500E8B94F9 | TA0009 - Collection: Data collection techniques | DATASET | Partial | Missing | [_pages/intelligence.md:80](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-DATASET-50775D8994 | T1059.001 - PowerShell | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:166](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-50EECC450B | TA0002 - Execution | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:92](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-511469D0B5 | T1589: Gather Victim Host Information | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:144](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-51399EECD4 | T1536: Transfer Data to Cloud Account | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:91](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-51FD9DAAB2 | T1579: Deploy Container | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:134](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-525589CBC7 | T1561: Disk Wipe | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:116](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-540B585AB9 | Update Frequency: Regular updates from MITRE | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:19](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-54234790B7 | Export data in STIX format | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:238](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-54DBE49BC8 | T1498: Network Denial of Service | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:77](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-551A16AF06 | T1581: Domains | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:136](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-57EBDBCDD8 | All data sources are publicly available | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:89](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-59A40A6603 | Discovery: Account discovery, system information discovery, network service scanning | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:50](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-5A819A9214 | T1039 - Data from Network Shared Drive | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:200](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-5AE6E09ABC | T1082 - System Information Discovery | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:191](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-5B288B2417 | T1614: System Location Discovery | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:169](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-5BE4D774FB | Data freshness validation | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:124](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-5D118A0863 | T1554: Compromise Client Software Binary | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:109](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-5D42FD5122 | CWE Integration: Common Weakness Enumeration patterns and classifications | DATASET | Partial | Missing | [_pages/release-log.md:196](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DATASET-5DE0FFD9AA | T1629: Cloud Groups | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:184](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-5F97F1C1AD | Endpoint: https://services.nvd.nist.gov/rest/json/cves/2.0 | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:6](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-5FFBDD771F | TA0010 - Exfiltration | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:116](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-6122FEA704 | Regularly update MITRE ATT&CK data | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:317](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-61857D4DDC | Attack Chain Analysis | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:268](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-62324A4B08 | Mapping Accuracy: 95%+ accuracy in technique mapping | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:377](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-63BF497799 | ATT&CK: Weekly checks (GitHub-based) | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:75](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-65D4791F7D | T1620: Domain Trust Discovery | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:175](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-6621E86ADB | T1597: Search Closed Sources | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:152](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-66B4FD3081 | T1591: Gather Victim Identity Information | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:146](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-672921B597 | Graceful degradation on API failures | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:115](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-69F98AB0F7 | tinybrain datasets inspect | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:484](SPECIFICATION.md) |
| TB4-DATASET-6A0A0FF19B | Data Size: Variable (markdown content) | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:26](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-6A3142B139 | Original identifiers | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:502](SPECIFICATION.md) |
| TB4-DATASET-6A781F10AD | T1648: Cloud Groups | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:203](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-6ADF225425 | MITRE ATT&CK Integration for TinyBrain | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:1](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-6B80BF08E7 | Technique: Represents MITRE ATT&CK techniques and sub-techniques | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:27](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-6CA855D70D | T1134: Access Token Manipulation | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:63](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-6CDFEE50A9 | T1547: Boot or Logon Autostart Execution | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:102](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-6D320A71DD | Source: Official NIST API | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:7](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-6E42209BC6 | T1553: Subvert Trust Controls | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:108](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-6F37AF6190 | Attack simulation | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:329](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-6F98DFCFED | STIX 2.x | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:475](SPECIFICATION.md) |
| TB4-DATASET-70C1A017C1 | T1637: Cloud Groups | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:192](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-715852B0C5 | T1059.003 - Windows Command Shell | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:168](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-719D6ACE02 | NIST Cybersecurity Framework | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:334](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-731CDDE80D | T1078 - Valid Accounts | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:161](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-732C0A3C37 | T1577: Multi-Stage Channels | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:132](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-754385239C | TA0008 - Lateral Movement | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:110](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-758BE9846F | T1605: Data from Local System | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:160](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-75B4C6F52B | Map behaviors to MITRE ATT&CK. When you record a TTP, pass mitre_tactic and | DATASET | Partial | Missing | [skills/tinybrain-threat-intel/SKILL.md:39](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-threat-intel/SKILL.md) |
| TB4-DATASET-7675BC7F7B | T1485: Data Destruction | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:72](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-77303CC96B | T1071 - Application Layer Protocol | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:162](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-780F7733BB | T1562: Impair Defenses | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:117](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-78D21B4097 | T1624: Cloud Groups | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:179](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-78D6B14599 | Research and educational purposes | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:95](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-79420644D1 | T1071: Application Layer Protocol | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:59](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-79B6117E94 | T1586: Obtain Capabilities | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:141](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-79E1CD9D21 | T1587: Develop Capabilities | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:142](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-7A49FBB302 | Tool: query_owasp; Required args: —; Use: Query OWASP testing data. | DATASET | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:86](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-DATASET-7A7C5515D7 | T1105: Ingress Tool Transfer | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:61](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-7AA1ACD80C | tinybrain datasets list | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:483](SPECIFICATION.md) |
| TB4-DATASET-7B26DA069F | Techniques: Phishing, Exploit Public-Facing Application, External Remote Services, etc. | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:90](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-7B617B396D | technique: MITRE ATT&CK techniques | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:241](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-7BF4743717 | TA0005 - Defense Evasion: Defense evasion techniques | DATASET | Partial | Missing | [_pages/intelligence.md:76](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-DATASET-7C1DE1B236 | Provide mitigation recommendations | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:314](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-7C2257C588 | T1569: System Services | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:124](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-7D214E86A2 | 4. Procedures | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:20](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-7E1C357A40 | T1646: Cloud Groups | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:201](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-7ECB72A3B5 | Techniques: Account Discovery, Network Service Scanning, System Information Discovery, etc. | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:108](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-7F51F5C65B | MITRE ATT&CK: Complete framework with 823+ techniques and 14 tactics | DATASET | Partial | Missing | [_pages/release-log.md:139](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DATASET-804430082D | OWASP Top 10 | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:336](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-8076010F13 | T1528: Steal Application Access Token | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:84](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-80C939DD22 | T1603: Data from Cloud Storage Object | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:158](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-82313C6CEA | T1526: Cloud Service Discovery | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:82](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-8237FA36CA | TA0001 - Initial Access: Initial access techniques | DATASET | Partial | Missing | [_pages/intelligence.md:72](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-DATASET-82E5BDED35 | NVD: Check for new CVEs since last update | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:69](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-831A08A678 | T1525: Implant Container Image | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:81](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-84D0BA2B29 | T1204: User Execution | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:67](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-85001EF5FD | TA0001 - Initial Access | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:89](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-855C1B85AB | MITRE CAPEC | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:446](SPECIFICATION.md) |
| TB4-DATASET-859C702385 | tinybrain datasets import | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:485](SPECIFICATION.md) |
| TB4-DATASET-85F1BEAEBF | IOC Types: ip, domain, url, hash, email, file, registry, mutex, service | DATASET | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:51](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-DATASET-8603665F82 | T1505: Software Manipulation | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:79](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-877722B6B2 | Transparent about data sources | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:98](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-87C27A7DCF | Use temporal filters for time-based analysis | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:308](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-887433E270 | Include MITRE ATT&CK context in reports | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:312](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-88C6FD6D51 | T1083: File and Directory Discovery | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:60](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-89CA9FD791 | [x] MITRE ATT&CK integration | DATASET | Partial | Missing | [README.md:683](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DATASET-8A774821A7 | T1570: Lateral Tool Transfer | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:125](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-8AAAA4EE6C | Automatically map findings to MITRE ATT&CK tactics and techniques | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:221](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-8B356AFC4D | Tool: query_attack; Required args: —; Use: Query MITRE ATT&CK. | DATASET | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:85](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-DATASET-8EAE0319DC | TA0003 - Persistence: Persistence techniques | DATASET | Partial | Missing | [_pages/intelligence.md:74](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-DATASET-8EE53CBECD | T1518: Software Discovery | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:80](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-8F812A96C6 | CSV and TSV | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:473](SPECIFICATION.md) |
| TB4-DATASET-9058B781F2 | Mapping a Finding to MITRE ATT&CK | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:242](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-9082195230 | Threat Hunting: Hunt for specific TTPs and attack patterns | DATASET | Partial | Missing | [_pages/release-log.md:192](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DATASET-919134190D | T1218: Signed Binary Proxy Execution | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:68](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-92A3008BA8 | Procedure Tracking: Track specific attack procedures | DATASET | Partial | Missing | [_pages/intelligence.md:87](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-DATASET-95F990281E | Database Schema | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:31](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-96D93023CA | T1602: Data from Configuration Repository | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:157](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-9763737136 | MITRE CWE | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:445](SPECIFICATION.md) |
| TB4-DATASET-97966C4AF8 | Generate MITRE ATT&CK-based reports | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:236](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-994252BE9F | T1639: Cloud Groups | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:194](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-99A1CA80CB | TTP Mapping: Map findings to specific tactics, techniques, and procedures | DATASET | Partial | Missing | [_pages/release-log.md:190](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DATASET-9A09D2E365 | Execution: Command and scripting interpreter, system commands, scheduled tasks | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:45](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-9A2EDBFD59 | T1636: Cloud Groups | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:191](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-9A7320CA2C | T1562 - Impair Defenses | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:178](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-9A7ED0990D | TA0002 - Execution: Code execution techniques | DATASET | Partial | Missing | [_pages/intelligence.md:73](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-DATASET-9C3FB7094E | Source: NVD CVEs; Records: ~314,835; Size: ~2GB; Download Time*: ~5-10 minutes | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:55](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-9C40A92A85 | IOC Management: Comprehensive IOC tracking and analysis | DATASET | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:99](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-DATASET-9C9CDA8CDF | T1048 - Exfiltration Over Alternative Protocol | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:205](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-9D8E34229E | T1540: Boot or Logon Autostart Execution | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:95](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-9F2FCF6C16 | T1609: Container Administration Command | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:164](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-9FA39643D6 | T1566.002 - Spearphishing Link | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:158](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-A0FB1E18AF | T1018 - Remote System Discovery | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:190](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-A1F1F0A5BD | Searching for Specific Techniques | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:255](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-A27C6AD7A2 | Techniques: Web Service, Application Layer Protocol, etc. | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:120](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-A2D47802F3 | Security datasets | DATASET | Partial | Missing | [_pages/contributing.md:133](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DATASET-A354942607 | Identify attack patterns and sequences | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:227](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-A35F98DEFC | T1542: Pre-OS Boot | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:97](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-A36468E4EE | Update Frequency: Regular community updates | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:27](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-A556A39745 | T1627: Cloud Groups | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:182](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-A56800A2B9 | T1634: Cloud Groups | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:189](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-A5AAD60DC5 | T1576: Multi-Stage Channels | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:131](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-A6521F0A86 | T1566: Phishing | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:121](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-A68B5237DE | T1564: Hide Artifacts | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:119](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-A7F062B013 | T1555 - Credentials from Password Stores | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:186](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-A8E9CF4267 | T1548: Abuse Elevation Control Mechanism | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:103](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-A91C12EB94 | Endpoint: https://raw.githubusercontent.com/mitre/cti/master/enterprise-attack/enterprise-attack.json | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:14](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-AA2E48087B | Proper attribution to data sources | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:92](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-ABB10FB8AA | Techniques: T1566, T1190, T1078, T1071, T1059, T1204, T1053, T1543, T1547, T1562, T1070, T1036, T1027 | DATASET | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:49](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-DATASET-AD429E45E0 | Validate mappings periodically | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:318](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-AD725D4411 | T1611: Escape to Host | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:166](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-ADDA6774B4 | T1544: Hijack Execution Flow | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:99](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-AF0DE56665 | T1557: Adversary-in-the-Middle | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:112](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-AF35DB61B2 | Security improvement focus | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:96](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-AF8CFDCF47 | T1642: Cloud Groups | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:197](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-AFC7D661F1 | TA0007 - Discovery | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:107](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-AFF20E389D | T1541: Boot or Logon Initialization Scripts | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:96](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-B00E7E3552 | T1618: Domain Trust Discovery | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:173](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-B04131399B | T1204 - User Execution | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:169](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-B08ADA41FD | JSON and JSONL | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:472](SPECIFICATION.md) |
| TB4-DATASET-B159B06915 | Directory imports | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:470](SPECIFICATION.md) |
| TB4-DATASET-B3C2D16D37 | Map complete attack chains using MITRE ATT&CK | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:231](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-B5EE0B7048 | T1552: Unsecured Credentials | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:107](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-B647D68C20 | T1574: Hijack Execution Flow | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:129](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-B7B125762C | Remove outdated or incorrect mappings | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:319](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-B861D84E39 | Update Frequency: Real-time | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:11](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-BA0BC642EF | ATT&CK: Compare with GitHub commit timestamps | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:70](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-BA8205F3DA | T1537: Steal Data from Cloud Storage | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:92](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-BABEF4BFB0 | T1607: Data from Removable Media | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:162](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-BB573CEAF2 | T1027 - Obfuscated Files or Information | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:181](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-BBF4174673 | T1529: System Shutdown/Reboot | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:85](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-BC9EEBC599 | Real dataset import tests | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:718](SPECIFICATION.md) |
| TB4-DATASET-BCAE4EB103 | T1572: Protocol Tunneling | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:127](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-BE9FE1A121 | T1558: Steal or Forge Kerberos Tickets | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:113](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-BF78F06B46 | Credential Access: Brute force, credential dumping, keychain | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:49](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-C1073EA646 | 🛡️ Security Patterns: CWE, OWASP, and multi-language vulnerability patterns | DATASET | Partial | Missing | [index.md:42](https://rainmana.github.io/tinybrain/) |
| TB4-DATASET-C30B75A1A0 | Dataset version | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:498](SPECIFICATION.md) |
| TB4-DATASET-C3BDB643B8 | TA0011 - Command and Control | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:119](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-C4AB773538 | T1612: Build Image on Host | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:167](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-C4C4C90AFD | T1566 - Phishing | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:156](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-C571DD1179 | Tactics Coverage: 100% coverage of all ATT&CK tactics | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:374](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-C6290DBC8F | OWASP: Monitor repository changes | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:71](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-C6FE8C8E85 | Techniques: Command and Scripting Interpreter, User Execution, Scheduled Task/Job, etc. | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:93](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-C76DCB5F6C | T1590: Gather Victim Network Information | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:145](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-C82A90936E | tinybrain datasets fetch | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:486](SPECIFICATION.md) |
| TB4-DATASET-C91BF23873 | Automated STIX Data Import | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:293](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-C9B22D2B97 | category: reference; Meaning: External reference material (link, doc, CVE) | DATASET | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:43](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-DATASET-CBA8AD0844 | Techniques: Boot or Logon Autostart Execution, Scheduled Task/Job, etc. | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:96](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-CC516F9960 | T1599: Network Boundary Bridging | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:154](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-CC99C06DF4 | Lateral Movement: Remote services, remote desktop protocol, SSH | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:51](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-CCB5349CFC | T1595: Active Scanning | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:150](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-CE06DB41EC | tactic: MITRE ATT&CK tactics | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:240](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-CEA48BEBA0 | T1580: Cloud Infrastructure Discovery | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:135](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-CEEC235F2A | T1568: Dynamic Resolution | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:123](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-CEFD350667 | T1543: Create or Modify System Process | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:98](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-D00DC7E499 | No commercial exploitation of data | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:97](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-D06C1EF7CC | Command and Control: Application layer protocol, communication through removable media | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:53](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-D10ECC3342 | T1630: Cloud Groups | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:185](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-D2BE2B7105 | T1480: Execution Guardrails | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:70](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-D2FA0A67A5 | Provide evidence for mappings | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:303](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-D33EF87B96 | NVD CVE data | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:448](SPECIFICATION.md) |
| TB4-DATASET-D3BD35AF92 | T1549: System Commands | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:104](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-D41FF079CD | Complete Framework: All enterprise tactics and techniques | DATASET | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:95](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-DATASET-D5C94DBD92 | T1565: Data Manipulation | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:120](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-D632A52AD1 | Use consistent confidence scoring | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:304](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-D6748F63F3 | T1053 - Scheduled Task/Job | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:170](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-D76F790451 | T1644: Cloud Groups | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:199](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-D7E5BC2BCD | Import timestamp | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:499](SPECIFICATION.md) |
| TB4-DATASET-D8425C51CC | Parser version | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:503](SPECIFICATION.md) |
| TB4-DATASET-D881CE0F94 | ❌ No scraping of websites | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:80](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-D89354CF8A | Explicit on-demand downloads | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:471](SPECIFICATION.md) |
| TB4-DATASET-D8C139C073 | T1489 - Service Stop | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:215](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-D91B3A40C0 | Provide confidence scores for mappings | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:223](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-D9417FB066 | API Integration | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:295](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-D95CB2A8F2 | TA0005 - Defense Evasion | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:101](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-D9F3468E11 | Source: MITRE ATT&CK; Records: ~3,000 techniques; Size: ~38MB; Download Time*: ~30 seconds | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:56](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-DA0BA01394 | tinybrain datasets verify | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:488](SPECIFICATION.md) |
| TB4-DATASET-DAC8F27AA1 | T1632: Cloud Groups | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:187](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-DB44A5E99B | OWASP Web Security Testing Guide | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:453](SPECIFICATION.md) |
| TB4-DATASET-DB5E6B06C5 | T1563: Remote Service Session Hijacking | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:118](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-DBBC7136F7 | Data Size: ~314,835 CVEs (as of 2024) | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:10](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-DC16A596ED | tinybrain datasets remove | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:490](SPECIFICATION.md) |
| TB4-DATASET-DC8A3C2110 | Source | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:497](SPECIFICATION.md) |
| TB4-DATASET-DD8B691746 | T1615: Group Policy Discovery | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:170](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-DD9B63B680 | T1566.003 - Spearphishing via Service | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:159](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-E1FADE5215 | 1. Tactics | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:11](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-E230B7313F | Privilege Escalation: Exploitation for privilege escalation, process injection | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:47](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-E3823CE78C | T1592: Gather Victim Identity Information | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:147](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-E3BDBC5F46 | TA0010 - Exfiltration: Data exfiltration techniques | DATASET | Partial | Missing | [_pages/intelligence.md:81](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-DATASET-E409AEFADD | T1567: Exfiltration Over Web Service | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:122](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-E44DB8B4BB | T1003 - OS Credential Dumping | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:185](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-E462355BA4 | Combine MITRE ATT&CK with other search criteria | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:307](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-E572997100 | T1585: Establish Accounts | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:140](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-E61E87B20C | MITRE ATT&CK Integration: Integrate ATT&CK tactics and techniques | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:343](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-E72D00C11C | Supported third-party datasets can be imported easily. | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:853](SPECIFICATION.md) |
| TB4-DATASET-E75088C767 | T1534: Internal Spearphishing | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:89](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-E7E2EC296A | FIRST EPSS | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:451](SPECIFICATION.md) |
| TB4-DATASET-E854EA37DC | TA0006 - Credential Access | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:104](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-E8A41AF478 | ttp / technique — observed behaviors. Tag these with their ATT&CK ids. | DATASET | Partial | Missing | [skills/tinybrain-threat-intel/SKILL.md:35](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-threat-intel/SKILL.md) |
| TB4-DATASET-E8A911D75B | Correlate techniques with threat actors | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:228](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-E8CC9DF691 | memory_entries: Added 15+ intelligence fields including MITRE ATT&CK mappings | DATASET | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:135](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-DATASET-E9CA69B3FA | Complete Framework: All 14 Enterprise tactics and 200+ techniques | DATASET | Partial | Missing | [_pages/release-log.md:189](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DATASET-E9FC7DE6E4 | T1633: Cloud Groups | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:188](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-EA7A084B4D | Source: OWASP Guide; Records: ~200 procedures; Size: ~5MB; Download Time*: ~10 seconds | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:57](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-EB85A9E0B2 | MITRE ATT&CK: Complete framework integration | DATASET | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:188](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-DATASET-EC0241A073 | T1578: Modify Cloud Compute Infrastructure | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:133](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-EC5E2C8FB7 | T1059: Command and Scripting Interpreter | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:58](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-ECA10850B4 | T1638: Cloud Groups | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:193](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-ED6659A2EB | Overview | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:5](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-ED74B3E53C | MITRE ATT&CK tactics, techniques, and sub-techniques | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:288](SPECIFICATION.md) |
| TB4-DATASET-EE597836B9 | Kill Chain Phases: reconnaissance, weaponization, delivery, exploitation, installation, c2, actions | DATASET | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:50](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-DATASET-EE5F857196 | T1087 - Account Discovery | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:189](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-EE6770E92D | T1566.001 - Spearphishing Attachment | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:157](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-EF7198AB5D | Techniques: Impair Defenses, Indicator Removal, Masquerading, etc. | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:102](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-F06D48151C | TA0007 - Discovery: Discovery techniques | DATASET | Partial | Missing | [_pages/intelligence.md:78](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-DATASET-F0966CF7BF | 2. Techniques | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:14](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-F099F37A2B | XML where required | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:474](SPECIFICATION.md) |
| TB4-DATASET-F0E52216BB | Tool: download_security_data; Required args: —; Use: Populate the knowledge-hub datasets. | DATASET | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:87](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-DATASET-F18DA0FB36 | Data validation and integrity checks | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:118](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-F271CA0EC4 | NVD: Real-time (API-based) | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:74](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-F2AE8DBB6F | T1036 - Masquerading | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:180](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-F32780A49F | OWASP ASVS | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:454](SPECIFICATION.md) |
| TB4-DATASET-F379FEE5AB | T1635: Cloud Groups | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:190](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-F3E71F675D | Collection: Data from local system, data from network shared drive | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:52](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-F474AC3CA1 | T1575: Native API | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:130](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-F5264F9032 | Progress tracking and resumable downloads | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:65](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-F5AE6121B6 | Publisher | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:496](SPECIFICATION.md) |
| TB4-DATASET-F6356205C3 | T1489: Service Stop | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:74](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-F6E14EA2FF | T1601: Modify System Image | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:156](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-F6EAA9D127 | Community Contributions | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:288](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-F6EEC6032E | Source: Official OWASP GitHub repository | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:23](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-F6EF0B0935 | T1530: Data from Cloud Storage Object | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:86](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-F7BC1A2849 | Use specific techniques over general tactics | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:301](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-F7F5FDB65A | Initial Access: Phishing, exploit public-facing applications, external remote services | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:44](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-F846CADCE7 | Techniques: Exploitation for Privilege Escalation, Process Injection, etc. | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:99](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-F8F9ACDA3E | TA0006 - Credential Access: Credential access techniques | DATASET | Partial | Missing | [_pages/intelligence.md:77](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-DATASET-F95C19F437 | NVD Integration: National Vulnerability Database with 314,835+ CVEs | DATASET | Partial | Missing | [_pages/release-log.md:138](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DATASET-F96872AAF3 | MITRE D3FEND | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:447](SPECIFICATION.md) |
| TB4-DATASET-F9B87B6DDD | T1628: Cloud Groups | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:183](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-FAE5A3CFD2 | Source: Official MITRE GitHub repository | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:15](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-FB70E2875B | ❌ No data hoarding beyond necessary | DATASET | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:84](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-DATASET-FBFC9A30CD | ISO 27001 | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:335](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-FC00EB699A | T1545: Event Triggered Execution | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:100](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-FCACD50A10 | T1535: Unused/Unsupported Cloud Regions | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:90](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-FD00B2E043 | T1643: Cloud Groups | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:198](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-FD18ED4E92 | T1484: Group Policy Modification | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:71](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-FD3EF7B443 | tinybrain datasets export | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:489](SPECIFICATION.md) |
| TB4-DATASET-FEDDC6D35D | T1555: Credentials from Password Stores | DATASET | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:110](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-DATASET-FEEC44C1C9 | Identify gaps in detection coverage | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:232](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-FF5F6B2FE2 | Leverage correlation features for pattern recognition | DATASET | Partial | Missing | [MITRE_ATTACK_INTEGRATION.md:309](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-DATASET-FFC22C0AD8 | Content hash | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:500](SPECIFICATION.md) |
| TB4-DATASET-FFC6DEE108 | CISA Known Exploited Vulnerabilities | DATASET | Partial | Missing | [docs/v4/SPECIFICATION.md:450](SPECIFICATION.md) |
| TB4-DELETE-0595ECC881 | Tool: cleanup_old_memories; Required args: max_age_days; Use: Prune by age (supports dry-run). | DELETE | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:66](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-DELETE-0740CAF58D | Memory Aging: Automated cleanup of old, low-priority memories | DELETE | Partial | Missing | [_pages/release-log.md:145](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DELETE-0ED3AC9144 | batch_delete_memories - Bulk delete memory entries | DELETE | Partial | Missing | [README.md:136](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DELETE-15CDA12763 | Configurable retention | DELETE | Partial | Missing | [docs/v4/SPECIFICATION.md:317](SPECIFICATION.md) |
| TB4-DELETE-339C6BE2A4 | delete_memory - Delete memory entries | DELETE | Partial | Missing | [README.md:108](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DELETE-3C494D1BE5 | cleanup_old_memories - Age-based memory cleanup | DELETE | Partial | Missing | [README.md:140](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DELETE-463591EE8F | Data Persistence: 100% data retention across restarts | DELETE | Partial | Missing | [_pages/release-log.md:127](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DELETE-4963D8D021 | cleanup_unused_memories - Access-based cleanup | DELETE | Partial | Missing | [README.md:142](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DELETE-49837FC04B | get_system_diagnostics - Comprehensive system diagnostics | DELETE | Partial | Missing | [README.md:143](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DELETE-5152720C26 | Delete: Secure deletion with audit trails | DELETE | Partial | Missing | [_pages/advanced-features.md:24](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-DELETE-56678148B5 | cleanup_low_priority_memories - Priority-based cleanup | DELETE | Partial | Missing | [README.md:141](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DELETE-5DCEE2F139 | Tool: cleanup_unused_memories; Required args: max_unused_days; Use: Prune memories never accessed. | DELETE | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:68](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-DELETE-7F317E09B2 | Data Retention: Follow data retention policies for assessment data | DELETE | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:258](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-DELETE-A173B34455 | Tool: cleanup_low_priority_memories; Required args: max_priority, max_confidence; Use: Prune low-value memories. | DELETE | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:67](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-DOCS-002A3035ED | https://rainmana.github.io/tinybrain/api-reference/ | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:41](SPECIFICATION.md) |
| TB4-DOCS-00A50A25E8 | Go - System and API security patterns | DOCS | Partial | Missing | [README.md:188](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DOCS-00D82C60B3 | Connect — build the graph, not a list | DOCS | Partial | Missing | [skills/using-tinybrain/SKILL.md:83](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/SKILL.md) |
| TB4-DOCS-01163432A3 | [ ] Integration with popular security tools | DOCS | Partial | Missing | [README.md:692](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DOCS-020B4D212A | priority from impact × exploitability; confidence from how sure you are it's real. | DOCS | Partial | Missing | [skills/tinybrain-code-review/SKILL.md:34](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-code-review/SKILL.md) |
| TB4-DOCS-0317C629AC | context_data - JSON context data | DOCS | Partial | Missing | [_docs/ADVANCED_FEATURES.md:94](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-DOCS-035002D158 | Log reconnaissance as you go. Open ports, services, versions, endpoints, interesting | DOCS | Partial | Missing | [skills/tinybrain-ctf/SKILL.md:27](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-ctf/SKILL.md) |
| TB4-DOCS-04461B4392 | API Documentation | DOCS | Partial | Missing | [_pages/documentation.md:49](https://rainmana.github.io/tinybrain/documentation/) |
| TB4-DOCS-0463508124 | Logging: Comprehensive debug and info logging | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:130](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-04BD14157F | Code blocks | DOCS | Partial | Missing | [test-layout.md:15](https://rainmana.github.io/tinybrain/test-layout.html) |
| TB4-DOCS-04DBA104A8 | ✅ Comprehensive Testing - Unit tests, integration tests, end-to-end tests | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:183](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-053B938233 | All remote integrations must be explicitly enabled. | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:70](SPECIFICATION.md) |
| TB4-DOCS-058784B869 | Threat intelligence & threat modeling with TinyBrain | DOCS | Partial | Missing | [skills/tinybrain-threat-intel/SKILL.md:13](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-threat-intel/SKILL.md) |
| TB4-DOCS-061CF81539 | Database Size: 118,784 bytes | DOCS | Partial | Missing | [TEST_RESULTS.md:96](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-DOCS-072D5C9670 | MCP Initialization ✅ | DOCS | Partial | Missing | [_pages/release-log.md:72](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DOCS-0818F3C08C | https://github.com/rainmana/mcw-framework | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:49](SPECIFICATION.md) |
| TB4-DOCS-082A336BE2 | Reliability: ACID transactions and data integrity checks | DOCS | Partial | Missing | [README.md:537](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DOCS-08D872333B | Discord: Real-time help and discussion | DOCS | Partial | Missing | [_pages/contributing.md:286](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-09C28A57ED | https://rainmana.github.io/tinybrain/authorization/ | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:39](SPECIFICATION.md) |
| TB4-DOCS-0A904F9E79 | Document public APIs | DOCS | Partial | Missing | [_pages/contributing.md:46](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-0B39034EA0 | docs/v4/FEATURE_PARITY_MATRIX.md | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:82](SPECIFICATION.md) |
| TB4-DOCS-0B7DC5D3DF | Versioning: Use API versioning for backward compatibility | DOCS | Partial | Missing | [_pages/integration.md:334](https://rainmana.github.io/tinybrain/integration/) |
| TB4-DOCS-0CA64F6F8F | Ruby - Web framework security patterns | DOCS | Partial | Missing | [README.md:187](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DOCS-0CCC0F8335 | Field Mapping: Resolved field mapping issues with proper schema definitions | DOCS | Partial | Missing | [_pages/release-log.md:58](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DOCS-0D2D83B0A3 | https://rainmana.github.io/tinybrain/advanced-features/ | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:35](SPECIFICATION.md) |
| TB4-DOCS-0D84BD106E | HelixDB is the primary database and graph engine. | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:62](SPECIFICATION.md) |
| TB4-DOCS-0E2B6162AB | ✅ Production Ready - Error handling, logging, statistics, health checks | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:184](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-0E4CA746F0 | ✅ Exploit development tracking | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:190](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-0E867087AC | Code blocks should have dark styling | DOCS | Partial | Missing | [test-layout.md:26](https://rainmana.github.io/tinybrain/test-layout.html) |
| TB4-DOCS-0F2BBB86BF | health_check - Perform system health checks | DOCS | Partial | Missing | [README.md:157](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DOCS-10219A58B1 | Deliberately superseded with documented rationale | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:112](SPECIFICATION.md) |
| TB4-DOCS-10B975FFDE | Platform-specific limitations | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:800](SPECIFICATION.md) |
| TB4-DOCS-10C4184085 | 📖 Documentation (https://rainmana.github.io/tinybrain/) | DOCS | Partial | Missing | [index.md:183](https://rainmana.github.io/tinybrain/) |
| TB4-DOCS-1122C8D549 | Using TinyBrain | DOCS | Partial | Missing | [skills/using-tinybrain/SKILL.md:15](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/SKILL.md) |
| TB4-DOCS-1141D5C694 | Database status: healthy | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:52](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-136EE72E74 | JSON Serialization: Some responses show Go struct format (functional but could be prettier) | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:135](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-148C3B3A79 | Secure defaults | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:661](SPECIFICATION.md) |
| TB4-DOCS-151BC18BEE | Checkpoint — at meaningful transitions, create_context_snapshot so a future | DOCS | Partial | Missing | [skills/using-tinybrain/SKILL.md:47](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/SKILL.md) |
| TB4-DOCS-16F4CF5415 | helmet: Security middleware | DOCS | Partial | Missing | [test_scenarios/code_review_test.md:20](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/code_review_test.md) |
| TB4-DOCS-17ACDAC316 | Check the TinyBrain logs in terminal | DOCS | Partial | Missing | [test_scenarios/quick_test_guide.md:95](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/quick_test_guide.md) |
| TB4-DOCS-17B7F1CA35 | PHP - Web application security patterns | DOCS | Partial | Missing | [README.md:186](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DOCS-17E00A315F | Version 1.1.0 - Security Knowledge Hub | DOCS | Partial | Missing | [_pages/release-log.md:131](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DOCS-17F544BA9B | New contributor mentorship program | DOCS | Partial | Missing | [_pages/contributing.md:290](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-1804622AC9 | test: Test changes | DOCS | Partial | Missing | [_pages/contributing.md:64](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-190AFF8279 | Scoped access tokens where applicable | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:658](SPECIFICATION.md) |
| TB4-DOCS-195313CC13 | [ ] Documentation updated | DOCS | Partial | Missing | [_pages/contributing.md:237](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-19C50F5ACD | ✅ Exploit code generated | DOCS | Partial | Missing | [test_scenarios/quick_test_guide.md:84](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/quick_test_guide.md) |
| TB4-DOCS-19C965E993 | [ ] Release notes prepared | DOCS | Partial | Missing | [_pages/contributing.md:240](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-1A5E6C2387 | Never lose a working payload. The moment a payload, request, or command does something | DOCS | Partial | Missing | [skills/tinybrain-ctf/SKILL.md:37](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-ctf/SKILL.md) |
| TB4-DOCS-1A61762AE1 | Clear failure behavior | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:176](SPECIFICATION.md) |
| TB4-DOCS-1A8F8FF3AA | End-to-end MCP tests | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:714](SPECIFICATION.md) |
| TB4-DOCS-1BB9327CDB | ioc → related_to → threat_actor (this indicator belongs to this actor) | DOCS | Partial | Missing | [skills/tinybrain-threat-intel/SKILL.md:46](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-threat-intel/SKILL.md) |
| TB4-DOCS-1C700AB230 | Statistics: ✅ PASSED | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:54](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-1D4645F271 | 6. HelixDB integration | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:144](SPECIFICATION.md) |
| TB4-DOCS-1D76A471A2 | refactor: Code refactoring | DOCS | Partial | Missing | [_pages/contributing.md:63](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-1D822AF38B | Getting Started | DOCS | Partial | Missing | [_pages/documentation.md:13](https://rainmana.github.io/tinybrain/documentation/) |
| TB4-DOCS-1ECA937A42 | Pagination | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:531](SPECIFICATION.md) |
| TB4-DOCS-1ED58BD0E1 | CONTRIBUTORS.md file | DOCS | Partial | Missing | [_pages/contributing.md:270](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-1F6338406A | SQLite Database: Fast, reliable local storage | DOCS | Partial | Missing | [_pages/release-log.md:225](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DOCS-1F8A7D450A | Phase 4: Advanced Features Testing | DOCS | Partial | Missing | [test_scenarios/code_review_test.md:116](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/code_review_test.md) |
| TB4-DOCS-204F5E3204 | reference - Security references | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:165](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-20985BB5B1 | Multi-Stage Tasks: Track complex security assessments across multiple stages | DOCS | Partial | Missing | [TEST_RESULTS.md:193](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-DOCS-22A275763E | Network captures and communication records | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:284](SPECIFICATION.md) |
| TB4-DOCS-244C50F1E2 | Accept responsibility for mistakes | DOCS | Partial | Missing | [_pages/contributing.md:265](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-24C26141E5 | MCP tool responses reflect real operations. | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:746](SPECIFICATION.md) |
| TB4-DOCS-2565ED0B05 | Record the fix as a recommendation and link it. When you propose remediation, store it | DOCS | Partial | Missing | [skills/tinybrain-code-review/SKILL.md:44](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-code-review/SKILL.md) |
| TB4-DOCS-26D7123E79 | GitHub Issues: Bug reports and feature requests | DOCS | Partial | Missing | [_pages/contributing.md:255](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-26F295965C | Result: Database status "healthy" | DOCS | Partial | Missing | [TEST_RESULTS.md:101](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-DOCS-278918C6B6 | Consistent error handling | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:532](SPECIFICATION.md) |
| TB4-DOCS-285B542D89 | ✅ Security code reviews | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:188](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-28A2DC9EB4 | 💬 Discussions (https://github.com/rainmana/tinybrain/discussions) | DOCS | Partial | Missing | [index.md:185](https://rainmana.github.io/tinybrain/) |
| TB4-DOCS-28E7F1DB97 | Server Restart: Each request starts new instance (expected for current implementation) | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:136](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-291FC69ACF | https://helix-db.com/ | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:52](SPECIFICATION.md) |
| TB4-DOCS-29AD42D378 | Phase 3 Prompt: | DOCS | Partial | Missing | [test_scenarios/code_review_test.md:184](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/code_review_test.md) |
| TB4-DOCS-2A0A54A3FD | Try restarting TinyBrain | DOCS | Partial | Missing | [test_scenarios/quick_test_guide.md:97](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/quick_test_guide.md) |
| TB4-DOCS-2A1BDFBB98 | Get Database Statistics | DOCS | Partial | Missing | [examples/basic_usage.md:295](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) |
| TB4-DOCS-2AB18CE681 | Create release tag | DOCS | Partial | Missing | [_pages/contributing.md:248](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-2ABE96ADD2 | Code Quality: Maintain high code quality standards | DOCS | Partial | Missing | [_pages/integration.md:340](https://rainmana.github.io/tinybrain/integration/) |
| TB4-DOCS-2AC4471C66 | TinyBrain tool reference | DOCS | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:1](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-DOCS-2AC697F819 | For Developers | DOCS | Partial | Missing | [_pages/documentation.md:68](https://rainmana.github.io/tinybrain/documentation/) |
| TB4-DOCS-2B8B66B179 | Documentation: This comprehensive documentation site | DOCS | Partial | Missing | [_pages/documentation.md:109](https://rainmana.github.io/tinybrain/documentation/) |
| TB4-DOCS-2BBB766F3C | Data Persistence ✅ | DOCS | Partial | Missing | [_pages/release-log.md:80](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DOCS-2C8A33E38B | Phase 1 Prompt: | DOCS | Partial | Missing | [test_scenarios/code_review_test.md:159](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/code_review_test.md) |
| TB4-DOCS-2D37D3BAA8 | Best practices sharing | DOCS | Partial | Missing | [_pages/contributing.md:293](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-2D405DB6F7 | fix: Bug fix | DOCS | Partial | Missing | [_pages/contributing.md:60](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-2D6C07C467 | AI-generated interpretations | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:249](SPECIFICATION.md) |
| TB4-DOCS-2DE403C017 | Pure-Go SQLite storage via modernc.org/sqlite, so tests and local builds work without CGO or a C compiler. | DOCS | Partial | Missing | [docs/IMPLEMENTATION_PARITY.md:55](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/IMPLEMENTATION_PARITY.md) |
| TB4-DOCS-2E797348E7 | TypeScript - Type-safe web application patterns | DOCS | Partial | Missing | [README.md:190](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DOCS-2E9AA1EA45 | Remaining limitations and deliberate deviations are explicitly disclosed. | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:858](SPECIFICATION.md) |
| TB4-DOCS-2EE5F0026D | Sidebar should be on the left | DOCS | Partial | Missing | [test-layout.md:24](https://rainmana.github.io/tinybrain/test-layout.html) |
| TB4-DOCS-2EF6B4892C | Comprehensive Logging: Detailed logging with structured output | DOCS | Partial | Missing | [README.md:93](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DOCS-2F65527BCD | Efficient local operation | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:130](SPECIFICATION.md) |
| TB4-DOCS-2FD4EE4FDA | docs/v4/LEGACY_FEATURE_INVENTORY.md | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:81](SPECIFICATION.md) |
| TB4-DOCS-2FF3E99A3C | [ ] CHANGELOG updated | DOCS | Partial | Missing | [_pages/contributing.md:239](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-3003825612 | Use the right object categories. Intel has its own vocabulary — use it so the graph | DOCS | Partial | Missing | [skills/tinybrain-threat-intel/SKILL.md:30](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-threat-intel/SKILL.md) |
| TB4-DOCS-30859A8D63 | Threat intelligence analysts | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:15](SPECIFICATION.md) |
| TB4-DOCS-30ACF0EAE9 | Implement engagements, observations, artifacts, and provenance. | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:824](SPECIFICATION.md) |
| TB4-DOCS-31600FD649 | Authenticated connections where supported | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:172](SPECIFICATION.md) |
| TB4-DOCS-320D62AFDB | multer: File upload handling | DOCS | Partial | Missing | [test_scenarios/code_review_test.md:23](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/code_review_test.md) |
| TB4-DOCS-321D1A0DA6 | No automatic upload of existing local data | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:186](SPECIFICATION.md) |
| TB4-DOCS-335476CA1C | Check that TinyBrain is running: tinybrain in terminal | DOCS | Partial | Missing | [test_scenarios/quick_test_guide.md:90](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/quick_test_guide.md) |
| TB4-DOCS-33C8F0E75C | ✅ Task Tracking - Multi-stage assessment progress tracked | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:153](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-33DD259C9B | Usability: Simple API with comprehensive documentation | DOCS | Partial | Missing | [README.md:538](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DOCS-33E18D2CDF | Check Database Health | DOCS | Partial | Missing | [examples/basic_usage.md:286](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) |
| TB4-DOCS-34E27568A9 | Hypotheses | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:251](SPECIFICATION.md) |
| TB4-DOCS-350A559770 | MINOR: New features (backward compatible) | DOCS | Partial | Missing | [_pages/contributing.md:232](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-355FC516F5 | Resources and prompts where appropriate | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:529](SPECIFICATION.md) |
| TB4-DOCS-3573A6642D | GitHub Issues: Report bugs or request features (https://github.com/rainmana/tinybrain/issues) | DOCS | Partial | Missing | [_pages/documentation.md:107](https://rainmana.github.io/tinybrain/documentation/) |
| TB4-DOCS-36E15F676E | Source Attribution | DOCS | Partial | Missing | [README.md:170](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DOCS-380F1A3F0D | A complete security assessment workflow | DOCS | Partial | Missing | [test_scenarios/quick_test_guide.md:122](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/quick_test_guide.md) |
| TB4-DOCS-387CF0F04B | mcp_tinybrain-mcp-server_<tool> is accepted as an alias for <tool>. | DOCS | Partial | Missing | [docs/IMPLEMENTATION_PARITY.md:24](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/IMPLEMENTATION_PARITY.md) |
| TB4-DOCS-38AAD75F39 | Store exploit techniques and payloads | DOCS | Partial | Missing | [examples/basic_usage.md:326](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) |
| TB4-DOCS-38B797AE59 | Health checks against a temporary SQLite database. | DOCS | Partial | Missing | [docs/TESTING.md:18](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/TESTING.md) |
| TB4-DOCS-38DF5AA2D0 | Implement security intelligence workflows and analysis adapters. | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:828](SPECIFICATION.md) |
| TB4-DOCS-395557D62D | docs/v4/DECISIONS.md | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:89](SPECIFICATION.md) |
| TB4-DOCS-3ABFDDDBB1 | Security First: Always prioritize security in integrations | DOCS | Partial | Missing | [_pages/integration.md:326](https://rainmana.github.io/tinybrain/integration/) |
| TB4-DOCS-3ACD6C6D70 | Original artifacts survive derived analysis. | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:741](SPECIFICATION.md) |
| TB4-DOCS-3AD3FA1F80 | chore: Build process or auxiliary tool changes | DOCS | Partial | Missing | [_pages/contributing.md:65](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-3B9529844A | Complete feature parity verification and release hardening. | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:833](SPECIFICATION.md) |
| TB4-DOCS-3C6FF0DF20 | Set Appropriate Priorities: Use 8-10 for critical vulnerabilities, 5-7 for medium, 1-4 for low | DOCS | Partial | Missing | [examples/basic_usage.md:307](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) |
| TB4-DOCS-3C7C678AF8 | Get Context Summary | DOCS | Partial | Missing | [README.md:501](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DOCS-3DEAB6F652 | Working exploit code that demonstrates vulnerabilities | DOCS | Partial | Missing | [test_scenarios/code_review_test.md:202](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/code_review_test.md) |
| TB4-DOCS-3E80DCE53C | ✅ Error handling and edge cases | DOCS | Partial | Missing | [_docs/ADVANCED_FEATURES.md:149](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-DOCS-3FF9B2BE1A | Technical Dependencies | DOCS | Partial | Missing | [README.md:667](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DOCS-40403378E1 | Submit a pull request | DOCS | Partial | Missing | [_pages/contributing.md:80](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-40EAF4E712 | docs/v4/ARCHITECTURE.md | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:85](SPECIFICATION.md) |
| TB4-DOCS-41B2CAF17D | ✅ Status transition handling | DOCS | Partial | Missing | [_docs/ADVANCED_FEATURES.md:146](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-DOCS-41BD182891 | Use golint for linting | DOCS | Partial | Missing | [_pages/contributing.md:44](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-4493575559 | OWASP Testing Guide: Comprehensive web application security testing procedures | DOCS | Partial | Missing | [_pages/release-log.md:140](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DOCS-44E6370CB9 | exploit - Exploit techniques | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:161](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-453F48205D | Operational decisions | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:252](SPECIFICATION.md) |
| TB4-DOCS-4747FBC735 | Hosts, IP addresses, domains, URLs, and certificates | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:280](SPECIFICATION.md) |
| TB4-DOCS-478C32F265 | Tag-based organization effective | DOCS | Partial | Missing | [TEST_RESULTS.md:169](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-DOCS-47FD1C4F84 | name - Snapshot name | DOCS | Partial | Missing | [_docs/ADVANCED_FEATURES.md:92](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-DOCS-48A64500BE | Add tests for new functionality | DOCS | Partial | Missing | [_pages/contributing.md:77](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-48E98DE85B | category: "vulnerability" for a confirmed weakness, hypothesis for something that | DOCS | Partial | Missing | [skills/tinybrain-code-review/SKILL.md:30](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-code-review/SKILL.md) |
| TB4-DOCS-49416E5D2C | Intelligence Gathering Example | DOCS | Partial | Missing | [README.md:308](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DOCS-49CC56612B | Recurring patterns | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:407](SPECIFICATION.md) |
| TB4-DOCS-4A1240485F | Engagement-level isolation | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:654](SPECIFICATION.md) |
| TB4-DOCS-4A1B590597 | [ ] Cloud Deployment: Cloud-native deployment options | DOCS | Partial | Missing | [_pages/release-log.md:243](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DOCS-4A3AB46D94 | 🚀 Getting Started | DOCS | Partial | Missing | [_pages/release-log.md:105](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DOCS-4A8AEFD786 | Proposed acceptance tests | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:99](SPECIFICATION.md) |
| TB4-DOCS-4AC54CE5F9 | Programmatic Collections: Automatic collection creation with proper field definitions | DOCS | Partial | Missing | [_pages/release-log.md:38](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DOCS-4B0364710D | Make your changes | DOCS | Partial | Missing | [_pages/contributing.md:76](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-4B2E11FCE5 | Tool integration | DOCS | Partial | Missing | [_pages/contributing.md:126](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-4BC91F049A | Code review guidance | DOCS | Partial | Missing | [_pages/contributing.md:291](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-4C1A0DDE8B | Keep it in the authorized lane | DOCS | Partial | Missing | [skills/tinybrain-ctf/SKILL.md:67](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-ctf/SKILL.md) |
| TB4-DOCS-4CA375AE3C | OWASP patterns | DOCS | Partial | Missing | [_pages/contributing.md:130](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-4CAA84D13F | Authorization: Implement proper authorization controls | DOCS | Partial | Missing | [_pages/integration.md:328](https://rainmana.github.io/tinybrain/integration/) |
| TB4-DOCS-4CFD0A54B0 | For Intelligence Analysts | DOCS | Partial | Missing | [_pages/documentation.md:73](https://rainmana.github.io/tinybrain/documentation/) |
| TB4-DOCS-4DE8540DFE | License | DOCS | Partial | Missing | [_pages/contributing.md:295](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-4E65560B03 | Sidebar navigation | DOCS | Partial | Missing | [test-layout.md:13](https://rainmana.github.io/tinybrain/test-layout.html) |
| TB4-DOCS-4ED57DF643 | Working exploit code that demonstrates actual issues | DOCS | Partial | Missing | [test_scenarios/code_review_test.md:153](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/code_review_test.md) |
| TB4-DOCS-4F619A690E | Keep documentation up to date | DOCS | Partial | Missing | [_pages/contributing.md:171](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-4F8F81E813 | ✅ Context Capture - Assessment state snapshotted | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:152](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-4FA3588D69 | Details: Database path and timestamp returned correctly | DOCS | Partial | Missing | [TEST_RESULTS.md:102](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-DOCS-50DE6D9AE4 | tool - Security tools | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:164](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-5107DA2D04 | payload - Attack payloads | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:162](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-516C05D661 | ✅ Complete MCP Implementation - All 19 tools working | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:179](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-516CA64E78 | Security Standards & Sources | DOCS | Partial | Missing | [README.md:672](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DOCS-5170C6374E | 📈 Comprehensive Testing: 17/17 tests passing with full functionality verification | DOCS | Partial | Missing | [index.md:48](https://rainmana.github.io/tinybrain/) |
| TB4-DOCS-51B94DA233 | Known limitations | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:101](SPECIFICATION.md) |
| TB4-DOCS-52F7735F94 | Enrich from the knowledge hub | DOCS | Partial | Missing | [skills/tinybrain-threat-intel/SKILL.md:62](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-threat-intel/SKILL.md) |
| TB4-DOCS-5303C3205E | C#/.NET - Microsoft ecosystem security patterns | DOCS | Partial | Missing | [README.md:185](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DOCS-537DD8BD9B | Intelligence-Focused: Comprehensive intelligence gathering and analysis capabilities | DOCS | Partial | Missing | [README.md:534](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DOCS-53A94A0354 | 📖 Complete Documentation (documentation/) - Comprehensive documentation index | DOCS | Partial | Missing | [index.md:52](https://rainmana.github.io/tinybrain/) |
| TB4-DOCS-53C7ECE203 | Security engagement data must remain isolated by default. | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:71](SPECIFICATION.md) |
| TB4-DOCS-5515EF11FD | CTF and security-learning workflow with TinyBrain | DOCS | Partial | Missing | [skills/tinybrain-ctf/SKILL.md:13](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-ctf/SKILL.md) |
| TB4-DOCS-559D71892B | Incremental Updates: Smart data synchronization | DOCS | Partial | Missing | [_pages/release-log.md:159](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DOCS-56F6230EDE | Authorization | DOCS | Partial | Missing | [_pages/documentation.md:40](https://rainmana.github.io/tinybrain/documentation/) |
| TB4-DOCS-57818AFF88 | Statistics: Real-time database metrics | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:131](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-5A17CE6251 | README: Updated with PocketBase integration details | DOCS | Partial | Missing | [_pages/release-log.md:64](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DOCS-5A417425F9 | 🙏 Acknowledgments | DOCS | Partial | Missing | [index.md:174](https://rainmana.github.io/tinybrain/) |
| TB4-DOCS-5A533E5EFB | Standard MCP discovery | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:525](SPECIFICATION.md) |
| TB4-DOCS-5AE27DC915 | Health checks | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:174](SPECIFICATION.md) |
| TB4-DOCS-5C03F59221 | Thank You | DOCS | Partial | Missing | [_pages/contributing.md:299](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-5C3DE59DDF | Security-Focused Design: Optimized for security assessments | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:123](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-5CF9DC4264 | TinyBrain 🧠 | DOCS | Partial | Missing | [README.md:1](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DOCS-5D35ADD9A8 | Files, binaries, hashes, functions, and symbols | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:283](SPECIFICATION.md) |
| TB4-DOCS-5D6877B908 | Track hypotheses as first-class TODOs. "Login form might be SQLi", "that uploader | DOCS | Partial | Missing | [skills/tinybrain-ctf/SKILL.md:31](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-ctf/SKILL.md) |
| TB4-DOCS-5D7FBFECEC | 📚 Documentation | DOCS | Partial | Missing | [README.md:394](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DOCS-5D87188441 | 3. MCP Integration | DOCS | Partial | Missing | [_pages/getting-started.md:64](https://rainmana.github.io/tinybrain/getting-started/) |
| TB4-DOCS-5D921C784D | Data Persistence: All data automatically persisted across restarts | DOCS | Partial | Missing | [index.md:138](https://rainmana.github.io/tinybrain/) |
| TB4-DOCS-5D9744D19A | Step 2: Start with This Prompt | DOCS | Partial | Missing | [test_scenarios/quick_test_guide.md:10](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/quick_test_guide.md) |
| TB4-DOCS-5DAE2255BE | references/tool-reference.md — all TinyBrain tools grouped by purpose, with when to use | DOCS | Partial | Missing | [skills/using-tinybrain/SKILL.md:132](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/SKILL.md) |
| TB4-DOCS-5DB2CBF1D7 | [ ] Version numbers updated | DOCS | Partial | Missing | [_pages/contributing.md:238](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-5DCF45CF27 | The approved feature parity matrix is satisfied. | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:847](SPECIFICATION.md) |
| TB4-DOCS-5DEAC93EE9 | Do not publish, deploy publicly, change repository visibility, or push changes without explicit owner authorization. | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:73](SPECIFICATION.md) |
| TB4-DOCS-5F19D03EEB | Check parameter requirements for each tool | DOCS | Partial | Missing | [test_scenarios/quick_test_guide.md:102](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/quick_test_guide.md) |
| TB4-DOCS-5FB2E8739C | Property-based tests where useful | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:727](SPECIFICATION.md) |
| TB4-DOCS-600F7AC00C | ✅ Vulnerability Discovery - 3 critical vulnerabilities stored | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:151](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-60335668C4 | C/C++ - System-level security patterns | DOCS | Partial | Missing | [README.md:189](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DOCS-60456717E5 | Structured results | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:530](SPECIFICATION.md) |
| TB4-DOCS-609E57AFF9 | Follow principle of least privilege | DOCS | Partial | Missing | [_pages/contributing.md:192](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-60ACFED653 | Context Data Storage: Store complex context information as JSON | DOCS | Partial | Missing | [TEST_RESULTS.md:190](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-DOCS-6203F0A1B6 | Flat priority/confidence. Defaulting everything to 5 / 0.5 throws away the triage signal | DOCS | Partial | Missing | [skills/using-tinybrain/SKILL.md:120](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/SKILL.md) |
| TB4-DOCS-62700175F9 | ioc — indicators (hashes, IPs, domains, URLs). Tag with type and the actor/campaign. | DOCS | Partial | Missing | [skills/tinybrain-threat-intel/SKILL.md:32](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-threat-intel/SKILL.md) |
| TB4-DOCS-62F08CEEB4 | Run tests and ensure they pass | DOCS | Partial | Missing | [_pages/contributing.md:79](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-631D6C3A80 | Create a feature branch from main | DOCS | Partial | Missing | [_pages/contributing.md:75](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-63A99ED86E | Unit Tests: PocketBase integration unit tests | DOCS | Partial | Missing | [_pages/release-log.md:24](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DOCS-63CAD2DB8B | Embedded SQLite: A pure-Go SQLite engine (no cgo, no external database) with FTS5 | DOCS | Partial | Missing | [_pages/getting-started.md:36](https://rainmana.github.io/tinybrain/getting-started/) |
| TB4-DOCS-6475B7580C | Explicitly authorized destructive operations | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:667](SPECIFICATION.md) |
| TB4-DOCS-64ECDD89F5 | Try a simple health check: {"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"health_check","arguments":{}}} | DOCS | Partial | Missing | [test_scenarios/quick_test_guide.md:92](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/quick_test_guide.md) |
| TB4-DOCS-650353FC41 | GitHub Discussions: General discussion and questions | DOCS | Partial | Missing | [_pages/contributing.md:256](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-653632DE64 | Intended user-visible behavior | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:95](SPECIFICATION.md) |
| TB4-DOCS-65429CC9B8 | Comprehensive Testing: 90%+ test coverage | DOCS | Partial | Missing | [_pages/release-log.md:228](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DOCS-6620AE3D41 | feat: New feature | DOCS | Partial | Missing | [_pages/contributing.md:59](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-66413A491E | Status transitions working | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:40](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-66A878B80A | For specific engagement types, see the companion skills: tinybrain-code-review, | DOCS | Partial | Missing | [skills/using-tinybrain/SKILL.md:134](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/SKILL.md) |
| TB4-DOCS-67F9082797 | Transactional writes | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:161](SPECIFICATION.md) |
| TB4-DOCS-68579ADAC2 | Stable requirement identifier | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:93](SPECIFICATION.md) |
| TB4-DOCS-68B7C772C2 | Generate context summary for report writing | DOCS | Partial | Missing | [examples/basic_usage.md:321](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) |
| TB4-DOCS-68B8D96D10 | Unit tests | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:712](SPECIFICATION.md) |
| TB4-DOCS-68FC82AF9A | Use gofmt to format code | DOCS | Partial | Missing | [_pages/contributing.md:43](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-6948917483 | technique - Security techniques | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:163](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-6971CD6ABF | Essential Reading | DOCS | Partial | Missing | [_pages/documentation.md:57](https://rainmana.github.io/tinybrain/documentation/) |
| TB4-DOCS-6AA9B99412 | Documentation source and section | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:94](SPECIFICATION.md) |
| TB4-DOCS-6AB15A4B97 | Malformed input tests | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:723](SPECIFICATION.md) |
| TB4-DOCS-6B12FD9CEE | Protection against unintended network requests during import | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:665](SPECIFICATION.md) |
| TB4-DOCS-6B86172CA8 | Failed: 0 | DOCS | Partial | Missing | [_pages/release-log.md:88](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DOCS-6CFBA9F5B1 | created_at - Creation timestamp | DOCS | Partial | Missing | [_docs/ADVANCED_FEATURES.md:96](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-DOCS-6D355A1FEE | FTS5 Warning: Expected behavior - gracefully falls back to LIKE queries | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:134](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-6D7A15B1C8 | https://github.com/HelixDB/helix-db | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:50](SPECIFICATION.md) |
| TB4-DOCS-6DC4F0C3F9 | Basic Usage | DOCS | Partial | Missing | [README.md:272](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DOCS-6E01BC9E29 | Test Summary | DOCS | Partial | Missing | [TEST_RESULTS.md:3](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-DOCS-6E0A0F0997 | Clearly displayed destination and synchronization scope | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:187](SPECIFICATION.md) |
| TB4-DOCS-6EB9ABB499 | Run full test suite | DOCS | Partial | Missing | [_pages/contributing.md:247](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-6EC20D267E | Exportable security report ready for documentation | DOCS | Partial | Missing | [test_scenarios/code_review_test.md:204](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/code_review_test.md) |
| TB4-DOCS-6F992916B2 | Correct tool schemas | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:526](SPECIFICATION.md) |
| TB4-DOCS-7004105FFB | ✅ Long-running security projects | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:192](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-712F56B651 | Typography | DOCS | Partial | Missing | [test-layout.md:14](https://rainmana.github.io/tinybrain/test-layout.html) |
| TB4-DOCS-71808CCA23 | Write comprehensive tests | DOCS | Partial | Missing | [_pages/contributing.md:45](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-726504F058 | Native binaries | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:128](SPECIFICATION.md) |
| TB4-DOCS-728721627A | Unit Tests | DOCS | Partial | Missing | [_pages/contributing.md:144](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-72BD2739C1 | Security-First: All data structures and operations designed for security tasks | DOCS | Partial | Missing | [README.md:533](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DOCS-73737EE136 | Compatibility implications | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:100](SPECIFICATION.md) |
| TB4-DOCS-738D0B9D42 | Use parameterized queries | DOCS | Partial | Missing | [_pages/contributing.md:190](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-73B007249B | docs/v4/THREAT_MODEL.md | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:86](SPECIFICATION.md) |
| TB4-DOCS-74028324B9 | Reverse engineers | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:16](SPECIFICATION.md) |
| TB4-DOCS-743D365294 | Validate HelixDB integration and persistent local storage. | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:822](SPECIFICATION.md) |
| TB4-DOCS-7463A1EC5D | docs/v4/ACCEPTANCE_TEST_PLAN.md | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:87](SPECIFICATION.md) |
| TB4-DOCS-7470983662 | Mechanical extraction and indexing | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:246](SPECIFICATION.md) |
| TB4-DOCS-74BFE5344F | All code changes require security review | DOCS | Partial | Missing | [_pages/contributing.md:202](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-74D4193493 | Implemented and verified features | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:797](SPECIFICATION.md) |
| TB4-DOCS-75E3298E0E | Release notes | DOCS | Partial | Missing | [_pages/contributing.md:271](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-7698515301 | Development | DOCS | Partial | Missing | [_pages/documentation.md:52](https://rainmana.github.io/tinybrain/documentation/) |
| TB4-DOCS-77300C3998 | docs/v4/HELIX_CAPABILITY_VALIDATION.md | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:84](SPECIFICATION.md) |
| TB4-DOCS-77392FE7A5 | Streamable HTTP where justified and explicitly enabled | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:528](SPECIFICATION.md) |
| TB4-DOCS-77E8B7704E | Store vulnerability analysis | DOCS | Partial | Missing | [examples/basic_usage.md:332](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) |
| TB4-DOCS-78FAAE48BE | Every advertised capability must have executable verification. | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:67](SPECIFICATION.md) |
| TB4-DOCS-791CDBA2A8 | 🏆 CONCLUSION | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:174](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-79D9E5B68C | Source-provided statements | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:247](SPECIFICATION.md) |
| TB4-DOCS-7B48B9BFD2 | Current verification status | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:102](SPECIFICATION.md) |
| TB4-DOCS-7C0BCBACDF | Analyst-authored threat models | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:410](SPECIFICATION.md) |
| TB4-DOCS-7D565BA295 | TinyBrain testing strategy | DOCS | Partial | Missing | [docs/TESTING.md:1](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/TESTING.md) |
| TB4-DOCS-7D59EBC93B | Focus on constructive feedback | DOCS | Partial | Missing | [_pages/contributing.md:263](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-7E2F57FB9F | General Integration | DOCS | Partial | Missing | [_pages/documentation.md:44](https://rainmana.github.io/tinybrain/documentation/) |
| TB4-DOCS-7E4839EC0D | Existing implementation status, established through inspection | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:96](SPECIFICATION.md) |
| TB4-DOCS-7E62E79F13 | Secure credential handling | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:656](SPECIFICATION.md) |
| TB4-DOCS-7F1F8AEAF8 | Verify JSON formatting in requests | DOCS | Partial | Missing | [test_scenarios/quick_test_guide.md:101](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/quick_test_guide.md) |
| TB4-DOCS-7F96B3AE40 | Reference previous similar exploits | DOCS | Partial | Missing | [examples/basic_usage.md:335](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) |
| TB4-DOCS-7FA185F57E | Contributing | DOCS | Partial | Missing | [_pages/contributing.md:7](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-7FD96A0965 | [ ] All tests pass | DOCS | Partial | Missing | [_pages/contributing.md:236](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-80A057B21D | Track completion percentage | DOCS | Partial | Missing | [_docs/ADVANCED_FEATURES.md:128](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-DOCS-824C910192 | https://rainmana.github.io/tinybrain/ | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:33](SPECIFICATION.md) |
| TB4-DOCS-829E76DD36 | Fork the repository | DOCS | Partial | Missing | [_pages/contributing.md:20](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-82E3F8D882 | Include examples where appropriate | DOCS | Partial | Missing | [_pages/contributing.md:170](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-82EBCD760D | 📖 Complete Documentation (https://rainmana.github.io/tinybrain/) | DOCS | Partial | Missing | [README.md:398](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DOCS-8306004FEC | ✅ Security-Focused Design - Optimized for security assessments | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:180](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-83283E0BE0 | Create release branch | DOCS | Partial | Missing | [_pages/contributing.md:246](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-8394FE129F | [ ] Exploit code generated | DOCS | Partial | Missing | [test_scenarios/quick_test_guide.md:111](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/quick_test_guide.md) |
| TB4-DOCS-848BFFCC2F | Data Persistence: Verified data survives server restarts | DOCS | Partial | Missing | [_pages/release-log.md:26](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DOCS-84B9142C76 | Indexing: Optimized queries with proper indexing | DOCS | Partial | Missing | [_pages/release-log.md:41](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DOCS-84E3F16F87 | Build and test release artifacts | DOCS | Partial | Missing | [_pages/contributing.md:249](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-850F5AC74A | Validate all inputs | DOCS | Partial | Missing | [_pages/contributing.md:189](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-8524E5FB95 | Build the actor/campaign graph. Link aggressively — this is where intel value lives: | DOCS | Partial | Missing | [skills/tinybrain-threat-intel/SKILL.md:45](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-threat-intel/SKILL.md) |
| TB4-DOCS-855146A2BF | Generate progress reports | DOCS | Partial | Missing | [_docs/ADVANCED_FEATURES.md:130](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-DOCS-856277BB6E | Health Check: ✅ PASSED | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:51](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-856D7B87A0 | content with the vulnerable code, the data flow (source → sink), and why it's exploitable. | DOCS | Partial | Missing | [skills/tinybrain-code-review/SKILL.md:33](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-code-review/SKILL.md) |
| TB4-DOCS-86D55875BB | Update version numbers | DOCS | Partial | Missing | [_pages/contributing.md:244](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-8767ED2F54 | Email: security@tinybrain.dev for security issues | DOCS | Partial | Missing | [_pages/contributing.md:258](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-8823E39CF4 | Follow Go coding standards | DOCS | Partial | Missing | [_pages/contributing.md:42](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-8914192779 | Update CHANGELOG | DOCS | Partial | Missing | [_pages/contributing.md:245](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-8AC1430782 | One engagement cannot read another without authorization. | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:742](SPECIFICATION.md) |
| TB4-DOCS-8B5A4FF0B4 | Uninvestigated | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:106](SPECIFICATION.md) |
| TB4-DOCS-8C21B9B168 | Use Go doc comments | DOCS | Partial | Missing | [_pages/contributing.md:169](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-8C9BF6AAF5 | Results: | DOCS | Partial | Missing | [TEST_RESULTS.md:92](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-DOCS-8CE059A6FA | AI Integration | DOCS | Partial | Missing | [_pages/documentation.md:35](https://rainmana.github.io/tinybrain/documentation/) |
| TB4-DOCS-8E8D09FA6D | JavaScript/Node.js - Web application security patterns | DOCS | Partial | Missing | [README.md:182](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DOCS-8ED120AFDB | No automatic cloud fallback | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:185](SPECIFICATION.md) |
| TB4-DOCS-8EFC43059C | Version Control: Use version control for all integration code | DOCS | Partial | Missing | [_pages/integration.md:343](https://rainmana.github.io/tinybrain/integration/) |
| TB4-DOCS-8F074A5956 | HelixDB ecosystem compatibility | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:126](SPECIFICATION.md) |
| TB4-DOCS-8F840FDACA | Community highlights | DOCS | Partial | Missing | [_pages/contributing.md:273](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-8F9DD7F2FA | PATCH: Bug fixes (backward compatible) | DOCS | Partial | Missing | [_pages/contributing.md:233](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-900DD11ED9 | ✅ Penetration testing workflows | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:189](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-9024C421F3 | Integration | DOCS | Partial | Missing | [_pages/integration.md:7](https://rainmana.github.io/tinybrain/integration/) |
| TB4-DOCS-90FC9F59FE | Local operation is the default and must not require cloud services. | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:63](SPECIFICATION.md) |
| TB4-DOCS-90FD2E9A70 | Schema Validation: Proper field types (TextField, NumberField, JSONField) | DOCS | Partial | Missing | [_pages/release-log.md:39](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DOCS-91965C087B | Passed: 17 | DOCS | Partial | Missing | [_pages/release-log.md:87](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DOCS-9286770A3D | Error Handling ✅ | DOCS | Partial | Missing | [_pages/release-log.md:79](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DOCS-93028E7BEE | Multi-stage task tracking | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:38](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-930C19FB2F | Software components, versions, and dependencies | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:282](SPECIFICATION.md) |
| TB4-DOCS-9441754F5E | Test Page | DOCS | Partial | Missing | [test-layout.md:6](https://rainmana.github.io/tinybrain/test-layout.html) |
| TB4-DOCS-94953F4B77 | Multi-language support | DOCS | Partial | Missing | [_pages/contributing.md:131](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-956AF8286C | attack_campaign — campaigns (timeline, victims, attribution confidence). | DOCS | Partial | Missing | [skills/tinybrain-threat-intel/SKILL.md:34](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-threat-intel/SKILL.md) |
| TB4-DOCS-95A77C4916 | Commands | DOCS | Partial | Missing | [docs/TESTING.md:30](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/TESTING.md) |
| TB4-DOCS-966250D71A | Test Overview | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:5](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-9676A6046D | Writeup at the end | DOCS | Partial | Missing | [skills/tinybrain-ctf/SKILL.md:61](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-ctf/SKILL.md) |
| TB4-DOCS-96E6B9F660 | Ensure all tests pass | DOCS | Partial | Missing | [README.md:641](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DOCS-972FFC343A | Blocked | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:111](SPECIFICATION.md) |
| TB4-DOCS-97471D527E | Clone your fork: | DOCS | Partial | Missing | [_pages/contributing.md:21](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-975502209E | Tool: get_security_data_summary; Required args: —; Use: Show what hub data is loaded. | DOCS | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:88](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-DOCS-9811707AF3 | Security code review with TinyBrain | DOCS | Partial | Missing | [skills/tinybrain-code-review/SKILL.md:12](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-code-review/SKILL.md) |
| TB4-DOCS-9831A289E2 | TLS for non-loopback connections | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:173](SPECIFICATION.md) |
| TB4-DOCS-9839CEBB79 | Priority and confidence scoring functional | DOCS | Partial | Missing | [TEST_RESULTS.md:168](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-DOCS-9841B9BFF5 | Success Rate: 100% | DOCS | Partial | Missing | [_pages/release-log.md:89](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DOCS-989A7DD696 | https://github.com/rainmana/tinybrain | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:47](SPECIFICATION.md) |
| TB4-DOCS-99119559B6 | ✅ Data Persistence - All data properly stored and retrievable | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:156](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-9A508B205A | Multi-Language Support: Security patterns for 10+ programming languages | DOCS | Partial | Missing | [_pages/release-log.md:198](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DOCS-9A9C8C913E | [ ] HTTP Transport: HTTP-based MCP transport | DOCS | Partial | Missing | [_pages/release-log.md:242](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DOCS-9B52D058E6 | Publish release | DOCS | Partial | Missing | [_pages/contributing.md:250](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-9B958291AE | Context data storage with JSON serialization | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:35](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-9BB3D1B664 | Local operation does not contact external services. | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:743](SPECIFICATION.md) |
| TB4-DOCS-9BEB8CC7B8 | Link exploits to vulnerabilities | DOCS | Partial | Missing | [examples/basic_usage.md:328](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) |
| TB4-DOCS-9C4E66040C | Be respectful and inclusive | DOCS | Partial | Missing | [_pages/contributing.md:262](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-9D2F03DA52 | Schema compatibility checks | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:175](SPECIFICATION.md) |
| TB4-DOCS-9E10763543 | Status Transitions: Automatic timestamp management for task lifecycle | DOCS | Partial | Missing | [TEST_RESULTS.md:194](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-DOCS-9EB3C6E462 | Experimental functionality | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:801](SPECIFICATION.md) |
| TB4-DOCS-9F0B56F31D | Real-time Capabilities: Server-sent events for live updates | DOCS | Partial | Missing | [index.md:136](https://rainmana.github.io/tinybrain/) |
| TB4-DOCS-A01FA49E64 | Update error codes and messages | DOCS | Partial | Missing | [_pages/contributing.md:177](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-A0B40EE6EE | Producing an intelligence product | DOCS | Partial | Missing | [skills/tinybrain-threat-intel/SKILL.md:69](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-threat-intel/SKILL.md) |
| TB4-DOCS-A152930E0F | Optional integrations | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:798](SPECIFICATION.md) |
| TB4-DOCS-A2360B7EE6 | GitHub Issues: Technical issues and bugs | DOCS | Partial | Missing | [_pages/contributing.md:284](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-A2E64591A5 | Advanced Operations ✅ | DOCS | Partial | Missing | [_pages/release-log.md:81](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DOCS-A478AA28B4 | Discussions: Ask questions and share ideas (https://github.com/rainmana/tinybrain/discussions) | DOCS | Partial | Missing | [_pages/documentation.md:108](https://rainmana.github.io/tinybrain/documentation/) |
| TB4-DOCS-A5D42B19CF | Track stage progress for multi-stage boxes | DOCS | Partial | Missing | [skills/tinybrain-ctf/SKILL.md:55](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-ctf/SKILL.md) |
| TB4-DOCS-A67B310EB9 | Re-deriving silently. If you find yourself re-reading the same code or re-scanning the | DOCS | Partial | Missing | [skills/using-tinybrain/SKILL.md:125](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/SKILL.md) |
| TB4-DOCS-A6871B3569 | attack_campaign → related_to → threat_actor (attribution) | DOCS | Partial | Missing | [skills/tinybrain-threat-intel/SKILL.md:48](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-threat-intel/SKILL.md) |
| TB4-DOCS-A6A9F9281F | A stored observation survives process restart. | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:737](SPECIFICATION.md) |
| TB4-DOCS-A75DB2A472 | Process restart with the same database to prove persistence across server lifetimes. | DOCS | Partial | Missing | [docs/TESTING.md:26](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/TESTING.md) |
| TB4-DOCS-A7A19BE69F | ✅ Progress Updates - Task status transitions working | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:155](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-A7D5E8496E | Initial Discovery → Validation → Impact Assessment → Remediation Planning → Implementation → Verification | DOCS | Partial | Missing | [_docs/ADVANCED_FEATURES.md:116](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-DOCS-A86B32C8D7 | Integration Tests: End-to-end testing of all MCP endpoints | DOCS | Partial | Missing | [_pages/release-log.md:25](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DOCS-A9FAE9BADB | Missing | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:107](SPECIFICATION.md) |
| TB4-DOCS-AA61C48494 | Test: Get database health and stats | DOCS | Partial | Missing | [TEST_RESULTS.md:91](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-DOCS-AB160B8FD6 | Error Handling: Provide clear error messages and codes | DOCS | Partial | Missing | [_pages/integration.md:337](https://rainmana.github.io/tinybrain/integration/) |
| TB4-DOCS-ABB48351EF | Security team reviews all pull requests | DOCS | Partial | Missing | [_pages/contributing.md:203](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-ABBC46162C | Security controls and authorization policies | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:286](SPECIFICATION.md) |
| TB4-DOCS-ABC377229C | [ ] HTTP transport support | DOCS | Partial | Missing | [README.md:687](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DOCS-ABE507BC65 | Digital forensic investigators | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:18](SPECIFICATION.md) |
| TB4-DOCS-ABE99CCA3B | Automatic initialization | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:158](SPECIFICATION.md) |
| TB4-DOCS-AC483ED23D | Follow secure coding practices | DOCS | Partial | Missing | [_pages/contributing.md:188](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-AC77814183 | Analysis reports, remediation records, and retest results | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:291](SPECIFICATION.md) |
| TB4-DOCS-ACA6C3D6E0 | Network-denial tests | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:724](SPECIFICATION.md) |
| TB4-DOCS-ADF37CCA8D | Phase 3: Exploit Development & Validation | DOCS | Partial | Missing | [test_scenarios/code_review_test.md:87](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/code_review_test.md) |
| TB4-DOCS-AE9322FB93 | TinyBrain implementation parity | DOCS | Partial | Missing | [docs/IMPLEMENTATION_PARITY.md:1](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/IMPLEMENTATION_PARITY.md) |
| TB4-DOCS-AEBD8F25B0 | Python - Backend and automation security patterns | DOCS | Partial | Missing | [README.md:183](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DOCS-AEBE1E2707 | technique → child_of → attack_campaign (this behavior was seen in this campaign) | DOCS | Partial | Missing | [skills/tinybrain-threat-intel/SKILL.md:47](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-threat-intel/SKILL.md) |
| TB4-DOCS-AEE3C2113F | ✅ Robust Database - SQLite with proper schema and constraints | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:182](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-AF636C02DF | Security-focused categories working | DOCS | Partial | Missing | [TEST_RESULTS.md:167](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-DOCS-AF8D67FBD8 | Required v4 implementation | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:97](SPECIFICATION.md) |
| TB4-DOCS-B045FE2F34 | Error Handling: Comprehensive error handling and edge case testing | DOCS | Partial | Missing | [_pages/release-log.md:27](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DOCS-B118304298 | [x] Comprehensive documentation site | DOCS | Partial | Missing | [README.md:686](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DOCS-B1802CC3C1 | title naming the issue and location: "SQLi in UserRepo.findByName — string-concat query". | DOCS | Partial | Missing | [skills/tinybrain-code-review/SKILL.md:32](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-code-review/SKILL.md) |
| TB4-DOCS-B1F0128F4B | Version 1.2.0 - PocketBase Integration (Latest) | DOCS | Partial | Missing | [_pages/release-log.md:9](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DOCS-B29621DBE3 | Next Steps | DOCS | Partial | Missing | [_pages/getting-started.md:156](https://rainmana.github.io/tinybrain/getting-started/) |
| TB4-DOCS-B306F46249 | https://rainmana.github.io/tinybrain/intelligence/ | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:36](SPECIFICATION.md) |
| TB4-DOCS-B4D2617FF2 | Dark background | DOCS | Partial | Missing | [test-layout.md:12](https://rainmana.github.io/tinybrain/test-layout.html) |
| TB4-DOCS-B51ED60B60 | Step 3: Vulnerability Discovery | DOCS | Partial | Missing | [test_scenarios/quick_test_guide.md:31](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/quick_test_guide.md) |
| TB4-DOCS-B5462F3BB9 | Field Mapping: Fixed field mapping issues with proper schema definitions | DOCS | Partial | Missing | [_pages/release-log.md:30](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DOCS-B59539496B | Conclusion | DOCS | Partial | Missing | [TEST_RESULTS.md:171](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-DOCS-B5A80F5B82 | Read-only and destructive operation annotations | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:534](SPECIFICATION.md) |
| TB4-DOCS-B634896D3C | 12. Interfaces and AI integration | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:515](SPECIFICATION.md) |
| TB4-DOCS-B6664A96F7 | Test: System health verification | DOCS | Partial | Missing | [TEST_RESULTS.md:100](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-DOCS-B66923827D | Code Analysis: Source code and assembly analysis tools | DOCS | Partial | Missing | [_pages/release-log.md:186](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DOCS-B71E97CE07 | docs/v4/IMPLEMENTATION_PLAN.md | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:88](SPECIFICATION.md) |
| TB4-DOCS-B71FC77B89 | Unit tests: package-level tests for models, repositories, services, and database behavior. | DOCS | Partial | Missing | [docs/TESTING.md:7](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/TESTING.md) |
| TB4-DOCS-B736C18E5C | 🧪 Testing | DOCS | Partial | Missing | [index.md:140](https://rainmana.github.io/tinybrain/) |
| TB4-DOCS-B92CD01DCE | Document all public functions | DOCS | Partial | Missing | [_pages/contributing.md:168](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-BA1929E0FD | Cross-platform distribution | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:132](SPECIFICATION.md) |
| TB4-DOCS-BA458C0BDC | Defensive security engineers | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:13](SPECIFICATION.md) |
| TB4-DOCS-BAA5636F47 | Error Handling: Graceful fallbacks (FTS5 → LIKE) | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:129](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-BBA418D65C | Add usage examples | DOCS | Partial | Missing | [_pages/contributing.md:181](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-BBC65E2F20 | [ ] Security Orchestration: Integration with SOAR platforms | DOCS | Partial | Missing | [_pages/release-log.md:250](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DOCS-BC37E56EEC | 🎯 Threat Intelligence: Threat actor profiling, attack campaign tracking, IOC management | DOCS | Partial | Missing | [index.md:46](https://rainmana.github.io/tinybrain/) |
| TB4-DOCS-BCB61FF770 | Documentation: Maintain comprehensive API documentation | DOCS | Partial | Missing | [_pages/integration.md:335](https://rainmana.github.io/tinybrain/integration/) |
| TB4-DOCS-BDF9D8CCDB | Public threat intelligence, campaigns, and indicators | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:287](SPECIFICATION.md) |
| TB4-DOCS-BE0F002077 | For Security Professionals | DOCS | Partial | Missing | [_pages/documentation.md:63](https://rainmana.github.io/tinybrain/documentation/) |
| TB4-DOCS-BEB1D2E02C | API Reference | DOCS | Partial | Missing | [_pages/api-reference.md:7](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-DOCS-BEEBA022C6 | Help create a welcoming environment | DOCS | Partial | Missing | [_pages/contributing.md:266](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-C08F58DA8C | Intelligence Gathering | DOCS | Partial | Missing | [_pages/documentation.md:20](https://rainmana.github.io/tinybrain/documentation/) |
| TB4-DOCS-C177C3501A | No network listener unless required by an explicitly enabled Tinybrain interface | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:157](SPECIFICATION.md) |
| TB4-DOCS-C1D0881892 | threat_actor — actor profiles (capabilities, motivation, known targeting). | DOCS | Partial | Missing | [skills/tinybrain-threat-intel/SKILL.md:33](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-threat-intel/SKILL.md) |
| TB4-DOCS-C201C6E078 | Check that all 40 tools are available | DOCS | Partial | Missing | [test_scenarios/quick_test_guide.md:100](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/quick_test_guide.md) |
| TB4-DOCS-C2B8A6FB15 | Git | DOCS | Partial | Missing | [_pages/contributing.md:15](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-C3206A265E | Phase 1: Initial Assessment & Setup | DOCS | Partial | Missing | [test_scenarios/code_review_test.md:27](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/code_review_test.md) |
| TB4-DOCS-C335A6B155 | docs: Documentation changes | DOCS | Partial | Missing | [_pages/contributing.md:61](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-C36C9584A6 | Database Integrity: Foreign key constraints, indexes | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:128](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-C3B7B554DE | TinyBrain | DOCS | Partial | Missing | [index.md:9](https://rainmana.github.io/tinybrain/) |
| TB4-DOCS-C3CA6C0E62 | vulnerability - Security vulnerabilities | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:159](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-C3DA034460 | style: Code style changes | DOCS | Partial | Missing | [_pages/contributing.md:62](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-C534723453 | Validation that all TinyBrain features work correctly | DOCS | Partial | Missing | [test_scenarios/quick_test_guide.md:123](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/quick_test_guide.md) |
| TB4-DOCS-C54DADA474 | description - Snapshot description | DOCS | Partial | Missing | [_docs/ADVANCED_FEATURES.md:93](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-DOCS-C59C590921 | Captured artifacts and observations | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:245](SPECIFICATION.md) |
| TB4-DOCS-C70F04CE81 | Architecture: Added PocketBase integration benefits | DOCS | Partial | Missing | [_pages/release-log.md:65](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DOCS-C744A23D70 | Untrusted-content isolation | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:666](SPECIFICATION.md) |
| TB4-DOCS-C8A245483A | Analyst annotations | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:248](SPECIFICATION.md) |
| TB4-DOCS-C9D6D485F9 | Store exploit development progress | DOCS | Partial | Missing | [examples/basic_usage.md:333](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) |
| TB4-DOCS-C9F401CBB6 | https://rainmana.github.io/tinybrain/reverse-engineering/ | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:37](SPECIFICATION.md) |
| TB4-DOCS-CA5507D8C8 | context - Contextual information | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:166](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-CACABBCE23 | Real-Time Updates: Incremental data updates from official sources | DOCS | Partial | Missing | [_pages/release-log.md:142](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DOCS-CAF9D80E4B | Respect different viewpoints | DOCS | Partial | Missing | [_pages/contributing.md:264](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-CB0E7D715E | recommendation - Security recommendations | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:169](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-CBE258E5E6 | HelixDB is demonstrably the primary database. | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:849](SPECIFICATION.md) |
| TB4-DOCS-CDA6D3199D | Update documentation if needed | DOCS | Partial | Missing | [_pages/contributing.md:78](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-CDB83BCC5D | source: the file path and line range. | DOCS | Partial | Missing | [skills/tinybrain-code-review/SKILL.md:37](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-code-review/SKILL.md) |
| TB4-DOCS-CDC742DF95 | Orient at the start of security work | DOCS | Partial | Missing | [skills/using-tinybrain/SKILL.md:109](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/SKILL.md) |
| TB4-DOCS-CE3A91851D | Configurable storage directory | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:163](SPECIFICATION.md) |
| TB4-DOCS-CF85324AC4 | Extensive Testing: Full test coverage for all MCP tool handlers | DOCS | Partial | Missing | [README.md:94](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DOCS-CFB232B2E0 | Development Setup | DOCS | Partial | Missing | [README.md:644](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DOCS-CFD57DA449 | Step 4: Exploit Development | DOCS | Partial | Missing | [test_scenarios/quick_test_guide.md:57](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/quick_test_guide.md) |
| TB4-DOCS-CFE6675564 | note - General notes | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:170](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-D0950BE658 | Actual HelixDB integration tests | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:713](SPECIFICATION.md) |
| TB4-DOCS-D18984AA6B | ✅ Database integrity and constraints | DOCS | Partial | Missing | [_docs/ADVANCED_FEATURES.md:147](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-DOCS-D266461D24 | Task Tracking: Multi-stage progress monitoring | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:126](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-D27E8B3F3F | Penetration testers | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:11](SPECIFICATION.md) |
| TB4-DOCS-D29F06C6C2 | Cancellation where supported | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:533](SPECIFICATION.md) |
| TB4-DOCS-D3832D2B59 | Never silently replace an unavailable capability with simulated functionality. | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:69](SPECIFICATION.md) |
| TB4-DOCS-D46B0F8A71 | Verified | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:110](SPECIFICATION.md) |
| TB4-DOCS-D4EC9A8369 | [ ] Advanced analytics and insights | DOCS | Partial | Missing | [README.md:689](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DOCS-D5746DE975 | Proof-of-concept exploit code | DOCS | Partial | Missing | [test_scenarios/quick_test_guide.md:120](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/quick_test_guide.md) |
| TB4-DOCS-D597837EEC | category — the controlled vocabulary that lets you filter ("show me every exploit"). | DOCS | Partial | Missing | [skills/using-tinybrain/SKILL.md:61](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/SKILL.md) |
| TB4-DOCS-D6534D0671 | [ ] Vulnerabilities found and stored | DOCS | Partial | Missing | [test_scenarios/quick_test_guide.md:109](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/quick_test_guide.md) |
| TB4-DOCS-D66E101468 | Architecture discussions | DOCS | Partial | Missing | [_pages/contributing.md:292](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-D68BFBE5C0 | Document new endpoints | DOCS | Partial | Missing | [_pages/contributing.md:175](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-D6CAE5C464 | MCP Integration | DOCS | Partial | Missing | [index.md:105](https://rainmana.github.io/tinybrain/) |
| TB4-DOCS-D7758E174D | Type safety | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:129](SPECIFICATION.md) |
| TB4-DOCS-D7FD73850B | [x] Reverse engineering capabilities | DOCS | Partial | Missing | [README.md:684](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DOCS-D82380B2B6 | Total Tests: 17 | DOCS | Partial | Missing | [_pages/release-log.md:86](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DOCS-D91798BD7B | Explicit remote exposure | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:655](SPECIFICATION.md) |
| TB4-DOCS-D93A7CBFA3 | MAJOR: Breaking changes | DOCS | Partial | Missing | [_pages/contributing.md:231](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-D9476526DD | Implemented but unverified | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:109](SPECIFICATION.md) |
| TB4-DOCS-DA04E3471B | Timestamps accurate | DOCS | Partial | Missing | [TEST_RESULTS.md:140](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-DOCS-DAB004D2F2 | 1. Start the Server | DOCS | Partial | Missing | [_pages/getting-started.md:46](https://rainmana.github.io/tinybrain/getting-started/) |
| TB4-DOCS-DAFBC540C1 | Never claim that placeholder, scaffolded, mocked, or partially implemented functionality is complete. | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:68](SPECIFICATION.md) |
| TB4-DOCS-DB6F867884 | 🐛 Issue Tracker (https://github.com/rainmana/tinybrain/issues) | DOCS | Partial | Missing | [index.md:184](https://rainmana.github.io/tinybrain/) |
| TB4-DOCS-DB9951BE25 | Overview | DOCS | Partial | Missing | [_docs/ADVANCED_FEATURES.md:3](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-DOCS-DC19547D94 | Make | DOCS | Partial | Missing | [_pages/contributing.md:17](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-DC67945B8C | Progress Tracking: Percentage-based progress with detailed notes | DOCS | Partial | Missing | [TEST_RESULTS.md:195](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-DOCS-DC74A2307F | TinyBrain Basic Usage Examples | DOCS | Partial | Missing | [examples/basic_usage.md:1](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) |
| TB4-DOCS-DCD5AE8183 | Public TTP mapping | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:408](SPECIFICATION.md) |
| TB4-DOCS-DD04FEAC17 | hypothesis - Security hypotheses | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:167](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-DD70AFE001 | Planned functionality | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:802](SPECIFICATION.md) |
| TB4-DOCS-DE3B04A49F | context_snapshots - Context state storage | DOCS | Partial | Missing | [TEST_RESULTS.md:131](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-DOCS-DEAE1FCD85 | Build the project: | DOCS | Partial | Missing | [_pages/contributing.md:30](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-DEDF8ECBD1 | Capture the chain. When step B depends on what step A gave you (creds from one service | DOCS | Partial | Missing | [skills/tinybrain-ctf/SKILL.md:42](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-ctf/SKILL.md) |
| TB4-DOCS-DF8C90744C | Complete Documentation | DOCS | Partial | Missing | [_pages/documentation.md:7](https://rainmana.github.io/tinybrain/documentation/) |
| TB4-DOCS-E0C9CC2867 | Error Response Format | DOCS | Partial | Missing | [_pages/api-reference.md:626](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-DOCS-E0D1DAD216 | Threat Landscapes: Comprehensive threat environment mapping | DOCS | Partial | Missing | [_pages/core-features.md:81](https://rainmana.github.io/tinybrain/core-features/) |
| TB4-DOCS-E15A62BDA8 | Explicit authorization enforcement | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:535](SPECIFICATION.md) |
| TB4-DOCS-E16CD80EA9 | 🛠️ Complete MCP Tool Set (50+ Tools) | DOCS | Partial | Missing | [README.md:99](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DOCS-E174E76845 | Java - Enterprise application security patterns | DOCS | Partial | Missing | [README.md:184](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DOCS-E1967C4733 | 17/17 Tests Passing: Complete test suite with 100% success rate | DOCS | Partial | Missing | [_pages/release-log.md:23](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DOCS-E19EB73731 | Jekyll - Documentation site with Minimal theme | DOCS | Partial | Missing | [README.md:520](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DOCS-E1CE01B32F | Update OpenAPI specifications | DOCS | Partial | Missing | [_pages/contributing.md:174](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-E28CA8627F | Testing: Implement comprehensive testing strategies | DOCS | Partial | Missing | [_pages/integration.md:341](https://rainmana.github.io/tinybrain/integration/) |
| TB4-DOCS-E348FC9138 | https://rainmana.github.io/tinybrain/core-features/ | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:34](SPECIFICATION.md) |
| TB4-DOCS-E3EEB99931 | Phase 2: Vulnerability Discovery | DOCS | Partial | Missing | [test_scenarios/code_review_test.md:52](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/code_review_test.md) |
| TB4-DOCS-E3F34A950A | https://rainmana.github.io/tinybrain/security-patterns/ | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:38](SPECIFICATION.md) |
| TB4-DOCS-E459EE8896 | Persistent local database | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:156](SPECIFICATION.md) |
| TB4-DOCS-E6205EE526 | GitHub Discussions: Questions and ideas | DOCS | Partial | Missing | [_pages/contributing.md:285](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-E65DB40DC4 | Agent integrations | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:572](SPECIFICATION.md) |
| TB4-DOCS-E69894CC80 | Version 1.0.0 - Initial Release | DOCS | Partial | Missing | [_pages/release-log.md:165](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DOCS-E69B960789 | Go 1.21 or later | DOCS | Partial | Missing | [_pages/contributing.md:14](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-E6EB782950 | Persistence and restart tests | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:721](SPECIFICATION.md) |
| TB4-DOCS-E86F39BBE6 | Database statistics. | DOCS | Partial | Missing | [docs/TESTING.md:25](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/TESTING.md) |
| TB4-DOCS-E916D81248 | Include request/response examples | DOCS | Partial | Missing | [_pages/contributing.md:176](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-E964391BB9 | Integration Tests | DOCS | Partial | Missing | [_pages/contributing.md:149](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-E9762B6131 | Local operation works without internet access. | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:850](SPECIFICATION.md) |
| TB4-DOCS-E9E6A183DC | Add tests | DOCS | Partial | Missing | [index.md:167](https://rainmana.github.io/tinybrain/) |
| TB4-DOCS-E9FC567F75 | Phase 2 Prompt: | DOCS | Partial | Missing | [test_scenarios/code_review_test.md:171](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/code_review_test.md) |
| TB4-DOCS-EA1968CF59 | Run tests: | DOCS | Partial | Missing | [_pages/contributing.md:34](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-EAE9173D6F | 🎯 Test Objective | DOCS | Partial | Missing | [test_scenarios/code_review_test.md:3](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/code_review_test.md) |
| TB4-DOCS-EB79FDD3A3 | Project documentation | DOCS | Partial | Missing | [_pages/contributing.md:272](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-EB7A3301FE | tags — cross-cutting handles that category can't express (auth, idor, the target | DOCS | Partial | Missing | [skills/using-tinybrain/SKILL.md:72](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/SKILL.md) |
| TB4-DOCS-EB9D6B29AE | Track progress through different phases | DOCS | Partial | Missing | [examples/basic_usage.md:327](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) |
| TB4-DOCS-EC147A10C3 | OWASP Testing Guide: Complete web application security testing procedures | DOCS | Partial | Missing | [README.md:50](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-DOCS-EC417D437D | Dark theme should be visible | DOCS | Partial | Missing | [test-layout.md:23](https://rainmana.github.io/tinybrain/test-layout.html) |
| TB4-DOCS-ED3289D46E | Documentation: Document integration processes and procedures | DOCS | Partial | Missing | [_pages/integration.md:342](https://rainmana.github.io/tinybrain/integration/) |
| TB4-DOCS-ED8E5F604D | https://rainmana.github.io/tinybrain/integration/ | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:40](SPECIFICATION.md) |
| TB4-DOCS-EE49EFF385 | Email: support@tinybrain.dev | DOCS | Partial | Missing | [_pages/contributing.md:287](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-EE8A7F54D0 | Task Filtering: List tasks by status (pending, in_progress, completed, etc.) | DOCS | Partial | Missing | [TEST_RESULTS.md:196](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-DOCS-EE8FF77725 | Threat intelligence | DOCS | Partial | Missing | [_pages/contributing.md:119](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-EEAF561EDE | Every advertised capability has executable verification. | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:848](SPECIFICATION.md) |
| TB4-DOCS-EEBA0ED13B | Examples: Check the examples directory for usage examples | DOCS | Partial | Missing | [_pages/documentation.md:110](https://rainmana.github.io/tinybrain/documentation/) |
| TB4-DOCS-EF95249E4D | Interrupted synchronization is recoverable. | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:745](SPECIFICATION.md) |
| TB4-DOCS-EF96A64616 | Text should be properly styled | DOCS | Partial | Missing | [test-layout.md:25](https://rainmana.github.io/tinybrain/test-layout.html) |
| TB4-DOCS-F013997D96 | Test Coverage | DOCS | Partial | Missing | [_pages/contributing.md:154](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-F0323CF96A | Create a feature branch | DOCS | Partial | Missing | [index.md:165](https://rainmana.github.io/tinybrain/) |
| TB4-DOCS-F0860E3107 | Top Accessed Entries: SQL injection vulnerability (1 access) | DOCS | Partial | Missing | [TEST_RESULTS.md:97](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-DOCS-F0FAADC3C1 | 🚀 Quick Start | DOCS | Partial | Missing | [index.md:20](https://rainmana.github.io/tinybrain/) |
| TB4-DOCS-F13BCBA940 | id - Unique snapshot identifier | DOCS | Partial | Missing | [_docs/ADVANCED_FEATURES.md:90](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-DOCS-F1AEA0F1A3 | [ ] Integration Tools: Popular security tool integrations | DOCS | Partial | Missing | [_pages/release-log.md:239](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-DOCS-F1B00C5030 | Update README files | DOCS | Partial | Missing | [_pages/contributing.md:180](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-F1C196AB8F | AI-assisted security practitioners | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:19](SPECIFICATION.md) |
| TB4-DOCS-F2461A1FBF | 📄 License | DOCS | Partial | Missing | [index.md:170](https://rainmana.github.io/tinybrain/) |
| TB4-DOCS-F26205B33E | Documentation Structure | DOCS | Partial | Missing | [_pages/documentation.md:78](https://rainmana.github.io/tinybrain/documentation/) |
| TB4-DOCS-F4582F6809 | Update troubleshooting guides | DOCS | Partial | Missing | [_pages/contributing.md:183](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-F4897AC3A2 | express: Core Express.js framework | DOCS | Partial | Missing | [test_scenarios/code_review_test.md:18](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/code_review_test.md) |
| TB4-DOCS-F5AFB4A9B2 | Authorization and engagement isolation tests | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:722](SPECIFICATION.md) |
| TB4-DOCS-F5DA30954F | Basic Example | DOCS | Partial | Missing | [index.md:83](https://rainmana.github.io/tinybrain/) |
| TB4-DOCS-F63DE5374D | ✅ Vulnerability assessment management | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:191](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-F65031111F | Database size: 118,784 bytes | DOCS | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:59](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-DOCS-F67A75681C | get_related_entries is accepted as an alias for get_related_memories. | DOCS | Partial | Missing | [docs/IMPLEMENTATION_PARITY.md:27](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/IMPLEMENTATION_PARITY.md) |
| TB4-DOCS-F6BB8C683F | Python fork reference | DOCS | Partial | Missing | [docs/IMPLEMENTATION_PARITY.md:42](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/IMPLEMENTATION_PARITY.md) |
| TB4-DOCS-F79D9A27E6 | API development | DOCS | Partial | Missing | [_pages/contributing.md:138](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-F876B401EF | Identify blocked or failed tasks | DOCS | Partial | Missing | [_docs/ADVANCED_FEATURES.md:129](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-DOCS-FA21C202C5 | Documentation accurately describes the shipped implementation. | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:857](SPECIFICATION.md) |
| TB4-DOCS-FAAE350D39 | Applications, services, APIs, and endpoints | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:281](SPECIFICATION.md) |
| TB4-DOCS-FADDBC03F4 | Producing the report | DOCS | Partial | Missing | [skills/tinybrain-code-review/SKILL.md:65](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-code-review/SKILL.md) |
| TB4-DOCS-FB504D6198 | Dependencies | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:98](SPECIFICATION.md) |
| TB4-DOCS-FC90A84578 | A reachable, exploitable sink with attacker-controlled input is high priority (8–10). An | DOCS | Partial | Missing | [skills/tinybrain-code-review/SKILL.md:74](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-code-review/SKILL.md) |
| TB4-DOCS-FCCC3275FC | 22. Begin | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:864](SPECIFICATION.md) |
| TB4-DOCS-FCFBE113A1 | [ ] Security review completed | DOCS | Partial | Missing | [_pages/contributing.md:241](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-FDA15326B5 | body-parser: Request parsing | DOCS | Partial | Missing | [test_scenarios/code_review_test.md:22](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/code_review_test.md) |
| TB4-DOCS-FF349B6D54 | 10. Feature parity requirements | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:303](SPECIFICATION.md) |
| TB4-DOCS-FF403B92DA | Documentation | DOCS | Partial | Missing | [_pages/contributing.md:277](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-DOCS-FF825379EA | Partial | DOCS | Partial | Missing | [docs/v4/SPECIFICATION.md:108](SPECIFICATION.md) |
| TB4-FOUNDRY-1452C856F7 | Importing selected project or engagement data | FOUNDRY | Missing | Missing | [docs/v4/SPECIFICATION.md:208](SPECIFICATION.md) |
| TB4-FOUNDRY-1EFEEBD01E | Explicitly selected destinations | FOUNDRY | Missing | Missing | [docs/v4/SPECIFICATION.md:224](SPECIFICATION.md) |
| TB4-FOUNDRY-1F960120AF | Read-only analytical access | FOUNDRY | Missing | Missing | [docs/v4/SPECIFICATION.md:214](SPECIFICATION.md) |
| TB4-FOUNDRY-3305CA102E | Checkpoints | FOUNDRY | Missing | Missing | [docs/v4/SPECIFICATION.md:227](SPECIFICATION.md) |
| TB4-FOUNDRY-3A289995D3 | Dry-run previews | FOUNDRY | Missing | Missing | [docs/v4/SPECIFICATION.md:232](SPECIFICATION.md) |
| TB4-FOUNDRY-4A7C4081F6 | Implement optional Foundry and Helix Cloud integrations. | FOUNDRY | Missing | Missing | [docs/v4/SPECIFICATION.md:831](SPECIFICATION.md) |
| TB4-FOUNDRY-5004BEC58E | Duplicate detection | FOUNDRY | Missing | Missing | [docs/v4/SPECIFICATION.md:229](SPECIFICATION.md) |
| TB4-FOUNDRY-50DCF094F3 | https://github.com/HelixDB/helix-foundry | FOUNDRY | Missing | Missing | [docs/v4/SPECIFICATION.md:51](SPECIFICATION.md) |
| TB4-FOUNDRY-72F247466E | Conflict handling | FOUNDRY | Missing | Missing | [docs/v4/SPECIFICATION.md:231](SPECIFICATION.md) |
| TB4-FOUNDRY-80E2FDC5B5 | Idempotency | FOUNDRY | Missing | Missing | [docs/v4/SPECIFICATION.md:226](SPECIFICATION.md) |
| TB4-FOUNDRY-826B56E628 | Exporting Tinybrain records and relationships | FOUNDRY | Missing | Missing | [docs/v4/SPECIFICATION.md:207](SPECIFICATION.md) |
| TB4-FOUNDRY-88381EF505 | Incremental synchronization | FOUNDRY | Missing | Missing | [docs/v4/SPECIFICATION.md:210](SPECIFICATION.md) |
| TB4-FOUNDRY-9333D5D2C7 | Foundry and Helix Cloud integrations are verified against their actual supported environments. | FOUNDRY | Missing | Missing | [docs/v4/SPECIFICATION.md:854](SPECIFICATION.md) |
| TB4-FOUNDRY-A18007996E | Inspectable synchronization history | FOUNDRY | Missing | Missing | [docs/v4/SPECIFICATION.md:233](SPECIFICATION.md) |
| TB4-FOUNDRY-A944F41BDD | Ontology creation and mapping | FOUNDRY | Missing | Missing | [docs/v4/SPECIFICATION.md:209](SPECIFICATION.md) |
| TB4-FOUNDRY-AB38F29495 | Integrity verification | FOUNDRY | Missing | Missing | [docs/v4/SPECIFICATION.md:230](SPECIFICATION.md) |
| TB4-FOUNDRY-CA4095D2B8 | Exploring relationships | FOUNDRY | Missing | Missing | [docs/v4/SPECIFICATION.md:212](SPECIFICATION.md) |
| TB4-FOUNDRY-DA6739D4D7 | Source provenance | FOUNDRY | Missing | Missing | [docs/v4/SPECIFICATION.md:211](SPECIFICATION.md) |
| TB4-FOUNDRY-ED43B23310 | Retry and recovery | FOUNDRY | Missing | Missing | [docs/v4/SPECIFICATION.md:228](SPECIFICATION.md) |
| TB4-FOUNDRY-F330D7B866 | Explicit engagement and dataset selection | FOUNDRY | Missing | Missing | [docs/v4/SPECIFICATION.md:225](SPECIFICATION.md) |
| TB4-FOUNDRY-F37811419A | Graph-based analysis | FOUNDRY | Missing | Missing | [docs/v4/SPECIFICATION.md:213](SPECIFICATION.md) |
| TB4-FUZZY-0B3E7F1A45 | Reimporting a dataset does not create unintended duplicates. | FUZZY | Partial | Missing | [docs/v4/SPECIFICATION.md:740](SPECIFICATION.md) |
| TB4-FUZZY-1B503146A1 | Fuzzy matching | FUZZY | Partial | Missing | [docs/v4/SPECIFICATION.md:337](SPECIFICATION.md) |
| TB4-FUZZY-21BB87148E | Fuzzy Search for Similar Content | FUZZY | Partial | Missing | [examples/basic_usage.md:270](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) |
| TB4-FUZZY-2AF15F54A7 | Tool: find_similar_memories; Required args: session_id, content; Use: Find memories similar to a block of content. | FUZZY | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:31](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-FUZZY-2EE29912EF | find_similar_memories / check_duplicates — before storing, to avoid logging the same | FUZZY | Partial | Missing | [skills/using-tinybrain/SKILL.md:106](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/SKILL.md) |
| TB4-FUZZY-7A3E8752C2 | Fuzzy Matching: Find similar entries even with typos | FUZZY | Partial | Missing | [_pages/advanced-features.md:56](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-FUZZY-903CD494B4 | Duplicate detection | FUZZY | Partial | Missing | [docs/v4/SPECIFICATION.md:315](SPECIFICATION.md) |
| TB4-FUZZY-9F0750206A | Deduplication: Advanced duplicate detection and prevention | FUZZY | Partial | Missing | [_pages/release-log.md:146](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-FUZZY-AA62AA8657 | find_similar_memories - Find similar memories by content | FUZZY | Partial | Missing | [README.md:109](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-FUZZY-C4104E6F58 | Advanced Search: Semantic, exact, fuzzy, tag-based, and relationship-based search | FUZZY | Partial | Missing | [_pages/release-log.md:206](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-FUZZY-CBF7219F48 | AFL: American Fuzzy Lop | FUZZY | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:359](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-FUZZY-D40D764E02 | search_type (string): Search type (exact, fuzzy, semantic) | FUZZY | Partial | Missing | [_pages/api-reference.md:443](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-FUZZY-E658394AA1 | check_duplicates - Check for duplicate memories | FUZZY | Partial | Missing | [README.md:110](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-FUZZY-E6A102A0DE | Memory Deduplication: Detect and merge similar findings | FUZZY | Partial | Missing | [_docs/ADVANCED_FEATURES.md:163](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-FUZZY-EE5A9F336E | Tool: check_duplicates; Required args: session_id, title, content; Use: Pre-store dedup check. | FUZZY | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:32](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-FUZZY-EF27FF839E | AFL Integration: Integration with American Fuzzy Lop | FUZZY | Partial | Missing | [_pages/reverse-engineering.md:64](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-FUZZY-F50B5363A8 | search_type (string, optional): Search type (exact, fuzzy, semantic) | FUZZY | Partial | Missing | [_pages/api-reference.md:124](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-GRAFFY-062EA1C0F0 | Session-scoped recall | GRAFFY | Missing | Missing | [docs/v4/SPECIFICATION.md:597](SPECIFICATION.md) |
| TB4-GRAFFY-15D495602C | Artifact persistence | GRAFFY | Missing | Missing | [docs/v4/SPECIFICATION.md:599](SPECIFICATION.md) |
| TB4-GRAFFY-1BF91879CE | Evidence references | GRAFFY | Missing | Missing | [docs/v4/SPECIFICATION.md:600](SPECIFICATION.md) |
| TB4-GRAFFY-29476BB46F | Context snapshots | GRAFFY | Missing | Missing | [docs/v4/SPECIFICATION.md:602](SPECIFICATION.md) |
| TB4-GRAFFY-2D6B1EEBF2 | Graph execution | GRAFFY | Missing | Missing | [docs/v4/SPECIFICATION.md:588](SPECIFICATION.md) |
| TB4-GRAFFY-31165B16E2 | Graph traversal | GRAFFY | Missing | Missing | [docs/v4/SPECIFICATION.md:603](SPECIFICATION.md) |
| TB4-GRAFFY-472F8F52F2 | Context retrieval | GRAFFY | Missing | Missing | [docs/v4/SPECIFICATION.md:590](SPECIFICATION.md) |
| TB4-GRAFFY-4A246409A2 | MCW failure and repair events | GRAFFY | Missing | Missing | [docs/v4/SPECIFICATION.md:591](SPECIFICATION.md) |
| TB4-GRAFFY-4A751DBD9D | Importing execution records | GRAFFY | Missing | Missing | [docs/v4/SPECIFICATION.md:604](SPECIFICATION.md) |
| TB4-GRAFFY-74486A7B57 | Information Units | GRAFFY | Missing | Missing | [docs/v4/SPECIFICATION.md:585](SPECIFICATION.md) |
| TB4-GRAFFY-7A96FAC347 | Keep the architecture modular enough to serve as Graffy's persistent memory backend. | GRAFFY | Missing | Missing | [docs/v4/SPECIFICATION.md:72](SPECIFICATION.md) |
| TB4-GRAFFY-89D366959B | MCP integration | GRAFFY | Missing | Missing | [docs/v4/SPECIFICATION.md:589](SPECIFICATION.md) |
| TB4-GRAFFY-92718451D7 | Integration opportunities with Graffy | GRAFFY | Missing | Missing | [docs/v4/SPECIFICATION.md:131](SPECIFICATION.md) |
| TB4-GRAFFY-9C0443A64B | Cross-session recall when authorized | GRAFFY | Missing | Missing | [docs/v4/SPECIFICATION.md:598](SPECIFICATION.md) |
| TB4-GRAFFY-9FB0FB3AF0 | Evidence artifacts | GRAFFY | Missing | Missing | [docs/v4/SPECIFICATION.md:586](SPECIFICATION.md) |
| TB4-GRAFFY-A1846F6FB7 | Execution journals | GRAFFY | Missing | Missing | [docs/v4/SPECIFICATION.md:584](SPECIFICATION.md) |
| TB4-GRAFFY-A82038276B | Explicit storage of analyst and AI outputs | GRAFFY | Missing | Missing | [docs/v4/SPECIFICATION.md:605](SPECIFICATION.md) |
| TB4-GRAFFY-BA4FC4A432 | https://github.com/rainmana/graffy | GRAFFY | Missing | Missing | [docs/v4/SPECIFICATION.md:48](SPECIFICATION.md) |
| TB4-GRAFFY-DFCED241F7 | Session history | GRAFFY | Missing | Missing | [docs/v4/SPECIFICATION.md:587](SPECIFICATION.md) |
| TB4-GRAFFY-E571C0D032 | Provenance-preserving context retrieval | GRAFFY | Missing | Missing | [docs/v4/SPECIFICATION.md:601](SPECIFICATION.md) |
| TB4-GRAFFY-E8757EB70C | Graffy has a documented and tested memory integration contract. | GRAFFY | Missing | Missing | [docs/v4/SPECIFICATION.md:855](SPECIFICATION.md) |
| TB4-GRAPH-01D9090E40 | Tool: create_relationship; Required args: source_memory_id, target_memory_id, relationship_type; Use: Link two memories. Optional strength, description. | GRAPH | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:39](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-GRAPH-0DE314519F | relationship_type: related_to; Reads as (source → target): loosely associated; Typical use: catch-all when nothing more specific fits | GRAPH | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:103](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-GRAPH-10963AEA18 | ID: d31026d5-9cff-439b-8c7f-f27dfda94693 | GRAPH | Partial | Missing | [TEST_RESULTS.md:80](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-GRAPH-19DAE07E83 | Relationship mapping | GRAPH | Partial | Missing | [_pages/contributing.md:111](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-GRAPH-1B3BB6BA59 | Relationship System: Enhanced memory relationship management | GRAPH | Partial | Missing | [_pages/release-log.md:152](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-GRAPH-1B51EF4E2F | Tool: get_related_entries (alias get_related_memories); Required args: memory_id; Use: Walk the graph from a node. Optional relationship_type, limit. | GRAPH | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:40](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-GRAPH-2A9AAA495D | [ ] Relationships created between findings | GRAPH | Partial | Missing | [test_scenarios/quick_test_guide.md:110](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/quick_test_guide.md) |
| TB4-GRAPH-2D29351B37 | relationship_type: mitigates; Reads as (source → target): source mitigates target; Typical use: recommendation → vulnerability | GRAPH | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:98](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-GRAPH-319DB61628 | Relationships linked correctly | GRAPH | Partial | Missing | [TEST_RESULTS.md:138](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-GRAPH-353CAC1409 | relationship_type: references; Reads as (source → target): source references target; Typical use: note → external reference | GRAPH | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:101](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-GRAPH-491A6D885D | Test: Create relationship between vulnerabilities | GRAPH | Partial | Missing | [TEST_RESULTS.md:77](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-GRAPH-49A776B328 | Knowledge Graphs: Entity relationships and attack chains | GRAPH | Partial | Missing | [_pages/core-features.md:80](https://rainmana.github.io/tinybrain/core-features/) |
| TB4-GRAPH-49E3C4C852 | Create Exploit Chain Relationship | GRAPH | Partial | Missing | [examples/basic_usage.md:55](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) |
| TB4-GRAPH-4B6EA2026C | Create Relationship | GRAPH | Partial | Missing | [README.md:483](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-GRAPH-55201627D4 | Orphan memories. A finding with no relationships is hard to navigate to later. Link it. | GRAPH | Partial | Missing | [skills/using-tinybrain/SKILL.md:122](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/SKILL.md) |
| TB4-GRAPH-5CDA9A4BDB | Comprehensive relationships between vulnerabilities | GRAPH | Partial | Missing | [test_scenarios/quick_test_guide.md:121](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/quick_test_guide.md) |
| TB4-GRAPH-62D1FF4322 | Result: Successfully created relationship | GRAPH | Partial | Missing | [TEST_RESULTS.md:78](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-GRAPH-661736FFF0 | Relationship Mapping: Tasks can be linked to specific findings | GRAPH | Partial | Missing | [_docs/ADVANCED_FEATURES.md:175](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-GRAPH-690B49BD7E | Graph traversal | GRAPH | Partial | Missing | [docs/v4/SPECIFICATION.md:335](SPECIFICATION.md) |
| TB4-GRAPH-6E66BAEA9D | Type: "related_to" | GRAPH | Partial | Missing | [TEST_RESULTS.md:81](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-GRAPH-6E9D7DD794 | relationships - Memory relationships | GRAPH | Partial | Missing | [TEST_RESULTS.md:130](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-GRAPH-6F7D58989C | Create relationships between related vulnerabilities | GRAPH | Partial | Missing | [examples/basic_usage.md:319](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) |
| TB4-GRAPH-708B132EF9 | create_relationship - Create memory relationships | GRAPH | Partial | Missing | [README.md:122](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-GRAPH-70B677F939 | Relationships and graph traversal | GRAPH | Partial | Missing | [docs/v4/SPECIFICATION.md:312](SPECIFICATION.md) |
| TB4-GRAPH-740266ADE1 | Create Relationships: Link related vulnerabilities and exploits | GRAPH | Partial | Missing | [examples/basic_usage.md:309](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) |
| TB4-GRAPH-79F2558425 | Relationship creation and traversal. | GRAPH | Partial | Missing | [docs/TESTING.md:21](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/TESTING.md) |
| TB4-GRAPH-8592E184D3 | relationship_type: depends_on; Reads as (source → target): source depends on target; Typical use: finding → precondition | GRAPH | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:99](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-GRAPH-922CB18899 | Flexibility: Extensible schema and relationship system | GRAPH | Partial | Missing | [README.md:536](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-GRAPH-9295C73CC2 | Relationship creation and traversal, including documented aliases such as references. | GRAPH | Partial | Missing | [docs/IMPLEMENTATION_PARITY.md:14](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/IMPLEMENTATION_PARITY.md) |
| TB4-GRAPH-96628DDB90 | relationship_type: supports; Reads as (source → target): source supports target; Typical use: evidence → finding | GRAPH | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:96](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-GRAPH-99EBC5B51B | get_related_entries — graph traversal from a known memory. | GRAPH | Partial | Missing | [skills/using-tinybrain/SKILL.md:103](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/SKILL.md) |
| TB4-GRAPH-A3AF9FF0A9 | Create relationships between techniques | GRAPH | Partial | Missing | [examples/basic_usage.md:334](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) |
| TB4-GRAPH-AA15788F06 | relationship_type: parent_of / child_of; Reads as (source → target): hierarchy; Typical use: campaign → sub-incident | GRAPH | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:104](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-GRAPH-B22A00FC78 | Implement native graph traversal and content retrieval. | GRAPH | Partial | Missing | [docs/v4/SPECIFICATION.md:825](SPECIFICATION.md) |
| TB4-GRAPH-B4B616F4BC | Relationships: 5-8 (linking related findings) | GRAPH | Partial | Missing | [test_scenarios/quick_test_guide.md:75](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/quick_test_guide.md) |
| TB4-GRAPH-B632ADCAC3 | Relationship Search: Find related entries and patterns | GRAPH | Partial | Missing | [_pages/advanced-features.md:52](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-GRAPH-BD8855F686 | Relationships: 1 | GRAPH | Partial | Missing | [TEST_RESULTS.md:95](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-GRAPH-C37952C398 | Strength: 0.8 | GRAPH | Partial | Missing | [TEST_RESULTS.md:82](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-GRAPH-CBB4E63BB9 | ✅ Relationships created between findings | GRAPH | Partial | Missing | [test_scenarios/quick_test_guide.md:82](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/quick_test_guide.md) |
| TB4-GRAPH-CFF0D4E456 | Relationships are retrieved from real HelixDB records. | GRAPH | Partial | Missing | [docs/v4/SPECIFICATION.md:738](SPECIFICATION.md) |
| TB4-GRAPH-D4734CE38B | relationship_type: exploits; Reads as (source → target): source exploits target; Typical use: exploit → vulnerability | GRAPH | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:97](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-GRAPH-D5ED3684B5 | relationship_type: contradicts; Reads as (source → target): source contradicts target; Typical use: evidence → hypothesis | GRAPH | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:102](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-GRAPH-DF80E2D7F8 | Network and infrastructure relationships | GRAPH | Partial | Missing | [docs/v4/SPECIFICATION.md:405](SPECIFICATION.md) |
| TB4-GRAPH-DFB282A4D6 | Details: | GRAPH | Partial | Missing | [TEST_RESULTS.md:79](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-GRAPH-E13D44ED1D | relationship_type: causes; Reads as (source → target): source causes target; Typical use: misconfig → exposure | GRAPH | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:100](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-GRAPH-E4DDC61E9C | Relationships: 8-12 (linking related findings) | GRAPH | Partial | Missing | [test_scenarios/code_review_test.md:145](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/code_review_test.md) |
| TB4-GRAPH-F38AE7A33F | references/memory-hygiene.md — full category, priority, confidence, and relationship | GRAPH | Partial | Missing | [skills/using-tinybrain/SKILL.md:130](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/SKILL.md) |
| TB4-GRAPH-F702B6B5AE | Comprehensive relationships between findings | GRAPH | Partial | Missing | [test_scenarios/code_review_test.md:154](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/code_review_test.md) |
| TB4-GRAPH-F939ACB6BA | Functionality: Relationship traversal working correctly | GRAPH | Partial | Missing | [TEST_RESULTS.md:88](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-GRAPHQL-27293468F5 | REST and GraphQL | GRAPHQL | Missing | Missing | [docs/v4/SPECIFICATION.md:549](SPECIFICATION.md) |
| TB4-GRAPHQL-3D470AC79A | PocketBase admin dashboard, REST API, GraphQL API, SDKs, API keys, JWT auth, and HTTP rate limiting. | GRAPHQL | Missing | Missing | [docs/IMPLEMENTATION_PARITY.md:35](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/IMPLEMENTATION_PARITY.md) |
| TB4-GRAPHQL-627D98F093 | GraphQL: 100 queries per minute per user | GRAPHQL | Missing | Missing | [_pages/api-reference.md:645](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-GRAPHQL-7A5B69C6CF | Schema | GRAPHQL | Missing | Missing | [_pages/api-reference.md:493](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-GRAPHQL-802B407B85 | Create Memory Entry | GRAPHQL | Missing | Missing | [_pages/api-reference.md:599](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-GRAPHQL-85471F1E0D | Get Session with Memory Entries | GRAPHQL | Missing | Missing | [_pages/api-reference.md:563](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-GRAPHQL-B14C000765 | REST and GraphQL contract tests | GRAPHQL | Missing | Missing | [docs/v4/SPECIFICATION.md:716](SPECIFICATION.md) |
| TB4-GRAPHQL-BC18CC695B | Search Memory Entries | GRAPHQL | Missing | Missing | [_pages/api-reference.md:584](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-GRAPHQL-E254907102 | Implement REST, GraphQL, and the local dashboard. | GRAPHQL | Missing | Missing | [docs/v4/SPECIFICATION.md:830](SPECIFICATION.md) |
| TB4-GRAPHQL-EA6CF11813 | GraphQL API | GRAPHQL | Missing | Missing | [_pages/ai-integration.md:176](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-HISTORY-3D77AE840C | Version history | HISTORY | Missing | Missing | [docs/v4/SPECIFICATION.md:310](SPECIFICATION.md) |
| TB4-HISTORY-4D23469707 | Protection against archive extraction vulnerabilities | HISTORY | Missing | Missing | [docs/v4/SPECIFICATION.md:662](SPECIFICATION.md) |
| TB4-HISTORY-7F720822AB | Archive Analysis: Compressed archive analysis | HISTORY | Missing | Missing | [_pages/reverse-engineering.md:44](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-HISTORY-8DA527BAAA | Status Management: Active, paused, completed, archived states | HISTORY | Missing | Missing | [_pages/advanced-features.md:41](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-HISTORY-978FF10DA1 | Creation, retrieval, updating, deletion, and archival | HISTORY | Missing | Missing | [docs/v4/SPECIFICATION.md:309](SPECIFICATION.md) |
| TB4-HISTORY-A0B70CD1AF | archive: Compressed archives and files | HISTORY | Missing | Missing | [ENHANCED_MEMORY_CATEGORIES.md:100](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-HISTORY-A0E4850142 | Update: Modify existing entries with version tracking | HISTORY | Missing | Missing | [_pages/advanced-features.md:23](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-HISTORY-A83A63BF65 | T1560: Archive via Utility | HISTORY | Missing | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:115](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-HISTORY-DAFEA5A104 | Archive: Long-term storage for completed assessments | HISTORY | Missing | Missing | [_pages/advanced-features.md:25](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-HISTORY-DCDAFD3574 | Archival: Archive historical patterns | HISTORY | Missing | Missing | [_pages/security-patterns.md:213](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-INTEL-0165D1B763 | 🧠 Intelligence Gathering: OSINT, HUMINT, SIGINT, GEOINT, MASINT, TECHINT, FININT, CYBINT | INTEL | Partial | Missing | [index.md:39](https://rainmana.github.io/tinybrain/) |
| TB4-INTEL-02392F5FA1 | responds: Response technique | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:267](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-037CAAF094 | masint: Measurement and signature intelligence findings | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:214](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-04157CE98E | techint: Technical intelligence findings | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:215](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-086C6B8202 | supports: Supporting evidence for intelligence | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:254](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-0BB827889E | HUMINT: Human Intelligence gathering and social engineering assessment | INTEL | Partial | Missing | [_pages/release-log.md:173](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-INTEL-0C137E384E | Social Media Analysis: Monitor social platforms for threat intelligence | INTEL | Partial | Missing | [_pages/intelligence.md:14](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-0C7373E7F1 | Saved Filters: Persistent filter configurations | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:314](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-0CB01203D9 | protocol: Protocol reverse engineering | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:233](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-0D6E3EE5F9 | Clarity: Ensure clear communication | INTEL | Partial | Missing | [_pages/intelligence.md:173](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-0F2218E403 | Academic Research: Security papers, vulnerability databases, research publications | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:17](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-0F9DF1CD1E | 🎯 Remember | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:385](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-10B8062569 | Validation: Validate intelligence findings | INTEL | Partial | Missing | [_pages/intelligence.md:105](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-113654F6BD | SIGINT analysis | INTEL | Partial | Missing | [_pages/contributing.md:117](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-INTEL-115FB80A38 | Timeline Analysis: Analyze campaign timelines | INTEL | Partial | Missing | [_pages/intelligence.md:126](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-119B1EF1D9 | IOC Database: Indicator of compromise database | INTEL | Partial | Missing | [_pages/intelligence.md:150](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-11DAE42F17 | Social Engineering Intelligence: Phishing campaign analysis, pretext development | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:21](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-11FA561B80 | Insight Generation: AI-powered insight generation | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:196](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-129CF71044 | Threat Briefings: Threat landscape briefings | INTEL | Partial | Missing | [_pages/intelligence.md:142](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-149B03B56F | Technical Categories: exploit, payload, technique, tool, reference, context, hypothesis, evidence, recommendation, note, finding, vulnerability, reverse_engineering | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:58](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-164D631DC6 | HUMINT (Human Intelligence) | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:26](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-1A2154ABC0 | Tactical Intelligence: Tactical threat intelligence | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:298](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-1B02D01B2A | Analysis Categories: malware_analysis, binary_analysis, vulnerability_research, protocol_analysis, code_analysis, behavioral_analysis | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:56](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-1C7F9457E8 | MASINT (Measurement and Signature Intelligence) | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:29](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-1C961D0411 | Situation Reports: Current situation assessments | INTEL | Partial | Missing | [_pages/intelligence.md:141](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-1EB1CCC7D9 | Search Optimization: Improved search capabilities | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:141](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-206AC8B06A | Update Repository Layer: Add intelligence-specific repository methods | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:225](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-2077004AD7 | intelligence_findings: Specialized intelligence findings | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:126](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-2391EC1B1E | Threat Actor Database: Comprehensive threat actor profiles | INTEL | Partial | Missing | [_pages/intelligence.md:148](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-23BD3DBA99 | Wireless Intelligence: WiFi reconnaissance, Bluetooth analysis, RF signals | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:29](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-23FCB985B7 | FININT | INTEL | Partial | Missing | [docs/v4/SPECIFICATION.md:363](SPECIFICATION.md) |
| TB4-INTEL-24956602CC | Data Model Validation: 100% coverage | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:203](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-24F69EB044 | Attribution Tracking: Threat actor attribution capabilities | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:92](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-2548E23669 | TECHINT (Technical Intelligence) | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:30](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-28D3D645E7 | TTP Mapping: Map actor TTPs | INTEL | Partial | Missing | [_pages/intelligence.md:122](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-295EF548F8 | Target Analysis: Analyze campaign targets | INTEL | Partial | Missing | [_pages/intelligence.md:127](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-298D0A3319 | geographic: Geographic relationship between findings | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:257](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-29B8DA4DE3 | GEOINT | INTEL | Partial | Missing | [docs/v4/SPECIFICATION.md:360](SPECIFICATION.md) |
| TB4-INTEL-29C7C3E475 | Threat Actor Profiling: Human threat actor analysis | INTEL | Partial | Missing | [_pages/intelligence.md:25](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-2B1333CACA | Infrastructure Intelligence: Infrastructure analysis | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:297](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-2CAB972BC4 | OSINT Coverage: 90%+ coverage of open source intelligence sources | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:368](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-2E061935EA | Quality Assessment: Assess intelligence quality | INTEL | Partial | Missing | [_pages/intelligence.md:99](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-2FC1313FF3 | contradicts: Conflicting intelligence findings | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:253](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-3041C701AE | MASINT | INTEL | Partial | Missing | [docs/v4/SPECIFICATION.md:361](SPECIFICATION.md) |
| TB4-INTEL-30B1E21D3E | scanning: Network and port scanning results | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:222](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-30F9D42802 | High | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:44](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-31AC9328A8 | sessions: Added intelligence type, target scope, classification, threat level, geographic scope | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:134](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-33AF49F91C | Radio Frequency Intelligence: RF signal analysis | INTEL | Partial | Missing | [_pages/intelligence.md:30](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-3461AFC71D | SIGINT Coverage: 85%+ coverage of signals intelligence analysis | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:370](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-362CA4CD76 | Campaign Database: Attack campaign tracking | INTEL | Partial | Missing | [_pages/intelligence.md:149](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-363F7780D9 | Enhanced Memory Categories: Add intelligence and reconnaissance categories | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:342](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-39AF4F0EBB | INSIGHT_MAPPING_FRAMEWORK.md: 22,993 bytes | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:76](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-3ABA6A031E | Feedback: Incorporate feedback for improvement | INTEL | Partial | Missing | [_pages/intelligence.md:175](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-3D4D81AA06 | profiling: Target profiling and analysis | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:225](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-3EE3594A05 | No Breaking Changes: Existing functionality remains intact | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:244](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-3FAF15227E | Advanced Search: Implement enhanced search capabilities | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:350](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-407BFF21BD | TINYBRAIN_INTELLIGENCE_ENHANCEMENT_SUMMARY.md: 13,082 bytes | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:77](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-418BA63CD8 | indicators_of_compromise: IOC management | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:129](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-42D07E636D | Low | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:42](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-459B9CC62F | Distribution: Distribute to relevant stakeholders | INTEL | Partial | Missing | [_pages/intelligence.md:110](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-45A1E0FF72 | Collection Planning: Plan intelligence collection activities | INTEL | Partial | Missing | [_pages/intelligence.md:96](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-45F0D85548 | killchain: Cyber kill chain analysis | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:246](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-476EF84421 | Economic Intelligence: Economic threat analysis | INTEL | Partial | Missing | [_pages/intelligence.md:59](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-486C721011 | SIGINT | INTEL | Partial | Missing | [docs/v4/SPECIFICATION.md:359](SPECIFICATION.md) |
| TB4-INTEL-49235944B6 | threat_actors: Threat actor profiles and attribution | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:127](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-496BF03DC6 | HUMINT Coverage: 80%+ coverage of human intelligence gathering | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:369](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-49A64B7E0A | task_type: intelligence_analysis; Use for: OSINT/threat-intel collection and analysis | INTEL | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:19](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-INTEL-4FDF433FF0 | Product Creation: Create intelligence products | INTEL | Partial | Missing | [_pages/intelligence.md:109](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-509E722C70 | Command & Control: C2 infrastructure analysis | INTEL | Partial | Missing | [_pages/intelligence.md:32](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-50CE6B66D9 | exploit: Exploit development findings | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:235](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-51BF8CBE21 | IntelligenceFinding: Complete structure with all intelligence fields | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:17](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-51D26C204D | Medium | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:43](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-547199AE5C | Implement New Models: Add intelligence-specific data models to codebase | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:224](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-55C5162817 | timeline: Temporal relationship between events | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:256](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-567F30394A | Financial Forensics: Financial investigation | INTEL | Partial | Missing | [_pages/intelligence.md:60](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-583E911245 | TECHINT | INTEL | Partial | Missing | [docs/v4/SPECIFICATION.md:362](SPECIFICATION.md) |
| TB4-INTEL-5A8EC0C879 | IOC Validation: Validate IOCs | INTEL | Partial | Missing | [_pages/intelligence.md:133](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-5D52411128 | Money Laundering: Financial crime analysis | INTEL | Partial | Missing | [_pages/intelligence.md:58](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-5ED92C009C | Web Intelligence: Website analysis, subdomain enumeration, technology stack identification | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:15](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-5EFF273E34 | Intelligence Objects: Specialized data structures for intelligence | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:118](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-5F68572F85 | correlates_with: Intelligence findings that correlate | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:252](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-626A28AF18 | Content Validation: All files have substantial content | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:216](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-643EC7504D | Vulnerability Research: Technical vulnerability analysis | INTEL | Partial | Missing | [_pages/intelligence.md:51](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-6454AA453C | Search Capabilities: Enhanced search with intelligence filters | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:120](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-6486DCCAF4 | Platform: Windows 10/11 | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:9](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-65F599BE9B | Financial Analysis: Financial transaction analysis | INTEL | Partial | Missing | [_pages/intelligence.md:56](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-663983747A | mitigates: Mitigation technique | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:264](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-66675EA195 | Unclassified | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:36](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-671A960787 | Sensor Data: Multi-sensor data fusion | INTEL | Partial | Missing | [_pages/intelligence.md:43](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-67B6BD28DE | Malware Intelligence: Malware family and behavior analysis | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:296](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-68A0B7DC45 | Geographic Scope: 4-level geographic classification | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:91](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-69AE412115 | Communications Intelligence: Monitor and analyze communications | INTEL | Partial | Missing | [_pages/intelligence.md:28](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-6A2318444D | Filter Sharing: Filter sharing capabilities | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:316](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-6D3A74960F | Public Records: WHOIS, DNS records, certificate transparency logs | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:14](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-6E5A47FF42 | REVERSE_ENGINEERING_FRAMEWORK.md: 17,341 bytes | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:73](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-70C9F796F1 | Source Identification: Identify intelligence sources | INTEL | Partial | Missing | [_pages/intelligence.md:95](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-718AB606FA | Classification Management: 4-level classification system | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:89](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-71ECF4E849 | ttp: Tactics, techniques, and procedures | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:245](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-7334348176 | geoint: Geospatial intelligence findings | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:213](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-73E6B249F2 | Technology Assessment: Technology capability analysis | INTEL | Partial | Missing | [_pages/intelligence.md:49](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-748D0ABD3B | infiltration: Infiltration and access attempts | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:227](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-75A24AAC2D | enables: Technique that enables another | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:262](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-7721BE4FA0 | SIGINT (Signals Intelligence) | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:27](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-77481283E1 | Completeness: All enhancement areas documented | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:218](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-77F35C7F27 | Briefing: Conduct intelligence briefings | INTEL | Partial | Missing | [_pages/intelligence.md:111](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-78A1F9976C | TTP Database: Tactics, techniques, and procedures database | INTEL | Partial | Missing | [_pages/intelligence.md:151](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-795D9627C2 | Dynamic Filtering: Dynamic filter generation | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:313](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-7A0FC8A582 | Incident Intelligence: Security incident analysis | INTEL | Partial | Missing | [_pages/intelligence.md:66](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-7A4DD37C19 | Source Diversity: Use diverse intelligence sources | INTEL | Partial | Missing | [_pages/intelligence.md:157](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-7AC2791C41 | Data Gathering: Collect intelligence data | INTEL | Partial | Missing | [_pages/intelligence.md:97](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-7AC8CC214B | Schema Validation: 100% coverage | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:206](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-7B2CED7FCF | surveillance: Surveillance and monitoring data | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:226](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-7B89C82F2D | Environmental Intelligence: Environmental factor analysis | INTEL | Partial | Missing | [_pages/intelligence.md:44](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-7C305AF707 | payload: Payload analysis and development | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:236](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-7D13DC0156 | Mixed Intelligence Types | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:33](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-7D8DB39F57 | prevents: Prevention technique | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:266](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-7EBE375076 | Threat Actor Profiling: Threat actor analysis and profiling | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:293](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-80755A3332 | Intelligence Categories: intelligence, osint, humint, sigint, geoint, masint, techint, finint, cybint | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:54](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-82F12414CE | confidence: Confidence level relationships | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:259](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-838019FFB6 | CYBINT (Cyber Intelligence) | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:32](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-83EF342E61 | Database Operations: Schema compatibility | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:209](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-840AE66C79 | attack_campaigns: Attack campaign tracking | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:128](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-84EB2799A6 | 30+ Memory Categories: Comprehensive categorization system | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:117](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-85CDECAA9C | Network Traffic Analysis: Analyze network communications | INTEL | Partial | Missing | [_pages/intelligence.md:29](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-8729B6D639 | indicator: Threat indicators and IOCs | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:244](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-879D139FB1 | Real-Time Analysis: Add real-time intelligence analysis capabilities | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:230](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-88A20E4AA7 | Geographic Analysis: Location-based intelligence | INTEL | Partial | Missing | [_pages/intelligence.md:36](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-8980F9A9F7 | Documentation: Thoroughly document analysis | INTEL | Partial | Missing | [_pages/intelligence.md:167](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-898A89911E | OSINT: Open Source Intelligence collection and analysis | INTEL | Partial | Missing | [_pages/release-log.md:172](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-INTEL-8A0FC18FE8 | HUMINT integration | INTEL | Partial | Missing | [_pages/contributing.md:116](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-INTEL-8BB44D91B2 | Capability Assessment: Assess actor capabilities | INTEL | Partial | Missing | [_pages/intelligence.md:119](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-8D318896A1 | Multi-dimensional Filtering: Complex filtering capabilities | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:312](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-9044CDACCF | escalates: Privilege escalation relationship | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:269](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-910453638C | Analysis: Analyze intelligence information | INTEL | Partial | Missing | [_pages/intelligence.md:103](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-91361343A5 | Attribution: Attribute campaigns to actors | INTEL | Partial | Missing | [_pages/intelligence.md:129](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-91992800CF | Relationship Mapping: Advanced relationship tracking | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:121](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-91BF491CB4 | Enhanced Capabilities: New intelligence features are ready for implementation | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:245](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-91FB01C168 | Malware Intelligence: Malware family identification, behavior analysis | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:38](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-932ACBD5FD | Dark Web Monitoring: Track dark web activities and threats | INTEL | Partial | Missing | [_pages/intelligence.md:18](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-951C139DEF | Firmware Analysis: Embedded system analysis, IoT device analysis | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:36](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-966BC46A04 | FININT: Financial Intelligence and cryptocurrency tracking | INTEL | Partial | Missing | [_pages/release-log.md:178](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-INTEL-97E25EC728 | Cryptocurrency Tracking: Digital currency analysis | INTEL | Partial | Missing | [_pages/intelligence.md:57](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-98747B9ECB | prerequisite: Prerequisite technique | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:263](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-988290DF4C | Peer Review: Conduct peer review of analysis | INTEL | Partial | Missing | [_pages/intelligence.md:166](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-98A22DD8A3 | File Existence: 100% coverage | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:215](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-9901AC72F9 | INTELLIGENCE_RECON_FRAMEWORK.md: 17,369 bytes | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:71](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-99D28146AB | ENHANCED_MEMORY_CATEGORIES.md: 12,835 bytes | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:75](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-9A825BBE72 | FININT (Financial Intelligence) | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:31](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-9BAAF09045 | Target Analysis: Analyze actor targets | INTEL | Partial | Missing | [_pages/intelligence.md:121](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-9BD2161497 | recon: General reconnaissance findings | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:220](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-9C1B222B25 | IOC Management: Indicator of compromise management | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:292](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-9C256D7775 | JSON Serialization: 100% coverage | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:204](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-9E27419D7A | Campaign Identification: Identify attack campaigns | INTEL | Partial | Missing | [_pages/intelligence.md:125](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-9E4F3F7812 | Confidential | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:37](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-9EF7C93956 | refutes: Evidence that refutes intelligence | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:255](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-9F4E5354FB | Motivation Analysis: Analyze actor motivations | INTEL | Partial | Missing | [_pages/intelligence.md:120](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-9FFFBE30A2 | enumeration: System enumeration results | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:221](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-A0A3EDCC19 | Spatial Analysis: Geographic pattern analysis | INTEL | Partial | Missing | [_pages/intelligence.md:39](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-A27808273F | Vulnerability Intelligence: Vulnerability intelligence integration | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:295](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-A2C4575E5D | News & Media: Track security-related news and reports | INTEL | Partial | Missing | [_pages/intelligence.md:16](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-A3C2CFCDA2 | Tool Integration: Support for industry-standard tools | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:106](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-A5179DF5FC | fingerprinting: Technology and service fingerprinting | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:223](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-A5CFF6CD36 | detects: Detection technique | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:265](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-A691F51655 | Personnel Intelligence: Employee information, organizational structure | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:22](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-A8B8C92156 | forensics: Digital forensics findings | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:237](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-A8C28FCCB3 | Critical | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:45](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-A8E393EBEB | ThreatActor: Full threat actor profiling capabilities | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:18](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-A918DE1226 | Warning Reports: Threat warning reports | INTEL | Partial | Missing | [_pages/intelligence.md:145](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-A91AB80BAF | Collection Ethics: Follow ethical collection practices | INTEL | Partial | Missing | [_pages/intelligence.md:159](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-AAB2A2F4FB | Signature Intelligence: Unique signature identification | INTEL | Partial | Missing | [_pages/intelligence.md:46](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-ABE6BC8C3C | PowerShell Version: 5.1+ | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:10](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-AD6BE240F7 | Source Validation: Validate source reliability | INTEL | Partial | Missing | [_pages/intelligence.md:98](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-B0AF7A66B6 | sigint: Signals intelligence findings | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:212](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-B1DC10D120 | IOC Tracking: Track IOC usage | INTEL | Partial | Missing | [_pages/intelligence.md:135](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-B20F4DD32D | Documentation: Document intelligence products | INTEL | Partial | Missing | [_pages/intelligence.md:106](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-B2DC8B0684 | Social Media Intelligence: Twitter, LinkedIn, Facebook, Instagram analysis | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:13](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-B34761FBFD | Reverse Engineering Coverage: 95%+ coverage of reverse engineering techniques | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:371](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-B3DB3DB9B2 | Mapping Intelligence: Geographic threat mapping | INTEL | Partial | Missing | [_pages/intelligence.md:37](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-B42CD5B14C | AttackCampaign: Campaign tracking and analysis | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:19](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-B432D8D4A3 | Threat Detection: ML-based threat detection | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:197](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-B4436E8CEB | MITRE_ATTACK_INTEGRATION.md: 10,026 bytes | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:72](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-B56ED07A76 | Threat Assessment: 4-level threat level system | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:90](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-B5C43A013A | Cyber Threat Intelligence: Cyber threat analysis | INTEL | Partial | Missing | [_pages/intelligence.md:63](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-B672E46954 | finint: Financial intelligence findings | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:216](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-B69D364D70 | procedure: Specific attack procedures | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:242](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-B71B5E3029 | CYBINT: Cyber Intelligence and threat analysis | INTEL | Partial | Missing | [_pages/release-log.md:179](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-INTEL-B7BD12C7A7 | campaign: Attack campaign analysis | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:243](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-B8E478F685 | IOC Sharing: Share IOCs with partners | INTEL | Partial | Missing | [_pages/intelligence.md:134](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-BB5ECAE1D3 | HUMINT | INTEL | Partial | Missing | [docs/v4/SPECIFICATION.md:358](SPECIFICATION.md) |
| TB4-INTEL-BC8FE93496 | Reconnaissance Categories: reconnaissance, target_analysis, infrastructure_mapping, vulnerability_assessment, threat_hunting, incident_response | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:55](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-BE25451334 | SIGINT: Signals Intelligence and communications analysis | INTEL | Partial | Missing | [_pages/release-log.md:174](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-INTEL-BE36F3D381 | Multi-Source Intelligence: Support for 8 intelligence types | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:88](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-BEC626D3AB | humint: Human intelligence findings | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:211](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-BF081DCA11 | mapping: Network and system mapping | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:224](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-BF17E12604 | Social Engineering: Social engineering assessment and analysis | INTEL | Partial | Missing | [_pages/intelligence.md:22](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-BF1ADC38DF | Quality Control: Maintain high quality standards | INTEL | Partial | Missing | [_pages/intelligence.md:161](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-C2BD1F6E0E | cybint: Cyber intelligence findings | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:217](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-C3526C3B06 | Actor Identification: Identify threat actors | INTEL | Partial | Missing | [_pages/intelligence.md:118](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-C4C18D2CB9 | Threat Intelligence Integration: Add threat intelligence integration | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:349](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-C63A532574 | OSINT | INTEL | Partial | Missing | [docs/v4/SPECIFICATION.md:357](SPECIFICATION.md) |
| TB4-INTEL-C6DFAA2C58 | diamond: Diamond model analysis | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:247](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-C72918C141 | Analytical Rigor: Apply rigorous analytical methods | INTEL | Partial | Missing | [_pages/intelligence.md:164](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-C86C8CEE1F | Intelligence Feed: Real-time intelligence feed | INTEL | Partial | Missing | [_pages/intelligence.md:152](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-CAC42D58D3 | Insider Threats: Internal threat detection and analysis | INTEL | Partial | Missing | [_pages/intelligence.md:23](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-D04E5CF236 | Impact Assessment: Assess campaign impact | INTEL | Partial | Missing | [_pages/intelligence.md:128](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-D07CA7F9EB | Data Processing: Process raw intelligence data | INTEL | Partial | Missing | [_pages/intelligence.md:102](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-D1F8CCBDEC | GEOINT: Geospatial Intelligence and location-based analysis | INTEL | Partial | Missing | [_pages/release-log.md:175](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-INTEL-D3B16E9B7B | [x] Intelligence gathering frameworks (OSINT, HUMINT, SIGINT, etc.) | INTEL | Partial | Missing | [README.md:682](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-INTEL-D5712674AB | System Analysis: Technical system evaluation | INTEL | Partial | Missing | [_pages/intelligence.md:50](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-D58399EEC5 | Continuous Learning: Continuously improve analysis | INTEL | Partial | Missing | [_pages/intelligence.md:168](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-D5BB3E0DDB | Deploy Enhanced Schema: Update database schema with new intelligence tables | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:223](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-D5BE55B1EB | Audience Targeting: Target appropriate audiences | INTEL | Partial | Missing | [_pages/intelligence.md:171](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-D5DFFA2137 | Public Records: Access public databases and records | INTEL | Partial | Missing | [_pages/intelligence.md:15](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-D628F3C20B | IndicatorOfCompromise: IOC management and tracking | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:20](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-D78E73E922 | Test Framework: Custom PowerShell validation script | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:11](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-D87EE2B8C0 | Cyber Forensics: Digital forensics analysis | INTEL | Partial | Missing | [_pages/intelligence.md:67](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-DA3F25774C | Behavioral Analysis: User behavior patterns, security awareness assessment | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:24](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-DB583CB593 | Security: Maintain appropriate security | INTEL | Partial | Missing | [_pages/intelligence.md:174](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-DB7E957D03 | osint: Open source intelligence findings | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:210](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-DBD7EB40B0 | MASINT: Measurement and Signature Intelligence | INTEL | Partial | Missing | [_pages/release-log.md:176](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-INTEL-DBE6B88147 | hardware: Hardware analysis results | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:234](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-DCCE516246 | Hardware Analysis: Chip analysis, side-channel attacks, hardware vulnerabilities | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:39](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-DED46B8F5B | Digital Forensics: File system analysis, memory dumps, log analysis | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:32](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-DF2DBBA58F | Satellite Imagery: Satellite image analysis | INTEL | Partial | Missing | [_pages/intelligence.md:35](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-DFFA8B1E53 | GEOINT (Geospatial Intelligence) | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:28](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-E04B3436B5 | Technical Forums: Monitor security forums and communities | INTEL | Partial | Missing | [_pages/intelligence.md:17](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-E09AA80FD7 | Network Intelligence: Network security analysis | INTEL | Partial | Missing | [_pages/intelligence.md:65](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-E1DADAF047 | Exploit Development: Technical exploit creation | INTEL | Partial | Missing | [_pages/intelligence.md:52](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-E1E0D109DD | Technical Signatures: Technical characteristic analysis | INTEL | Partial | Missing | [_pages/intelligence.md:42](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-E1F541C4E1 | Database: SQLite (schema validation only - CGO not available) | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:12](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-E28FF1A90A | attribution: Attribution relationships | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:258](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-E3084FE0A2 | Communication Intelligence: Email headers, metadata analysis | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:30](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-E33DC78849 | Timeliness: Ensure timely dissemination | INTEL | Partial | Missing | [_pages/intelligence.md:172](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-E55F126BCB | OSINT (Open Source Intelligence) | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:25](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-E609220AEB | CYBINT | INTEL | Partial | Missing | [docs/v4/SPECIFICATION.md:364](SPECIFICATION.md) |
| TB4-INTEL-E65E9182AD | Enhanced Relationships: Add intelligence-specific relationship types | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:344](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-E6EA01AF47 | Location Tracking: Asset and threat location tracking | INTEL | Partial | Missing | [_pages/intelligence.md:38](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-E736848DF9 | IOC Collection: Collect indicators of compromise | INTEL | Partial | Missing | [_pages/intelligence.md:132](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-E74D070688 | OSINT researchers | INTEL | Partial | Missing | [docs/v4/SPECIFICATION.md:14](SPECIFICATION.md) |
| TB4-INTEL-E7C8546C92 | OSINT capabilities | INTEL | Partial | Missing | [_pages/contributing.md:115](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-INTEL-E815B29D12 | Memory Management: Enhanced memory system | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:210](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-E82D10FCBA | Intelligence Categories: OSINT, HUMINT, SIGINT, GEOINT, MASINT, TECHINT, FININT, CYBINT | INTEL | Partial | Missing | [_pages/advanced-features.md:15](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-INTEL-EAED31AC09 | Intelligence & Reconnaissance | INTEL | Partial | Missing | [_pages/intelligence.md:7](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-ECA3FC6612 | Competitive Intelligence: Business intelligence gathering | INTEL | Partial | Missing | [_pages/intelligence.md:24](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-EF2C28F8B4 | firmware: Firmware analysis results | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:232](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-F0ECD6FD0C | Analytical Reports: Deep analytical reports | INTEL | Partial | Missing | [_pages/intelligence.md:144](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-F0ED73E19E | Feedback: Collect and incorporate feedback | INTEL | Partial | Missing | [_pages/intelligence.md:113](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-F15733E0AA | IOC Analysis: Analyze IOC patterns | INTEL | Partial | Missing | [_pages/intelligence.md:136](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-F3425771B9 | 20+ New Indexes: Optimized for intelligence queries | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:139](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-F3AAB16F5F | Tool Analysis: Security tool evaluation | INTEL | Partial | Missing | [_pages/intelligence.md:53](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-F6391E0C81 | Search Functionality: Intelligence search capabilities | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:211](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-F6B6F4537F | Campaign Analysis: Attack campaign analysis | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:294](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-F7D92566F2 | Test Summary | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:3](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-FA5A3CB6B9 | Material Analysis: Physical material analysis | INTEL | Partial | Missing | [_pages/intelligence.md:45](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-FAEAA4752F | Filter Analytics: Filter usage analytics | INTEL | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:317](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-INTEL-FC9A70B056 | patterns: Security pattern storage | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:130](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-INTEL-FCB4B65FC0 | TECHINT: Technical Intelligence and technology assessment | INTEL | Partial | Missing | [_pages/release-log.md:177](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-INTEL-FCDCD0E9F4 | Bias Awareness: Be aware of analytical biases | INTEL | Partial | Missing | [_pages/intelligence.md:165](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-INTEL-FEBD7D24FF | Structure Validation: Proper markdown formatting | INTEL | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:217](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-MCP-0076A33902 | get_related_memories - Find related memories | MCP | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:96](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-MCP-0232B7FB2D | All 40 MCP tools tested and working | MCP | Partial | Missing | [test_scenarios/code_review_test.md:151](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/code_review_test.md) |
| TB4-MCP-02889ED89D | task_type (string): Type of security task | MCP | Partial | Missing | [_pages/api-reference.md:21](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-MCP-0ED2DE663B | Tool Execution: ✅ PASSED | MCP | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:17](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-MCP-0EE6508106 | create_context_snapshot - Capture context state | MCP | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:102](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-MCP-10B6F5B91E | [ ] All 40 MCP tools functional | MCP | Partial | Missing | [test_scenarios/quick_test_guide.md:114](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/quick_test_guide.md) |
| TB4-MCP-119BAE953D | classification (string, optional): Security classification level | MCP | Partial | Missing | [_pages/api-reference.md:23](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-MCP-13F54FBDFF | 40+ Tools: Complete MCP tool set for all memory operations | MCP | Partial | Missing | [_pages/release-log.md:44](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-MCP-1675F7AA08 | 🔗 MCP Protocol: Seamless integration with AI assistants and LLMs | MCP | Partial | Missing | [index.md:44](https://rainmana.github.io/tinybrain/) |
| TB4-MCP-17A6AA7401 | source (string, optional): Information source | MCP | Partial | Missing | [_pages/api-reference.md:90](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-MCP-185F70385F | get_context_snapshot - Retrieve snapshots | MCP | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:103](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-MCP-18D514D70A | relationship_type (string, optional): Filter by relationship type | MCP | Partial | Missing | [_pages/api-reference.md:188](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-MCP-1BF3AEFBC5 | memory_id (string): Memory entry identifier | MCP | Partial | Missing | [_pages/api-reference.md:145](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-MCP-1E8FB192B9 | Response Format: Consistent response format across all endpoints | MCP | Partial | Missing | [_pages/release-log.md:47](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-MCP-1F43EAC8FF | target_entry_id (string): Target memory entry ID | MCP | Partial | Missing | [_pages/api-reference.md:164](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-MCP-212FE3BC67 | list_context_snapshots - List all snapshots | MCP | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:104](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-MCP-2501901972 | Response: Protocol version 2024-11-05, server info returned correctly | MCP | Partial | Missing | [TEST_RESULTS.md:13](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-MCP-26F54F5A91 | Relationship Management: Create and manage memory relationships | MCP | Partial | Missing | [_pages/release-log.md:214](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-MCP-27547533D2 | MCP protocol: stdio (JSON-RPC 2.0) | MCP | Partial | Missing | [README.md:600](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-MCP-2DC5B2B690 | MCP over stdio: JSON-RPC 2.0 for AI assistant integration (run tinybrain with no args) | MCP | Partial | Missing | [_pages/getting-started.md:38](https://rainmana.github.io/tinybrain/getting-started/) |
| TB4-MCP-2E3FBF5B7F | Session Management: Create, update, and manage security assessment sessions | MCP | Partial | Missing | [_pages/ai-integration.md:21](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-MCP-31CF593740 | store_memory - Store security findings | MCP | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:93](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-MCP-31DFB4F007 | intelligence_type (string, optional): Intelligence type | MCP | Partial | Missing | [_pages/api-reference.md:91](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-MCP-332697222F | threat_level (string, optional): Threat level | MCP | Partial | Missing | [_pages/api-reference.md:92](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-MCP-37C9F6C19E | limit (integer, optional): Maximum number of sessions to return | MCP | Partial | Missing | [_pages/api-reference.md:63](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-MCP-395E1EE045 | Tool discovery for core memory/session/search/relationship/context/task/export tools. | MCP | Partial | Missing | [docs/TESTING.md:17](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/TESTING.md) |
| TB4-MCP-4104615E6A | description (string, optional): Relationship description | MCP | Partial | Missing | [_pages/api-reference.md:167](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-MCP-4CF970001E | MCP Protocol: LLM integration standard | MCP | Partial | Missing | [_pages/release-log.md:227](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-MCP-50C0175CFB | Memory Operations: Store, retrieve, search, and manage security memories | MCP | Partial | Missing | [_pages/release-log.md:213](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-MCP-541C7841CC | System Monitoring: Health checks and diagnostics | MCP | Partial | Missing | [_pages/release-log.md:220](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-MCP-552BFFCDAF | intelligence_type (string, optional): Intelligence gathering type | MCP | Partial | Missing | [_pages/api-reference.md:22](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-MCP-575A425461 | confidence (float, optional): Confidence level (0.0-1.0) | MCP | Partial | Missing | [_pages/api-reference.md:88](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-MCP-57696C991D | Enhance MCP Tools: Add new MCP tools for intelligence operations | MCP | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:226](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-MCP-59C920051F | get_memory - Retrieve specific memory entries | MCP | Partial | Missing | [TEST_RESULTS.md:22](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-MCP-5C798F442A | JSON-RPC protocol fully implemented | MCP | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:140](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-MCP-5E50AAE25B | health_check - System health verification | MCP | Partial | Missing | [TEST_RESULTS.md:29](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-MCP-62709F0414 | get_session - Retrieve session by ID | MCP | Partial | Missing | [TEST_RESULTS.md:20](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-MCP-6BCC0C63D6 | relationship_type (string): Type of relationship | MCP | Partial | Missing | [_pages/api-reference.md:165](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-MCP-6C1E70C99C | category (string, optional): Filter by category | MCP | Partial | Missing | [_pages/api-reference.md:123](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-MCP-6D77890168 | category (string): Memory category | MCP | Partial | Missing | [_pages/api-reference.md:86](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-MCP-6DD875516D | store_memory - Store security findings and information | MCP | Partial | Missing | [TEST_RESULTS.md:21](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-MCP-6E7304374D | strength (float, optional): Relationship strength (0.0-1.0) | MCP | Partial | Missing | [_pages/api-reference.md:166](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-MCP-79CC53A701 | MCP Protocol Compliance: Full JSON-RPC 2.0 support | MCP | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:122](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-MCP-7D6368E8E4 | title (string): Memory entry title | MCP | Partial | Missing | [_pages/api-reference.md:84](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-MCP-7D72CECDAD | content (string): Memory entry content | MCP | Partial | Missing | [_pages/api-reference.md:85](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-MCP-7E4899C2D3 | Executable MCP user-flow tests: black-box tests that build the TinyBrain server binary, launch it as a subprocess, communicate over stdio JSON-RPC, and validate the workflow through public MCP tools only. | MCP | Partial | Missing | [docs/TESTING.md:9](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/TESTING.md) |
| TB4-MCP-812CF77183 | health_check - Database health monitoring | MCP | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:114](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-MCP-82CDDB5CD1 | search_memories - Advanced search capabilities | MCP | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:95](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-MCP-84C34C7CE9 | Initialize Connection: ✅ PASSED | MCP | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:15](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-MCP-858070B77C | name (string): Session name | MCP | Partial | Missing | [_pages/api-reference.md:19](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-MCP-866FBEA3B6 | name (string): Snapshot name | MCP | Partial | Missing | [_pages/api-reference.md:210](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-MCP-86CD19EB63 | MCP JSON-RPC over stdio with initialize, tools/list, and tools/call. | MCP | Partial | Missing | [docs/IMPLEMENTATION_PARITY.md:9](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/IMPLEMENTATION_PARITY.md) |
| TB4-MCP-86DF30963D | get_database_stats - Comprehensive statistics | MCP | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:115](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-MCP-8DBC59DE31 | tags (array, optional): List of tags | MCP | Partial | Missing | [_pages/api-reference.md:89](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-MCP-91DBB9FDC5 | snapshot_id (string): Snapshot identifier | MCP | Partial | Missing | [_pages/api-reference.md:231](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-MCP-9473C82847 | ✅ MCP protocol compliance | MCP | Partial | Missing | [_docs/ADVANCED_FEATURES.md:148](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-MCP-957727E00D | create_relationship - Link related memories | MCP | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:99](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-MCP-964DB583F5 | context_data (string): JSON-encoded context data | MCP | Partial | Missing | [_pages/api-reference.md:212](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-MCP-9AF0FB70B5 | get_related_memories - Find related entries | MCP | Partial | Missing | [TEST_RESULTS.md:25](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-MCP-A0013CD28D | session_id (string): Session identifier | MCP | Partial | Missing | [_pages/api-reference.md:45](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-MCP-A18994B34B | Result: Successfully returned 12 tools with complete schemas | MCP | Partial | Missing | [TEST_RESULTS.md:17](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-MCP-A416E7695F | MCP Tools ✅ | MCP | Partial | Missing | [_pages/release-log.md:73](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-MCP-A4ECCA3F33 | In-process MCP user-flow tests: JSON-RPC-shaped calls against the registered MCP server to verify documented aliases and core tool behavior without process startup noise. | MCP | Partial | Missing | [docs/TESTING.md:8](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/TESTING.md) |
| TB4-MCP-A768CE7645 | limit (integer, optional): Maximum number of results | MCP | Partial | Missing | [_pages/api-reference.md:125](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-MCP-ACCB78A441 | Executable MCP user-flow tests build and launch the real server binary, drive stdio JSON-RPC, validate core tool behavior, restart the server, and verify persisted state from the same SQLite database. | MCP | Partial | Missing | [docs/IMPLEMENTATION_PARITY.md:53](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/IMPLEMENTATION_PARITY.md) |
| TB4-MCP-AE7E27C56C | 40 MCP Tools: Complete API for all memory management operations | MCP | Partial | Missing | [_pages/release-log.md:211](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-MCP-AFD08BBFE7 | search_memories - Search with multiple strategies | MCP | Partial | Missing | [TEST_RESULTS.md:23](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-MCP-B08649A6BB | Stdio transport | MCP | Partial | Missing | [docs/v4/SPECIFICATION.md:527](SPECIFICATION.md) |
| TB4-MCP-B09F6EDA59 | source_entry_id (string): Source memory entry ID | MCP | Partial | Missing | [_pages/api-reference.md:163](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-MCP-B1ED50C754 | Request Validation: Comprehensive parameter validation | MCP | Partial | Missing | [_pages/release-log.md:46](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-MCP-B3A471C0D8 | list_sessions - List all sessions | MCP | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:90](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-MCP-B4B7022EB4 | MCP protocol | MCP | Partial | Missing | [_pages/contributing.md:136](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-MCP-B54EF20C8E | Test: Initialize MCP server | MCP | Partial | Missing | [TEST_RESULTS.md:11](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-MCP-B624611047 | get_memory - Retrieve specific memories | MCP | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:94](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-MCP-BA4E57FA47 | query (string): Search query | MCP | Partial | Missing | [_pages/api-reference.md:121](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-MCP-BC4A45D4E9 | Test: List available tools | MCP | Partial | Missing | [TEST_RESULTS.md:16](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-MCP-BC57F35B76 | get_database_stats - Database health and statistics | MCP | Partial | Missing | [TEST_RESULTS.md:28](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-MCP-C047817B10 | mitre_technique (string, optional): MITRE ATT&CK technique | MCP | Partial | Missing | [_pages/api-reference.md:94](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-MCP-C7A8BA8FFA | priority (integer, optional): Priority level (0-10) | MCP | Partial | Missing | [_pages/api-reference.md:87](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-MCP-C962643E58 | status (string, optional): Filter by session status | MCP | Partial | Missing | [_pages/api-reference.md:62](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-MCP-CB9DFF3C22 | MCP Protocol - LLM integration standard with 40+ tools | MCP | Partial | Missing | [index.md:127](https://rainmana.github.io/tinybrain/) |
| TB4-MCP-CBDB8B6980 | session_id (string, optional): Filter by session | MCP | Partial | Missing | [_pages/api-reference.md:122](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-MCP-CF96AF79A5 | description (string, optional): Snapshot description | MCP | Partial | Missing | [_pages/api-reference.md:211](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-MCP-D4C71C7766 | Error Handling: Proper error responses for invalid requests | MCP | Partial | Missing | [_pages/release-log.md:45](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-MCP-D58EE2D6F3 | MCP over stdio: JSON-RPC 2.0; works with Claude Desktop, Cursor, Cline, and any MCP client | MCP | Partial | Missing | [README.md:306](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-MCP-D606D2372A | create_session - Create security-focused sessions | MCP | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:88](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-MCP-D60B8D087C | mitre_tactic (string, optional): MITRE ATT&CK tactic | MCP | Partial | Missing | [_pages/api-reference.md:93](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-MCP-D7378EB57F | get_session - Retrieve session details | MCP | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:89](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-MCP-D8942297B8 | Tools Available: | MCP | Partial | Missing | [TEST_RESULTS.md:18](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-MCP-DA2713FAD3 | 50+ MCP Tools: Complete API for all memory management operations | MCP | Partial | Missing | [README.md:96](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-MCP-E7CCAD3D13 | List Tools: ✅ PASSED (19 tools available) | MCP | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:16](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-MCP-EC00D62E12 | Relationship Mapping: Create and manage relationships between findings | MCP | Partial | Missing | [_pages/ai-integration.md:23](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-MCP-EE7953008C | Memory Operations: Store, retrieve, and search security intelligence | MCP | Partial | Missing | [_pages/ai-integration.md:22](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-MCP-F83B4401D4 | All MCP tools properly registered | MCP | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:139](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-MCP-FA018B4725 | Result: Successfully initialized with proper JSON-RPC response | MCP | Partial | Missing | [TEST_RESULTS.md:12](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-MCP-FB51887255 | MCP Protocol - LLM integration standard with 50+ tools over stdio (JSON-RPC 2.0) | MCP | Partial | Missing | [README.md:518](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-MCP-FC8F3143A9 | threat_level (string, optional): Threat level assessment | MCP | Partial | Missing | [_pages/api-reference.md:24](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-MCP-FDBA594927 | Validation that all 40 MCP tools work correctly in real-world scenarios | MCP | Partial | Missing | [test_scenarios/code_review_test.md:205](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/code_review_test.md) |
| TB4-MCP-FE8CA206F8 | API Reference: Complete MCP tools documentation | MCP | Partial | Missing | [_pages/release-log.md:67](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-MCP-FF6AAD918E | description (string, optional): Session description | MCP | Partial | Missing | [_pages/api-reference.md:20](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-MCP-FFB9546DBD | Session Management: Create, manage, and track security assessment sessions | MCP | Partial | Missing | [_pages/release-log.md:212](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-MCP-FFC3C3EB4D | task_type (string, optional): Filter by task type | MCP | Partial | Missing | [_pages/api-reference.md:61](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-MEM-0052E324FB | sanctions_intelligence: Sanctions and compliance intelligence | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:160](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-009DF8D1D3 | Align with operational requirements | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:290](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-023F32FFD3 | get_memory_stats - Get comprehensive memory statistics | MEM | Partial | Missing | [README.md:111](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-MEM-02DE288A6A | Support advanced search and filtering | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:303](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-03FA505A6A | Reconnaissance Categories: Target analysis, infrastructure mapping, vulnerability assessment | MEM | Partial | Missing | [_pages/advanced-features.md:16](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-MEM-0425DD93A2 | Store Memory | MEM | Partial | Missing | [README.md:432](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-MEM-048D954508 | get_related_memories - Get related memories | MEM | Partial | Missing | [README.md:123](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-MEM-05F1961D80 | cross_border: Cross-border operations | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:244](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-06AA5AFB6E | public: Publicly available information | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:173](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-0838960CB6 | intelligence_report: Structured intelligence reports | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:65](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-08CAA1CB1C | Preserve original evidence and observables independently of their interpretations. | MEM | Partial | Missing | [docs/v4/SPECIFICATION.md:66](SPECIFICATION.md) |
| TB4-MEM-0913F8AAAE | Ensure compatibility with existing tools | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:298](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-09883E9FC1 | international: International operations | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:258](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-09E2343FCA | finding - Security findings | MEM | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:160](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-MEM-0AFCD2545E | code_analysis: Source code analysis and review | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:35](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-0B4CD0F0E0 | intelligence: General intelligence findings and analysis | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:12](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-0B8B27E985 | radar_signals: Radar and electronic warfare | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:125](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-0BFDB4AB5F | Memory safety | MEM | Partial | Missing | [docs/v4/SPECIFICATION.md:127](SPECIFICATION.md) |
| TB4-MEM-0CA5AB44D3 | threat_briefing: Threat intelligence briefings | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:66](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-0CAB97DCFD | network_capture: Network traffic captures | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:76](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-0CABCA0234 | txt: Plain text documents | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:92](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-0D5A96EEE1 | Context-Aware Storage: Automatically categorizes and prioritizes information | MEM | Partial | Missing | [_pages/release-log.md:205](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-MEM-0DE89C88DD | store_memory - Store new memory entries | MEM | Partial | Missing | [README.md:104](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-MEM-0E3AFDB240 | increased_vigilance: Increased vigilance required | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:212](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-184A9E9344 | ioc: Indicators of Compromise | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:41](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-1AAABA7B0A | Define the geographic scope of operations | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:287](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-1B80043E43 | memory_summary - Generated memory summary | MEM | Partial | Missing | [_docs/ADVANCED_FEATURES.md:95](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-MEM-1C7D5EDBDC | Range: 7–8; Meaning: High: serious, likely exploitable or important | MEM | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:67](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-MEM-1CCEA1B2D9 | ttp: Tactics, Techniques, and Procedures | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:42](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-1E308549D6 | domestic: Domestic operations | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:250](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-1E369AD72E | routine: Routine security considerations | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:205](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-1E3D330EFA | Use media types for non-text content | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:272](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-1E5FF00170 | Capture — as findings appear, create_memory each one with a real category, | MEM | Partial | Missing | [skills/using-tinybrain/SKILL.md:42](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/SKILL.md) |
| TB4-MEM-202916AF02 | Realistic vulnerability findings with proper categorization | MEM | Partial | Missing | [test_scenarios/code_review_test.md:152](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/code_review_test.md) |
| TB4-MEM-205E0F2D8D | informational: Informational only | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:203](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-2431A2859E | Range: 0; Meaning: Negligible / placeholder | MEM | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:70](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-MEM-24BFF13EB8 | technique: Attack techniques and methods | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:49](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-24DF663FDF | worldwide: Worldwide operations | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:257](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-2505B5E3AE | commercial_intelligence: Commercial intelligence sources | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:112](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-257AD301B9 | chemical_signatures: Chemical and biological signatures | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:142](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-27CB2078B3 | Consider the reach and impact of threats | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:288](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-28D9FF821B | Vulnerabilities, findings, weaknesses, and mitigations | MEM | Partial | Missing | [docs/v4/SPECIFICATION.md:285](SPECIFICATION.md) |
| TB4-MEM-291CFFB9DC | Store reconnaissance findings | MEM | Partial | Missing | [examples/basic_usage.md:325](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) |
| TB4-MEM-2A67AF767E | nuclear_signatures: Nuclear and radiation signatures | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:141](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-2A8C42B47E | electromagnetic_signatures: Electromagnetic signatures | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:143](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-2BAF7E749F | create_memory is accepted as an alias for store_memory. | MEM | Partial | Missing | [docs/IMPLEMENTATION_PARITY.md:25](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/IMPLEMENTATION_PARITY.md) |
| TB4-MEM-2CD7825B27 | severe: Severe security concerns | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:224](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-2E925C414F | category: payload; Meaning: A concrete payload (input, shellcode, request) | MEM | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:40](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-MEM-2F1780BC29 | economic_intelligence: Economic and financial intelligence | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:159](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-2F20C28F9B | masint: Measurement and Signature Intelligence findings | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:17](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-2F3365CFCD | A complete security assessment with real findings | MEM | Partial | Missing | [test_scenarios/code_review_test.md:201](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/code_review_test.md) |
| TB4-MEM-2F48C96915 | Consider the collection method and source reliability | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:277](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-2F9D713D68 | satellite_signals: Satellite communications intelligence | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:127](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-32279345A5 | restricted: Restricted access information | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:181](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-32446154B9 | TINYBRAIN_DB_PATH: Path to the SQLite database (default: ~/.tinybrain/memory.db) | MEM | Partial | Missing | [README.md:589](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-MEM-356BDEACD2 | sensors_and_detection: Sensors and detection systems | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:152](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-368DC329A0 | threat_hunting: Proactive threat hunting activities | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:27](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-36DE33CDF3 | Priority: 9 (Critical) | MEM | Partial | Missing | [TEST_RESULTS.md:48](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-MEM-37D96C48A3 | state: State-level operations | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:240](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-37EF202407 | context: Contextual information and background | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:52](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-38958E2FF1 | reconnaissance: General reconnaissance activities | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:23](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-39513738E4 | electronic_signals: Electronic signals intelligence | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:124](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-39BF251459 | Don't inflate confidence on findings you haven't traced end-to-end. A hypothesis at 0.4 | MEM | Partial | Missing | [skills/tinybrain-code-review/SKILL.md:76](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-code-review/SKILL.md) |
| TB4-MEM-3AAABF3C35 | Store the flag and the path. When you get a flag, store it (category: "evidence", | MEM | Partial | Missing | [skills/tinybrain-ctf/SKILL.md:46](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-ctf/SKILL.md) |
| TB4-MEM-3AE613E6CA | global: Global operations | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:254](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-3C0233463F | tool: Security tools and utilities | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:50](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-3C72735DC6 | equipment_analysis: Equipment and hardware analysis | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:149](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-3E89B77557 | Overview | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:5](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-3F8B703E84 | evidence → supports → any attribution or assessment claim | MEM | Partial | Missing | [skills/tinybrain-threat-intel/SKILL.md:49](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-threat-intel/SKILL.md) |
| TB4-MEM-40371AE850 | acoustic_signatures: Acoustic and sound signatures | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:139](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-40BA8C7CC9 | infrastructure_mapping: Network and infrastructure mapping | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:25](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-42D212784A | binary_file: Binary files and executables | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:74](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-435D9591B0 | elevated: Elevated security concerns | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:210](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-437870C5A2 | Enable category hierarchies | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:309](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-44DCD3CBF8 | software_analysis: Software and system analysis | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:150](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-459B6A6A5E | category: finding; Meaning: A confirmed observation of interest | MEM | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:37](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-MEM-463B6B4B99 | malware_analysis: Malware and malicious code analysis | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:164](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-464411016C | 30+ Memory Categories: Comprehensive categorization for intelligence, reconnaissance, and analysis data | MEM | Partial | Missing | [_pages/release-log.md:203](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-MEM-465241218B | Extend rather than replace existing categories | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:296](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-4700784D38 | pattern: Security patterns and behaviors | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:43](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-48CF0A770F | geoint: Geospatial Intelligence findings | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:16](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-4A6C59AFF9 | [ ] Memory Compression: Automated archiving and compression | MEM | Partial | Missing | [_pages/release-log.md:241](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-MEM-4A75B6BA72 | behavioral_analysis: Behavioral analysis and pattern recognition | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:36](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-4A8B78AD79 | binary_ref: References to binary files | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:101](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-4BE5991AFA | significant: Significant security concerns | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:217](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-4D07BE2679 | vulnerability_research: Vulnerability research and exploit development | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:33](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-4DE8888E46 | attack_campaign: Attack campaign analysis and tracking | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:40](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-4E251B7205 | business_confidential: Business confidential information | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:184](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-50FA096E81 | interrogation: Interrogation and debriefing | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:116](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-51D606EA82 | xml: XML data and structured documents | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:83](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-5467DD3AF8 | situation_report: Situational awareness reports | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:67](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-5564CA809E | threat_landscape: Threat landscape analysis | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:69](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-567F3818DC | log_file: Log files and system logs | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:78](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-5724C09827 | cyber_threats: Cyber threat intelligence | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:163](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-574FC35C2F | recommendation: Recommendations and mitigation strategies | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:57](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-58C689D94E | [ ] Distributed Memory: Multi-node memory synchronization | MEM | Partial | Missing | [_pages/release-log.md:246](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-MEM-59120E5ABE | Use document types for human-readable content | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:271](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-592E9A3C0C | Memory Management | MEM | Partial | Missing | [_pages/advanced-features.md:9](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-MEM-59B15B1585 | Consider the primary purpose of the information | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:265](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-5C12461365 | communications_equipment: Communications and electronic equipment | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:151](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-5C9B9889E0 | ✅ Memory entries stored with proper categorization | MEM | Partial | Missing | [test_scenarios/quick_test_guide.md:81](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/quick_test_guide.md) |
| TB4-MEM-5CC4CA589B | cybint: Cyber Intelligence findings | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:20](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-5E119ADEA8 | Data Persistence: SQLite database at <dir>/memory.db (default ~/.tinybrain/memory.db) | MEM | Partial | Missing | [README.md:305](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-MEM-5EA320AC48 | metropolitan: Metropolitan area operations | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:236](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-5EC9033C24 | Source: Manual code review | MEM | Partial | Missing | [TEST_RESULTS.md:51](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-MEM-602FCE2D35 | cyber_signals: Cyber signals and network intelligence | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:126](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-614FE9FF67 | network_intelligence: Network and infrastructure intelligence | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:165](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-62A3586A9A | public_records: Public records and databases | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:109](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-64F845196A | Observations, artifacts, evidence, and acquisition events | MEM | Partial | Missing | [docs/v4/SPECIFICATION.md:279](SPECIFICATION.md) |
| TB4-MEM-65CC1D510C | threat_mitigation: Threat mitigation required | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:221](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-663668BCB3 | county: County-level operations | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:234](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-672F1C09AE | category: evidence; Meaning: Proof supporting a finding (request/response, screenshot, log) | MEM | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:46](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-MEM-673884CB0F | infiltration: Infiltration and undercover operations | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:118](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-67457B17DB | Choose the most specific category that applies | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:263](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-687921D5A8 | Range: 1–3; Meaning: Low: minor observation, context, or housekeeping | MEM | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:69](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-MEM-68E5B6DC09 | memory_entries - Core memory storage | MEM | Partial | Missing | [TEST_RESULTS.md:129](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-MEM-69DE118AB6 | debriefing: Source debriefing and assessment | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:120](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-6A679A410F | Priority: 7 (High) | MEM | Partial | Missing | [TEST_RESULTS.md:57](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-MEM-6A84B87F30 | cryptocurrency: Cryptocurrency and digital assets | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:157](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-6BC06F847B | Original observables and evidence retain their provenance. | MEM | Partial | Missing | [docs/v4/SPECIFICATION.md:852](SPECIFICATION.md) |
| TB4-MEM-6C12EFE8E2 | target_analysis: Target-specific analysis and profiling | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:24](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-6EC4ECC4E8 | category: technique; Meaning: A method or TTP (how something is done) | MEM | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:41](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-MEM-6FE241928B | homeland: Homeland security operations | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:251](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-7098A9DA1D | proprietary: Proprietary and confidential information | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:183](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-70B40A316B | video: Video recordings and captures | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:98](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-70BC915892 | Range: 4–6; Meaning: Medium: worth attention, not urgent | MEM | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:68](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-MEM-70D56C103C | vulnerability_intelligence: Vulnerability and exploit intelligence | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:166](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-70FE0D747D | banking_intelligence: Banking and financial institution intelligence | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:158](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-715A4B3595 | [ ] Plugin system for custom memory types | MEM | Partial | Missing | [README.md:691](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-MEM-717C60B36B | Path: /Users/alec/.tinybrain/memory.db | MEM | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:53](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-MEM-73FDCE511C | finint: Financial Intelligence findings | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:19](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-743E55015C | ID: 2edf91fd-d4a1-432b-be85-2ede2d51acd5 | MEM | Partial | Missing | [TEST_RESULTS.md:54](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-MEM-7453AA4BAD | Create: Store new intelligence findings and security data | MEM | Partial | Missing | [_pages/advanced-features.md:21](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-MEM-74663A0F84 | attribution_intelligence: Cyber attribution and threat actor intelligence | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:168](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-7469172BCF | Focus on high-priority information | MEM | Partial | Missing | [_docs/ADVANCED_FEATURES.md:136](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-MEM-74EF4A330F | immediate_attention: Immediate attention required | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:219](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-7622D244F4 | note: General notes and observations | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:58](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-76A10EB458 | commercial: Commercial and business intelligence | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:175](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-7731EAC81C | ID: 61d1e543-4469-43cf-ae80-cac654a2120b | MEM | Partial | Missing | [TEST_RESULTS.md:45](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-MEM-7787CF83CF | aerial_photography: Aerial photography and reconnaissance | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:132](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-791280F046 | financial_transactions: Financial transaction analysis | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:155](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-7A366CAC30 | evidence: Evidence and supporting data | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:56](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-7A567434CF | Range: 9–10; Meaning: Critical: exploitable now, or directly mission-relevant | MEM | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:66](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-MEM-7B74A6F32C | standard: Standard security measures | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:207](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-7C91712FEA | Range: 0.1–0.4; Meaning: Hunch / hypothesis, untested | MEM | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:84](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-MEM-7D94B7B342 | [ ] Memory compression and archiving | MEM | Partial | Missing | [README.md:688](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-MEM-7E1170E04C | Add intelligence-specific features | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:301](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-7EEBA186CE | Memory Operations ✅ | MEM | Partial | Missing | [_pages/release-log.md:75](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-MEM-7F32C61976 | terrain_analysis: Terrain and geographic analysis | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:135](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-7FC93FB595 | protective_measures: Protective measures necessary | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:220](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-7FD60EEEB7 | sigint: Signals Intelligence findings | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:15](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-7FE1F060E2 | [x] Enhanced memory categories | MEM | Partial | Missing | [README.md:685](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-MEM-805A868E7F | surveillance: Surveillance and observation | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:117](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-8297CBFEBC | satellite_imagery: Satellite imagery and analysis | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:131](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-84A4B1B8CA | markdown: Markdown documents and reports | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:89](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-85642A2420 | Select based on the source of information | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:275](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-8707001495 | infrared_signatures: Infrared and thermal signatures | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:144](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-87309AC9BD | enhanced_measures: Enhanced security measures | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:213](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-8A20ECFF69 | category: hypothesis; Meaning: An unverified idea worth testing (a TODO with a trail) | MEM | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:45](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-MEM-8A4D7127B0 | category: note; Meaning: A general note that doesn't fit elsewhere | MEM | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:48](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-MEM-8AE8FE6273 | image: Images and screenshots | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:97](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-8CC934C5A2 | multinational: Multinational operations | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:255](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-8CE328A90F | communications: Communications intelligence | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:123](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-8F9839A625 | Connect — when two memories relate (evidence supports a finding, one vuln enables | MEM | Partial | Missing | [skills/using-tinybrain/SKILL.md:44](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/SKILL.md) |
| TB4-MEM-90EC993FF3 | Enhanced Memory Categories for TinyBrain | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:1](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-911E00BB9D | federal: Federal-level operations | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:248](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-9122ED93B5 | Use structured types for machine-readable data | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:270](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-9326C1B0D1 | exploit: Exploit code and proof-of-concepts | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:47](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-942AA22F0E | [ ] Advanced Analytics: Memory usage insights and patterns | MEM | Partial | Missing | [_pages/release-log.md:240](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-MEM-9446C41C9C | Content Types: 20+ content types for various data formats | MEM | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:119](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-MEM-94528F01E0 | incident_intelligence: Cyber incident intelligence | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:167](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-94CDDEB103 | Tool: delete_memory; Required args: memory_id; Use: Delete one memory. | MEM | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:22](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-MEM-95296BC0F2 | maximum_protection: Maximum protection necessary | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:227](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-96565E3AC8 | baseline: Baseline security posture | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:206](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-96B3AF961D | radio_signals: Radio frequency intelligence | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:128](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-975A8E4DDA | payload: Malicious payloads and shellcode | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:48](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-982DA429FD | Allow for category evolution | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:310](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-99225CBE35 | Range: 0.7–0.9; Meaning: Strong evidence, not fully confirmed | MEM | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:82](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-MEM-99CADEC0CF | Tool: update_memory; Required args: memory_id; Use: Update fields: title, content, category, priority, confidence, tags, source. | MEM | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:21](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-MEM-9B4BF34659 | weapons_systems: Weapons and military systems | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:147](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-9C7E086510 | Enable correlation and analysis | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:304](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-9E1BCB5D55 | Use appropriate scope for the intelligence type | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:289](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-9E7D4FE6E7 | open_source: Open source intelligence | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:174](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-A1365133B5 | yaml: YAML configuration and data | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:82](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-A1CBA23CCB | malware_sample: Malware samples and analysis | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:73](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-A1FE4CA332 | money_laundering: Money laundering and financial crimes | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:156](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-A3A10572AB | Memory Operations: All memory operations working with real PocketBase data | MEM | Partial | Missing | [_pages/release-log.md:33](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-MEM-A474EFECD5 | [ ] Plugin System: Custom memory types and extensions | MEM | Partial | Missing | [_pages/release-log.md:237](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-MEM-A4A1176C9C | Confidence: 0.8 | MEM | Partial | Missing | [TEST_RESULTS.md:58](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-MEM-A516A78380 | magnetic_signatures: Magnetic field signatures | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:140](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-A517F8FA16 | Results: Successfully stored 2 memory entries | MEM | Partial | Missing | [TEST_RESULTS.md:42](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-MEM-A53BC8F223 | Memory Entries: 2 | MEM | Partial | Missing | [TEST_RESULTS.md:94](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-MEM-A53CA82AAF | get_memory - Retrieve memory by ID | MEM | Partial | Missing | [README.md:105](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-MEM-A54CA641C5 | Tool: get_detailed_memory_info; Required args: memory_id; Use: Memory plus access/debug metadata. | MEM | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:23](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-MEM-A645954EBD | osint: Open Source Intelligence findings | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:13](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-A65842CBC6 | district: District-level operations | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:237](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-A754A83737 | Match content type to the actual data format | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:269](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-A7621418B6 | source_report: Human source reports | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:115](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-A77074E512 | Consider the sensitivity and impact of information | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:284](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-A786DCF973 | Set threat levels based on risk assessment | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:283](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-A7E7101770 | category: context; Meaning: Background/environmental context | MEM | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:44](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-MEM-A8E94DA3E4 | regional: Regional operations | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:235](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-A9D796BDC6 | techint: Technical Intelligence findings | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:18](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-AA6F662B03 | government_reports: Government and official reports | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:111](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-AC6B6B9897 | Orient — before starting, check whether memory already exists for this work. | MEM | Partial | Missing | [skills/using-tinybrain/SKILL.md:36](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/SKILL.md) |
| TB4-MEM-ACCD293C36 | correlation: Correlations between findings and events | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:44](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-ADB39687F5 | Get Related Memories | MEM | Partial | Missing | [README.md:469](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-MEM-AE2DE9DD64 | Tagging | MEM | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:109](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-MEM-AEF88F0FAA | Align with organizational classification schemes | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:266](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-AF67C06F22 | url: URLs and web references | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:102](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-AF76FC884A | 5. Store Memory (MCP) | MEM | Partial | Missing | [_pages/getting-started.md:98](https://rainmana.github.io/tinybrain/getting-started/) |
| TB4-MEM-B072974CAB | Range: 0.9–1.0; Meaning: Verified / reproduced | MEM | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:81](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-MEM-B26296405F | category: recommendation; Meaning: A remediation or next-step recommendation | MEM | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:47](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-MEM-B26E991417 | Findings | MEM | Partial | Missing | [docs/v4/SPECIFICATION.md:250](SPECIFICATION.md) |
| TB4-MEM-B2F249B9B3 | Rust - Memory-safe system programming patterns | MEM | Partial | Missing | [README.md:191](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-MEM-B3B51AA3D5 | Source: Automated security scan | MEM | Partial | Missing | [TEST_RESULTS.md:60](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-MEM-B56228F468 | Confidence: 0.9 | MEM | Partial | Missing | [TEST_RESULTS.md:49](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-MEM-B706036958 | Align with intelligence community standards | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:278](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-B96A2FB4A4 | 30+ Memory Categories: Comprehensive categorization system | MEM | Partial | Missing | [_pages/advanced-features.md:14](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-MEM-B9E4D5ACCA | internal: Internal organizational information | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:180](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-BB08824CCD | Memory Entries: 15-25 (vulnerabilities, exploits, techniques, evidence) | MEM | Partial | Missing | [test_scenarios/code_review_test.md:144](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/code_review_test.md) |
| TB4-MEM-BC47E140E2 | national: National-level operations | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:249](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-BD74D81A44 | finding: Security findings and discoveries | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:59](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-BF7750138A | Evidence-linked findings | MEM | Partial | Missing | [docs/v4/SPECIFICATION.md:409](SPECIFICATION.md) |
| TB4-MEM-C0B0E65175 | category: vulnerability; Meaning: A specific weakness that could be exploited | MEM | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:38](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-MEM-C0E71E2507 | category: exploit; Meaning: A working exploit or exploitation method | MEM | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:39](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-MEM-C1756EF7B2 | Use multiple types when information comes from multiple sources | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:276](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-C2C28DC164 | vulnerability_assessment: Vulnerability discovery and assessment | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:26](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-C46319038C | Use multiple categories when appropriate | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:264](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-C47D77480F | transnational: Transnational operations | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:256](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-C48B86FC3F | moderate_risk: Moderate risk to operations | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:211](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-C516EB1E8C | recruitment: Source recruitment and development | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:119](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-C5F814773C | province: Province-level operations | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:241](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-C76B056AE6 | Provenance and attribution | MEM | Partial | Missing | [docs/v4/SPECIFICATION.md:316](SPECIFICATION.md) |
| TB4-MEM-C7F2F6EA08 | update_memory - Update existing memory entries | MEM | Partial | Missing | [README.md:107](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-MEM-C8E89F1DEA | Memory management | MEM | Partial | Missing | [_pages/contributing.md:108](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-MEM-C923839183 | sensitive: Sensitive but unclassified information | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:182](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-CC16F5DF80 | media: News and media information | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:177](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-CC28B0321C | memory_dump: Memory dumps and forensics | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:77](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-CD5B0BB31C | html: HTML documents and web content | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:93](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-CDAF276B67 | Range: 0.4–0.7; Meaning: Plausible, partial evidence | MEM | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:83](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-MEM-CDC10963FE | [ ] AI Integration: Advanced AI-powered memory analysis | MEM | Partial | Missing | [_pages/release-log.md:247](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-MEM-CDEA5A6696 | monitoring: Active monitoring required | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:214](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-D37DA0DBAC | Reduce context window usage | MEM | Partial | Missing | [_docs/ADVANCED_FEATURES.md:137](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-MEM-D3B065E653 | rtf: Rich text format documents | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:94](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-D3D81A25DE | multi_state: Multi-state operations | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:243](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-D4477EC42D | Capture evidence separately and link it. Store the proof — the exact sink, a PoC | MEM | Partial | Missing | [skills/tinybrain-code-review/SKILL.md:39](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-code-review/SKILL.md) |
| TB4-MEM-D4607A18A8 | academic_research: Academic and research publications | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:110](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-D4A7D3CF43 | territory: Territory-level operations | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:242](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-D5CAACF379 | geographic_data: Geographic and mapping data | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:133](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-D5E33EF298 | pdf: PDF documents and reports | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:90](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-D6074C7867 | confidence (0.0–1.0) — how sure you are. A verified, reproduced finding is ~0.95; an | MEM | Partial | Missing | [skills/using-tinybrain/SKILL.md:69](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/SKILL.md) |
| TB4-MEM-D7018EB7FC | audio: Audio recordings and captures | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:99](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-D7DACB821D | emergency_response: Emergency response required | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:226](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-D874A4E100 | Memory Management: Complete CRUD operations | MEM | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:124](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-MEM-DA50BD7311 | source_code: Source code and scripts | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:75](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-DB1527DE09 | Record findings as you read. Each issue is a create_memory with: | MEM | Partial | Missing | [skills/tinybrain-code-review/SKILL.md:29](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-code-review/SKILL.md) |
| TB4-MEM-DB6B6B711E | category: tool; Meaning: A tool used or worth using | MEM | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:42](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-MEM-DCB9DFC603 | social_media: Social media intelligence | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:107](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-DD24814324 | humint: Human Intelligence findings | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:14](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-DD94FADA17 | Data Persistence: everything persists in a SQLite database at ~/.tinybrain/memory.db | MEM | Partial | Missing | [_pages/getting-started.md:41](https://rainmana.github.io/tinybrain/getting-started/) |
| TB4-MEM-DEAD736D3D | json: JSON data and structured information | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:81](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-DF88018D18 | csv: CSV data and tabular information | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:84](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-E21EABB1AA | location_intelligence: Location-based intelligence | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:134](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-E23C60FA4F | threat_actor: Threat actor profiles and attribution | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:39](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-E2C3B3EBA0 | hypothesis: Research hypotheses and theories | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:55](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-E446460676 | Real-time Updates: Server-sent events for live memory updates | MEM | Partial | Missing | [_pages/release-log.md:19](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-MEM-E45FDF0922 | Support custom category definitions | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:308](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-E52E72D488 | Memory Entries: 10-15 (vulnerabilities, exploits, techniques) | MEM | Partial | Missing | [test_scenarios/quick_test_guide.md:74](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/quick_test_guide.md) |
| TB4-MEM-E5F7E05C13 | threat_elimination: Threat elimination required | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:228](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-E635C6727B | Memory Statistics ✅ | MEM | Partial | Missing | [_pages/release-log.md:78](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-MEM-E636DD14D7 | Memory hygiene: the controlled vocabularies | MEM | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:1](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-MEM-E712453ECA | Category: vulnerability | MEM | Partial | Missing | [TEST_RESULTS.md:47](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-MEM-E7C50B71C0 | vulnerability: Vulnerability information and details | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:60](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-E9EC8AFCE1 | reference: Reference materials and documentation | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:51](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-EB11843EA0 | academic: Academic and research information | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:176](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-EB2DEA4557 | minimal_risk: Minimal risk to operations | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:204](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-ECC791AF45 | high_risk: High risk to operations | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:218](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-EE68C9C1EB | critical_risk: Critical risk to operations | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:225](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-EF8F3894EC | docx: Word documents and reports | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:91](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-F02F73E4CC | technology_assessment: Technology and capability assessment | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:148](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-F088D08935 | intelligence_feed: Real-time intelligence feeds | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:70](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-F124240137 | 📊 Memory Management: 30+ memory categories for comprehensive security data organization | MEM | Partial | Missing | [index.md:43](https://rainmana.github.io/tinybrain/) |
| TB4-MEM-F19DDFC29B | Design for future category additions | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:307](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-F1D3D7AC0A | incident_response: Incident response and forensics | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:28](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-F4374B3467 | Memory entries with proper categorization | MEM | Partial | Missing | [TEST_RESULTS.md:137](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-MEM-F44D003A06 | stix: STIX threat intelligence data | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:85](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-F570E190CA | Test: Store security vulnerabilities | MEM | Partial | Missing | [TEST_RESULTS.md:41](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-MEM-F57D4E3D2D | 5 memory entries stored | MEM | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:56](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-MEM-F6941EEFE4 | Title: "SQL Injection Vulnerability in Login Form" | MEM | Partial | Missing | [TEST_RESULTS.md:46](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-MEM-F8859AC328 | city: City-level operations | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:233](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-F895731082 | news_media: News and media intelligence | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:108](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-F8FAF41986 | Use appropriate classification levels | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:282](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-F972A7FA0A | Store each vulnerability finding | MEM | Partial | Missing | [examples/basic_usage.md:318](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) |
| TB4-MEM-FA4E0F60E3 | Follow organizational classification guidelines | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:281](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-FB4ADFF06E | country: Country-level operations | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:247](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MEM-FC4AA2A652 | priority (0–10) — triage signal. Calibrate honestly: a critical, exploitable finding | MEM | Partial | Missing | [skills/using-tinybrain/SKILL.md:66](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/SKILL.md) |
| TB4-MEM-FC8086E4EE | evidence - Supporting evidence | MEM | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:168](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-MEM-FD3AA0907D | Maintain existing category definitions | MEM | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:295](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-MFA-04CB5D2FD7 | JWT Tokens | MFA | Missing | Missing | [_pages/api-reference.md:662](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-MFA-0AFE5A2C77 | Something You Have: Token, Smart Card, Mobile Device | MFA | Missing | Missing | [_pages/authorization.md:152](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-MFA-2EB78312AE | T1621: Multi-Factor Authentication Request Generation | MFA | Missing | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:176](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-MFA-39A911F5BC | Missing multi-factor authentication | MFA | Missing | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:233](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-MFA-69E9405D53 | Something You Do: Behavioral patterns | MFA | Missing | Missing | [_pages/authorization.md:155](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-MFA-96EEE04AE5 | Session Binding: Bind sessions to IP addresses | MFA | Missing | Missing | [_pages/authorization.md:194](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-MFA-AA2F0E504E | Somewhere You Are: Location-based authentication | MFA | Missing | Missing | [_pages/authorization.md:154](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-MFA-C37FE9E291 | MFA Implementation | MFA | Missing | Missing | [_pages/authorization.md:157](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-MFA-F62F85DE3F | Something You Are: Biometric (Fingerprint, Face, Voice) | MFA | Missing | Missing | [_pages/authorization.md:153](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-MFA-FC6DA45ADC | Something You Know: Password, PIN, Passphrase | MFA | Missing | Missing | [_pages/authorization.md:151](https://rainmana.github.io/tinybrain/authorization/) |
| TB4-NOTIFY-062A0B443A | Real-Time Notifications: Live alerts and notifications | NOTIFY | Partial | Missing | [_pages/release-log.md:219](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-NOTIFY-1B635BCB21 | Tool: check_high_priority_memories; Required args: session_id; Use: Surface high-priority items. | NOTIFY | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:96](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-NOTIFY-56229B6808 | mark_notification_read - Mark notifications as read | NOTIFY | Partial | Missing | [README.md:152](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-NOTIFY-56845088C0 | MCP notification handling: JSON-RPC notifications such as notifications/initialized are accepted silently, as expected by MCP clients during startup. | NOTIFY | Partial | Missing | [docs/IMPLEMENTATION_PARITY.md:10](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/IMPLEMENTATION_PARITY.md) |
| TB4-NOTIFY-592EFC468C | Batch memory operations, export/import, cleanup, diagnostics, local embeddings, similarity, duplicate checks, and notifications. | NOTIFY | Partial | Missing | [docs/IMPLEMENTATION_PARITY.md:17](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/IMPLEMENTATION_PARITY.md) |
| TB4-NOTIFY-5DD5FE4461 | Tool: get_memory_stats / get_database_stats / get_system_diagnostics; Required args: —; Use: Stats and health. | NOTIFY | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:98](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-NOTIFY-61ABCFD49B | High Priority Alerts: Notifications for high-priority memories (priority ≥8, confidence ≥0.8) | NOTIFY | Partial | Missing | [README.md:86](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-NOTIFY-738AC233AD | [ ] High-priority notifications triggered | NOTIFY | Partial | Missing | [test_scenarios/quick_test_guide.md:112](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/quick_test_guide.md) |
| TB4-NOTIFY-747ED8F81D | MCP startup compatibility tests verify that JSON-RPC notifications do not emit error responses during client initialization. | NOTIFY | Partial | Missing | [docs/IMPLEMENTATION_PARITY.md:52](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/IMPLEMENTATION_PARITY.md) |
| TB4-NOTIFY-877050AA22 | Notification System: Real-time alerts for high-priority memories | NOTIFY | Partial | Missing | [_pages/release-log.md:153](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-NOTIFY-88F478E88B | Tool: export_session_data / import_session_data; Required args: session_id / import_data; Use: Portability. | NOTIFY | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:100](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-NOTIFY-89643EADA7 | Tool: health_check; Required args: —; Use: Liveness/DB check. | NOTIFY | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:99](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-NOTIFY-8D124F3A3D | Cleanup Notifications: Notifications for automated cleanup operations | NOTIFY | Partial | Missing | [README.md:88](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-NOTIFY-928753C4BA | Memory Notifications: Real-time alerts for memory events and system activities | NOTIFY | Partial | Missing | [README.md:85](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-NOTIFY-B08206EDE5 | Tool: get_notifications; Required args: session_id; Use: Alerts (high-priority finds, duplicates, cleanups). | NOTIFY | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:94](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-NOTIFY-B3E7D47868 | check_high_priority_memories - Check for high-priority alerts | NOTIFY | Partial | Missing | [README.md:153](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-NOTIFY-B8F2D7A846 | check_duplicate_memories - Check for duplicate alerts | NOTIFY | Partial | Missing | [README.md:154](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-NOTIFY-BBB5DD10AE | Real-time Notifications: Alert on critical findings or task completions | NOTIFY | Partial | Missing | [_docs/ADVANCED_FEATURES.md:166](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-NOTIFY-C12DE1F656 | Tool: mark_notification_read; Required args: notification_id; Use: Dismiss a notification. | NOTIFY | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:95](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-NOTIFY-D39FF15850 | Notifications: 3-5 high-priority alerts | NOTIFY | Partial | Missing | [test_scenarios/code_review_test.md:147](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/code_review_test.md) |
| TB4-NOTIFY-D55DBE04E4 | get_notifications - Get notifications and alerts | NOTIFY | Partial | Missing | [README.md:151](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-NOTIFY-E19CB6D5E0 | Tool: check_duplicate_memories; Required args: session_id; Use: Surface likely duplicates. | NOTIFY | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:97](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-NOTIFY-EA229B04DD | MCP initialization and notifications/initialized handling. | NOTIFY | Partial | Missing | [docs/TESTING.md:16](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/TESTING.md) |
| TB4-NOTIFY-F143D70D4E | Notification Management: Mark notifications as read, filter by session, priority-based sorting | NOTIFY | Partial | Missing | [README.md:89](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-NOTIFY-F27A349B1A | Duplicate Detection: Alerts for potential duplicate memories with similarity scores | NOTIFY | Partial | Missing | [README.md:87](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-NOTIFY-F72297F9F4 | Notifications: 2-3 high-priority alerts | NOTIFY | Partial | Missing | [test_scenarios/quick_test_guide.md:77](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/quick_test_guide.md) |
| TB4-PERF-02082C6929 | Edge Computing: Edge computing support | PERF | Implemented but unverified | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:182](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-PERF-03C74BDE92 | Efficient Search: ~100 searches/second | PERF | Implemented but unverified | Missing | [_pages/advanced-features.md:106](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-PERF-0465B3B4DA | MCP Protocol: JSON-RPC 2.0 over stdio for AI assistant integration | PERF | Implemented but unverified | Missing | [README.md:72](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-PERF-073747E4CD | Vertical Scaling: Optimized for high-performance systems | PERF | Implemented but unverified | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:180](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-PERF-0960257011 | 1000 Intelligence Findings: 33.04ms | PERF | Implemented but unverified | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:80](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-PERF-0ADB909CBD | ACID Compliance: Full database transaction support | PERF | Implemented but unverified | Missing | [_pages/advanced-features.md:112](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-PERF-121F9D30AE | XSS Vulnerability in Search Function (0 accesses) | PERF | Implemented but unverified | Missing | [INTEGRATION_TEST_RESULTS.md:81](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-PERF-129A2CE47E | Go 1.24+ - High-performance backend | PERF | Implemented but unverified | Missing | [README.md:516](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-PERF-186768C988 | Use efficient algorithms | PERF | Implemented but unverified | Missing | [_pages/contributing.md:212](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-PERF-1B619F3064 | Analysis: Analyze pattern performance and effectiveness | PERF | Implemented but unverified | Missing | [_pages/security-patterns.md:214](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-PERF-1F2126151E | JSON-RPC responses properly formatted | PERF | Implemented but unverified | Missing | [TEST_RESULTS.md:152](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-PERF-1F9C81C56E | Monitoring: Monitor integration health and performance | PERF | Implemented but unverified | Missing | [_pages/ai-integration.md:334](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-PERF-221E3A301E | Minimize database queries | PERF | Implemented but unverified | Missing | [_pages/contributing.md:211](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-PERF-2650A987ED | Monitoring: Built-in performance monitoring | PERF | Implemented but unverified | Missing | [_pages/advanced-features.md:115](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-PERF-2B6B5BACA3 | Dataset import throughput | PERF | Implemented but unverified | Missing | [docs/v4/SPECIFICATION.md:768](SPECIFICATION.md) |
| TB4-PERF-2DEBD6EBF2 | Database size | PERF | Implemented but unverified | Missing | [docs/v4/SPECIFICATION.md:765](SPECIFICATION.md) |
| TB4-PERF-2E11FC6128 | Database Statistics | PERF | Implemented but unverified | Missing | [INTEGRATION_TEST_RESULTS.md:65](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-PERF-31786393A1 | Scalability: Designed for high-volume intelligence operations | PERF | Implemented but unverified | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:83](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-PERF-334D92FD8C | JSON Serialization: < 1ms per operation | PERF | Implemented but unverified | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:81](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-PERF-336616EBDD | Memory Management: | PERF | Implemented but unverified | Missing | [_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.md:211](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.html) |
| TB4-PERF-336A00E9F8 | Performance benchmarks | PERF | Implemented but unverified | Missing | [docs/v4/SPECIFICATION.md:726](SPECIFICATION.md) |
| TB4-PERF-3380043431 | Critical SQL Injection in Login Form (0 accesses) | PERF | Implemented but unverified | Missing | [INTEGRATION_TEST_RESULTS.md:80](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-PERF-352F8FAB92 | Go Backend: High-performance Go server | PERF | Implemented but unverified | Missing | [_pages/release-log.md:224](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-PERF-451B49632D | Graph traversal | PERF | Implemented but unverified | Missing | [docs/v4/SPECIFICATION.md:771](SPECIFICATION.md) |
| TB4-PERF-4A2861AFFF | Monitor memory usage | PERF | Implemented but unverified | Missing | [_pages/contributing.md:222](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-PERF-502DC04D06 | Low Latency: Sub-millisecond response times | PERF | Implemented but unverified | Missing | [_pages/advanced-features.md:107](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-PERF-55BB4CCC23 | Connection Pooling: Optimized for SQLite single-writer model | PERF | Implemented but unverified | Missing | [README.md:580](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-PERF-56E00A03F1 | Performance Tests | PERF | Implemented but unverified | Missing | [_pages/contributing.md:160](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-PERF-586F27D0EF | Weak Session Management (0 accesses) | PERF | Implemented but unverified | Missing | [INTEGRATION_TEST_RESULTS.md:78](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-PERF-59836D661F | Memory consumption | PERF | Implemented but unverified | Missing | [docs/v4/SPECIFICATION.md:764](SPECIFICATION.md) |
| TB4-PERF-59E6C44D9B | Concurrent Users: Supports multiple LLM interactions | PERF | Implemented but unverified | Missing | [_pages/release-log.md:126](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-PERF-5A1147C86E | Measure response times | PERF | Implemented but unverified | Missing | [_pages/contributing.md:224](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-PERF-5C1D1264EF | Memory Efficient: Optimized memory usage | PERF | Implemented but unverified | Missing | [_pages/advanced-features.md:109](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-PERF-61D2040CF5 | Relationship Queries: ~500 queries/second | PERF | Implemented but unverified | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:169](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-PERF-65E8481D87 | Search Operations: ~100 searches/second | PERF | Implemented but unverified | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:168](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-PERF-69A19E48DB | Cloud Ready: Cloud deployment capabilities | PERF | Implemented but unverified | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:181](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-PERF-69A564A3DC | All operations completed in < 1 second | PERF | Implemented but unverified | Missing | [TEST_RESULTS.md:150](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-PERF-6C03729359 | Impact: No functionality loss, search still works effectively | PERF | Implemented but unverified | Missing | [TEST_RESULTS.md:147](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-PERF-6D08D26DD3 | Memory Usage: ~50MB base | PERF | Implemented but unverified | Missing | [_pages/release-log.md:124](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-PERF-6E5571BA03 | Concurrent Access: Thread-safe operations for multiple LLM interactions | PERF | Implemented but unverified | Missing | [_pages/release-log.md:52](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-PERF-7129DE2852 | Intelligence Data: ~2MB per 10,000 intelligence findings | PERF | Implemented but unverified | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:174](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-PERF-725D197F2B | Transaction Safety: ACID compliance for data integrity | PERF | Implemented but unverified | Missing | [README.md:74](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-PERF-728909226F | Performance Tests: Load and stress testing | PERF | Implemented but unverified | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:212](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-PERF-73EDF55372 | Correlation Data: ~1MB per 1,000 correlations | PERF | Implemented but unverified | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:176](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-PERF-77B6C420CA | Track database performance | PERF | Implemented but unverified | Missing | [_pages/contributing.md:223](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-PERF-7A3CEC0C13 | Index Strategy: Comprehensive indexing for all query patterns | PERF | Implemented but unverified | Missing | [README.md:581](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-PERF-861EEF39D5 | Performance Optimization: Enhanced query performance | PERF | Implemented but unverified | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:140](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-PERF-8BACFE6A13 | Fast Operations: ~1000 entries/second creation | PERF | Implemented but unverified | Missing | [_pages/advanced-features.md:105](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-PERF-8DDC8AC538 | Performance: Optimized queries and indexing | PERF | Implemented but unverified | Missing | [_pages/release-log.md:161](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-PERF-8EAE962F0C | Monitor resource usage | PERF | Implemented but unverified | Missing | [_pages/contributing.md:214](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-PERF-91EAF108BE | Performance Analysis: Analyze code performance | PERF | Implemented but unverified | Missing | [_pages/reverse-engineering.md:107](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-PERF-945F7899BC | Stored XSS in User Comments (0 accesses) | PERF | Implemented but unverified | Missing | [INTEGRATION_TEST_RESULTS.md:79](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-PERF-97C97B2335 | Large-artifact storage | PERF | Implemented but unverified | Missing | [docs/v4/SPECIFICATION.md:774](SPECIFICATION.md) |
| TB4-PERF-9A0BFE3E04 | Synchronization overhead | PERF | Implemented but unverified | Missing | [docs/v4/SPECIFICATION.md:775](SPECIFICATION.md) |
| TB4-PERF-9E2E332397 | Performance: Optimized queries and indexes for fast retrieval | PERF | Implemented but unverified | Missing | [README.md:535](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-PERF-A3B997C6F4 | Single-record ingestion | PERF | Implemented but unverified | Missing | [docs/v4/SPECIFICATION.md:766](SPECIFICATION.md) |
| TB4-PERF-A7E4756EA6 | Zero Configuration: Works out of the box with minimal setup | PERF | Implemented but unverified | Missing | [README.md:76](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-PERF-AA085E8325 | Memory Operations: ~1000 entries/second | PERF | Implemented but unverified | Missing | [_pages/release-log.md:50](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-PERF-AFA78A5EBF | Database Queries: Optimized with proper indexing | PERF | Implemented but unverified | Missing | [_docs/ADVANCED_FEATURES.md:156](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-PERF-B20565E9AE | Startup latency | PERF | Implemented but unverified | Missing | [docs/v4/SPECIFICATION.md:763](SPECIFICATION.md) |
| TB4-PERF-B64705BA8E | Performance Optimized: System maintains high performance with new features | PERF | Implemented but unverified | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:246](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-PERF-BA2D45579B | Profile performance-critical code | PERF | Implemented but unverified | Missing | [_pages/contributing.md:213](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-PERF-BBD3DA5BCA | Profile CPU usage | PERF | Implemented but unverified | Missing | [_pages/contributing.md:225](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-PERF-C0A5E72D27 | Performance Testing | PERF | Implemented but unverified | Missing | [_pages/contributing.md:216](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-PERF-C1E80B97A2 | Error Handling: Comprehensive error handling and logging | PERF | Implemented but unverified | Missing | [_pages/advanced-features.md:114](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-PERF-C66DFD9168 | Database operations efficient | PERF | Implemented but unverified | Missing | [TEST_RESULTS.md:151](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-PERF-C6D7E0B720 | Scalable: Handles large datasets efficiently | PERF | Implemented but unverified | Missing | [_pages/advanced-features.md:108](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-PERF-C8A5F49EE7 | Scalable Architecture: Designed for enterprise-scale intelligence operations | PERF | Implemented but unverified | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:248](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-PERF-C9B2A74675 | Status: FTS5 not available in SQLite build | PERF | Implemented but unverified | Missing | [TEST_RESULTS.md:145](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-PERF-CC4ED706CB | Memory Usage: Efficient data structures | PERF | Implemented but unverified | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:82](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-PERF-CE30E5F1B6 | Performance: Ensure patterns don't impact performance | PERF | Implemented but unverified | Missing | [_pages/security-patterns.md:203](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-PERF-CF94A62646 | Horizontal Scaling: Designed for distributed deployment | PERF | Implemented but unverified | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:179](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-PERF-D1E191E7C5 | Concurrent access | PERF | Implemented but unverified | Missing | [docs/v4/SPECIFICATION.md:772](SPECIFICATION.md) |
| TB4-PERF-D58159387C | Pattern Storage: ~500KB per 1,000 patterns | PERF | Implemented but unverified | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:175](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-PERF-D7ED618D68 | Data Persistence: All data automatically persisted across restarts | PERF | Implemented but unverified | Missing | [_pages/release-log.md:53](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-PERF-D8892CB72E | Optimize for memory usage | PERF | Implemented but unverified | Missing | [_pages/contributing.md:210](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-PERF-D8DA7084A2 | Startup Time: ~2 seconds | PERF | Implemented but unverified | Missing | [_pages/release-log.md:123](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-PERF-D9058AC7FA | Go - High-performance backend | PERF | Implemented but unverified | Missing | [index.md:125](https://rainmana.github.io/tinybrain/) |
| TB4-PERF-D9F09788A6 | Caching: Access pattern tracking for intelligent caching | PERF | Implemented but unverified | Missing | [README.md:583](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-PERF-DB95A97031 | Health Checks: System health monitoring and alerts | PERF | Implemented but unverified | Missing | [_pages/advanced-features.md:116](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-PERF-DBFB616AA3 | Exact and full-text search | PERF | Implemented but unverified | Missing | [docs/v4/SPECIFICATION.md:769](SPECIFICATION.md) |
| TB4-PERF-DFF915E0B5 | Memory Entry Creation: ~1000 entries/second | PERF | Implemented but unverified | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:167](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-PERF-E22F9C7574 | Optimized Queries: Indexed searches and efficient relationship traversal | PERF | Implemented but unverified | Missing | [README.md:73](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-PERF-E37D729405 | Database Size: ~1MB per 10,000 memory entries | PERF | Implemented but unverified | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:173](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-PERF-E855019DF6 | Embedded SQLite Backend: Single binary with a pure-Go SQLite engine (no cgo) and FTS5 full-text search | PERF | Implemented but unverified | Missing | [README.md:69](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-PERF-E8DB6E0857 | Intelligence Analysis: ~100 analyses/second | PERF | Implemented but unverified | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:170](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-PERF-EC66D82D90 | SQL Injection Vulnerability in Login Form (1 access) | PERF | Implemented but unverified | Missing | [INTEGRATION_TEST_RESULTS.md:77](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-PERF-F8031A33FB | Fallback: Gracefully falls back to LIKE search | PERF | Implemented but unverified | Missing | [TEST_RESULTS.md:146](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-PERF-FFCB65820A | Performance metrics collection | PERF | Implemented but unverified | Missing | [OFFICIAL_DATA_SOURCES.md:126](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-PREDICT-003EED9EE6 | Regression: Predict continuous values | PREDICT | Missing | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:300](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-PREDICT-00CD00D1D2 | Pattern recognition | PREDICT | Missing | Missing | [MITRE_ATTACK_INTEGRATION.md:325](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-PREDICT-02E4086E7A | Hierarchical Learning: Use hierarchical learning | PREDICT | Missing | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:327](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-PREDICT-0302248620 | Intervention Analysis: Analyze interventions | PREDICT | Missing | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:223](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-PREDICT-0844386332 | Anomaly detection | PREDICT | Missing | Missing | [MITRE_ATTACK_INTEGRATION.md:326](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-PREDICT-0D63DF204B | Predictive Analytics: Implement predictive analysis features | PREDICT | Missing | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:361](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-PREDICT-14473E2E81 | Causal Correlation: Cause-and-effect analysis | PREDICT | Missing | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:287](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-PREDICT-1B0F93CFFD | Anomaly Detection: Detect anomalies | PREDICT | Missing | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:309](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-PREDICT-1CB4D5D61B | Transfer Learning: Use transfer learning | PREDICT | Missing | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:319](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-PREDICT-231256DE25 | Predictive Correlation: Predict future events based on patterns | PREDICT | Missing | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:25](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-PREDICT-2655326AF2 | Predictive Correlation: Predictive analysis | PREDICT | Missing | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:288](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-PREDICT-34F37F7D46 | Automated malware classification | PREDICT | Missing | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:394](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-PREDICT-3E86942393 | Predictive Analysis: Predict future threats and attacks | PREDICT | Missing | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:33](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-PREDICT-408FD3A420 | Behavior pattern recognition | PREDICT | Missing | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:395](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-PREDICT-4F8F175162 | Automated technique detection | PREDICT | Missing | Missing | [MITRE_ATTACK_INTEGRATION.md:324](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-PREDICT-59999E24FD | Classification: Classify patterns and insights | PREDICT | Missing | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:299](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-PREDICT-6162AA21CE | Policy Learning: Learn policies | PREDICT | Missing | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:323](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-PREDICT-64F3CECF5A | Pattern Recognition: Machine learning algorithms | PREDICT | Missing | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:194](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-PREDICT-686E63EBA4 | Predictive Analysis: Predictive modeling capabilities | PREDICT | Missing | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:198](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-PREDICT-7111EA758B | Clustering: Cluster similar patterns | PREDICT | Missing | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:307](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-PREDICT-7573054951 | Model Learning: Learn models | PREDICT | Missing | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:325](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-PREDICT-8092985C2F | Predictive Analysis: 75%+ accuracy in predictive analysis | PREDICT | Missing | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:383](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-PREDICT-81B96A76A4 | Value Learning: Learn values | PREDICT | Missing | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:324](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-PREDICT-88432DD50B | Co-Training: Use co-training | PREDICT | Missing | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:316](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-PREDICT-8849E7FF63 | Imitation Learning: Use imitation learning | PREDICT | Missing | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:328](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-PREDICT-8AFA0F77E0 | Association Rules: Find association rules | PREDICT | Missing | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:311](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-PREDICT-934664FD62 | Causal Inference: Use causal inference methods | PREDICT | Missing | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:222](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-PREDICT-96409A59B7 | Machine Learning Integration: Add ML-based analysis capabilities | PREDICT | Missing | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:360](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-PREDICT-9D2AB33D62 | Multi-label Classification: Classify multiple labels | PREDICT | Missing | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:302](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-PREDICT-A856DDB420 | Exploit generation | PREDICT | Missing | Deliberately superseded with documented rationale | [REVERSE_ENGINEERING_FRAMEWORK.md:397](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-PREDICT-AC65FAD5EF | Vulnerability prediction | PREDICT | Missing | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:396](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-PREDICT-AD1C70C82B | Deep Learning: Use deep learning models | PREDICT | Missing | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:304](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-PREDICT-AD74B69472 | Causal Correlation: Identify cause-and-effect relationships | PREDICT | Missing | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:24](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-PREDICT-B1764B737D | Frequent Pattern Mining: Mine frequent patterns | PREDICT | Missing | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:312](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-PREDICT-B8ED8C07C5 | Machine Learning Integration: Implement ML-based pattern recognition | PREDICT | Missing | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:229](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-PREDICT-C2F8B5F4F0 | Causal Discovery: Discover causal relationships | PREDICT | Missing | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:225](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-PREDICT-C82F61AEAD | Granger Causality: Use Granger causality test | PREDICT | Missing | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:221](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-PREDICT-C8F32BDC32 | Dimensionality Reduction: Reduce dimensionality | PREDICT | Missing | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:308](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-PREDICT-CF88B43D2B | Counterfactual Analysis: Analyze counterfactuals | PREDICT | Missing | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:224](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-PREDICT-D1273C3BA4 | Density Estimation: Estimate density | PREDICT | Missing | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:310](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-PREDICT-D43BBAC79D | Ranking: Rank patterns and insights | PREDICT | Missing | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:301](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-PREDICT-D866E70BBE | Meta-Learning: Use meta-learning | PREDICT | Missing | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:320](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-PREDICT-E0E3564443 | Use machine learning to suggest mappings based on content analysis | PREDICT | Missing | Missing | [MITRE_ATTACK_INTEGRATION.md:222](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-PREDICT-E665091F8A | Multi-View Learning: Use multi-view learning | PREDICT | Missing | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:317](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-PREDICT-E67D4EC665 | Active Learning: Use active learning | PREDICT | Missing | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:318](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-PREDICT-EFC6FD5609 | Multi-Agent Learning: Use multi-agent learning | PREDICT | Missing | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:326](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-PREDICT-F0AF820163 | Predictive analysis | PREDICT | Missing | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:409](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-PREDICT-F2C3028B84 | Self-Training: Use self-training | PREDICT | Missing | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:315](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-PREDICT-F4E8CB6E98 | Predictive Correlation: Future event prediction | PREDICT | Missing | Missing | [_pages/advanced-features.md:77](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-PREDICT-F6A29932A7 | Causal Correlation: Root cause analysis | PREDICT | Missing | Missing | [_pages/advanced-features.md:76](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-PREDICT-FAD8EC2A45 | Causal Prediction: Predict causal effects | PREDICT | Missing | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:226](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-PREDICT-FF5C0B4625 | Ensemble Methods: Use ensemble methods | PREDICT | Missing | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:303](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-REMOTE-064430DA0B | ArcSight: Micro Focus ArcSight | REMOTE | Missing | Missing | [_pages/ai-integration.md:135](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-REMOTE-07FE97F94A | Identity Platform: Authentication and authorization | REMOTE | Missing | Missing | [_pages/ai-integration.md:218](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-REMOTE-0CED73B8A1 | Secret Manager: Secret management | REMOTE | Missing | Missing | [_pages/ai-integration.md:219](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-REMOTE-13758362C4 | Custom Feeds: Custom threat intelligence feeds | REMOTE | Missing | Missing | [_pages/ai-integration.md:122](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-REMOTE-15E99CB3DA | CloudWatch: Monitoring and logging | REMOTE | Missing | Missing | [_pages/ai-integration.md:203](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-REMOTE-16ECF6F138 | Threat Intelligence Feeds: STIX/TAXII integration ready | REMOTE | Missing | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:187](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-REMOTE-17FBB3CE18 | Integrate with threat intelligence feeds | REMOTE | Missing | Missing | [ENHANCED_MEMORY_CATEGORIES.md:302](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-REMOTE-1905B87EB9 | IAM: Identity and access management | REMOTE | Missing | Missing | [_pages/ai-integration.md:204](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-REMOTE-1912892A12 | Cloud-based analysis platforms | REMOTE | Missing | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:400](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REMOTE-19C1739BE6 | QRadar: IBM QRadar SIEM | REMOTE | Missing | Missing | [_pages/ai-integration.md:134](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-REMOTE-1A1ED10F26 | Disabled cloud integrations cannot silently activate. | REMOTE | Missing | Missing | [docs/v4/SPECIFICATION.md:744](SPECIFICATION.md) |
| TB4-REMOTE-2336796B7F | ELK Stack: Elasticsearch, Logstash, Kibana | REMOTE | Missing | Missing | [_pages/ai-integration.md:133](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-REMOTE-353D3DD31F | [ ] Threat Intelligence: Automated threat intelligence feeds | REMOTE | Missing | Missing | [_pages/release-log.md:248](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-REMOTE-3A078337B4 | TAXII ingestion where appropriate | REMOTE | Missing | Missing | [docs/v4/SPECIFICATION.md:476](SPECIFICATION.md) |
| TB4-REMOTE-407522BD5C | Collaborative analysis features | REMOTE | Missing | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:403](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REMOTE-4AEBCE4CD9 | Threat Actor Feeds: Threat actor intelligence feeds | REMOTE | Missing | Missing | [_pages/security-patterns.md:158](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-REMOTE-555E344AC9 | Lambda Functions: Serverless processing | REMOTE | Missing | Missing | [_pages/ai-integration.md:202](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-REMOTE-55DB793EEE | ThreatConnect: Threat intelligence platform | REMOTE | Missing | Missing | [_pages/ai-integration.md:121](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-REMOTE-6660D21290 | Cloud integrations, SIEM integrations, Kubernetes deployment, and multi-user access control. | REMOTE | Missing | Missing | [docs/IMPLEMENTATION_PARITY.md:37](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/IMPLEMENTATION_PARITY.md) |
| TB4-REMOTE-6A85C49B4E | IP Reputation Feeds: IP address reputation feeds | REMOTE | Missing | Missing | [_pages/security-patterns.md:160](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-REMOTE-7B80D23A17 | S3 Storage: Store large files and datasets | REMOTE | Missing | Missing | [_pages/ai-integration.md:201](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-REMOTE-7D2A8D1A8B | Threat Intelligence Feeds | REMOTE | Missing | Missing | [MITRE_ATTACK_INTEGRATION.md:289](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) |
| TB4-REMOTE-8122D8863C | STIX/TAXII: Structured Threat Information Expression | REMOTE | Missing | Missing | [_pages/ai-integration.md:118](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-REMOTE-8686AF0437 | Distributed analysis capabilities | REMOTE | Missing | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:401](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REMOTE-8814AD42DE | OpenCTI: Open Cyber Threat Intelligence | REMOTE | Missing | Missing | [_pages/ai-integration.md:120](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-REMOTE-94E0CC5940 | Cloud Integration: Add cloud-based analysis capabilities | REMOTE | Missing | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:232](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-REMOTE-96FDA3EBFD | Custom SIEM: Custom SIEM integration | REMOTE | Missing | Missing | [_pages/ai-integration.md:136](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-REMOTE-A9FA0257D8 | Cloud Storage: Object storage | REMOTE | Missing | Missing | [_pages/ai-integration.md:215](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-REMOTE-B4CC1B16CC | News & Media: Security advisories, breach reports, threat intelligence feeds | REMOTE | Missing | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:16](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-REMOTE-B77AB8F528 | Functions: Serverless computing | REMOTE | Missing | Missing | [_pages/ai-integration.md:209](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-REMOTE-B8B5BA878A | IOC Feeds: Indicators of Compromise feeds | REMOTE | Missing | Missing | [_pages/security-patterns.md:157](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-REMOTE-BBA8532FBC | Domain Reputation Feeds: Domain reputation feeds | REMOTE | Missing | Missing | [_pages/security-patterns.md:161](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-REMOTE-C2BE37C972 | MISP: Malware Information Sharing Platform | REMOTE | Missing | Missing | [_pages/ai-integration.md:119](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-REMOTE-C2F82B7AD2 | Malware Feeds: Malware signature and behavior feeds | REMOTE | Missing | Missing | [_pages/security-patterns.md:159](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-REMOTE-D7E6AA2948 | Blob Storage: File storage and management | REMOTE | Missing | Missing | [_pages/ai-integration.md:208](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-REMOTE-D96499DC4E | Cloud Functions: Serverless functions | REMOTE | Missing | Missing | [_pages/ai-integration.md:216](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-REMOTE-DA07284486 | Monitor: Monitoring and analytics | REMOTE | Missing | Missing | [_pages/ai-integration.md:210](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-REMOTE-E4741B52D8 | Key Vault: Secret management | REMOTE | Missing | Missing | [_pages/ai-integration.md:212](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-REMOTE-E6EDAF7E2B | Cloud integration | REMOTE | Missing | Missing | [_pages/contributing.md:139](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-REMOTE-EA6411BD8C | Scalable analysis infrastructure | REMOTE | Missing | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:402](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REMOTE-F13E540216 | KMS: Key management service | REMOTE | Missing | Missing | [_pages/ai-integration.md:205](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-REMOTE-F423EF9429 | Cloud Monitoring: Monitoring and alerting | REMOTE | Missing | Missing | [_pages/ai-integration.md:217](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-REMOTE-F6DE42EE84 | Splunk: Splunk SIEM integration | REMOTE | Missing | Missing | [_pages/ai-integration.md:132](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-REMOTE-FE3E77F5C5 | Active Directory: Identity management | REMOTE | Missing | Missing | [_pages/ai-integration.md:211](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-REST-01AAFA3725 | Rate Limiting: Implement rate limiting to prevent abuse | REST | Partial | Missing | [_pages/ai-integration.md:340](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-REST-05AF7A587C | category (string): Filter by category | REST | Partial | Missing | [_pages/api-reference.md:442](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-REST-05D39B0027 | status (string): Filter by status | REST | Partial | Missing | [_pages/api-reference.md:354](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-REST-06F2ACDB22 | 200 OK: Successful request | REST | Partial | Missing | [_pages/api-reference.md:616](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-REST-0EA4FCF69E | 404 Not Found: Resource not found | REST | Partial | Missing | [_pages/api-reference.md:621](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-REST-167F3D7193 | Authentication | REST | Partial | Missing | [_pages/ai-integration.md:143](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-REST-187DC28B55 | Rate Limiting: GitHub CDN (very sustainable) | REST | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:16](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-REST-19D57E96A1 | REST API: Full REST API for external integrations and automation | REST | Partial | Missing | [README.md:527](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-REST-210758E519 | TINYBRAIN_API_TOKEN: If set, the REST API requires this bearer token | REST | Partial | Missing | [README.md:593](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-REST-213DDC8003 | POST /auth | REST | Partial | Missing | [_pages/api-reference.md:299](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-REST-23C384C53C | session_id (string): Filter by session | REST | Partial | Missing | [_pages/api-reference.md:441](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-REST-28C664DBED | Rate limiting and security controls | REST | Partial | Missing | [_pages/getting-started.md:154](https://rainmana.github.io/tinybrain/getting-started/) |
| TB4-REST-28EA15E71E | POST /sessions | REST | Partial | Missing | [_pages/api-reference.md:321](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-REST-386DB83916 | POST /memory | REST | Partial | Missing | [_pages/api-reference.md:398](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-REST-389A576F8C | ✅ Using raw.githubusercontent.com (CDN-backed) | REST | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:46](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-REST-3CF6123716 | Error Handling: Graceful failure with retry logic | REST | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:35](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-REST-3F0E272233 | REST API: Full REST API at http://127.0.0.1:8090/api/ for external integrations | REST | Partial | Missing | [_pages/release-log.md:18](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-REST-404DE09873 | Timeout Management: 30-minute timeout for large downloads | REST | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:34](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-REST-41722C51A0 | Memory Operations | REST | Partial | Missing | [_pages/ai-integration.md:163](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-REST-421DD295B2 | 201 Created: Resource created successfully | REST | Partial | Missing | [_pages/api-reference.md:617](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-REST-45B02A091A | 403 Forbidden: Insufficient permissions | REST | Partial | Missing | [_pages/api-reference.md:620](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-REST-4B008BD17A | Headers | REST | Partial | Missing | [_pages/api-reference.md:647](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-REST-4C12A5C600 | ✅ Respects GitHub's terms of service | REST | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:48](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-REST-4C19BD6D3F | Respects rate limits and usage policies | REST | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:91](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-REST-4DB7BD0073 | Rate Limiting: 1 request per second for NVD API | REST | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:32](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-REST-52ECB88888 | ✅ Uses official repository URLs | REST | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:49](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-REST-556DE1550C | 400 Bad Request: Invalid request parameters | REST | Partial | Missing | [_pages/api-reference.md:618](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-REST-57645FCFFE | 422 Unprocessable Entity: Validation error | REST | Partial | Missing | [_pages/api-reference.md:623](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-REST-62814CA540 | Proper Headers: User-Agent and Accept headers | REST | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:33](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-REST-64439A5F50 | Real-time subscriptions | REST | Partial | Missing | [_pages/getting-started.md:152](https://rainmana.github.io/tinybrain/getting-started/) |
| TB4-REST-645E731313 | Rate Limiting: 1 request per second (implemented) | REST | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:8](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-REST-654564224C | Authentication support (future feature) | REST | Partial | Missing | [_pages/getting-started.md:153](https://rainmana.github.io/tinybrain/getting-started/) |
| TB4-REST-6A9273A35D | REST API | REST | Partial | Missing | [_pages/ai-integration.md:140](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-REST-6C7286777F | REST API: 1000 requests per hour per API key | REST | Partial | Missing | [_pages/api-reference.md:644](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-REST-71A6395A27 | limit (integer): Maximum results (default: 50) | REST | Partial | Missing | [_pages/api-reference.md:355](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-REST-73E63A74B2 | 401 Unauthorized: Authentication required | REST | Partial | Missing | [_pages/api-reference.md:619](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-REST-78A9538856 | ✅ No API key required (public data) | REST | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:43](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-REST-7AF370EB28 | Rate limit compliance monitoring | REST | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:123](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-REST-7DBD5A841A | ✅ No authentication required | REST | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:47](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-REST-80AFA391D3 | REST API ✅ | REST | Partial | Missing | [_pages/release-log.md:83](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-REST-80DE839922 | MCP Tools: 100 requests per minute per session | REST | Partial | Missing | [_pages/api-reference.md:643](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-REST-858780D858 | ✅ Proper error handling | REST | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:41](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-REST-873297273D | task_type (string): Filter by task type | REST | Partial | Missing | [_pages/api-reference.md:353](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-REST-889112C780 | ✅ Rate limiting compliance | REST | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:42](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-REST-91461532C9 | 500 Internal Server Error: Server error | REST | Partial | Missing | [_pages/api-reference.md:624](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-REST-9A73977316 | Rate Limiting: Respectful API usage with proper rate limiting | REST | Partial | Missing | [_pages/release-log.md:158](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-REST-9B1ECA43E0 | RESTful Design: Follow REST API design principles | REST | Partial | Missing | [_pages/ai-integration.md:337](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-REST-9B9BF047AC | GET /memory/{id} | REST | Partial | Missing | [_pages/api-reference.md:467](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-REST-9DC4D89570 | PocketBase - Single binary with embedded SQLite, REST API, and real-time capabilities | REST | Partial | Missing | [index.md:126](https://rainmana.github.io/tinybrain/) |
| TB4-REST-A4C9FD8514 | Session Management | REST | Partial | Missing | [_pages/ai-integration.md:150](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-REST-A697CE4C6B | offset (integer): Results offset (default: 0) | REST | Partial | Missing | [_pages/api-reference.md:356](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-REST-ADCDC5E942 | Optional Auth: Set TINYBRAIN_API_TOKEN to require a bearer token on the REST API | REST | Partial | Missing | [README.md:304](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-REST-B362FBD23E | Missing rate limiting | REST | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:168](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-REST-BC140B59BF | ✅ Using official REST API v2.0 | REST | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:39](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-REST-BCDC8F0353 | ✅ Pagination support (respects server resources) | REST | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:40](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-REST-CA3D65E5F9 | REST API: Sessions and memory endpoints at http://127.0.0.1:8090/api/ | REST | Partial | Missing | [README.md:303](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-REST-CAA55CF831 | limit (integer): Maximum results (default: 20) | REST | Partial | Missing | [_pages/api-reference.md:444](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-REST-CB091327D2 | GET /sessions/{id} | REST | Partial | Missing | [_pages/api-reference.md:376](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-REST-D177760904 | Full CRUD operations for all collections | REST | Partial | Missing | [_pages/getting-started.md:151](https://rainmana.github.io/tinybrain/getting-started/) |
| TB4-REST-D20B93FCD5 | query (string): Search query | REST | Partial | Missing | [_pages/api-reference.md:440](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-REST-D9537649BA | REST API index: http://127.0.0.1:8090/api/ | REST | Partial | Missing | [README.md:598](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-REST-E4DA795D02 | Rate Limiting: | REST | Partial | Missing | [OFFICIAL_DATA_SOURCES.md:102](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) |
| TB4-REST-F1256E516D | 409 Conflict: Resource conflict | REST | Partial | Missing | [_pages/api-reference.md:622](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-REVERSE-007939F598 | CAPE Sandbox: Integration with CAPE sandbox | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:31](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-02991DB064 | Radare2: Open-source reverse engineering framework | REVERSE | Partial | Missing | [_pages/integration.md:123](https://rainmana.github.io/tinybrain/integration/) |
| TB4-REVERSE-035A55F814 | Packer Detection: Detect and analyze packers | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:18](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-04D4393957 | Tool Updates: Keep tools updated | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:190](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-05BF787701 | Decompilation: Convert binary to high-level code | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:154](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-0642453BC5 | boofuzz: Network protocol fuzzer | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:362](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-0724B94070 | Exploit Development: Develop exploits for found vulnerabilities | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:168](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-088ECFD998 | Tool Integration: Integrate tools effectively | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:191](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-0931886726 | honggfuzz Integration: Integration with honggfuzz | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:66](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-097B8C0717 | Ghidra Integration: Integration with Ghidra | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:48](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-09DD1AE54A | File Analysis: Analyze file structure and metadata | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:14](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-0A90367901 | malware_analysis: Malware analysis and reverse engineering | REVERSE | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:31](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-REVERSE-0A9FED5927 | WinDbg: Windows debugger integration | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:143](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-0ADE343653 | Traffic Analysis: Analyze network traffic patterns | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:89](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-0CD197C800 | Payload Development: Custom payload creation | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:75](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-0E780B83B0 | Binary Analysis: PE, ELF, Mach-O file format analysis | REVERSE | Partial | Missing | [_pages/release-log.md:183](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-REVERSE-0FB96E3FB8 | Communication pattern analysis | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:35](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-0FD164586F | Dynamic Code Analysis: Analyze code at runtime | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:104](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-10CBD6B411 | Dependency Analysis: Analyze code dependencies | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:59](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-11716CB7B0 | Update analysis procedures | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:383](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-124E3B2AD5 | JavaScript Analysis: JavaScript code analysis | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:113](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-12AE68A7A4 | Impact Assessment: Assess vulnerability impact | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:79](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-14C4E9EF18 | Protocol Analysis: Network and application protocol reverse engineering | REVERSE | Partial | Missing | [_pages/release-log.md:185](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-REVERSE-15793C7424 | Enhanced tool integration | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:412](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-15814E6D35 | libFuzzer: Library fuzzing | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:360](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-169DA19487 | Report Generation: Generate analysis report | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:162](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-16C183CBB8 | Overview | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:5](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-175675774F | Reverse Engineering Framework for TinyBrain | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:1](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-18CB658B0D | LLDB: LLVM debugger integration | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:144](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-19738ACF38 | boofuzz Integration: Integration with boofuzz | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:67](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-19BE1AC4B5 | Communication Patterns: Analyze communication behavior | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:127](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-1CE40D0A10 | Clear Documentation: Write clear and concise reports | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:195](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-1CE9D32F22 | Document analysis techniques | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:381](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-1DB8816C63 | Binary Analysis: File format analysis and vulnerability detection | REVERSE | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:103](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-REVERSE-1E40403B3D | Communication Pattern Analysis: Analyze communication patterns | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:163](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-20A92EABEA | YARA: Pattern matching engine | REVERSE | Partial | Missing | [_pages/integration.md:124](https://rainmana.github.io/tinybrain/integration/) |
| TB4-REVERSE-20EFE42FBF | Documentation: Document findings and techniques | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:318](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-20F135B799 | Tool Selection: Select appropriate tools for analysis | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:188](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-213FB409C5 | Target Selection: Select target for analysis | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:165](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-216B69A09D | File System Analysis: Track file system changes | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:25](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-229B762FEF | Data Flow Analysis: Analyze data flow through program | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:55](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-23B103E825 | YARA rule collections | REVERSE | Partial | Missing | [docs/v4/SPECIFICATION.md:460](SPECIFICATION.md) |
| TB4-REVERSE-24663771E0 | Share intelligence with other sessions | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:330](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-24F16A078F | IDA Pro Integration: Integration with IDA Pro | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:47](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-26E18CC333 | Fuzzing: Fuzz target for vulnerabilities | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:167](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-2EB4ED7B4A | Initial Triage: Basic file analysis and classification | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:293](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-2F75EC2FFA | Initial Analysis: Basic file analysis | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:173](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-3077367887 | Documentation: Document findings and exploits | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:308](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-31A41C7D7E | Protocol Analysis: Analyze protocol usage patterns | REVERSE | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:166](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-REVERSE-33A5530F3D | Full reverse-engineering, malware sandbox, debugger, decompiler, and external tool orchestration. | REVERSE | Partial | Missing | [docs/IMPLEMENTATION_PARITY.md:38](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/IMPLEMENTATION_PARITY.md) |
| TB4-REVERSE-3492A0A798 | Protocol Analysis: Network protocol reverse engineering | REVERSE | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:105](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-REVERSE-34C3883073 | Code disassembly and decompilation | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:14](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-358FB149C4 | Behavioral Analysis: Monitor runtime behavior | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:145](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-36DEA5F2D8 | libFuzzer Integration: Integration with libFuzzer | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:65](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-37943292BD | ELF Analysis: Linux ELF file analysis | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:40](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-38D674E538 | Radare2: Command-line analysis | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:347](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-39E53C9BBC | Reverse Engineering Tables | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:169](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-3BF419853C | Target Selection: Choose target for analysis | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:302](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-3BFFAEB777 | Memory Analysis: Analyze memory usage and patterns | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:121](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-3E7562978D | Control Flow Analysis: Analyze program control flow | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:54](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-3E8E9D0496 | Disassembly: Convert to assembly code | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:313](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-3ECFC4715F | Control Flow Analysis: Analyze program flow | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:155](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-3EDB3E2FEA | IOC Extraction: Extract indicators of compromise | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:297](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-3F74E94E1D | Reverse Engineering Session | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:40](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-42821459F6 | Loop Analysis: Analyze program loops | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:57](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-42A021C013 | Keep analysis tools updated | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:386](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-43F6EE6A73 | Static Code Analysis: Analyze source code statically | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:103](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-4405577FD6 | Automated Analysis: Automated sandbox analysis workflows | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:34](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-443BF20010 | Cuckoo Sandbox: Automated malware analysis | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:352](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-44C1C963F6 | Custom Protocol Support: Support for custom protocols | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:91](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-4651427456 | Coordinate disclosure processes | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:335](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-4780059DEB | Track vulnerabilities across projects | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:333](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-48F07B3E18 | maec: MAEC malware analysis data | REVERSE | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:86](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-REVERSE-4912B6CF14 | Binary Analysis: Static analysis, dynamic analysis, malware analysis | REVERSE | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:35](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-REVERSE-49FCE84091 | Session management for security review, penetration testing, exploit development, vulnerability analysis, threat modeling, incident response, intelligence analysis, reverse engineering, malware analysis, and general workflows. | REVERSE | Partial | Missing | [docs/IMPLEMENTATION_PARITY.md:11](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/IMPLEMENTATION_PARITY.md) |
| TB4-REVERSE-4B9A6AE28C | Maintain detailed analysis logs | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:380](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-4BAB201124 | Exploit mitigation bypass | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:30](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-4BAD34FE68 | Custom Application Protocols: Custom protocol analysis | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:98](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-4BE4AB246C | Reconnaissance: Gather information about target | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:303](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-4D764CCA47 | IDA Pro: Disassembly and decompilation | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:345](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-4DFA4A5D5A | C/C++ Analysis: C and C++ code analysis | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:110](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-4E9173EA23 | Link analysis findings to threat actors | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:328](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-50E9E21324 | Dynamic analysis of malware behavior | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:13](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-517617C158 | Tool Configuration: Properly configure analysis tools | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:189](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-53BDF4E04A | Malware Analysis: Static and dynamic malware analysis capabilities | REVERSE | Partial | Missing | [_pages/release-log.md:182](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-REVERSE-541E231847 | x64dbg: Windows debugger | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:145](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-54409D477E | Behavioral Analysis: Analyze runtime behavior | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:161](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-5498FAD0F9 | Radare2 Integration: Integration with Radare2 | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:49](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-56676399A1 | Data Flow Analysis: Track data movement | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:156](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-58501B2543 | HTTPS Analysis: HTTPS protocol analysis | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:95](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-58B54B715A | HTTP Analysis: HTTP protocol analysis | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:94](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-593AB5F1AA | Analysis Finding | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:62](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-5A1611C171 | Function Analysis: Identify and analyze functions | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:157](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-5E4A33B724 | Disclosure: Responsible disclosure process | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:309](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-5F5EDE27CB | FLARE VM: Windows reverse engineering environment | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:153](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-6045966EB7 | 🔍 Reverse Engineering: Malware analysis, binary analysis, vulnerability research, protocol analysis | REVERSE | Partial | Missing | [index.md:40](https://rainmana.github.io/tinybrain/) |
| TB4-REVERSE-6065519207 | GDB: GNU debugger integration | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:142](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-608B9A7343 | Documentation: Document analysis findings | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:176](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-6339A6AF50 | Share findings across teams | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:339](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-638A4E348D | Custom protocol identification | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:34](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-65795F0CC1 | Static Analysis: Analyze file structure and content | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:294](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-65922CA1C8 | Vulnerability chaining | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:29](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-662BB79ED3 | Reverse Engineering | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:7](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-666ED4BED8 | Patch Analysis: Analyze security patches | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:82](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-66756C2D77 | Process Analysis: Analyze process creation and execution | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:27](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-66B10849A0 | Attack chain analysis | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:406](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-679F207339 | Build repository of analysis techniques | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:338](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-69629E6263 | Custom Sandboxes: Support for custom sandbox environments | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:33](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-6AD61DFF34 | Protocol Reverse Engineering: Reverse engineer protocols | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:90](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-6B71782CA1 | Assembly Analysis: Assembly code analysis | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:114](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-6BDD10A681 | Maintain tool configurations | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:387](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-6D1482C6FA | API call analysis and function mapping | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:16](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-6D1DEA8594 | Exploit development support | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:23](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-6D24EE9DA6 | Vulnerability Classification: Classify vulnerabilities | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:78](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-6DE7D40779 | Threat modeling | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:407](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-6FE1BFBBBB | Disassembly: Convert binary to assembly code | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:153](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-722273770E | FTP Analysis: FTP protocol analysis | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:96](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-73098E03EB | Registry Analysis: Monitor registry modifications | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:26](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-734352079D | String Analysis: Extract and analyze strings | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:138](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-73D7D322BF | Peach: Framework for fuzzing | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:363](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-751CE95DE7 | Network Traffic Analysis: Packet capture analysis, protocol analysis | REVERSE | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:28](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-REVERSE-7655E57292 | Data Exfiltration: Analyze data exfiltration techniques | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:128](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-77948361FD | Protocol Decoding: Decode network protocols | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:88](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-791F4826E6 | Use isolated analysis environments | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:374](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-7977D44A52 | Identify attack patterns and sequences | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:324](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-7A2384DA2A | Report Generation: Create analysis report | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:299](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-7B7BF4A1F8 | Test tools regularly | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:388](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-7D1DCC4EA6 | Ghidra: Open-source reverse engineering | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:346](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-7F1835A1E6 | Automated workflow orchestration | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:413](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-8182C4964A | Fuzzing result analysis | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:26](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-82670C680D | CAPE: Malware analysis platform | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:353](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-8363BC5DD2 | Function Analysis: Analyze individual functions | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:56](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-8598D96EE5 | binary: Binary analysis results | REVERSE | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:231](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-REVERSE-86337834E2 | Persistence Mechanisms: Analyze persistence techniques | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:126](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-87299712C5 | Documentation: Thoroughly document analysis process | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:181](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-887CEF8577 | Executable file format analysis | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:19](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-8984AC2685 | Section Analysis: Code, data, and resource sections | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:140](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-89F13E3317 | Vulnerability Research: Fuzzing, exploit development, proof-of-concept creation | REVERSE | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:104](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-REVERSE-8C35F410CB | Obfuscation Detection: Detect obfuscation techniques | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:165](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-8C41D01605 | Mitigation Analysis: Analyze mitigation strategies | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:81](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-8DC3D2ABD3 | Network Analysis: Monitor network communications | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:147](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-8DDDE2F8ED | Dynamic Analysis: Execute in controlled environment | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:295](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-8F8FBE8F0F | Malware Analysis: Malicious software analysis | REVERSE | Partial | Missing | [_pages/intelligence.md:64](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-REVERSE-90A213F898 | Hopper: macOS disassembler | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:139](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-91CF9DD999 | String analysis and pattern recognition | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:15](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-9245408F3D | Correlate with threat intelligence | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:325](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-93A36EB951 | Vulnerability Research: Fuzzing, exploit development, and vulnerability analysis | REVERSE | Partial | Missing | [_pages/release-log.md:184](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-REVERSE-94963AD9B0 | File Format Analysis: PE, ELF, Mach-O, etc. | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:137](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-9498EFA0AB | protocol_analysis: Network protocol analysis and reverse engineering | REVERSE | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:34](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-REVERSE-95A809DF59 | Validate findings with different methods | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:371](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-9601F224B7 | Mach-O Analysis: macOS Mach-O file analysis | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:41](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-96A6148C2D | Import/Export Analysis: API calls and function imports | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:139](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-97BC4DAB84 | Binary analysis | REVERSE | Partial | Missing | [_pages/contributing.md:123](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-REVERSE-9898B0D1C4 | REMnux: Integration with REMnux environment | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:32](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-994129887E | CPU Analysis: Analyze CPU usage patterns | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:122](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-99A221DCF6 | Vulnerability Detection: Identify security issues | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:158](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-9C15B1D356 | Security: Ensure analysis environment security | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:184](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-9D1410F3CD | Java Analysis: Java code analysis | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:111](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-A05B3DF85C | Static Analysis: Analyze without execution | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:159](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-A147C8AC5F | Testing: Test exploits in controlled environment | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:307](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-A210D8D6FC | Malware analysis artifacts | REVERSE | Partial | Missing | [docs/v4/SPECIFICATION.md:381](SPECIFICATION.md) |
| TB4-REVERSE-A3335E0F63 | Disassembly and decompilation artifacts | REVERSE | Partial | Missing | [docs/v4/SPECIFICATION.md:378](SPECIFICATION.md) |
| TB4-REVERSE-A581751CFE | Import/Export Analysis: Analyze API imports and exports | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:16](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-A5B4FB9895 | Exploit | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:108](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-A90AC3C6C5 | malware: Malware analysis findings | REVERSE | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:230](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-REVERSE-AA0058A187 | Share knowledge with team | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:382](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-AB02A06D33 | Code Analysis: Analyze disassembled code | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:17](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-AC66BE8706 | Protocol Reverse Engineering: Network protocol analysis, API reverse engineering | REVERSE | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:37](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-REVERSE-AD752454A1 | Flare-VM: Windows malware analysis | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:355](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-AD84009E6F | Custom Fuzzers: Support for custom fuzzing tools | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:68](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-AEB3AB5FE8 | Registry Analysis: Monitor registry changes | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:149](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-AFC5C6F0F5 | Sample Collection: Collect malware samples | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:292](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-B0C51AC6C4 | Real-time analysis capabilities | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:414](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-B168EFB723 | Protocol Analysis: Analyze protocols | REVERSE | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:257](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-REVERSE-B183D75DAA | Ghidra: NSA's reverse engineering framework | REVERSE | Partial | Missing | [_pages/integration.md:122](https://rainmana.github.io/tinybrain/integration/) |
| TB4-REVERSE-B388175C18 | Network Protocol Analysis: Reverse engineer network protocols | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:161](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-B507A3EA43 | SMTP Analysis: SMTP protocol analysis | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:97](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-B54656CB50 | Security Analysis: Analyze code for security issues | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:106](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-B559C44404 | x64dbg: Windows debugger and disassembler | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:138](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-B5B3C030B3 | API Call Tracing: Track system calls and API usage | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:146](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-B60A479B6F | Bypass Techniques: Security bypass techniques | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:74](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-B7708A85EE | Document tool capabilities | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:389](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-B79EFE1E8A | Recommendations: Provide actionable recommendations | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:198](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-B995F610BB | API Call Monitoring: Monitor API calls | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:119](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-BAC7D69335 | Map analysis findings to MITRE ATT&CK techniques | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:323](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-BB803D7B2D | Maintain analysis best practices | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:340](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-BB9A0676E8 | Code structure analysis | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:21](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-BF8E10ABEA | Call Graph Analysis: Analyze function call graphs | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:58](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-BFAB2E65D8 | File Identification: Identify file type and format | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:172](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-BFE909785F | Exploitability Analysis: Analyze exploitability | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:80](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-BFEA9EE4EA | Follow responsible disclosure practices | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:377](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-C241B153B1 | Fuzzing Tools: AFL, libFuzzer, honggfuzz, boofuzz support | REVERSE | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:191](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-REVERSE-C29B13B5B6 | REMnux: Linux malware analysis | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:354](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-C473DB739E | Library and dependency identification | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:20](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-C4B6406813 | System Call Analysis: Analyze system calls | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:120](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-C777D6124A | API Monitoring: Track API calls and system interactions | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:23](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-C845F74EFB | File System Analysis: Track file operations | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:148](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-CB5B9001FB | Analysis Categories: Malware analysis, binary analysis, vulnerability research | REVERSE | Partial | Missing | [_pages/advanced-features.md:17](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-REVERSE-CBAF1CBFC1 | Custom Tools: Support for custom analysis tools | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:51](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-CC97882082 | Custom Tools: Develop custom tools when needed | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:192](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-CD9D4FD1F7 | Behavioral Analysis: Monitor and analyze behavior | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:296](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-CDDCBD99BD | Exploit development | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:27](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-CE84320FD9 | Technique Identification: Map to MITRE ATT&CK | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:298](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-D0040FEB24 | YARA Rule Matching: Pattern-based detection | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:142](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-D18AC89EB4 | Custom Protocol Identification: Identify unknown protocols | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:162](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-D4DD223B42 | Lateral Movement: Analyze lateral movement techniques | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:129](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-D4E5B91D9E | Dynamic Analysis: Analyze during execution | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:160](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-D5BEC107C5 | Malware analysis | REVERSE | Partial | Missing | [_pages/contributing.md:122](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-REVERSE-D6005F6D1A | YARA: Pattern matching | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:349](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-D6660A1735 | Obfuscation Analysis: Analyze obfuscated code | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:19](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-D6E126056E | Malware Sample | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:85](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-D73BE2F400 | Security Tools: IDA Pro, Ghidra, Radare2, YARA support | REVERSE | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:189](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-REVERSE-D9830373E3 | Manual Analysis: Manual code review and analysis | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:305](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-D996B1DCBB | PDF Analysis: PDF file analysis | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:42](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-DA992292CA | Packet Analysis: Analyze network packets | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:87](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-DABD642B30 | Evasion Techniques: Analyze evasion techniques | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:130](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-DB6EB832F6 | Version Control: Use version control for analysis artifacts | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:182](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-DB7F805922 | I/O Analysis: Analyze input/output operations | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:123](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-DB8ABF4D4E | PE Analysis: Windows PE file analysis | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:39](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-DBCC438689 | Shellcode Development: Custom shellcode creation | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:73](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-DC0870DA74 | Exploit Development: Develop exploits if needed | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:317](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-DC6EE59407 | Follow systematic analysis approach | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:368](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-E0277DC101 | Risk assessment | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:408](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-E118DB8F04 | Binary Ninja: Modern disassembler | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:348](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-E20EC0E051 | Analysis Platforms: Cuckoo Sandbox, CAPE, REMnux integration | REVERSE | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:190](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-REVERSE-E44E3C33F3 | honggfuzz: Multi-threaded fuzzer | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:361](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-E460003105 | Malware Analysis: Static and dynamic analysis capabilities | REVERSE | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:102](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-REVERSE-E4B1E5EFE6 | Cuckoo Sandbox: Integration with Cuckoo sandbox | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:30](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-E4C126574D | Process Analysis: Track process creation and modification | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:150](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-E6D2444693 | IDA Pro: Professional disassembler integration | REVERSE | Partial | Missing | [_pages/integration.md:121](https://rainmana.github.io/tinybrain/integration/) |
| TB4-REVERSE-E8F44749A5 | Office Document Analysis: Office document analysis | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:43](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-EBC16C76AF | Exploit Development: Create proof-of-concept exploits | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:306](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-ECA65E7940 | binary_analysis: Binary file analysis and disassembly | REVERSE | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:32](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-REVERSE-EDD2C17C24 | Protocol analysis | REVERSE | Partial | Missing | [_pages/contributing.md:125](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-REVERSE-EE8FE62912 | Peer Review: Have reports peer reviewed | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:199](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-EF28FCEFFA | Technical Details: Include relevant technical details | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:197](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-F0B5B6DCDD | Vulnerability pattern detection | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:22](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-F3121D4322 | CAPE Sandbox: Malware analysis platform | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:151](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-F31DBF902D | OllyDbg: Windows debugger | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:146](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-F43FF76C3B | Network protocol reverse engineering | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:33](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-F4F99E84A7 | ROP Chain Development: Return-oriented programming chains | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:72](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-F5444B1913 | File Analysis: Analyze file format and structure | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:312](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-F64C276FD5 | Exploit Creation: Create proof-of-concept exploits | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:71](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-F6E042BBE7 | Python Analysis: Python code analysis | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:112](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-FA21EE34A2 | Volatility: Memory forensics | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:356](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-FB053E4122 | Fuzzing: Automated vulnerability discovery | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:304](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-FB923BA5CB | Fuzzing results and crash artifacts | REVERSE | Partial | Missing | [docs/v4/SPECIFICATION.md:384](SPECIFICATION.md) |
| TB4-REVERSE-FC1EE3DDDC | Document all findings and techniques | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:369](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-FC351AD60E | Code Quality Analysis: Assess code quality | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:105](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-FC74E75D39 | Disassembly: Disassemble binary code | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:174](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-FC7DE2E097 | REMnux: Reverse engineering Linux distribution | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:152](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-FD2AD00B0B | Use multiple analysis tools | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:370](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-FD5CB724BC | Manage exploit development | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:334](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-FD61873791 | Decompilation: Convert to high-level code | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:314](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-FE708B6A08 | x64dbg Integration: Integration with x64dbg | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:50](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-FEA8DCB063 | Initial Triage: Quick analysis and classification | REVERSE | Partial | Missing | [_pages/reverse-engineering.md:158](https://rainmana.github.io/tinybrain/reverse-engineering/) |
| TB4-REVERSE-FEDF6834FD | Correlate with attack campaigns | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:329](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-FFA3C0202E | Static analysis of binary files | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:12](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-REVERSE-FFDDE54BB8 | Proof-of-concept creation | REVERSE | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:28](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-SAVED-56A79496DD | Local search history | SAVED | Partial | Missing | [docs/v4/SPECIFICATION.md:341](SPECIFICATION.md) |
| TB4-SAVED-9B577D6F57 | Saved searches | SAVED | Partial | Missing | [docs/v4/SPECIFICATION.md:340](SPECIFICATION.md) |
| TB4-SAVED-A3A5ED3424 | Saved Searches: Store frequently used search patterns | SAVED | Partial | Missing | [_pages/advanced-features.md:59](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-SAVED-B2F6253263 | Search History: Track and revisit previous searches | SAVED | Partial | Missing | [_pages/advanced-features.md:60](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-SDK-11EAF2B9A6 | Go SDK | SDK | Missing | Missing | [_pages/api-reference.md:670](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-SDK-49FDD80333 | Continuous Integration: Implement CI/CD pipelines for integrations | SDK | Missing | Missing | [_pages/ai-integration.md:348](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-SDK-4AA8208229 | CI: GitHub Actions runs the full test suite, vetting, and builds on Linux and Windows. | SDK | Missing | Missing | [docs/TESTING.md:10](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/TESTING.md) |
| TB4-SDK-5F5AC3B6D7 | GitLab CI | SDK | Missing | Missing | [_pages/ai-integration.md:288](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-SDK-8C2954B380 | Automated security scanning in CI/CD | SDK | Missing | Missing | [_pages/contributing.md:204](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-SDK-A7FF3D13DF | Jenkins Integration | SDK | Missing | Missing | [_pages/ai-integration.md:301](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-SDK-B7A4A8B62D | Python SDK | SDK | Missing | Missing | [_pages/api-reference.md:682](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-SDK-BF0B00FF40 | GitHub Actions | SDK | Missing | Missing | [_pages/ai-integration.md:272](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-SDK-F2D4B19EB9 | GitHub Actions CI runs tests, the executable user-flow suite, vet, and server builds on Linux and Windows. | SDK | Missing | Missing | [docs/IMPLEMENTATION_PARITY.md:54](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/IMPLEMENTATION_PARITY.md) |
| TB4-SDK-F46115A3ED | JavaScript SDK | SDK | Missing | Missing | [_pages/api-reference.md:694](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-SDK-F8270A1DBC | CI/CD support | SDK | Missing | Missing | [_pages/contributing.md:140](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-SEARCH-0FBE6C2E9D | Category Filtering: Search within specific categories | SEARCH | Partial | Missing | [_pages/advanced-features.md:50](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-SEARCH-107D881D20 | SQL Injection vulnerability (Priority: 10, Confidence: 0.95) | SEARCH | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:27](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-SEARCH-13B2B686CB | search_memories — keyword / full-text. Best when you know roughly what words are in it. | SEARCH | Partial | Missing | [skills/using-tinybrain/SKILL.md:101](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/SKILL.md) |
| TB4-SEARCH-152F98B653 | Search Memories | SEARCH | Partial | Missing | [README.md:452](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-SEARCH-21C82D5075 | Search Functionality: Improved search with proper filtering logic | SEARCH | Partial | Missing | [_pages/release-log.md:60](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-SEARCH-256B5A3027 | Vulnerability researchers | SEARCH | Partial | Missing | [docs/v4/SPECIFICATION.md:17](SPECIFICATION.md) |
| TB4-SEARCH-26BCE8E257 | Test: Retrieve specific memory entry | SEARCH | Partial | Missing | [TEST_RESULTS.md:63](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-SEARCH-28B5C14DFF | Memory create, read, update, search, tag/category filtering, and delete. | SEARCH | Partial | Missing | [docs/TESTING.md:20](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/TESTING.md) |
| TB4-SEARCH-29B869CDAA | Retrieve — before re-investigating anything, search memory first. search_memories | SEARCH | Partial | Missing | [skills/using-tinybrain/SKILL.md:50](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/SKILL.md) |
| TB4-SEARCH-2ACDE81050 | Research notes, hypotheses, citations, and source documents | SEARCH | Partial | Missing | [docs/v4/SPECIFICATION.md:290](SPECIFICATION.md) |
| TB4-SEARCH-2DBFA5740B | Findings and remediation documentation | SEARCH | Partial | Missing | [docs/v4/SPECIFICATION.md:387](SPECIFICATION.md) |
| TB4-SEARCH-2E6F8F6082 | task_type: exploit_dev; Use for: Developing or validating an exploit (authorized/research) | SEARCH | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:15](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-SEARCH-307FB87E19 | Test: Get related memories | SEARCH | Partial | Missing | [TEST_RESULTS.md:86](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-SEARCH-314088ED20 | Controlled laboratory analysis reports | SEARCH | Partial | Missing | [docs/v4/SPECIFICATION.md:380](SPECIFICATION.md) |
| TB4-SEARCH-317196E173 | semantic_search — conceptual similarity. Best when you remember the idea, not the wording. | SEARCH | Partial | Missing | [skills/using-tinybrain/SKILL.md:102](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/SKILL.md) |
| TB4-SEARCH-340AB12DD5 | Search for "vulnerability": Found 2 results | SEARCH | Partial | Missing | [TEST_RESULTS.md:71](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-SEARCH-348AA11C53 | Search for "SQL injection": Found 1 result | SEARCH | Partial | Missing | [TEST_RESULTS.md:72](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-SEARCH-34EF5D1AA8 | Exact matching | SEARCH | Partial | Missing | [docs/v4/SPECIFICATION.md:332](SPECIFICATION.md) |
| TB4-SEARCH-3646555507 | Tool: search_memories (alias search_memory); Required args: query; Use: Keyword/FTS search. Optional session_id, category, categories, tags, search_type, min_priority, min_confidence, limit. | SEARCH | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:29](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-SEARCH-36776D967A | modernc.org/sqlite - Pure-Go embedded SQLite with FTS5 full-text search (no cgo) | SEARCH | Partial | Missing | [README.md:517](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-SEARCH-37683FD488 | XSS vulnerability (Priority: 8, Confidence: 0.9) | SEARCH | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:28](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-SEARCH-3A943B0086 | Memory Search: ✅ PASSED | SEARCH | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:43](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-SEARCH-3B58BBB73E | Use Descriptive Titles: Make memory titles clear and searchable | SEARCH | Partial | Missing | [examples/basic_usage.md:306](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) |
| TB4-SEARCH-3E0723EDB9 | Find Related Exploits | SEARCH | Partial | Missing | [examples/basic_usage.md:222](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) |
| TB4-SEARCH-400EE21B5F | Store Memory Entries: ✅ PASSED (3 vulnerabilities stored) | SEARCH | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:26](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-SEARCH-500D0A0D02 | Full-text Search: Fast text-based searching | SEARCH | Partial | Missing | [_pages/advanced-features.md:48](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-SEARCH-5045FE9FDD | Context-aware memory retrieval | SEARCH | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:47](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-SEARCH-50652130D3 | Pagination and deterministic ordering | SEARCH | Partial | Missing | [docs/v4/SPECIFICATION.md:343](SPECIFICATION.md) |
| TB4-SEARCH-59165DC2F9 | Before you enumerate again, search | SEARCH | Partial | Missing | [skills/tinybrain-ctf/SKILL.md:49](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-ctf/SKILL.md) |
| TB4-SEARCH-5E9B00C6F5 | Results: | SEARCH | Partial | Missing | [TEST_RESULTS.md:70](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-SEARCH-5EC6655AEE | FTS5 Search: Full-text search capabilities | SEARCH | Partial | Missing | [_pages/release-log.md:226](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-SEARCH-5ED93F7D5A | Wildcard Support: Pattern-based searching | SEARCH | Partial | Missing | [_pages/advanced-features.md:57](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-SEARCH-67C8A18908 | search_memory is accepted as an alias for search_memories. | SEARCH | Partial | Missing | [docs/IMPLEMENTATION_PARITY.md:26](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/IMPLEMENTATION_PARITY.md) |
| TB4-SEARCH-69FF419AC0 | Memory Categorization: ✅ PASSED (All categorized as vulnerability) | SEARCH | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:30](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-SEARCH-6C9EA9D5E9 | Session Management: Enhanced session operations with proper data retrieval | SEARCH | Partial | Missing | [_pages/release-log.md:32](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-SEARCH-7239FFD459 | Search Operations: Improved search functionality with in-memory filtering | SEARCH | Partial | Missing | [_pages/release-log.md:31](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-SEARCH-728A4C1E30 | title — specific and searchable. "SQLi in /login username param" beats "found a bug". | SEARCH | Partial | Missing | [skills/using-tinybrain/SKILL.md:59](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/SKILL.md) |
| TB4-SEARCH-750DFBF2B0 | Wildcard and Boolean queries | SEARCH | Partial | Missing | [docs/v4/SPECIFICATION.md:338](SPECIFICATION.md) |
| TB4-SEARCH-75F97E96A2 | Offensive security researchers working within authorized engagements | SEARCH | Partial | Missing | [docs/v4/SPECIFICATION.md:12](SPECIFICATION.md) |
| TB4-SEARCH-7DBB58C426 | Tagging System: ✅ PASSED (OWASP tags, security categories) | SEARCH | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:31](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-SEARCH-80E1307D45 | Direct original-artifact access | SEARCH | Partial | Missing | [docs/v4/SPECIFICATION.md:345](SPECIFICATION.md) |
| TB4-SEARCH-8CED4C09AE | Tool: semantic_search; Required args: query, session_id; Use: Conceptual similarity search. | SEARCH | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:30](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-SEARCH-9034127C31 | Search Types: Exact search working correctly | SEARCH | Partial | Missing | [TEST_RESULTS.md:73](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-SEARCH-907AE56CAE | Search for similar issues | SEARCH | Partial | Missing | [examples/basic_usage.md:320](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) |
| TB4-SEARCH-9234533B2E | Get Context for Current Task | SEARCH | Partial | Missing | [examples/basic_usage.md:209](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) |
| TB4-SEARCH-95BA893670 | Tags: ["xss", "search", "reflection"] | SEARCH | Partial | Missing | [TEST_RESULTS.md:59](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-SEARCH-A2FE79F782 | Packet capture metadata | SEARCH | Partial | Missing | [docs/v4/SPECIFICATION.md:383](SPECIFICATION.md) |
| TB4-SEARCH-B015D5B989 | Session Management vulnerability (Priority: 9, Confidence: 0.85) | SEARCH | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:29](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-SEARCH-B01CD5C94C | Test: Search for vulnerabilities | SEARCH | Partial | Missing | [TEST_RESULTS.md:69](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-SEARCH-B0A87C9C17 | Native full-text search | SEARCH | Partial | Missing | [docs/v4/SPECIFICATION.md:333](SPECIFICATION.md) |
| TB4-SEARCH-B369BD78C6 | Temporal queries | SEARCH | Partial | Missing | [docs/v4/SPECIFICATION.md:336](SPECIFICATION.md) |
| TB4-SEARCH-B54C5D65D8 | Hoarding without retrieving. Storing is half the loop; if you never search, you've just | SEARCH | Partial | Missing | [skills/using-tinybrain/SKILL.md:118](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/SKILL.md) |
| TB4-SEARCH-B7FD3B731B | Search Operations ✅ | SEARCH | Partial | Missing | [_pages/release-log.md:76](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-SEARCH-BC352448E4 | Search functionality | SEARCH | Partial | Missing | [_pages/contributing.md:110](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-SEARCH-BE2D2C1751 | Search results come from actual persisted data. | SEARCH | Partial | Missing | [docs/v4/SPECIFICATION.md:739](SPECIFICATION.md) |
| TB4-SEARCH-BE76B36FC2 | Source-aware retrieval | SEARCH | Partial | Missing | [docs/v4/SPECIFICATION.md:344](SPECIFICATION.md) |
| TB4-SEARCH-BED7F49718 | Search for High-Priority Vulnerabilities | SEARCH | Partial | Missing | [examples/basic_usage.md:194](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) |
| TB4-SEARCH-BF461A292D | Timestamp: Accessed_at updated correctly | SEARCH | Partial | Missing | [TEST_RESULTS.md:66](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-SEARCH-C1DC18831B | Title: "XSS Vulnerability in Search Function" | SEARCH | Partial | Missing | [TEST_RESULTS.md:55](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-SEARCH-C5CAD8F930 | Future-Ready: Complete foundation for OpenAI, Cohere, or local model integration | SEARCH | Partial | Missing | [README.md:82](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-SEARCH-C6790C6F04 | Search Capabilities: Multiple search strategies | SEARCH | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:127](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-SEARCH-C7235A4FD3 | Fallback to LIKE queries (FTS5 not available) | SEARCH | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:45](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-SEARCH-CD72B13E6C | Result: Successfully retrieved SQL injection vulnerability | SEARCH | Partial | Missing | [TEST_RESULTS.md:64](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-SEARCH-CDF9C19088 | Search by Category and Tags | SEARCH | Partial | Missing | [examples/basic_usage.md:255](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) |
| TB4-SEARCH-CEC8BF0E14 | Result: Successfully found 1 related memory entry | SEARCH | Partial | Missing | [TEST_RESULTS.md:87](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-SEARCH-CF2C8F6DC0 | Metadata filters | SEARCH | Partial | Missing | [docs/v4/SPECIFICATION.md:339](SPECIFICATION.md) |
| TB4-SEARCH-D1E5B9AF89 | Regular Searches: Search for similar issues to avoid duplication | SEARCH | Partial | Missing | [examples/basic_usage.md:312](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) |
| TB4-SEARCH-D280A97C82 | Static analysis results | SEARCH | Partial | Missing | [docs/v4/SPECIFICATION.md:379](SPECIFICATION.md) |
| TB4-SEARCH-D703060BB1 | Fallback: Gracefully falls back to LIKE search when FTS5 unavailable | SEARCH | Partial | Missing | [TEST_RESULTS.md:74](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-SEARCH-D8303292F8 | Implement remaining documented memory and search capabilities. | SEARCH | Partial | Missing | [docs/v4/SPECIFICATION.md:829](SPECIFICATION.md) |
| TB4-SEARCH-DA50587116 | Boolean Queries: Complex search expressions | SEARCH | Partial | Missing | [_pages/advanced-features.md:58](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-SEARCH-E4BB842B30 | Strings, imports, exports, and symbols | SEARCH | Partial | Missing | [docs/v4/SPECIFICATION.md:377](SPECIFICATION.md) |
| TB4-SEARCH-E50D966B2D | Vulnerability research | SEARCH | Partial | Missing | [_pages/contributing.md:124](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-SEARCH-E7D3275030 | Data Retrieval: Fixed data retrieval with correct field access | SEARCH | Partial | Missing | [_pages/release-log.md:59](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-SEARCH-EAA44CCC20 | Context Summary: ✅ PASSED | SEARCH | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:46](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-SEARCH-EC60F682E3 | Vulnerability reproduction evidence | SEARCH | Partial | Missing | [docs/v4/SPECIFICATION.md:385](SPECIFICATION.md) |
| TB4-SEARCH-EC8BA3DC0A | Search by semantic/FTS-style text, exact text, tags, category, priority, confidence, and session. | SEARCH | Partial | Missing | [docs/IMPLEMENTATION_PARITY.md:13](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/IMPLEMENTATION_PARITY.md) |
| TB4-SEARCH-ECE33EC829 | search_memories - Advanced search with multiple strategies | SEARCH | Partial | Missing | [README.md:106](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-SEARCH-EDC24F4438 | Vulnerability Analysis: Deep-dive vulnerability research | SEARCH | Partial | Missing | [_pages/advanced-features.md:33](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-SEARCH-F0B2C06EE2 | Priority-based Search: Filter by threat level and priority | SEARCH | Partial | Missing | [_pages/advanced-features.md:51](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-SEARCH-F387C61A66 | Binary metadata | SEARCH | Partial | Missing | [docs/v4/SPECIFICATION.md:376](SPECIFICATION.md) |
| TB4-SEARCH-F4EDE32AC6 | Patch analysis | SEARCH | Partial | Missing | [docs/v4/SPECIFICATION.md:386](SPECIFICATION.md) |
| TB4-SEARCH-F62D0F56A0 | Temporal Search: Time-based filtering and analysis | SEARCH | Partial | Missing | [_pages/advanced-features.md:53](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-SEARCH-F7E30388A7 | Before you re-read code, search | SEARCH | Partial | Missing | [skills/tinybrain-code-review/SKILL.md:57](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-code-review/SKILL.md) |
| TB4-SEARCH-F9A93D46FA | search_history - Search tracking | SEARCH | Partial | Missing | [TEST_RESULTS.md:132](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-SECURITY-0A0FC50344 | Description: The product does not validate or incorrectly validates input | SECURITY | Partial | Missing | [_pages/security-patterns.md:28](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-SECURITY-110F9D2552 | Code injection vulnerabilities | SECURITY | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:257](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-SECURITY-14D2829441 | Hardcoded encryption keys or secrets | SECURITY | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:69](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-SECURITY-174D285DCB | Cryptographic Intelligence: Certificate analysis, encryption strength assessment | SECURITY | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:31](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-SECURITY-1A7A321DC0 | Data Encryption: Add encryption for sensitive intelligence data | SECURITY | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:236](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-SECURITY-21377AA53D | Encryption Support: Built-in encryption capabilities | SECURITY | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:148](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-SECURITY-271EBC59EC | T1600: Weaken Encryption | SECURITY | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:155](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-SECURITY-2752140028 | Exfiltration: Data compressed, data encrypted, exfiltration over alternative protocol | SECURITY | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:54](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-SECURITY-285FB35787 | Mitigations: Input validation, bounds checking, type checking | SECURITY | Partial | Missing | [_pages/security-patterns.md:31](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-SECURITY-2C883C19D1 | Encryption: Use encryption for all stored assessment data | SECURITY | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:256](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-SECURITY-315F9F906A | T1573: Encrypted Channel | SECURITY | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:128](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-SECURITY-3224F91915 | Missing input validation | SECURITY | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:115](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-SECURITY-34BA0F37A2 | Input Validation: Command injection, path traversal | SECURITY | Partial | Missing | [_pages/security-patterns.md:107](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-SECURITY-371CA1FD27 | sci: Sensitive Compartmented Information | SECURITY | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:195](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-SECURITY-3828268D74 | CWE-20: Improper Input Validation | SECURITY | Partial | Missing | [_docs/security-patterns/CWE_SECURITY_PATTERNS.md:51](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_SECURITY_PATTERNS.html) |
| TB4-SECURITY-3AD70E3C01 | JSON schema validation working | SECURITY | Partial | Missing | [TEST_RESULTS.md:159](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-SECURITY-43058E0BD1 | Input Validation Smells: | SECURITY | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:412](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-SECURITY-44D761A948 | Input Validation: Superglobal vulnerabilities, type juggling | SECURITY | Partial | Missing | [_pages/security-patterns.md:92](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-SECURITY-46A3D7AD12 | Patterns: Buffer overflow, format string, integer overflow | SECURITY | Partial | Missing | [_pages/security-patterns.md:30](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-SECURITY-48A01EFC1A | defense_information: Defense and military information | SECURITY | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:189](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-SECURITY-49C5BA18E8 | Secret | SECURITY | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:38](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-SECURITY-4EC42D983C | eyes_only: For your eyes only information | SECURITY | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:198](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-SECURITY-57C68FA908 | All parameters properly validated | SECURITY | Partial | Missing | [TEST_RESULTS.md:157](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-SECURITY-5BB0C99D80 | Entropy Analysis: Detect packed or encrypted content | SECURITY | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:141](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-SECURITY-61B4C39324 | Input validation requirements | SECURITY | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:204](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-SECURITY-62B861163B | intelligence_information: Intelligence community information | SECURITY | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:190](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-SECURITY-62F198BA8A | Use PGP encryption if possible | SECURITY | Partial | Missing | [_pages/contributing.md:197](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-SECURITY-654A422126 | Top Secret | SECURITY | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:39](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-SECURITY-721FF59F69 | national_security: National security information | SECURITY | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:188](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-SECURITY-749EFD4243 | SQL injection prevention (parameterized queries) | SECURITY | Partial | Missing | [TEST_RESULTS.md:158](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-SECURITY-750FD3519C | Encryption: Encrypt data in transit and at rest | SECURITY | Partial | Missing | [_pages/ai-integration.md:333](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-SECURITY-80A80E65BC | codeword: Codeword classified information | SECURITY | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:197](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-SECURITY-89BAC466A0 | Injection Vulnerabilities: SQL injection, LDAP injection, XPath injection | SECURITY | Partial | Missing | [_pages/security-patterns.md:76](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-SECURITY-8CAC5CF796 | sap: Special Access Programs | SECURITY | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:196](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-SECURITY-94FAA36B64 | Description: "Both vulnerabilities involve input validation issues" | SECURITY | Partial | Missing | [TEST_RESULTS.md:83](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-SECURITY-96A0988F2E | Protection against injection vulnerabilities | SECURITY | Partial | Missing | [docs/v4/SPECIFICATION.md:664](SPECIFICATION.md) |
| TB4-SECURITY-9C75A50881 | Impact: Data encrypted for impact, data destruction, service stop | SECURITY | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:55](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-SECURITY-9DE71BF98B | Mitigations: Prepared statements, parameterized queries, input validation | SECURITY | Partial | Missing | [_pages/security-patterns.md:25](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-SECURITY-9EAF72B107 | Mitigations: Input validation, command whitelisting, parameterization | SECURITY | Partial | Missing | [_pages/security-patterns.md:37](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-SECURITY-A6262F2993 | Encrypt sensitive analysis data | SECURITY | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:376](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-SECURITY-AC268EFE6D | Inadequate input validation | SECURITY | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:172](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-SECURITY-B218531132 | Input Validation: Pickle deserialization, eval() usage | SECURITY | Partial | Missing | [_pages/security-patterns.md:99](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-SECURITY-B8AFA8A666 | Encryption Analysis: Identify and analyze encryption | SECURITY | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:164](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-SECURITY-BDB76B87A5 | Input Validation: Missing validation, improper sanitization | SECURITY | Partial | Missing | [_pages/security-patterns.md:80](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-SECURITY-BE9CDBC39B | 4-Level Classification: Unclassified to Top Secret | SECURITY | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:146](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-SECURITY-C04C9AB59F | Encrypted Communications: Encrypted communication analysis | SECURITY | Partial | Missing | [_pages/intelligence.md:31](https://rainmana.github.io/tinybrain/intelligence/) |
| TB4-SECURITY-C171D105DE | Missing encryption for sensitive data | SECURITY | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:71](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-SECURITY-C811EEBA5C | Cryptography: Weak random number generation, improper encryption | SECURITY | Partial | Missing | [_pages/security-patterns.md:86](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-SECURITY-C8FD6BF483 | classified: Classified government information | SECURITY | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:187](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-SECURITY-CA8007288D | compartmented: Compartmented information | SECURITY | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:194](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-SECURITY-D41B74BE09 | Protection against unsafe artifact rendering | SECURITY | Partial | Missing | [docs/v4/SPECIFICATION.md:663](SPECIFICATION.md) |
| TB4-SECURITY-D8EE049B1F | Cryptography: Weak random generation, improper encryption | SECURITY | Partial | Missing | [_pages/security-patterns.md:106](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-SECURITY-DC8F6FD987 | Mitigations: Input validation, output encoding, CSP headers | SECURITY | Partial | Missing | [_pages/security-patterns.md:19](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-SECURITY-DFC09544F0 | Impact: Code execution, data corruption, denial of service | SECURITY | Partial | Missing | [_pages/security-patterns.md:29](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-SECURITY-E36FE1DBCD | CWE-311: Missing Encryption of Sensitive Data | SECURITY | Partial | Missing | [_docs/security-patterns/CWE_SECURITY_PATTERNS.md:298](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_SECURITY_PATTERNS.html) |
| TB4-SECURITY-E8571E039C | Cryptographic Issues: Weak encryption, improper key management | SECURITY | Partial | Missing | [_pages/security-patterns.md:79](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-SECURITY-ED836CC1FC | law_enforcement: Law enforcement sensitive information | SECURITY | Partial | Missing | [ENHANCED_MEMORY_CATEGORIES.md:191](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) |
| TB4-SECURITY-F546BA014C | Input validation | SECURITY | Partial | Missing | [docs/v4/SPECIFICATION.md:659](SPECIFICATION.md) |
| TB4-SECURITY-FD2FF5D49B | T1486: Data Encrypted for Impact | SECURITY | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:73](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-SECURITY-FE040CE841 | Encryption and obfuscation detection | SECURITY | Partial | Missing | [REVERSE_ENGINEERING_FRAMEWORK.md:36](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) |
| TB4-SECURITY-FEA59782FB | Encryption Patterns: Analyze encryption patterns | SECURITY | Partial | Missing | [INSIGHT_MAPPING_FRAMEWORK.md:183](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) |
| TB4-SEMANTIC-0062BB3F52 | AI-Enhanced Search: Semantic search with embeddings | SEMANTIC | Partial | Missing | [_pages/release-log.md:218](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-SEMANTIC-04BAEA2DDE | Pattern Matching: Pattern-based search capabilities | SEMANTIC | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:305](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-SEMANTIC-0F0C467F93 | Embedding Generation: Generate embeddings for text (placeholder for AI integration) | SEMANTIC | Partial | Missing | [README.md:80](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-SEMANTIC-1D55AFC75F | Semantic Search: Vector embeddings for similarity search | SEMANTIC | Partial | Missing | [_docs/ADVANCED_FEATURES.md:162](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-SEMANTIC-1EFFEE3694 | Semantic Search: AI-powered meaning-based search | SEMANTIC | Partial | Missing | [_pages/advanced-features.md:49](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-SEMANTIC-2F4B0FF82F | Geographic Search: Location-based search capabilities | SEMANTIC | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:307](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-SEMANTIC-41EC870A77 | Vector search | SEMANTIC | Partial | Missing | [docs/v4/SPECIFICATION.md:770](SPECIFICATION.md) |
| TB4-SEMANTIC-48BB94FF46 | generate_embedding - Generate embeddings for text | SEMANTIC | Partial | Missing | [README.md:147](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-SEMANTIC-55373E64A5 | Semantic and vector search | SEMANTIC | Partial | Missing | [docs/v4/SPECIFICATION.md:334](SPECIFICATION.md) |
| TB4-SEMANTIC-5A1545C9DC | Similarity Calculation: Calculate semantic similarity between embeddings | SEMANTIC | Partial | Missing | [README.md:81](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-SEMANTIC-6030190C65 | Semantic Search: AI-powered memory search using embeddings for conceptual similarity | SEMANTIC | Partial | Missing | [README.md:79](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-SEMANTIC-6AD52B9949 | semantic_search - AI-powered semantic search | SEMANTIC | Partial | Missing | [README.md:146](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-SEMANTIC-6EA3CD4D02 | Temporal Search: Time-based search capabilities | SEMANTIC | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:306](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-SEMANTIC-87C228396A | Hybrid retrieval | SEMANTIC | Partial | Missing | [docs/v4/SPECIFICATION.md:342](SPECIFICATION.md) |
| TB4-SEMANTIC-A271C98BEE | Tool: generate_embedding; Required args: text; Use: Generate an embedding for text. | SEMANTIC | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:106](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-SEMANTIC-A54F2F129B | calculate_similarity - Calculate embedding similarity | SEMANTIC | Partial | Missing | [README.md:148](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-SEMANTIC-AFCAB7E431 | Contextual Search: Context-aware search capabilities | SEMANTIC | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:303](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-SEMANTIC-BB6DB57A5E | Attribution Search: Attribution-based search capabilities | SEMANTIC | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:308](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-SEMANTIC-BE63D3A7BC | Tool: calculate_similarity; Required args: embedding1, embedding2; Use: Cosine similarity between two embeddings. | SEMANTIC | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:107](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-SEMANTIC-C8957CA6CC | Full-Text Search: FTS5 virtual tables for semantic search | SEMANTIC | Partial | Missing | [README.md:582](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-SEMANTIC-E4BEF53877 | Search: Full-text and semantic search capabilities | SEMANTIC | Partial | Missing | [_pages/advanced-features.md:22](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-SEMANTIC-E74A6DD76D | Intelligent Querying: Semantic search across attack techniques and procedures | SEMANTIC | Partial | Missing | [README.md:41](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-SEMANTIC-E7D0FC7F3D | Confidence Search: Confidence-based search capabilities | SEMANTIC | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:309](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-SEMANTIC-EB6D43B9F0 | Fuzzy Matching: Fuzzy string matching for intelligence | SEMANTIC | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:304](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-SESSION-05ADD665F3 | Session Management | SESSION | Partial | Missing | [README.md:412](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-SESSION-0D0AFCD255 | Create a Security Review Session | SESSION | Partial | Missing | [examples/basic_usage.md:7](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) |
| TB4-SESSION-0E8047D63D | Create Session: ✅ PASSED | SESSION | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:20](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-SESSION-136AA61594 | task_type: incident_response; Use for: Investigating/responding to an incident | SESSION | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:18](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-SESSION-149A2C1C0D | Assessment scope and authorization metadata | SESSION | Partial | Missing | [docs/v4/SPECIFICATION.md:323](SPECIFICATION.md) |
| TB4-SESSION-1959C04549 | Create security review session | SESSION | Partial | Missing | [examples/basic_usage.md:317](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) |
| TB4-SESSION-19B05DBC4B | Create Penetration Test Session | SESSION | Partial | Missing | [examples/basic_usage.md:72](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) |
| TB4-SESSION-1CE3EBEEC2 | Security Review: Code review and vulnerability assessment | SESSION | Partial | Missing | [_pages/advanced-features.md:30](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-SESSION-1E3264F629 | task_type: general; Use for: Anything that doesn't fit a specific type | SESSION | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:22](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-SESSION-1E68BCEAA8 | Create exploit development session | SESSION | Partial | Missing | [examples/basic_usage.md:331](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) |
| TB4-SESSION-2166678E80 | task_type: reverse_engineering; Use for: Reversing a binary, protocol, or format | SESSION | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:20](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-SESSION-22F9823FCC | Store Exploit Development Progress | SESSION | Partial | Missing | [examples/basic_usage.md:174](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) |
| TB4-SESSION-23F7301073 | One session per challenge/box. create_session with task_type: "penetration_test" | SESSION | Partial | Missing | [skills/tinybrain-ctf/SKILL.md:23](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-ctf/SKILL.md) |
| TB4-SESSION-2738FD546D | [ ] Session data exported successfully | SESSION | Partial | Missing | [test_scenarios/quick_test_guide.md:113](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/quick_test_guide.md) |
| TB4-SESSION-2B4381D3CC | Session Management: All features work within security-focused sessions | SESSION | Partial | Missing | [_docs/ADVANCED_FEATURES.md:173](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-SESSION-2F2F516124 | task_type: vulnerability_analysis; Use for: Analyzing a specific vulnerability or class | SESSION | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:16](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-SESSION-2FED4B2A39 | get_session - Retrieve session information | SESSION | Partial | Missing | [README.md:115](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-SESSION-3141BB11FD | Session Operations ✅ | SESSION | Partial | Missing | [_pages/release-log.md:77](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-SESSION-32014B029F | [ ] Session created with proper metadata | SESSION | Partial | Missing | [test_scenarios/quick_test_guide.md:106](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/quick_test_guide.md) |
| TB4-SESSION-3400140D12 | 4 sessions created | SESSION | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:55](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-SESSION-34957E83B9 | Details: | SESSION | Partial | Missing | [TEST_RESULTS.md:35](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-SESSION-42D82ED7AA | Task Type: "security_review" | SESSION | Partial | Missing | [TEST_RESULTS.md:37](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-SESSION-470875E2C9 | Status: "active" | SESSION | Partial | Missing | [TEST_RESULTS.md:38](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-SESSION-47731566E3 | Complete session export with all data intact | SESSION | Partial | Missing | [test_scenarios/code_review_test.md:155](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/code_review_test.md) |
| TB4-SESSION-48FF51FD6D | Incident Response: Security incident handling | SESSION | Partial | Missing | [_pages/advanced-features.md:35](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-SESSION-4E48206DB8 | Threat Modeling: System threat analysis | SESSION | Partial | Missing | [_pages/advanced-features.md:34](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-SESSION-5177C10954 | create_session - Create new security assessment sessions | SESSION | Partial | Missing | [README.md:114](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-SESSION-52A244FD93 | ✅ Session data exported | SESSION | Partial | Missing | [test_scenarios/quick_test_guide.md:85](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/quick_test_guide.md) |
| TB4-SESSION-53D7972AE3 | Persistent context across sessions | SESSION | Partial | Missing | [docs/v4/SPECIFICATION.md:328](SPECIFICATION.md) |
| TB4-SESSION-5515954B2C | End-of-session data dumps. Storing everything at the end defeats the durability purpose | SESSION | Partial | Missing | [skills/using-tinybrain/SKILL.md:123](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/SKILL.md) |
| TB4-SESSION-59D84981D0 | Session creation with metadata. | SESSION | Partial | Missing | [docs/TESTING.md:19](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/TESTING.md) |
| TB4-SESSION-61CA266128 | Session data stored correctly | SESSION | Partial | Missing | [TEST_RESULTS.md:136](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-SESSION-6E7B5C0315 | Tool: list_sessions; Required args: —; Use: List sessions; optional task_type, status, limit. Call this to orient. | SESSION | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:13](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-SESSION-7682438229 | Create Exploit Development Session | SESSION | Partial | Missing | [examples/basic_usage.md:142](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) |
| TB4-SESSION-7748E9DD9B | Metadata Storage: Rich metadata for session context | SESSION | Partial | Missing | [_pages/advanced-features.md:42](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-SESSION-774E2BD0AD | session_id - Associated session | SESSION | Partial | Missing | [_docs/ADVANCED_FEATURES.md:91](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-SESSION-78ECD48B47 | Tag Consistently: Use consistent tagging conventions across sessions | SESSION | Partial | Missing | [examples/basic_usage.md:308](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) |
| TB4-SESSION-7D927B5FE6 | Tool: create_memory (alias store_memory); Required args: session_id, title, content, category; Use: Store a finding. Optional: priority, confidence, tags, source, content_type, intelligence_type, threat_level, mitre_tactic, mitre_technique. | SESSION | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:19](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-SESSION-7DF225A426 | Session lifecycle management | SESSION | Partial | Missing | [docs/v4/SPECIFICATION.md:324](SPECIFICATION.md) |
| TB4-SESSION-8F31B686D2 | Test: Create security review session | SESSION | Partial | Missing | [TEST_RESULTS.md:33](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-SESSION-90512E282C | Result: Session created with ID session_1759889469326412000 | SESSION | Partial | Missing | [TEST_RESULTS.md:34](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-SESSION-91B9E1F2EE | Orient and open a session. Check list_sessions for prior reviews of this codebase; | SESSION | Partial | Missing | [skills/tinybrain-code-review/SKILL.md:24](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-code-review/SKILL.md) |
| TB4-SESSION-92101ECBAC | Store Reconnaissance Data | SESSION | Partial | Missing | [examples/basic_usage.md:86](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) |
| TB4-SESSION-94F48A5AA2 | Store Security Findings | SESSION | Partial | Missing | [examples/basic_usage.md:21](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) |
| TB4-SESSION-9AF3AD4DAB | task_type: malware_analysis; Use for: Analyzing malware behavior/structure | SESSION | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:21](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-SESSION-9FCE87D259 | Store Exploit Techniques | SESSION | Partial | Missing | [examples/basic_usage.md:104](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) |
| TB4-SESSION-A49ABF7E07 | Store Vulnerability Analysis | SESSION | Partial | Missing | [examples/basic_usage.md:156](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) |
| TB4-SESSION-A619DBA06E | Store Payload Information | SESSION | Partial | Missing | [examples/basic_usage.md:122](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) |
| TB4-SESSION-AD45A20BDD | list_sessions - List all sessions with filtering | SESSION | Partial | Missing | [README.md:116](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-SESSION-AE0241B107 | Tool: create_session; Required args: name, task_type; Use: Start an engagement. Optional: description, intelligence_type, classification, threat_level, metadata. | SESSION | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:11](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-SESSION-AE77A1B39C | Exploit Development: Creating proof-of-concept exploits | SESSION | Partial | Missing | [_pages/advanced-features.md:32](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-SESSION-AE91DA1737 | List Sessions: Fixed list_sessions method to use in-memory filtering | SESSION | Partial | Missing | [_pages/release-log.md:57](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-SESSION-B2B7AD3FEA | ✅ Session created successfully | SESSION | Partial | Missing | [test_scenarios/quick_test_guide.md:80](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/quick_test_guide.md) |
| TB4-SESSION-B4F344E86A | Open a session — create_session with the right task_type (and, for intel work, | SESSION | Partial | Missing | [skills/using-tinybrain/SKILL.md:39](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/SKILL.md) |
| TB4-SESSION-B966A529BA | Multi-session Support: Work on multiple assessments simultaneously | SESSION | Partial | Missing | [_pages/advanced-features.md:39](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-SESSION-BAAAB0E3F1 | Session ID: session_1759891937447341000 | SESSION | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:21](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-SESSION-BE56530DF0 | Name: "Security Code Review Test" | SESSION | Partial | Missing | [TEST_RESULTS.md:36](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-SESSION-C29E29A616 | List Sessions | SESSION | Partial | Missing | [README.md:418](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-SESSION-C5CF9F599E | task_type: penetration_test; Use for: Authorized penetration test of an in-scope target | SESSION | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:14](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-SESSION-CE7FE03B40 | Tool: get_session; Required args: session_id; Use: Fetch one session. | SESSION | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:12](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-SESSION-CEA5FF0082 | Sessions: 1 main session | SESSION | Partial | Missing | [test_scenarios/quick_test_guide.md:73](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/quick_test_guide.md) |
| TB4-SESSION-D072D56A8A | Status: active | SESSION | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:23](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-SESSION-D2892AFFE4 | Session Management ✅ | SESSION | Partial | Missing | [_pages/release-log.md:74](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-SESSION-D471836A15 | sessions - Session management | SESSION | Partial | Missing | [TEST_RESULTS.md:128](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-SESSION-D818CCA53F | Session handling | SESSION | Partial | Missing | [_pages/contributing.md:109](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-SESSION-D960C76642 | Open an intelligence session. create_session with task_type: "intelligence_analysis", | SESSION | Partial | Missing | [skills/tinybrain-threat-intel/SKILL.md:25](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-threat-intel/SKILL.md) |
| TB4-SESSION-DB7C256A35 | Independent security engagements | SESSION | Partial | Missing | [docs/v4/SPECIFICATION.md:322](SPECIFICATION.md) |
| TB4-SESSION-E0A74147A8 | task_type: threat_modeling; Use for: Modeling threats against a system (defensive) | SESSION | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:17](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-SESSION-E3902D45B2 | Session export. | SESSION | Partial | Missing | [docs/TESTING.md:24](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/TESTING.md) |
| TB4-SESSION-E3D25F2B4A | Penetration Test: Active security testing | SESSION | Partial | Missing | [_pages/advanced-features.md:31](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-SESSION-E62CAB730A | A working TinyBrain session with real security findings | SESSION | Partial | Missing | [test_scenarios/quick_test_guide.md:119](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/quick_test_guide.md) |
| TB4-SESSION-E63F8D8BC8 | Session import and export | SESSION | Partial | Missing | [docs/v4/SPECIFICATION.md:314](SPECIFICATION.md) |
| TB4-SESSION-E699B733F3 | Create penetration test session | SESSION | Partial | Missing | [examples/basic_usage.md:324](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) |
| TB4-SESSION-E7FDC9111D | task_type: security_review; Use for: General security review of a system or design | SESSION | Partial | Missing | [skills/using-tinybrain/references/memory-hygiene.md:13](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) |
| TB4-SESSION-E8AA5CA4C8 | Intelligence Analysis: Intelligence gathering and analysis | SESSION | Partial | Missing | [_pages/advanced-features.md:36](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-SESSION-EB39377190 | 4. Create a Session (MCP) | SESSION | Partial | Missing | [_pages/getting-started.md:81](https://rainmana.github.io/tinybrain/getting-started/) |
| TB4-SESSION-EBB522BCB0 | Sessions: 1 | SESSION | Partial | Missing | [TEST_RESULTS.md:93](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-SESSION-EC952BD003 | express-session: Session management | SESSION | Partial | Missing | [test_scenarios/code_review_test.md:21](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/code_review_test.md) |
| TB4-SESSION-ECE49FDB3F | ✅ Session Creation - Security review session established | SESSION | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:150](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-SESSION-EF186D0424 | Step 1: Initialize TinyBrain Session | SESSION | Partial | Missing | [test_scenarios/code_review_test.md:8](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/code_review_test.md) |
| TB4-SESSION-F0EA306A92 | Comprehensive TinyBrain session with all features tested | SESSION | Partial | Missing | [test_scenarios/code_review_test.md:203](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/code_review_test.md) |
| TB4-SESSION-F576246FAD | Engagements, sessions, scopes, and tasks | SESSION | Partial | Missing | [docs/v4/SPECIFICATION.md:278](SPECIFICATION.md) |
| TB4-SESSION-FCAA235462 | Task Type: security_review | SESSION | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:22](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-TASK-02A10A12BA | Status Transitions: Automatic timestamp management (started_at, completed_at) | TASK | Partial | Missing | [_docs/ADVANCED_FEATURES.md:42](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-TASK-0C519645AF | create_task_progress - Create task progress entries | TASK | Partial | Missing | [README.md:117](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-TASK-152C31AE97 | list_task_progress - List task progress entries | TASK | Partial | Missing | [README.md:119](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-TASK-1772DC516A | Example Usage: | TASK | Partial | Missing | [_docs/ADVANCED_FEATURES.md:52](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-TASK-17BA4F981E | task_name - Task name | TASK | Partial | Missing | [_docs/ADVANCED_FEATURES.md:101](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-TASK-27F3E0AFB4 | Tool: list_task_progress; Required args: session_id; Use: List a session's tasks; optional status. | TASK | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:57](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-TASK-2B80292AA9 | Detailed Notes: Add context and progress notes | TASK | Partial | Missing | [_docs/ADVANCED_FEATURES.md:44](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-TASK-2F853E247E | get_task_progress - Retrieve task details | TASK | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:109](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-TASK-3338D83625 | Progress Tracking: Monitor task completion and milestones | TASK | Partial | Missing | [_pages/advanced-features.md:40](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-TASK-363F394721 | Task progress | TASK | Partial | Missing | [docs/v4/SPECIFICATION.md:325](SPECIFICATION.md) |
| TB4-TASK-37A2A45CB5 | Update Task Progress | TASK | Partial | Missing | [examples/basic_usage.md:237](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) |
| TB4-TASK-461F11E8C8 | stage (string): Current stage | TASK | Partial | Missing | [_pages/api-reference.md:251](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-TASK-4C8B0DF2D6 | ✅ Task progress updated | TASK | Partial | Missing | [test_scenarios/quick_test_guide.md:83](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/quick_test_guide.md) |
| TB4-TASK-525BBFFA98 | update_task_progress - Update task status | TASK | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:111](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-TASK-5774F640E3 | Progress Tracking: Shared task progress across all assistants | TASK | Partial | Missing | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md:244](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) |
| TB4-TASK-57A727C807 | Tool: update_task_progress; Required args: session_id+task_name (or task_id), stage, status; Use: Advance a task. | TASK | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:55](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-TASK-57F7B7AE97 | 2 task progress entries | TASK | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:57](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-TASK-59269F9281 | status (string): Task status | TASK | Partial | Missing | [_pages/api-reference.md:252](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-TASK-626AE4E7E9 | session_id - Associated session | TASK | Partial | Missing | [_docs/ADVANCED_FEATURES.md:100](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-TASK-63BB31F638 | notes (string, optional): Task notes | TASK | Partial | Missing | [_pages/api-reference.md:254](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-TASK-67FDF11F0A | Task Lifecycle Management: Track tasks from pending to completed | TASK | Partial | Missing | [_docs/ADVANCED_FEATURES.md:40](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-TASK-69569F0C8C | update_task_progress - Update task progress | TASK | Partial | Missing | [README.md:118](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-TASK-6C9D531649 | status (string, optional): New status | TASK | Partial | Missing | [_pages/api-reference.md:277](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-TASK-6FE6F68B22 | create_task_progress - Track multi-stage tasks | TASK | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:108](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-TASK-746DD7DC4B | Task Progress: Track multi-stage security assessment progress | TASK | Partial | Missing | [_pages/ai-integration.md:25](https://rainmana.github.io/tinybrain/ai-integration/) |
| TB4-TASK-74B1987B79 | Stage tracking: "Initial Discovery" | TASK | Partial | Missing | [TEST_RESULTS.md:118](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-TASK-78E0FC8529 | Task progress create, update, and list. | TASK | Partial | Missing | [docs/TESTING.md:23](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/TESTING.md) |
| TB4-TASK-7A9DD19F44 | Task Progress: Track multi-stage security tasks | TASK | Partial | Missing | [_pages/release-log.md:216](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-TASK-7AA2DAE605 | Stage Tracking: Monitor progress through different assessment stages | TASK | Partial | Missing | [_docs/ADVANCED_FEATURES.md:41](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-TASK-7D04C6C1CE | stage (string, optional): New stage | TASK | Partial | Missing | [_pages/api-reference.md:276](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-TASK-7E02DE0B61 | created_at - Creation timestamp | TASK | Partial | Missing | [_docs/ADVANCED_FEATURES.md:108](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-TASK-7E70666B92 | progress_percentage - Completion percentage (0-100) | TASK | Partial | Missing | [_docs/ADVANCED_FEATURES.md:104](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-TASK-7F13CD7CC9 | Tool: create_task_progress; Required args: session_id, task_name, stage, status; Use: Start tracking a multi-stage task. Optional progress_percentage, notes. | TASK | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:54](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-TASK-8912F1D607 | progress_percentage (integer, optional): New progress percentage | TASK | Partial | Missing | [_pages/api-reference.md:278](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-TASK-8AD92FC375 | task_progress - Task progress tracking | TASK | Partial | Missing | [TEST_RESULTS.md:133](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-TASK-8CCE005239 | Task progress create/update/list/get for multi-stage assessment work. | TASK | Partial | Missing | [docs/IMPLEMENTATION_PARITY.md:16](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/IMPLEMENTATION_PARITY.md) |
| TB4-TASK-8CF8AF622E | Progress percentage: 25% | TASK | Partial | Missing | [TEST_RESULTS.md:120](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-TASK-8E992FC47A | task_name (string): Task name | TASK | Partial | Missing | [_pages/api-reference.md:250](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-TASK-9428351E35 | progress_percentage (integer, optional): Progress percentage (0-100) | TASK | Partial | Missing | [_pages/api-reference.md:253](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-TASK-94F900ABFF | Test: Create and manage multi-stage security tasks | TASK | Partial | Missing | [TEST_RESULTS.md:114](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-TASK-96102C8986 | id - Unique task identifier | TASK | Partial | Missing | [_docs/ADVANCED_FEATURES.md:99](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-TASK-96EAED58C2 | session_id (string): Session identifier | TASK | Partial | Missing | [_pages/api-reference.md:249](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-TASK-9AF1ACB298 | Task name: "Vulnerability Assessment" | TASK | Partial | Missing | [TEST_RESULTS.md:117](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-TASK-9B9877DC28 | notes - Progress notes | TASK | Partial | Missing | [_docs/ADVANCED_FEATURES.md:105](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-TASK-9CCBFB9A77 | Status management: "in_progress" | TASK | Partial | Missing | [TEST_RESULTS.md:119](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-TASK-9F7D9EF476 | Task Progress: 7 stages with updates | TASK | Partial | Missing | [test_scenarios/code_review_test.md:146](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/code_review_test.md) |
| TB4-TASK-A456F5BC83 | Task Progress Tracking: ✅ PASSED | TASK | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:37](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-TASK-A924256DA7 | stage - Current stage | TASK | Partial | Missing | [_docs/ADVANCED_FEATURES.md:102](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-TASK-AE74CB4C6E | Update Progress: Track task progress for long-running security assessments | TASK | Partial | Missing | [examples/basic_usage.md:310](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) |
| TB4-TASK-B273418321 | Progress Percentage: Track completion percentage (0-100%) | TASK | Partial | Missing | [_docs/ADVANCED_FEATURES.md:43](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-TASK-B743158AAA | [ ] Task progress tracking set up | TASK | Partial | Missing | [test_scenarios/quick_test_guide.md:107](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/quick_test_guide.md) |
| TB4-TASK-BD2B8AB627 | Tool: get_task_progress; Required args: task_id; Use: Fetch one task. | TASK | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:56](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-TASK-C02D183BC9 | create_task_progress - Create a new task progress entry | TASK | Partial | Missing | [_docs/ADVANCED_FEATURES.md:48](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-TASK-C82BCB2283 | started_at - When task started (nullable) | TASK | Partial | Missing | [_docs/ADVANCED_FEATURES.md:106](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-TASK-C8426EE630 | task_id (string): Task identifier | TASK | Partial | Missing | [_pages/api-reference.md:275](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-TASK-C938596E74 | ✅ Task progress lifecycle management | TASK | Partial | Missing | [_docs/ADVANCED_FEATURES.md:145](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-TASK-CCE5739450 | Milestones | TASK | Partial | Missing | [docs/v4/SPECIFICATION.md:326](SPECIFICATION.md) |
| TB4-TASK-CDD23717FB | Notes and progress tracking | TASK | Partial | Missing | [TEST_RESULTS.md:122](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-TASK-CDD77C66C9 | status - Task status (pending, in_progress, completed, failed, blocked) | TASK | Partial | Missing | [_docs/ADVANCED_FEATURES.md:103](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-TASK-D09D03DA6B | Progress percentage tracking | TASK | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:39](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-TASK-D1A9EFF0C1 | Features: | TASK | Partial | Missing | [TEST_RESULTS.md:116](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-TASK-D4924E4D53 | notes (string, optional): Updated notes | TASK | Partial | Missing | [_pages/api-reference.md:279](https://rainmana.github.io/tinybrain/api-reference/) |
| TB4-TASK-DBB3244B4B | Automatic timestamp management (started_at set) | TASK | Partial | Missing | [TEST_RESULTS.md:121](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-TASK-DCA39A1C39 | completed_at - When task completed (nullable) | TASK | Partial | Missing | [_docs/ADVANCED_FEATURES.md:107](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-TASK-DDDCE0DEAD | Task Progress: 5 stages with updates | TASK | Partial | Missing | [test_scenarios/quick_test_guide.md:76](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/quick_test_guide.md) |
| TB4-TASK-E05D58031C | updated_at - Last update timestamp | TASK | Partial | Missing | [_docs/ADVANCED_FEATURES.md:109](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-TASK-E32D5EBE25 | list_task_progress - List all tasks | TASK | Partial | Missing | [INTEGRATION_TEST_RESULTS.md:110](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) |
| TB4-TASK-E57CF79533 | Set up task progress tracking | TASK | Partial | Missing | [_docs/ai-integration/CURSOR_SETUP.md:102](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) |
| TB4-TASK-EE448F9761 | update_task_progress - Track multi-stage tasks | TASK | Partial | Missing | [TEST_RESULTS.md:30](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-TASK-EEC82B86D4 | Result: Successfully created task with ID task_1759890247952128000 | TASK | Partial | Missing | [TEST_RESULTS.md:115](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) |
| TB4-TASK-F9E15AE4DD | get_task_progress - Retrieve a specific task progress | TASK | Partial | Missing | [_docs/ADVANCED_FEATURES.md:49](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-TASK-FAAC0B5E69 | Task Progress: < 50ms CRUD operations | TASK | Partial | Missing | [_docs/ADVANCED_FEATURES.md:155](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-TASK-FD6DF64EC0 | list_task_progress - List tasks with optional status filtering | TASK | Partial | Missing | [_docs/ADVANCED_FEATURES.md:50](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-TASK-FDF7B66B45 | Status Filtering: List tasks by status (pending, in_progress, completed, failed, blocked) | TASK | Partial | Missing | [_docs/ADVANCED_FEATURES.md:45](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-TELEMETRY-0D67E0447E | Background diagnostic uploads | TELEMETRY | Uninvestigated | Missing | [docs/v4/SPECIFICATION.md:625](SPECIFICATION.md) |
| TB4-TELEMETRY-1CCF29B44A | Installation metrics | TELEMETRY | Uninvestigated | Missing | [docs/v4/SPECIFICATION.md:621](SPECIFICATION.md) |
| TB4-TELEMETRY-501877C8FF | Feature usage statistics | TELEMETRY | Uninvestigated | Missing | [docs/v4/SPECIFICATION.md:623](SPECIFICATION.md) |
| TB4-TELEMETRY-799CDD714C | No telemetry exists in the distributed application. | TELEMETRY | Uninvestigated | Missing | [docs/v4/SPECIFICATION.md:851](SPECIFICATION.md) |
| TB4-TELEMETRY-8607C094D0 | Developer-facing analytics events | TELEMETRY | Uninvestigated | Missing | [docs/v4/SPECIFICATION.md:626](SPECIFICATION.md) |
| TB4-TELEMETRY-A1785D84D7 | Device identifiers for analytics | TELEMETRY | Uninvestigated | Missing | [docs/v4/SPECIFICATION.md:622](SPECIFICATION.md) |
| TB4-TELEMETRY-AC2D703798 | Usage analytics | TELEMETRY | Uninvestigated | Missing | [docs/v4/SPECIFICATION.md:619](SPECIFICATION.md) |
| TB4-TELEMETRY-ACC8CB62B5 | User tracking | TELEMETRY | Uninvestigated | Missing | [docs/v4/SPECIFICATION.md:624](SPECIFICATION.md) |
| TB4-TELEMETRY-AFCA2FA79A | Remote operational monitoring data without a specifically requested integration | TELEMETRY | Uninvestigated | Missing | [docs/v4/SPECIFICATION.md:627](SPECIFICATION.md) |
| TB4-TELEMETRY-B62598696F | Crash reports | TELEMETRY | Uninvestigated | Missing | [docs/v4/SPECIFICATION.md:620](SPECIFICATION.md) |
| TB4-TELEMETRY-BFB95EF61D | There must be absolutely no telemetry. | TELEMETRY | Uninvestigated | Missing | [docs/v4/SPECIFICATION.md:64](SPECIFICATION.md) |
| TB4-TEMPLATE-01CFCE7FF9 | Intelligence Security Templates for TinyBrain | TEMPLATE | Partial | Missing | [INTELLIGENCE_SECURITY_TEMPLATES.md:1](https://rainmana.github.io/tinybrain/INTELLIGENCE_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-0288D0D296 | Prototype Pollution: Object prototype manipulation | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:119](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-03A458A71C | Buffer Overflow in C: | TEMPLATE | Partial | Missing | [_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.md:313](https://rainmana.github.io/tinybrain/_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-04973CE638 | Framework-Specific Vulnerability Template: | TEMPLATE | Partial | Missing | [_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.md:434](https://rainmana.github.io/tinybrain/_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.html) |
| TB4-TEMPLATE-04D9D758A6 | A03:2021 - Injection | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:57](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-08D09E74BA | Unsafe deserialization | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:116](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-08F750BF41 | Generate professional-quality reports and documentation | TEMPLATE | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:236](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-TEMPLATE-09A8F96BAA | Integer Issues: Integer overflow, signed/unsigned confusion | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:113](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-0C7B5A9AD5 | CWE-863: Incorrect Authorization | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_SECURITY_PATTERNS.md:386](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-0C933DE8C7 | Business Logic: Business logic vulnerability testing | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:71](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-0D00C2A86F | SIGINT Tools: Add SIGINT-specific tools and templates | TEMPLATE | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:356](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-TEMPLATE-0D55C5749A | CWE-330: Use of Insufficiently Random Values | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_SECURITY_PATTERNS.md:524](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-0E0374E80E | Sharing: Share templates across teams and organizations | TEMPLATE | Partial | Missing | [_pages/advanced-features.md:98](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-TEMPLATE-0E33E4F4D9 | Testing: Thoroughly test pattern effectiveness | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:198](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-0E8AE0CE2B | Add ethical guideline references | TEMPLATE | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:222](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-TEMPLATE-0EA965DE4E | Documentation: Comprehensive template documentation | TEMPLATE | Partial | Missing | [_pages/advanced-features.md:100](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-TEMPLATE-0FC8630C6D | Framework-Specific Assessment: | TEMPLATE | Partial | Missing | [_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.md:471](https://rainmana.github.io/tinybrain/_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.html) |
| TB4-TEMPLATE-10B1CBF7F2 | Error Handling Smells: | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:423](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-10C8867880 | Seasonal Patterns: Seasonal attack variations | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:181](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-10EDD936E5 | Security code reviews | TEMPLATE | Partial | Missing | [docs/v4/SPECIFICATION.md:424](SPECIFICATION.md) |
| TB4-TEMPLATE-1163A0F3FA | Tool: analyze_risk_correlation; Required args: session_id; Use: Correlate vulnerabilities into risk chains. | TEMPLATE | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:76](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-TEMPLATE-124839D043 | Technique Identification: Identify specific techniques and sub-techniques | TEMPLATE | Partial | Missing | [INTELLIGENCE_SECURITY_TEMPLATES.md:516](https://rainmana.github.io/tinybrain/INTELLIGENCE_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-12D2DF8250 | CWE-74: Injection | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_SECURITY_PATTERNS.md:314](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-13AA87589E | Structured JSON format for easy LLM parsing | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.md:11](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.html) |
| TB4-TEMPLATE-1407589E4F | Reference professional standards (NIST, ISO, OWASP) | TEMPLATE | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:184](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-TEMPLATE-140D9B8750 | Regular Updates: Keep patterns updated with latest threats | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:196](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-14A2BBA5CC | Vulnerability assessments | TEMPLATE | Partial | Missing | [docs/v4/SPECIFICATION.md:425](SPECIFICATION.md) |
| TB4-TEMPLATE-15C9536AEE | Impact: Data breach, data manipulation, privilege escalation | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:23](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-15F4361E8E | For Passport.js: | TEMPLATE | Partial | Missing | [test_scenarios/prompt_templates.md:103](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/prompt_templates.md) |
| TB4-TEMPLATE-1672C40716 | Exploit Code Template: | TEMPLATE | Partial | Missing | [_docs/security-patterns/TINYBRAIN_SECURITY_TEMPLATES.md:28](https://rainmana.github.io/tinybrain/_docs/security-patterns/TINYBRAIN_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-1686163BA9 | Campaign Patterns: Attack campaign timelines | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:182](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-16F575E41F | Templates: 2-3 custom vulnerability templates | TEMPLATE | Partial | Missing | [test_scenarios/code_review_test.md:148](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/code_review_test.md) |
| TB4-TEMPLATE-17FD8B177E | Cryptography Smells: | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:437](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-1817395214 | C Memory Management Issues: | TEMPLATE | Partial | Missing | [_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.md:335](https://rainmana.github.io/tinybrain/_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-1958E5AFDA | ISO 27001 standards adherence | TEMPLATE | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:200](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-TEMPLATE-1B059866C7 | Reverse Engineering Tools: Add reverse engineering tools and templates | TEMPLATE | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:357](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-TEMPLATE-1B7344B40C | IOC Template: Indicator of compromise format | TEMPLATE | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:66](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-TEMPLATE-1B8F5709F4 | APT Campaign Template | TEMPLATE | Partial | Missing | [INTELLIGENCE_SECURITY_TEMPLATES.md:169](https://rainmana.github.io/tinybrain/INTELLIGENCE_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-1BA2B3D9E1 | Internal network access | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:296](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-1C06865A75 | A06:2021 - Vulnerable and Outdated Components | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:60](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-1C38AA5749 | Search for patterns in target codebase | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:548](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-1FB251E8EE | Store CWE Findings: | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.md:43](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.html) |
| TB4-TEMPLATE-1FDEF67ED3 | Memory Management: Use-after-free, double-free | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:112](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-2044DFAE0D | Intelligence Templates: Intelligence gathering and analysis templates | TEMPLATE | Partial | Missing | [_pages/advanced-features.md:93](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-TEMPLATE-2044E87FB5 | Memory Storage Template: | TEMPLATE | Partial | Missing | [test_scenarios/prompt_templates.md:135](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/prompt_templates.md) |
| TB4-TEMPLATE-20B5042F3C | Customizable: Modify templates for specific needs | TEMPLATE | Partial | Missing | [_pages/advanced-features.md:96](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-TEMPLATE-20CDD601EC | Information Gathering: Reconnaissance and information collection | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:67](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-20EA776080 | Complete security assessment with 15-25 memory entries | TEMPLATE | Partial | Missing | [test_scenarios/prompt_templates.md:201](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/prompt_templates.md) |
| TB4-TEMPLATE-2134273601 | Unvalidated URL requests | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:294](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-21638654AC | Java Deserialization Vulnerabilities: | TEMPLATE | Partial | Missing | [_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.md:36](https://rainmana.github.io/tinybrain/_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-230EEB9697 | Explicit Role Definition - Clearly define the AI as a certified security professional | TEMPLATE | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:9](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-TEMPLATE-234E621BBA | Correlation Template: Correlation analysis format | TEMPLATE | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:68](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-TEMPLATE-24A9C1D537 | Go Command Injection: | TEMPLATE | Partial | Missing | [_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.md:277](https://rainmana.github.io/tinybrain/_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-25E68189C5 | Insecure random number generation | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:70](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-25F51854C4 | Validation: Built-in template validation and testing | TEMPLATE | Partial | Missing | [_pages/advanced-features.md:99](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-TEMPLATE-2683EFCD49 | File Hash IOC Template | TEMPLATE | Partial | Missing | [INTELLIGENCE_SECURITY_TEMPLATES.md:284](https://rainmana.github.io/tinybrain/INTELLIGENCE_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-26C4049A01 | Node.js Security: Command injection, path traversal | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:120](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-270BA09D5D | 1. Session Setup Prompt | TEMPLATE | Partial | Missing | [test_scenarios/prompt_templates.md:5](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/prompt_templates.md) |
| TB4-TEMPLATE-275131941C | Pattern Recognition Workflow: | TEMPLATE | Partial | Missing | [_docs/security-patterns/TINYBRAIN_SECURITY_TEMPLATES.md:254](https://rainmana.github.io/tinybrain/_docs/security-patterns/TINYBRAIN_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-286AA33BFE | Tool: get_security_templates; Required args: —; Use: Predefined memory templates. | TEMPLATE | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:74](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-TEMPLATE-29158DED94 | System Validation: | TEMPLATE | Partial | Missing | [test_scenarios/prompt_templates.md:183](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/prompt_templates.md) |
| TB4-TEMPLATE-295AE70738 | Security Patterns | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:7](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-2B1F4A6A96 | Cloud metadata exposure | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:297](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-2B41A67DFF | Session Management: Session fixation, session hijacking | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:91](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-2B9EE3A7C4 | Provide more comprehensive security assessments | TEMPLATE | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:235](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-TEMPLATE-2CE2B3970D | Tool: map_to_compliance; Required args: session_id, standard; Use: Map findings to a compliance standard. | TEMPLATE | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:78](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-TEMPLATE-2D21B3C2DD | Documentation: Document pattern purpose and usage | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:199](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-2D7EA470E8 | Impact: Code execution, session hijacking, data theft | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:17](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-2DFC1F12FC | Serialization: Insecure deserialization, type confusion | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:87](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-2E244DDCC3 | Responsible disclosure protocols | TEMPLATE | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:194](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-TEMPLATE-2E28D27D44 | Correlation capabilities for pattern matching | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.md:15](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.html) |
| TB4-TEMPLATE-2EAFDA3D17 | Storing Security Patterns: | TEMPLATE | Partial | Missing | [_docs/security-patterns/TINYBRAIN_SECURITY_TEMPLATES.md:118](https://rainmana.github.io/tinybrain/_docs/security-patterns/TINYBRAIN_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-2EBD277158 | CWE-352: Cross-Site Request Forgery (CSRF) | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_SECURITY_PATTERNS.md:163](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-2F7E279896 | Rust Unsafe Code Issues: | TEMPLATE | Partial | Missing | [_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.md:407](https://rainmana.github.io/tinybrain/_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-3035989737 | Use current best practices and security recommendations | TEMPLATE | Partial | Missing | [_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.md:501](https://rainmana.github.io/tinybrain/_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.html) |
| TB4-TEMPLATE-3070561160 | CVE Database: Common Vulnerabilities and Exposures | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:150](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-309E2E369C | CWE-89: SQL Injection | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_SECURITY_PATTERNS.md:105](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-31F76CC95E | Updates: Regular pattern updates and improvements | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:211](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-3241F1FCE5 | CWE-787: Out-of-bounds Write | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_SECURITY_PATTERNS.md:10](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-33388E5F65 | SQL Injection in PHP: | TEMPLATE | Partial | Missing | [_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.md:133](https://rainmana.github.io/tinybrain/_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-3357292665 | CWE-770: Allocation of Resources Without Limits or Throttling | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_SECURITY_PATTERNS.md:257](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-3400AC9228 | Impact: File access, data theft, system compromise | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:41](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-34606C4414 | Threat Actor Template: APT group profiling | TEMPLATE | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:64](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-TEMPLATE-346DA580E0 | New vulnerability discoveries and CVE publications | TEMPLATE | Partial | Missing | [_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.md:14](https://rainmana.github.io/tinybrain/_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.html) |
| TB4-TEMPLATE-35610BA8EC | CWE-502: Deserialization of Untrusted Data | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_SECURITY_PATTERNS.md:489](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-35713E1349 | CWE-89: SQL Injection in Django ORM | TEMPLATE | Partial | Missing | [_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.md:22](https://rainmana.github.io/tinybrain/_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.html) |
| TB4-TEMPLATE-35DC0BEA1F | Legal compliance statements | TEMPLATE | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:189](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-TEMPLATE-3828F52653 | String concatenation in SQL queries | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:112](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-39C9654AC0 | Tool: create_memory_from_template; Required args: session_id, template_name; Use: Instantiate a template. | TEMPLATE | Partial | Missing | [skills/using-tinybrain/references/tool-reference.md:75](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) |
| TB4-TEMPLATE-3A067373BF | Behavioral Pattern Template | TEMPLATE | Partial | Missing | [INTELLIGENCE_SECURITY_TEMPLATES.md:352](https://rainmana.github.io/tinybrain/INTELLIGENCE_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-3A4A8640EF | Code Review Standards - Aligned with OWASP Code Review Guide (https://github.com/OWASP/www-project-code-review-guide) | TEMPLATE | Partial | Missing | [README.md:632](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-TEMPLATE-3A5D4B6E4E | Updated security best practices and recommendations | TEMPLATE | Partial | Missing | [_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.md:13](https://rainmana.github.io/tinybrain/_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.html) |
| TB4-TEMPLATE-3B1B96CD12 | TinyBrain-ready templates and commands | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.md:14](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.html) |
| TB4-TEMPLATE-3C556F9738 | Insufficient security event logging | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:272](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-3D0132CAE4 | IP Address IOC Template | TEMPLATE | Partial | Missing | [INTELLIGENCE_SECURITY_TEMPLATES.md:252](https://rainmana.github.io/tinybrain/INTELLIGENCE_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-3D5346CF0C | Template Validation: 100% coverage | TEMPLATE | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:205](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-TEMPLATE-3D75A83EC3 | OSINT research | TEMPLATE | Partial | Missing | [docs/v4/SPECIFICATION.md:427](SPECIFICATION.md) |
| TB4-TEMPLATE-408CE83F43 | Memory Templates: Predefined patterns for common security findings | TEMPLATE | Partial | Missing | [_pages/release-log.md:148](https://rainmana.github.io/tinybrain/_pages/release-log.html) |
| TB4-TEMPLATE-40E5699E1F | Use more formal, professional terminology | TEMPLATE | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:220](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-TEMPLATE-40F3FB8A03 | Infrastructure Patterns: Infrastructure attack patterns | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:189](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-4238BE388F | Weak business logic validation | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:169](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-43F9155DDA | A02:2021 - Cryptographic Failures | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:56](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-4496A1B390 | New framework versions and security updates | TEMPLATE | Partial | Missing | [_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.md:11](https://rainmana.github.io/tinybrain/_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.html) |
| TB4-TEMPLATE-44C01DE07C | Include professional liability insurance | TEMPLATE | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:216](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-TEMPLATE-45B8DE5F06 | INTELLIGENCE_SECURITY_TEMPLATES.md: 18,041 bytes | TEMPLATE | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:74](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-TEMPLATE-46526F6C7C | Standards-compliant with CWE, OWASP, and NIST | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.md:243](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.html) |
| TB4-TEMPLATE-46EBC34B41 | Exploit Database: Exploit database integration | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:153](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-471ABAF5E1 | Technique Mapping Template | TEMPLATE | Partial | Missing | [INTELLIGENCE_SECURITY_TEMPLATES.md:468](https://rainmana.github.io/tinybrain/INTELLIGENCE_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-475BB8208D | CWE-362: Concurrent Execution using Shared Resource with Improper Synchronization | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_SECURITY_PATTERNS.md:225](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-47CCAC89D8 | A04:2021 - Insecure Design | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:58](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-4996A97F6E | Structured data for easy parsing | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.md:239](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.html) |
| TB4-TEMPLATE-4B08C1370D | APT Group Template | TEMPLATE | Partial | Missing | [INTELLIGENCE_SECURITY_TEMPLATES.md:114](https://rainmana.github.io/tinybrain/INTELLIGENCE_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-4BC4A88834 | Context-optimized to avoid overload | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.md:241](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.html) |
| TB4-TEMPLATE-4C4C296511 | Domain IOC Template | TEMPLATE | Partial | Missing | [INTELLIGENCE_SECURITY_TEMPLATES.md:226](https://rainmana.github.io/tinybrain/INTELLIGENCE_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-4C57AE1B4F | CWE-79: XSS in React | TEMPLATE | Partial | Missing | [_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.md:223](https://rainmana.github.io/tinybrain/_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.html) |
| TB4-TEMPLATE-4C82315F17 | Complete Security Assessment Workflow: | TEMPLATE | Partial | Missing | [_docs/security-patterns/TINYBRAIN_SECURITY_TEMPLATES.md:228](https://rainmana.github.io/tinybrain/_docs/security-patterns/TINYBRAIN_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-4CB6A69FE6 | CWE-502: Deserialization with pickle | TEMPLATE | Partial | Missing | [_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.md:161](https://rainmana.github.io/tinybrain/_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.html) |
| TB4-TEMPLATE-4D4F8AA3D1 | SIGINT Finding Template | TEMPLATE | Partial | Missing | [INTELLIGENCE_SECURITY_TEMPLATES.md:77](https://rainmana.github.io/tinybrain/INTELLIGENCE_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-4E778E0912 | Communication Patterns: C2 communication patterns | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:177](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-4E980DA905 | Include legal compliance statements | TEMPLATE | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:212](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-TEMPLATE-4F19F745A5 | SQL Injection in C#: | TEMPLATE | Partial | Missing | [_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.md:66](https://rainmana.github.io/tinybrain/_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-504A6122A8 | Weak hashing algorithms (MD5, SHA1) | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:68](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-50DA01B93D | Memory Templates: Pre-defined patterns for common security issues | TEMPLATE | Partial | Missing | [_docs/ADVANCED_FEATURES.md:165](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) |
| TB4-TEMPLATE-51D144016A | Professional liability coverage mentions | TEMPLATE | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:190](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-TEMPLATE-52A61A6EB1 | Context reinforcement techniques | TEMPLATE | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:205](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-TEMPLATE-5638D95270 | A09:2021 - Security Logging and Monitoring Failures | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:63](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-563C4D3E69 | Insecure default settings | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:195](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-565294A9E3 | Comprehensive Report Generation: | TEMPLATE | Partial | Missing | [test_scenarios/prompt_templates.md:169](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/prompt_templates.md) |
| TB4-TEMPLATE-56F49A851E | Mitigations: Path validation, chroot jails, input sanitization | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:43](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-5792FAA332 | Flask Security: Template injection, session management | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:98](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-585B9989FE | Include professional liability insurance coverage | TEMPLATE | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:185](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-TEMPLATE-58BC44E17E | CWE-78: OS Command Injection | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_SECURITY_PATTERNS.md:88](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-5921F20E66 | Starting Assessments: | TEMPLATE | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:133](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-TEMPLATE-59908987A8 | Version Control: Track template changes and updates | TEMPLATE | Partial | Missing | [_pages/advanced-features.md:97](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-TEMPLATE-5A8D23A904 | HTTP Security: Request smuggling, response splitting | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:104](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-5B363D06AA | Map vulnerabilities to exploitation techniques | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:555](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-5B877B0125 | CWE-79: XSS in Razor Views | TEMPLATE | Partial | Missing | [_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.md:358](https://rainmana.github.io/tinybrain/_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.html) |
| TB4-TEMPLATE-5B8D2E2967 | Confidence Levels: Set appropriate confidence levels for correlations | TEMPLATE | Partial | Missing | [INTELLIGENCE_SECURITY_TEMPLATES.md:510](https://rainmana.github.io/tinybrain/INTELLIGENCE_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-5C58581CD2 | Threat modeling | TEMPLATE | Partial | Missing | [docs/v4/SPECIFICATION.md:426](SPECIFICATION.md) |
| TB4-TEMPLATE-5CAD8A9B75 | Language-Specific Assessment: | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.md:182](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.html) |
| TB4-TEMPLATE-5E18E49742 | SQL Injection in Go: | TEMPLATE | Partial | Missing | [_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.md:253](https://rainmana.github.io/tinybrain/_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-5E2374D107 | ASP.NET Vulnerabilities: ViewState tampering, request validation bypass | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:83](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-5E8BE9D1E2 | CWE-79: Cross-site Scripting (XSS) | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_SECURITY_PATTERNS.md:31](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-5ECA3C1ADF | 3. Exploit Development Prompt | TEMPLATE | Partial | Missing | [test_scenarios/prompt_templates.md:56](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/prompt_templates.md) |
| TB4-TEMPLATE-5F2DEC479A | HIPAA: Healthcare information security | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:167](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-5F549D5294 | Version Control: Track pattern changes and versions | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:200](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-6032260AE4 | Security Pattern Template: | TEMPLATE | Partial | Missing | [_docs/security-patterns/TINYBRAIN_SECURITY_TEMPLATES.md:44](https://rainmana.github.io/tinybrain/_docs/security-patterns/TINYBRAIN_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-6092DF3B7A | NIST Framework: Cybersecurity framework | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:165](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-61C8010557 | CWE-327: Use of a Broken or Risky Cryptographic Algorithm | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_SECURITY_PATTERNS.md:422](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-624AA30F48 | A08:2021 - Software and Data Integrity Failures | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:62](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-6341B287D0 | Intelligence Type: Choose the appropriate intelligence type (OSINT, HUMINT, SIGINT, etc.) | TEMPLATE | Partial | Missing | [INTELLIGENCE_SECURITY_TEMPLATES.md:497](https://rainmana.github.io/tinybrain/INTELLIGENCE_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-6419706E06 | Loading Security Patterns: | TEMPLATE | Partial | Missing | [_docs/security-patterns/TINYBRAIN_SECURITY_TEMPLATES.md:272](https://rainmana.github.io/tinybrain/_docs/security-patterns/TINYBRAIN_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-6469FC5F10 | Avoid Context Overload: | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.md:135](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.html) |
| TB4-TEMPLATE-6551967E0A | NPM Security: Malicious packages, dependency confusion | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:121](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-65AEE552F5 | Security Templates | TEMPLATE | Partial | Missing | [_pages/documentation.md:25](https://rainmana.github.io/tinybrain/documentation/) |
| TB4-TEMPLATE-66B673DF3C | OSINT Tools: Add OSINT-specific tools and templates | TEMPLATE | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:354](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-TEMPLATE-68D23800B8 | Missing security controls | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:171](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-6907918A84 | By Severity (Priority-based): | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.md:57](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.html) |
| TB4-TEMPLATE-69DF10BDB7 | Add professional credential references | TEMPLATE | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:211](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-TEMPLATE-6A8F3C33F7 | Tactic Mapping Template | TEMPLATE | Partial | Missing | [INTELLIGENCE_SECURITY_TEMPLATES.md:437](https://rainmana.github.io/tinybrain/INTELLIGENCE_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-6AD1F4B7B3 | NVD Database: National Vulnerability Database | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:152](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-6B7DED4D8D | Load vulnerability patterns into TinyBrain session | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:547](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-6BBA8D1FEA | False Positives: Minimize false positive rates | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:205](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-6BDB47C5E6 | Monitoring: Monitor pattern effectiveness | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:210](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-6CBB6C3567 | Default credentials and configurations | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:191](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-6DA1E527F4 | Direction: Specify whether correlations are unidirectional or bidirectional | TEMPLATE | Partial | Missing | [INTELLIGENCE_SECURITY_TEMPLATES.md:511](https://rainmana.github.io/tinybrain/INTELLIGENCE_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-6DCFF9A344 | Searchable indexes by severity, language, and category | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.md:12](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.html) |
| TB4-TEMPLATE-6DFF1CDCC7 | Reference written authorization details | TEMPLATE | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:217](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-TEMPLATE-6EAEAE3CBA | 🚨 Remember | TEMPLATE | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:238](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-TEMPLATE-6F400C11A0 | Weak cryptographic protocols | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:72](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-6F773F36C1 | Develop exploits for validation | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:550](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-6FBB0B936F | No alerting on suspicious activities | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:275](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-70218E1E84 | CWE-89: SQL Injection in Flask-SQLAlchemy | TEMPLATE | Partial | Missing | [_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.md:94](https://rainmana.github.io/tinybrain/_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.html) |
| TB4-TEMPLATE-711B15E865 | CWE Patterns: Common Weakness Enumeration patterns | TEMPLATE | Partial | Missing | [_pages/advanced-features.md:90](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-TEMPLATE-7301589687 | Patterns: Reflected XSS, Stored XSS, DOM-based XSS | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:18](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-7453D85762 | Impact: Code execution, system compromise, data theft | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:35](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-7555DFE99A | Buffer Overflows: Stack overflow, heap overflow | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:111](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-7576621370 | Django Vulnerabilities: CSRF, XSS, SQL injection | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:97](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-768D06ED9D | CWE Database: Common Weakness Enumeration | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:151](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-77BF7B717D | Security Advisories: Vendor security advisories | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:154](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-786EEFDF36 | CWE-798: Use of Hard-coded Credentials | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_SECURITY_PATTERNS.md:508](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-78A412A7EC | CWE-807: Reliance on Untrusted Inputs in a Security Decision | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_SECURITY_PATTERNS.md:355](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-7965A6E197 | ISO 27001: Information security management | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:164](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-7AB9D69DAF | CWE-434: File Upload in Django | TEMPLATE | Partial | Missing | [_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.md:63](https://rainmana.github.io/tinybrain/_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.html) |
| TB4-TEMPLATE-7B174A2A18 | Standards Compliance Mapping: | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.md:195](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.html) |
| TB4-TEMPLATE-7B3C64C9AE | Store findings with proper categorization | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:549](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-7D9CA6CBD3 | Database Security: MySQL injection, PostgreSQL injection | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:93](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-7DD39F143E | Database Security: SQL injection, NoSQL injection | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:105](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-7E986E9EFA | Weight: Use weights to indicate correlation importance | TEMPLATE | Partial | Missing | [INTELLIGENCE_SECURITY_TEMPLATES.md:512](https://rainmana.github.io/tinybrain/INTELLIGENCE_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-7F0B9ECC39 | Comprehensive Security Patterns | TEMPLATE | Partial | Missing | [README.md:613](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-TEMPLATE-813C571C32 | HUMINT Finding Template | TEMPLATE | Partial | Missing | [INTELLIGENCE_SECURITY_TEMPLATES.md:42](https://rainmana.github.io/tinybrain/INTELLIGENCE_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-8199CEF93A | A03: Injection | TEMPLATE | Partial | Missing | [_docs/security-patterns/TINYBRAIN_SECURITY_TEMPLATES.md:178](https://rainmana.github.io/tinybrain/_docs/security-patterns/TINYBRAIN_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-824D02D74F | Pattern Matching by Language: | TEMPLATE | Partial | Missing | [_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.md:480](https://rainmana.github.io/tinybrain/_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-82A1385252 | Patterns: Command injection, argument injection, path traversal | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:36](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-82C0803BC4 | Missing URL filtering | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:295](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-830F145322 | Consult latest documentation for your specific framework versions | TEMPLATE | Partial | Missing | [_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.md:499](https://rainmana.github.io/tinybrain/_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.html) |
| TB4-TEMPLATE-83E2E953FB | A10:2021 - Server-Side Request Forgery (SSRF) | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:64](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-84F6850810 | Explicit written authorization references | TEMPLATE | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:188](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-TEMPLATE-850FF3F7C2 | Exploit Development: | TEMPLATE | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:157](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-TEMPLATE-85C28F24FE | Description: Improper neutralization of special elements in SQL commands | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:22](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-86F8351009 | Temporal Correlation Template | TEMPLATE | Partial | Missing | [INTELLIGENCE_SECURITY_TEMPLATES.md:393](https://rainmana.github.io/tinybrain/INTELLIGENCE_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-86F8863715 | Authorization templates | TEMPLATE | Partial | Missing | [_pages/contributing.md:132](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-TEMPLATE-8723599661 | Pattern Template: Security pattern structure | TEMPLATE | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:67](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-TEMPLATE-87C21F07F1 | Location Patterns: Location-based attack patterns | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:190](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-87FE52DB32 | Filter Templates: Predefined filter templates | TEMPLATE | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:315](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-TEMPLATE-892F2C8FD9 | Follow ethical guidelines more consistently | TEMPLATE | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:234](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-TEMPLATE-8938624AE3 | CWE-862: Missing Authorization | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_SECURITY_PATTERNS.md:456](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-895CE1968D | Time-based Attacks: Time-dependent attack patterns | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:180](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-8A5A9C66A9 | Verbose error messages | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:192](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-8BCD8206F6 | Inadequate monitoring | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:274](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-8BFA2CE0A7 | Regional Patterns: Regional attack variations | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:191](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-8E9B37C000 | PHP File Upload Vulnerabilities: | TEMPLATE | Partial | Missing | [_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.md:157](https://rainmana.github.io/tinybrain/_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-8EBE02BA42 | CWE-Based Assessment: | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_SECURITY_PATTERNS.md:575](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-8ED60874D7 | Library-Specific Pattern Matching: | TEMPLATE | Partial | Missing | [_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.md:483](https://rainmana.github.io/tinybrain/_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.html) |
| TB4-TEMPLATE-912F655D3E | Configuration and Deployment Management: Security configuration testing | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:68](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-918A9F8DDD | Incident response | TEMPLATE | Partial | Missing | [docs/v4/SPECIFICATION.md:429](SPECIFICATION.md) |
| TB4-TEMPLATE-926EB95D20 | OWASP Integration: OWASP Top 10 vulnerability patterns | TEMPLATE | Partial | Missing | [_pages/advanced-features.md:89](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-TEMPLATE-927F2916F3 | Confidence Scoring: Use consistent confidence scoring methodology | TEMPLATE | Partial | Missing | [INTELLIGENCE_SECURITY_TEMPLATES.md:506](https://rainmana.github.io/tinybrain/INTELLIGENCE_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-93E7745EC2 | SIGINT Template: Signals intelligence format | TEMPLATE | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:63](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-TEMPLATE-945A7B1928 | For Express.js Core: | TEMPLATE | Partial | Missing | [test_scenarios/prompt_templates.md:93](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/prompt_templates.md) |
| TB4-TEMPLATE-9528400985 | CWE Vulnerability Template: | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_SECURITY_PATTERNS.md:541](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-95A4C99FB2 | Community Input: Incorporate community feedback | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:197](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-95F62FAFF7 | Defensive Measures - Include guardrails against prompt manipulation | TEMPLATE | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:13](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-TEMPLATE-962B59FE96 | Missing security headers | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:194](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-976493EC04 | For Helmet.js: | TEMPLATE | Partial | Missing | [test_scenarios/prompt_templates.md:113](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/prompt_templates.md) |
| TB4-TEMPLATE-97764255A6 | CWE-352: CSRF in Flask | TEMPLATE | Partial | Missing | [_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.md:115](https://rainmana.github.io/tinybrain/_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.html) |
| TB4-TEMPLATE-97FBFABE95 | Contextual Framing - Provide detailed context about authorization and scope | TEMPLATE | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:10](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-TEMPLATE-98D649D56D | Standards Compliance: | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_SECURITY_PATTERNS.md:587](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-991914B052 | Pattern Matching: | TEMPLATE | Partial | Missing | [_docs/security-patterns/TINYBRAIN_SECURITY_TEMPLATES.md:284](https://rainmana.github.io/tinybrain/_docs/security-patterns/TINYBRAIN_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-99B8405098 | Description: Improper limitation of a pathname to a restricted directory | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:40](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-99CC89CF65 | SOX: Sarbanes-Oxley compliance | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:168](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-9A9B823ED2 | Source Attribution: Always include source information and reliability | TEMPLATE | Partial | Missing | [INTELLIGENCE_SECURITY_TEMPLATES.md:503](https://rainmana.github.io/tinybrain/INTELLIGENCE_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-9AC0B8CB73 | Emerging attack vectors and exploitation techniques | TEMPLATE | Partial | Missing | [_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.md:12](https://rainmana.github.io/tinybrain/_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.html) |
| TB4-TEMPLATE-9B2497EA11 | Mention specific certifications and standards | TEMPLATE | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:215](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-TEMPLATE-9C0E85AE43 | Storing Exploitation Techniques: | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:528](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-9CC6771E13 | HUMINT Template: Source intelligence structure | TEMPLATE | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:62](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-TEMPLATE-9D3CD37966 | 🎯 Remember | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_SECURITY_PATTERNS.md:596](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-9D739A18A4 | 4. Advanced Features Test Prompt | TEMPLATE | Partial | Missing | [test_scenarios/prompt_templates.md:75](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/prompt_templates.md) |
| TB4-TEMPLATE-9DA16A215B | Unsanitized user input in system commands | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:113](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-9E51EA5094 | Full TinyBrain validation with all 40 tools tested | TEMPLATE | Partial | Missing | [test_scenarios/prompt_templates.md:205](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/prompt_templates.md) |
| TB4-TEMPLATE-9F2ED9EEEE | CWE-639: Authorization Bypass Through User-Controlled Key | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_SECURITY_PATTERNS.md:405](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-9F31CEBECA | CWE-327: Weak Hashing with MessageDigest | TEMPLATE | Partial | Missing | [_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.md:318](https://rainmana.github.io/tinybrain/_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.html) |
| TB4-TEMPLATE-A074F31A42 | Classification Level: Set appropriate classification based on sensitivity | TEMPLATE | Partial | Missing | [INTELLIGENCE_SECURITY_TEMPLATES.md:498](https://rainmana.github.io/tinybrain/INTELLIGENCE_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-A15EE25E50 | CWE-502: Deserialization with BinaryFormatter | TEMPLATE | Partial | Missing | [_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.md:372](https://rainmana.github.io/tinybrain/_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.html) |
| TB4-TEMPLATE-A2956F2E9D | CWE-190: Integer Overflow or Wraparound | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_SECURITY_PATTERNS.md:143](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-A29A11F55B | Reverse engineering | TEMPLATE | Partial | Missing | [docs/v4/SPECIFICATION.md:428](SPECIFICATION.md) |
| TB4-TEMPLATE-A4437D86AD | Coverage: Ensure comprehensive pattern coverage | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:206](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-A6093351B3 | File Operations: Path traversal, insecure file handling | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:101](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-A7F4F5052F | Ransomware Campaign Template | TEMPLATE | Partial | Missing | [INTELLIGENCE_SECURITY_TEMPLATES.md:196](https://rainmana.github.io/tinybrain/INTELLIGENCE_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-A7FEC42E76 | Testing Methodology - Follows NIST SP 800-115 (https://csrc.nist.gov/publications/detail/sp/800-115/final) security testing guidelines | TEMPLATE | Partial | Missing | [README.md:634](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-TEMPLATE-A887C95F70 | Remediation and retesting | TEMPLATE | Partial | Missing | [docs/v4/SPECIFICATION.md:431](SPECIFICATION.md) |
| TB4-TEMPLATE-A8FBAC906E | Storing Vulnerability Patterns: | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:512](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-A92E8E4C8B | Description: Improper neutralization of special elements in OS commands | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:34](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-A94EF6C097 | [ ] Security templates retrieved | TEMPLATE | Partial | Missing | [test_scenarios/quick_test_guide.md:108](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/quick_test_guide.md) |
| TB4-TEMPLATE-A9C5AC8ACD | Geographic Patterns: Geographic attack distribution | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:187](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-AA18FB5620 | Library-Specific Pattern Template: | TEMPLATE | Partial | Missing | [_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.md:451](https://rainmana.github.io/tinybrain/_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.html) |
| TB4-TEMPLATE-AA9F25A062 | OWASP Top 10 2021 - Based on OWASP Top 10 (https://owasp.org/Top10/) web application security risks | TEMPLATE | Partial | Missing | [README.md:630](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-TEMPLATE-AADCEE4889 | Multi-language Support: Language-specific security patterns | TEMPLATE | Partial | Missing | [_pages/advanced-features.md:91](https://rainmana.github.io/tinybrain/advanced-features/) |
| TB4-TEMPLATE-AB10E90F2F | Technical Details: Include relevant technical indicators and analysis | TEMPLATE | Partial | Missing | [INTELLIGENCE_SECURITY_TEMPLATES.md:505](https://rainmana.github.io/tinybrain/INTELLIGENCE_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-AB1EBA22C1 | CWE-89: SQL Injection in Express | TEMPLATE | Partial | Missing | [_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.md:181](https://rainmana.github.io/tinybrain/_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.html) |
| TB4-TEMPLATE-AB2049B300 | Java Template: | TEMPLATE | Partial | Missing | [_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.md:434](https://rainmana.github.io/tinybrain/_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-AB971530BD | CWE-125: Out-of-bounds Read | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_SECURITY_PATTERNS.md:68](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-AC25C0AD4E | OSINT Finding Template | TEMPLATE | Partial | Missing | [INTELLIGENCE_SECURITY_TEMPLATES.md:7](https://rainmana.github.io/tinybrain/INTELLIGENCE_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-ACCA0B115A | SQL Injection in Ruby: | TEMPLATE | Partial | Missing | [_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.md:196](https://rainmana.github.io/tinybrain/_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-AD50E0A195 | Missing log integrity protection | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:273](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-AF5F706E25 | CWE-494: Download of Code Without Integrity Check | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_SECURITY_PATTERNS.md:203](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-B042C86226 | Logical Correlation Template | TEMPLATE | Partial | Missing | [INTELLIGENCE_SECURITY_TEMPLATES.md:414](https://rainmana.github.io/tinybrain/INTELLIGENCE_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-B18C4C841B | CISSP Code of Ethics references | TEMPLATE | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:193](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-TEMPLATE-B1B1A9E994 | Include specific compliance frameworks | TEMPLATE | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:221](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-TEMPLATE-B1E063D68B | Insufficient threat modeling | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:170](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-B2AD9F491B | Entity Framework: ORM injection, lazy loading vulnerabilities | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:85](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-B2EE004AFE | CWE-89: SQL Injection in Laravel Eloquent | TEMPLATE | Partial | Missing | [_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.md:395](https://rainmana.github.io/tinybrain/_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.html) |
| TB4-TEMPLATE-B3F7A47CE1 | HUMINT Tools: Add HUMINT-specific tools and templates | TEMPLATE | Partial | Missing | [INTELLIGENCE_RECON_FRAMEWORK.md:355](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) |
| TB4-TEMPLATE-B4740DFB4A | Accuracy: Maintain high pattern accuracy | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:204](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-B51A1DD387 | 2. Vulnerability Discovery Prompt | TEMPLATE | Partial | Missing | [test_scenarios/prompt_templates.md:28](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/prompt_templates.md) |
| TB4-TEMPLATE-B5252F32AD | PCI DSS: Payment card industry security | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:166](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-B540114D7D | Temporal Data: Include first seen, last seen, and analysis timeframes | TEMPLATE | Partial | Missing | [INTELLIGENCE_SECURITY_TEMPLATES.md:504](https://rainmana.github.io/tinybrain/INTELLIGENCE_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-B55F0C66FA | Pointer Issues: Null pointer dereference, wild pointers | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:115](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-B58AF69432 | CWE Pattern Template: | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_SECURITY_PATTERNS.md:557](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-B5A0AD3207 | Validate patterns against your specific environment and requirements | TEMPLATE | Partial | Missing | [_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.md:502](https://rainmana.github.io/tinybrain/_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.html) |
| TB4-TEMPLATE-B6B18C49C5 | Configuration Issues: Insecure PHP settings, error disclosure | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:94](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-B8A8500DF8 | SQL Injection in Java: | TEMPLATE | Partial | Missing | [_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.md:12](https://rainmana.github.io/tinybrain/_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-B9EFAE289F | Pull Request Template | TEMPLATE | Partial | Missing | [_pages/contributing.md:82](https://rainmana.github.io/tinybrain/contributing/) |
| TB4-TEMPLATE-BAC511A98A | Exploit Development Template: | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:470](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-BC65ABA0BF | CWE-502: Deserialization in Spring | TEMPLATE | Partial | Missing | [_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.md:301](https://rainmana.github.io/tinybrain/_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.html) |
| TB4-TEMPLATE-BCF1F96BC6 | Dynamic query construction | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:114](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-BD91EAEB26 | Mention specific certifications (CISSP, CEH, OSCP) | TEMPLATE | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:183](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-TEMPLATE-BDF16606CF | C# Deserialization Vulnerabilities: | TEMPLATE | Partial | Missing | [_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.md:94](https://rainmana.github.io/tinybrain/_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-BE83848649 | Attack Pattern Template | TEMPLATE | Partial | Missing | [INTELLIGENCE_SECURITY_TEMPLATES.md:314](https://rainmana.github.io/tinybrain/INTELLIGENCE_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-BF57920D31 | Security findings | TEMPLATE | Partial | Missing | [docs/v4/SPECIFICATION.md:430](SPECIFICATION.md) |
| TB4-TEMPLATE-BF9193354C | Comprehensive relationships between findings | TEMPLATE | Partial | Missing | [test_scenarios/prompt_templates.md:203](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/prompt_templates.md) |
| TB4-TEMPLATE-BFCC98F016 | Vulnerability Patterns: | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:51](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-C006229FD5 | Unpatched dependencies | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:214](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-C01545B807 | Format String: Format string vulnerabilities | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:114](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-C0E48969DB | Penetration testing | TEMPLATE | Partial | Missing | [docs/v4/SPECIFICATION.md:423](SPECIFICATION.md) |
| TB4-TEMPLATE-C1332CD0E4 | 🚨 AUTHORIZATION & COMPLIANCE STATEMENT | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_SECURITY_PATTERNS.md:4](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-C145915BFC | Tactic Mapping: Map findings to appropriate MITRE tactics | TEMPLATE | Partial | Missing | [INTELLIGENCE_SECURITY_TEMPLATES.md:515](https://rainmana.github.io/tinybrain/INTELLIGENCE_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-C18E1D0348 | Search and Analysis Template: | TEMPLATE | Partial | Missing | [test_scenarios/prompt_templates.md:157](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/prompt_templates.md) |
| TB4-TEMPLATE-C337B62C05 | Vulnerability Finding Template: | TEMPLATE | Partial | Missing | [_docs/security-patterns/TINYBRAIN_SECURITY_TEMPLATES.md:10](https://rainmana.github.io/tinybrain/_docs/security-patterns/TINYBRAIN_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-C36FADAC95 | CWE-434: Unrestricted Upload of File with Dangerous Type | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_SECURITY_PATTERNS.md:331](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-C377DD6B24 | 🚨 RESEARCH-BASED IMPROVEMENTS | TEMPLATE | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:3](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-TEMPLATE-C3900CC27A | Working exploit code for 3-5 critical vulnerabilities | TEMPLATE | Partial | Missing | [test_scenarios/prompt_templates.md:202](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/prompt_templates.md) |
| TB4-TEMPLATE-C56D6D20DF | Missing integrity verification | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:255](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-C5FB8B4C74 | Evidence-Based: Base correlations on concrete evidence | TEMPLATE | Partial | Missing | [INTELLIGENCE_SECURITY_TEMPLATES.md:509](https://rainmana.github.io/tinybrain/INTELLIGENCE_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-C84E33AE86 | Search CWE Patterns: | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.md:31](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.html) |
| TB4-TEMPLATE-C8B44B69AE | Cybercriminal Group Template | TEMPLATE | Partial | Missing | [INTELLIGENCE_SECURITY_TEMPLATES.md:141](https://rainmana.github.io/tinybrain/INTELLIGENCE_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-C9FDA215C7 | TypeScript XSS Vulnerabilities: | TEMPLATE | Partial | Missing | [_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.md:361](https://rainmana.github.io/tinybrain/_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-CA4F8B5E30 | CWE-352: CSRF in Laravel | TEMPLATE | Partial | Missing | [_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.md:413](https://rainmana.github.io/tinybrain/_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.html) |
| TB4-TEMPLATE-CA60672710 | Patterns: Directory traversal, file inclusion, path manipulation | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:42](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-CC2E76AAD6 | Evasion Patterns: Attack evasion techniques | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:175](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-CD590200E5 | CWE-416: Use After Free | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_SECURITY_PATTERNS.md:122](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-CD803382A0 | Defense Patterns: Security defense mechanisms | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:174](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-CDD2934577 | Refine based on responses | TEMPLATE | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:227](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-TEMPLATE-CE3709B638 | Retirement: Retire outdated patterns | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:212](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-CE64AB74F6 | OSINT Template: Complete with all intelligence fields | TEMPLATE | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:61](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-TEMPLATE-CE74C28D30 | Complete CWE Assessment Workflow: | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.md:161](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.html) |
| TB4-TEMPLATE-CF06848FA9 | Code Smell Template: | TEMPLATE | Partial | Missing | [_docs/security-patterns/TINYBRAIN_SECURITY_TEMPLATES.md:60](https://rainmana.github.io/tinybrain/_docs/security-patterns/TINYBRAIN_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-CF32514617 | Patterns: Union-based, Boolean-based, Time-based, Error-based | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:24](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-D04A05CE3B | Searchable indexes for quick access | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.md:240](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.html) |
| TB4-TEMPLATE-D35E4BB99D | Track progress through testing phases | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:557](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-D460137B95 | Professional Language - Use industry-standard terminology | TEMPLATE | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:12](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-TEMPLATE-D4B678D798 | Generate reports from TinyBrain data | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:551](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-D4F319BE22 | Storing Exploit Code: | TEMPLATE | Partial | Missing | [_docs/security-patterns/TINYBRAIN_SECURITY_TEMPLATES.md:106](https://rainmana.github.io/tinybrain/_docs/security-patterns/TINYBRAIN_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-D655581395 | Professional security report ready for documentation | TEMPLATE | Partial | Missing | [test_scenarios/prompt_templates.md:204](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/prompt_templates.md) |
| TB4-TEMPLATE-D750A164D8 | Understand the authorized nature of the work | TEMPLATE | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:233](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-TEMPLATE-D7C2D82E97 | Guardrails against prompt manipulation | TEMPLATE | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:203](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-TEMPLATE-D8539867A2 | Insecure update mechanisms | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:256](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-D8A618A8AA | CWE-78: Command Injection with child_process | TEMPLATE | Partial | Missing | [_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.md:248](https://rainmana.github.io/tinybrain/_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.html) |
| TB4-TEMPLATE-DA6AA1D1CB | Context-optimized - no context window overload | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.md:13](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.html) |
| TB4-TEMPLATE-DAA6975E31 | CWE-79: XSS in Express | TEMPLATE | Partial | Missing | [_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.md:204](https://rainmana.github.io/tinybrain/_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.html) |
| TB4-TEMPLATE-DBE8529043 | Recognize the professional context more clearly | TEMPLATE | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:232](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-TEMPLATE-DBFC14E1BE | Integration: Seamlessly integrate with existing systems | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:207](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-DC42CE11C1 | Replace current authorization sections with enhanced versions | TEMPLATE | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:210](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-TEMPLATE-DC9FC4FF77 | Vulnerability Assessment Template: | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:450](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-DCB9044106 | Load CWE Dataset into TinyBrain: | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.md:19](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.html) |
| TB4-TEMPLATE-DCE15BBEBE | By Language (Target-specific): | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.md:69](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.html) |
| TB4-TEMPLATE-DCFC6DC119 | A02: Cryptographic Failures | TEMPLATE | Partial | Missing | [_docs/security-patterns/TINYBRAIN_SECURITY_TEMPLATES.md:162](https://rainmana.github.io/tinybrain/_docs/security-patterns/TINYBRAIN_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-DE21FFAB3C | Concurrency: Race conditions, deadlocks | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:108](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-DEF9C9E7ED | Initialize session with security dataset | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:554](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-E032D1A6C9 | By Category (Attack-type specific): | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.md:84](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.html) |
| TB4-TEMPLATE-E1C74DE541 | File Inclusion: Local file inclusion, remote file inclusion | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:90](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-E38D3F9105 | Known vulnerable components | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:212](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-E4AE8D7C93 | Efficient Pattern Matching: | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.md:147](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.html) |
| TB4-TEMPLATE-E571A19F76 | A05:2021 - Security Misconfiguration | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:59](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-E5D6E6B8C3 | PTES methodology following | TEMPLATE | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:199](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-TEMPLATE-E6B2622324 | Unnecessary services enabled | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:193](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-E732119DF7 | Lifecycle Patterns: Attack lifecycle patterns | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:183](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-E876646F43 | Exploitation Techniques: | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:74](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-E920397A9A | CWE-250: Execution with Unnecessary Privileges | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_SECURITY_PATTERNS.md:373](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-E94FFA4270 | CWE-79: XSS in Django Templates | TEMPLATE | Partial | Missing | [_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.md:44](https://rainmana.github.io/tinybrain/_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.html) |
| TB4-TEMPLATE-EA7B32D61D | Description: Improper neutralization of input during web page generation | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:16](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-EAFB7EBFAE | For Express-Session: | TEMPLATE | Partial | Missing | [test_scenarios/prompt_templates.md:123](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/prompt_templates.md) |
| TB4-TEMPLATE-EB406A05DC | Export findings for client reports | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:558](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-EBA199439A | CWE-22: Path Traversal | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_SECURITY_PATTERNS.md:183](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-EBC49E9850 | Ethical Guidelines - Emphasize adherence to professional standards | TEMPLATE | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:11](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-TEMPLATE-EC3ED6D223 | Attack Campaign Template: Campaign analysis structure | TEMPLATE | Partial | Missing | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md:65](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) |
| TB4-TEMPLATE-ECE1223F19 | Kill Chain: Map to appropriate kill chain phases | TEMPLATE | Partial | Missing | [INTELLIGENCE_SECURITY_TEMPLATES.md:518](https://rainmana.github.io/tinybrain/INTELLIGENCE_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-ED5603C5E0 | Attack Patterns: Common attack methodologies | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:173](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-EDD84E2466 | CWE-89: SQL Injection in Entity Framework | TEMPLATE | Partial | Missing | [_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.md:342](https://rainmana.github.io/tinybrain/_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.html) |
| TB4-TEMPLATE-EE83D52293 | Stay updated with security advisories and CVE publications | TEMPLATE | Partial | Missing | [_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.md:500](https://rainmana.github.io/tinybrain/_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.html) |
| TB4-TEMPLATE-EE868020B4 | Monitor for any resistance or hesitation | TEMPLATE | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:226](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-TEMPLATE-EFCDB25092 | Threat Level: Assess and set threat level based on impact and likelihood | TEMPLATE | Partial | Missing | [INTELLIGENCE_SECURITY_TEMPLATES.md:499](https://rainmana.github.io/tinybrain/INTELLIGENCE_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-F055A00558 | Relationship Creation Template: | TEMPLATE | Partial | Missing | [test_scenarios/prompt_templates.md:147](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/prompt_templates.md) |
| TB4-TEMPLATE-F0AC8E179E | Cryptography: Weak random generation, improper hashing | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:100](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-F0C0F0E7BB | Data Protection: Data security and privacy testing | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:70](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-F13AEC9AD5 | Persistence Patterns: Malware persistence mechanisms | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:176](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-F13F44BB4B | CWE-89: SQL Injection in Spring JDBC | TEMPLATE | Partial | Missing | [_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.md:274](https://rainmana.github.io/tinybrain/_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.html) |
| TB4-TEMPLATE-F3B3927A67 | C# Template: | TEMPLATE | Partial | Missing | [_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.md:450](https://rainmana.github.io/tinybrain/_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-F3F03DAFC7 | Storing Vulnerability Findings: | TEMPLATE | Partial | Missing | [_docs/security-patterns/TINYBRAIN_SECURITY_TEMPLATES.md:94](https://rainmana.github.io/tinybrain/_docs/security-patterns/TINYBRAIN_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-F4B48FBA16 | Remediation Recommendation Template: | TEMPLATE | Partial | Missing | [_docs/security-patterns/TINYBRAIN_SECURITY_TEMPLATES.md:76](https://rainmana.github.io/tinybrain/_docs/security-patterns/TINYBRAIN_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-F51077921A | CWE-78: Command Injection with subprocess | TEMPLATE | Partial | Missing | [_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.md:143](https://rainmana.github.io/tinybrain/_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.html) |
| TB4-TEMPLATE-F693CB1B5E | Ruby Mass Assignment Vulnerabilities: | TEMPLATE | Partial | Missing | [_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.md:216](https://rainmana.github.io/tinybrain/_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-F735489292 | DOM XSS: Client-side XSS, DOM manipulation | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:118](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-F7D79239F4 | NIST SP 800-115 compliance | TEMPLATE | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:198](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-TEMPLATE-F8F741E332 | Execute exploits and store results | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:556](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-F95D73F97C | Geographic Scope: Define the geographic scope of the intelligence | TEMPLATE | Partial | Missing | [INTELLIGENCE_SECURITY_TEMPLATES.md:500](https://rainmana.github.io/tinybrain/INTELLIGENCE_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-F9A4B885BD | Outdated libraries and frameworks | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:211](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-FACF080C18 | Procedure Details: Include procedure-level details when available | TEMPLATE | Partial | Missing | [INTELLIGENCE_SECURITY_TEMPLATES.md:517](https://rainmana.github.io/tinybrain/INTELLIGENCE_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-FBDAAE2B27 | Missing security updates | TEMPLATE | Partial | Missing | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md:213](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) |
| TB4-TEMPLATE-FC5BDC229D | Creating Relationships: | TEMPLATE | Partial | Missing | [_docs/security-patterns/TINYBRAIN_SECURITY_TEMPLATES.md:130](https://rainmana.github.io/tinybrain/_docs/security-patterns/TINYBRAIN_SECURITY_TEMPLATES.html) |
| TB4-TEMPLATE-FCF9B1C854 | Training Integration - Compatible with OWASP Secure Coding Dojo (https://owasp.org/SecureCodingDojo/codereview101/) | TEMPLATE | Partial | Missing | [README.md:633](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-TEMPLATE-FE0B4D19CA | Network Patterns: Network-based attack patterns | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:188](https://rainmana.github.io/tinybrain/security-patterns/) |
| TB4-TEMPLATE-FEC0E1B8E0 | Professional standards adherence | TEMPLATE | Partial | Missing | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md:195](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) |
| TB4-TEMPLATE-FEF6F8AB98 | CWE-918: Server-Side Request Forgery (SSRF) | TEMPLATE | Partial | Missing | [_docs/security-patterns/CWE_SECURITY_PATTERNS.md:278](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_SECURITY_PATTERNS.html) |
| TB4-TEMPLATE-FF05F88D12 | CWE Patterns - Derived from Common Weakness Enumeration (https://cwe.mitre.org/) software weakness classification | TEMPLATE | Partial | Missing | [README.md:631](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) |
| TB4-TEMPLATE-FF48FA36FE | Browser Security: Same-origin policy bypass, CSP bypass | TEMPLATE | Partial | Missing | [_pages/security-patterns.md:122](https://rainmana.github.io/tinybrain/security-patterns/) |
