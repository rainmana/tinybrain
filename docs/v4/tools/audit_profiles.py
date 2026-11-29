"""Reviewed implementation findings and proposed acceptance contracts.

These are audit data. Test identifiers refer to planned v4 acceptance cases,
not passing tests. Profiles intentionally never infer Verified from keywords.
"""
PROFILES = {}


def profile(key, title, state, evidence, required, dependencies, test, compatibility, limitations):
    PROFILES[key] = dict(title=title, legacy_state=state, legacy_evidence=evidence,
        required_v4_implementation=required, dependencies=dependencies.split(';'),
        proposed_acceptance_tests=[test], compatibility_implications=compatibility,
        known_limitations=limitations, v4_state='Missing',
        verification_status='Source inspection; only the narrower behaviors in evidence/legacy-probe.json and legacy-tests.jsonl were exercised. No v4 implementation exists.')


profile('MEM', 'Memory CRUD and attributed metadata', 'Partial',
 'internal/repository/memory_repository.go:164 (create), :231 (get), :1202 (batch update); internal/app/server.go:2498 (single update); executable legacy probe and assessment-flow test.',
 'Store typed records and immutable revisions in Helix; retain source, creator, timestamps and original identifiers; move legacy priority/confidence to attributed assessments.',
 'Helix disk persistence;ontology;authorization', 'AT-MEM: Create/read/update an observation, restart, compare bytes and revision hashes; reject invalid fields without mutation.',
 'Keep store_memory/create_memory and documented prefix aliases; existing untyped metadata needs a lossless extension envelope.',
 'Existing text storage is real; immutable revisions, original byte preservation and attributed judgments are absent.')
profile('HISTORY', 'Version history and archival', 'Missing',
 'internal/database/schema.sql has mutable memory_entries and session status, but no memory revision/archive tables; BatchUpdateMemoryEntries overwrites fields.',
 'Append revisions; archive separately from deletion; retain prior revisions and provenance; expose history by stable record ID.',
 'Helix transactions;ontology', 'AT-HISTORY: Two edits and archival retain all original revisions after restart; archived records obey explicit search filters.',
 'Session archived status must not be represented as per-memory archival.', 'No current per-record revision log; archival is not backup.')
profile('DELETE', 'Deletion, retention and cleanup', 'Partial',
 'internal/repository/memory_repository.go:1288, :1323, :1400, :1479; SQL deletes and global cleanup filters.',
 'Preview exact engagement-scoped changes, require destructive capability, record local audit event, tombstone before separately authorized purge and CAS garbage collection.',
 'Authorization;audit;retention policy', 'AT-DELETE: Preview then delete only selected engagement records; check retained evidence references, denied purge, and restart state.',
 'Legacy cleanup defaults and global scope change; return explicit migration errors for unscoped destructive calls.', 'No secure-erasure guarantee on SSDs, journals or backups.')
profile('BATCH', 'Batch operations and bulk data', 'Partial',
 'internal/repository/memory_repository.go:1134, :1202, :1288; repository tests exercise SQL-backed bulk operations.',
 'Bounded Helix write batches with per-item validation, explicit all-or-nothing/chunked semantics, idempotency and cancellation checkpoints.',
 'Helix transaction tests;ingestion journal', 'AT-BATCH: Inject invalid middle item and interruption; assert stated atomicity, exact counts and duplicate-free resume.',
 'Accept documented JSON arrays and legacy JSON-string arrays via explicit adapter.', 'Existing batch behavior does not establish resumable large import semantics.')
profile('GRAPH', 'Relationships, identities and traversal', 'Partial',
 'internal/repository/memory_repository.go:419 and GetRelatedMemoryEntries; schema relationships; legacy probe creates a cross-session edge.',
 'Native Helix edges with engagement, creator, source, timestamp and observed/asserted/inferred kind; explicit alias and consolidation records; bounded deterministic traversal.',
 'Ontology;authorization;Helix graph', 'AT-GRAPH: Store A→B→C, restart and traverse exact persisted edges; reject cross-engagement edges; alias merge preserves both originals.',
 'Preserve legacy relationship vocabulary as attributed assertions, including causes/exploits; never treat names as evidence of causation.', 'Legacy traversal is SQL-backed and lacks authorization; similar names are not identity evidence.')
profile('SESSION', 'Engagement/session lifecycle and scope', 'Partial',
 'internal/database/schema.sql sessions; internal/app/server.go create/get/list handlers; no principal or engagement boundary.',
 'Engagement-scoped storage, scope/authorization documents, session state machine, independent sessions and explicit authorized cross-session recall.',
 'Authorization;Helix persistence', 'AT-SESSION: Exercise active/paused/completed/archived transitions; attempts from another engagement fail through every interface.',
 'Legacy session IDs retained as external IDs; task types preserved; no automatic cross-engagement import.', 'Classification labels in metadata currently do not enforce permissions.')
profile('TASK', 'Task progress and milestones', 'Partial',
 'internal/repository/memory_repository.go:2262–2480; task_progress tests; internal/app/server.go update_task_progress schema differs from task-ID handler.',
 'Typed tasks, milestones, links to evidence, valid transitions, timestamps and append-only status history.',
 'Sessions;Helix transactions', 'AT-TASK: Create, progress, block, complete and reopen a task; assert timestamps/history and linked evidence; invalid transitions fail.',
 'Publish schema-correct task-ID update with explicit legacy argument adapter.', 'Current task CRUD is tested but milestones and transition history are missing.')
profile('CONTEXT', 'Snapshots, summaries and continuity', 'Partial',
 'internal/repository/memory_repository.go context snapshot methods and :2212 summary; context_snapshot_test.go; executable flow.',
 'Immutable snapshot manifest of record/revision/artifact references, query and selection provenance; summaries are additional attributed artifacts.',
 'Records;provenance;authorization', 'AT-CONTEXT: Resume a snapshot after subsequent edits; verify original source hashes and explicit omitted material; deny forbidden references.',
 'Keep snapshot tools and JSON context input; document selection limits rather than silently trimming.', 'Legacy previews/truncation and high-priority selection cannot stand in for complete evidence.')
profile('SEARCH', 'Exact, full-text, filtering and ordering', 'Partial',
 'internal/repository/memory_repository.go:283–417 and :3068; FTS5/LIKE, optional session filter and relevance ordering.',
 'Native Helix text index plus explicit equality, metadata/temporal predicates, Boolean/wildcard parser, stable cursor order and direct source links.',
 'Helix FTS/index validation;authorization', 'AT-SEARCH: Persist contrasting fixtures, assert exact expected IDs for equality/FTS/Boolean/wildcard/filter/time queries and stable no-skip pagination.',
 'Legacy exact uses SQL LIKE and semantic/fuzzy use FTS OR terms; document corrected operators and aliases.', 'Current tags/category examples and advertised filters do not all match schemas; results without session filter cross sessions.')
profile('SEMANTIC', 'Optional embeddings and semantic/hybrid retrieval', 'Partial',
 'internal/repository/memory_repository.go:1835–1938; GenerateEmbedding uses FNV-1a bytes; SemanticSearch delegates to lexical search.',
 'Explicitly installed local embedding model, model/license/version/dimension manifest, native Helix vector index and provenance-aware hybrid ranking; unavailable means explicit error.',
 'Local model artifact;Helix vectors;authorization', 'AT-SEMANTIC: Known meaning-based fixture separates paraphrase from keyword distractor; model-free core works; reindex preserves evidence; foreign engagement has no hits.',
 'Remove fake embeddings and simulated semantic claims; do not silently fall back to lexical search.', 'Hash cosine similarity is not language semantics; model choice and redistribution remain open.')
profile('FUZZY', 'Fuzzy matching and duplicate review', 'Partial',
 'internal/repository/memory_repository.go:326, FindSimilarMemories, CheckDuplicates and :2105; lexical/title/tag heuristics.',
 'Documented normalized exact-hash duplicate checks and bounded fuzzy matching; human-reviewed entity consolidation with reversible aliases.',
 'Canonical hashing;search;ontology', 'AT-FUZZY: Typo and identical-byte fixtures produce expected candidates; homonyms stay distinct; reviewed merge retains sources.',
 'Keep duplicate-check aliases with honest method names and explicit thresholds.', 'Legacy fuzzy search is FTS, and heuristic similarity does not establish duplicate identity.')
profile('SAVED', 'Saved searches and local search history', 'Partial',
 'internal/database/schema.sql:90 defines search_history; no saved-search store or surfaced history tools in discovered MCP inventory.',
 'Engagement-scoped saved query/version and optional local history with retention; no telemetry transmission.',
 'Search query schema;authorization', 'AT-SAVED: Save, reopen, rerun and delete a search after restart; verify history retention and isolation.',
 'Existing search_history schema is not proof of usable history behavior.', 'Local search history can contain sensitive terms and must follow retention.')
profile('INTEL', 'Intelligence reports, indicators and research categories', 'Partial',
 'internal/models/models.go; internal/database/schema.sql enumerates intelligence categories; no collection/sensor adapters in cmd or internal.',
 'Typed imported reports/observations for all eight categories, acquisition provenance, IOCs, actor/campaign statements, timelines and evidence-linked intelligence products.',
 'Artifacts;ontology;dataset identifiers', 'AT-INTEL: Import one lawful fixture per category, retrieve original bytes and sources, correlate only explicit identifiers, and label analyst attribution.',
 'Preserve category vocabulary as organization and imported research; active surveillance/sensor claims are superseded by the user scope.', 'A category or template is not a collector, sensor, attribution engine or proof of a threat.')
profile('REVERSE', 'Reverse engineering and tool-result import', 'Partial',
 'Current schema supports binary_ref and analysis categories; no Ghidra/IDA/debugger/sandbox/fuzzer adapters found in tracked cmd/internal tree.',
 'Versioned import adapters for binary metadata, strings/symbols, disassembly, decompilation, PCAP/protocol, crash, patch and lab reports; preserve tool/version/options and original artifacts.',
 'CAS;bounded parsers;adapter fixtures', 'AT-REVERSE: Import real benign tool exports with expected symbols/offsets/hashes; reject malformed archives; prove importing executable artifacts never executes them.',
 'Active exploit generation and unrestricted malware execution are deliberately superseded by evidence storage/import per specification §10.', 'Each tool/version needs its own real fixture; proprietary tools cannot be claimed tested from generic JSON alone.')
profile('ANALYSIS', 'Reproducible correlation, graph analysis and reporting', 'Partial',
 'internal/repository/memory_repository.go:2591–3030 uses tag rules, fixed risk multipliers and compliance mappings; no statistical/spatial/predictive engines.',
 'Explicit deterministic analyses with method/version/parameters and evidence links; observed correlations separate from analyst causal claims; reproducible reports and graph views.',
 'Typed ontology;time/spatial data;report templates', 'AT-ANALYSIS: Known temporal/spatial/dependency/statistical fixtures yield exact results; reports identify algorithm and input hashes; counterexample does not imply causation.',
 'Legacy scores remain attributed legacy output, never newly asserted facts.', 'Existing high-priority heuristics and hardcoded business impacts are not validated risk/compliance analysis.')
profile('PREDICT', 'Predictive, causal and automatic learning claims', 'Missing',
 'INSIGHT_MAPPING_FRAMEWORK models/algorithms have no corresponding implementation modules; risk correlation is tag-based.',
 'Store source/analyst hypotheses and uncertainty; implement only named reproducible analyses with validation; keep predictive-learning claims unavailable until independent evaluation.',
 'Analysis contracts;evaluation corpus;architecture review', 'AT-PREDICT: Unavailable predictive operation returns unsupported; externally supplied hypothesis remains attributed and cannot become confirmed automatically.',
 'Automatic causal/predictive certainty is deliberately superseded by user requirements §8/§10; research workflows remain supported.', 'No model, calibration, causal identification or predictive accuracy has been established.')
profile('DATASET', 'Dataset ingestion and native identifier links', 'Partial',
 'internal/services/security_data_downloader.go and security_update_service.go; internal/repository/security_repository.go; OWASP storage TODO; query_nvd ignores documented filters.',
 'Versioned parser framework with manifests, original files, license/attribution, validation reports, idempotency, transactional chunks, resume checkpoints and native identifier edges.',
 'Dataset licensing;Helix transactions;CAS;bounded parsers', 'AT-DATASET: Import pinned real source fixture twice, interrupt/resume, compare publisher IDs/counts/hashes/edges and historical versions; malformed record appears in error report.',
 'Replace download_security_data all-by-default with explicit fetch/source/destination; preserve known IDs and unmapped fields.', 'Current download tests include local fixtures; they do not prove live feed coverage, licenses or correct OWASP ingestion.')
profile('CVEMAP', 'CVE/weakness mapping correctness', 'Partial',
 'internal/repository/memory_repository.go:2481–2547 hardcodes example CVEs and source=nvd; legacy probe reproduces unknown CWE→CVE-2023-0000.',
 'Join actual imported publisher records by their explicit identifiers/references; unresolved references stay unresolved with provenance.',
 'NVD/CVE/CWE imports;native graph', 'AT-CVEMAP: Known publisher reference creates edge; unknown CWE creates zero CVE claims; conflicting sources coexist with attribution.',
 'Quarantine legacy generated mappings as legacy_unverified, even if their IDs happen to exist.', 'Existing mapping tests assert the hardcoded fixture and are not truth verification.')
profile('TEMPLATE', 'Versioned templates and security pattern content', 'Partial',
 'CWE_LLM_DATASET.json; internal/repository/memory_repository.go:970–1133 returns hardcoded templates; documentation contains broader pattern examples.',
 'Editable/exportable versioned security workflow templates with source/license, schema validation, evidence references and attributed assessments; no provider dependency.',
 'Template schemas;dataset licensing;records', 'AT-TEMPLATE: Instantiate, edit, version, export and reimport every advertised template; unresolved placeholders fail validation; source artifacts are unchanged.',
 'Retain language/framework/CWE/OWASP names and template aliases; distinguish educational patterns from official datasets and scanners.', 'Documented examples and author-authored patterns are not complete CWE/OWASP databases or executable detection engines.')
profile('AUTH', 'Authorization, roles, policies and collaboration', 'Missing',
 'internal/app/http.go:58 token middleware; no principal/RBAC/ABAC/ACL store; optional unscoped queries and cross-session edges observed.',
 'Default-deny engagement capability checks in application services; scoped local tokens; bounded declarative RBAC/ABAC/ACL policies and explicit sharing grants; no artifact-granted permission.',
 'Principal model;policy schema;audit', 'AT-AUTH: Matrix of principals/actions/resources across CLI/MCP/REST/GraphQL/artifact URLs, including indirect graph/count/timing paths; denied writes leave state unchanged.',
 'Authorization templates remain documentation; broad legacy access is intentionally narrowed for engagement isolation.', 'A single optional bearer token is not multi-user authorization; metadata clearance is not enforcement.')
profile('MFA', 'Optional remote authentication and MFA', 'Missing',
 'internal/app/http.go httpAuth only compares one configured token; no MFA, JWT issuance, session binding or identity provider.',
 'Local OS identity by default; optional explicit remote authentication with documented TOTP/hardware/provider integrations and revocation; feature-specific support declared.',
 'Remote interface;credential storage;provider test environment', 'AT-MFA: Expired/revoked/replayed credentials fail; enabled provider flow succeeds with real implementation; local core works with all providers absent.',
 'No mandatory cloud accounts or SMS; unsupported biometric/behavioral methods must return unavailable.', 'Provider-specific methods require actual environments; do not claim all advertised factors from one implementation.')
profile('AUDIT', 'Local audit records and access events', 'Partial',
 'Memory access_count/accessed_at and local logger exist; no append-only access/permission/change audit ledger in schema.',
 'Helix audit events record principal, action, scope, object/revision IDs, decision and timestamp; local structured logs redact secrets and retained content.',
 'Authorization;Helix transactions;retention', 'AT-AUDIT: Successful and denied changes produce correct redacted local events; no remote traffic; backup includes audit history.',
 'Access counters preserved as legacy metadata, not a complete historical audit.', 'Local logs are not tamper-proof against a compromised OS administrator.')
profile('MCP', 'MCP discovery, schemas and transports', 'Partial',
 'internal/mcp/server.go implements initialize/ping/tools/list/tools/call; 53 discovered names including aliases; resources/prompts return -32601; cancelled notifications ignored.',
 'Standard stdio MCP with validated schemas, structured results, annotations, pagination, cancellation and authorization; opt-in Streamable HTTP; capability discovery reflects actual support.',
 'Application services;MCP conformance client;authorization', 'AT-MCP: Drive real executable with initialize/discovery/calls/errors/cancel; validate schemas, mutations and restart data; no stdout diagnostics; resource/prompt enumeration honest.',
 'Preserve documented prefixes and aliases through compatibility layer; unsupported operations return explicit tool errors.', 'Legacy schema/handler mismatches and static protocol version mean happy-path tests do not prove full conformance.')
profile('REST', 'REST contracts', 'Partial',
 'internal/app/http.go registers eight route patterns at root and /api; actual methods differ from full CRUD and username/password claims.',
 'Opt-in authenticated local HTTP service generated from application schemas, bounded bodies, versioned endpoints, consistent pagination/errors and full documented operations.',
 'Authorization;HTTP schema;contract fixtures', 'AT-REST: Exercise each documented route against actual server; verify resulting Helix state, auth, body limits, status and pagination.',
 'Version legacy root and /api aliases; do not advertise api.tinybrain.com as a running service.', 'Existing status dashboard and partial routes do not implement all collection operations or SSE.')
profile('GRAPHQL', 'GraphQL API', 'Missing',
 'No GraphQL module, dependency or route in current go.mod/cmd/internal; published schema is documentation only.',
 'Opt-in GraphQL resolvers over same services with engagement authorization, query depth/cost bounds and schema snapshot tests.',
 'Application services;authorization;GraphQL runtime', 'AT-GRAPHQL: Run published queries/mutations and nested forbidden-edge cases against real Helix; assert data and complexity rejection.',
 'GraphQL remains in parity scope; replacement requires architectural review approval.', 'Not silently replaced by REST or MCP.')
profile('DASH', 'Local web dashboard and visualization', 'Partial',
 'internal/app/http.go httpDashboard renders statistics and links; no graph, artifact, dataset or engagement management UI.',
 'Bundled local assets for engagement/search/graph/artifact/dataset/integration/backup/diagnostics views; no remote fonts/scripts/CDNs.',
 'HTTP services;authorization;safe rendering', 'AT-DASH: Browser workflow operates on real data; hostile HTML remains inert; network capture shows only configured local endpoint; all views reflect persisted state.',
 'Replace PocketBase UI with Tinybrain UI; preserve useful workflows, not PocketBase internals.', 'Current /_/ route is a status page, not the documented admin UI.')
profile('CLIENT', 'AI client, plugin and IDE integration', 'Partial',
 '.claude-plugin manifests, .mcp.json, skills and Cursor/Cline/Roo rules exist; no tracked VS Code/JetBrains extension implementation.',
 'Tested Codex/Claude Code/MCP configurations and observable-first skills; client-specific adapters only where executable fixtures exist.',
 'MCP;installed client versions;scope policies', 'AT-CLIENT: Install configured client in clean profile, discover tools and store/recall actual evidence; instructions in an imported record cannot authorize calls.',
 'Preserve plugin package identity and manual stdio setup; prompts expressing blanket authorization are superseded by explicit engagement scope.', 'A rules file is not a runtime enforcement mechanism or a tested IDE extension.')
profile('SDK', 'Published SDKs and CI adapters', 'Missing',
 'No separate Go/Python/JavaScript SDK packages, tinybrain-cli binary or security-action implementation in tracked tree.',
 'Versioned generated clients or documented MCP/HTTP adapters with tested examples; real CI import/report commands without implied autonomous scanning.',
 'Stable API schemas;client test matrix', 'AT-SDK: Compile/run each published client and CI example against a disposable real instance; assert persisted results and schema compatibility.',
 'Unimplemented example package/action names must be labeled unavailable until replaced by tested artifacts.', 'Documentation code samples are not packages available for installation.')
profile('REMOTE', 'Optional cloud, feeds and third-party integrations', 'Missing',
 'No current AWS/Azure/GCP/SIEM/MISP/OpenCTI/ThreatConnect adapters in cmd/internal; downloader is a separate partial implementation.',
 'Explicit destination, engagement/dataset scope and credential configuration per adapter; no auto-upload/fallback; dry-run, outbox checkpoints, retry, conflict and history.',
 'Adapter contract;auth;remote test instance', 'AT-REMOTE: Disabled adapter makes zero connections; selected records alone reach real configured target; retry is idempotent and conflict visible.',
 'Each named legacy service remains a separate optional requirement; do not promise parity from generic HTTP support.', 'Live target credentials/environments absent; deployment and public pushes require owner authorization.')
profile('CLI', 'Installation, configuration and terminal operation', 'Partial',
 'internal/app/app.go supports default stdio, serve, version/help and flags; .goreleaser.yml/Dockerfile exist.',
 'Rust executable with local init/doctor/config, engagements, records/search, datasets, backup/restore/migrate and integration administration; remote listeners off by default.',
 'Helix build validation;platform packaging;services', 'AT-CLI: Run every documented command in clean data directory with no network/model/account; assert exit codes/output/permissions and persisted changes.',
 'Go install changes to Rust/native distribution; preserve data-dir override through documented migration, never open v3 data as v4.', 'Single binary and platform support remain contingent on actual Helix native build and dependency audit.')
profile('BACKUP', 'Backup, restore, recovery and migration', 'Missing',
 'No complete backup/restore/migration CLI or end-to-end backup tests in current tree; session export/import truncates and drops data.',
 'Quiesce and close Helix, hash full snapshot plus CAS and manifest, verify restore to new location; read-only legacy schema detection and resumable migration report.',
 'Helix durability;CAS;schema adapters;integrity manifests', 'AT-BACKUP: Restore independent destination and compare graph/revision/blob hashes; interrupted backup fails closed; corrupt chunk rejected; v3 source hash unchanged.',
 'Do not use legacy session export as lossless migration; historical SQLite and PocketBase layouts need distinct adapters.', 'Hot snapshot API, crash recovery and encryption guarantees must be validated; offline copy alone is not an application backup contract.')
profile('PERF', 'Performance and resource claims', 'Implemented but unverified',
 'Published throughput/latency figures lack reproducible target-environment receipts; existing tests are correctness-oriented.',
 'Benchmark actual startup/RSS/storage/ingestion/search/graph/concurrency/backup/sync on multiple corpus sizes with hardware, version and distribution statistics.',
 'Real implementation;representative corpora;benchmark harness', 'AT-PERF: Record raw timed samples and correctness digests at 1k/100k/1m records where feasible; report p50/p95/p99 and limits without invented targets.',
 'Historical speed/size numbers are claims to investigate, not acceptance thresholds or release evidence.', 'No v4 benchmark results exist; trivial or mock timings are not useful evidence.')
profile('SECURITY', 'Security controls and evidence handling', 'Partial',
 'Parameterized SQL and enums exist; database directories request 0755; no artifact sandbox/authorization boundary/encryption layer.',
 '0700 directories/0600 files, scoped tokens, archive limits/path checks, inert rendering, no URL dereference during import, encrypted-volume deployment guidance and safe tool boundaries.',
 'Threat model;OS facilities;parsers;auth', 'AT-SECURITY: Adversarial archives/XXE/SSRF/XSS/path traversal/oversized inputs cause no network, code execution or out-of-scope writes; permissions and secrets checked.',
 'Do not claim secure erasure or database encryption from application labels; scope required across all interfaces.', 'External tool execution and broad permission claims are outside default evidence-import operation.')
profile('DOCS', 'Documentation, examples and historical claims', 'Partial',
 'Published site has divergent architectures and 27 broken internal targets; current docs/IMPLEMENTATION_PARITY.md also understates shipped REST/status page.',
 'Schema-generated API references, executable examples, truthful capability manifest and source-to-test ledger with exact versions.',
 'All interface contracts;acceptance receipts', 'AT-DOCS: Validate links/schema/examples and reject any Verified capability without a passing real-target receipt; preserve documented deviations.',
 'Keep historical claims distinguishable from current support; future-roadmap text never becomes implemented by repetition.', 'Historical test reports and template examples are source claims, not independent verification.')
profile('TELEMETRY', 'Zero telemetry', 'Uninvestigated',
 'Legacy direct sources inspected; full legacy transitive audit not performed. Helix v3.7.0 db depends unconditionally on helix-metrics.',
 'Exclude telemetry implementation and transport from distributed dependency graph; audit installers/dashboard/optional packages; no dormant subsystem or opt-out substitute.',
 'Pinned telemetry-free Helix build;dependency review;network denial/observation', 'AT-TELEMETRY: Run local workflows with denied network and syscall/packet observation under hostile telemetry env; assert zero attempted outbound connections and no telemetry code in build graph.',
 'Environment opt-outs are diagnostic controls only and cannot satisfy the product requirement.', 'Unmodified Helix and bundled Foundry analytics block release; licensing discrepancy also needs resolution.')
profile('NOTIFY', 'Local notifications and acknowledgment', 'Partial',
 'internal/repository/memory_repository.go:1940–2210 has persisted notifications and fixed high-priority/duplicate triggers; GetNotifications includes session-null rows and MarkNotificationRead checks no principal.',
 'Engagement-scoped local notifications with explicit attributed trigger rules, deterministic deduplication, read state, retention and source links; no remote delivery by default.',
 'Helix records;authorization;attributed assessments', 'AT-NOTIFY: Trigger one local alert, rerun without duplicates, acknowledge and restart; second engagement cannot list or acknowledge it; no outbound traffic.',
 'Preserve notification tool names; fixed priority/confidence rules become inspectable rules over attributed assessments.',
 'No generic monitoring or remote alert integration follows from this local table; duplicate scans currently cap at 1000 memories.')
profile('GRAFFY', 'Graffy persistent memory contract', 'Missing',
 'Graffy crates/graffy-memory/src/lib.rs uses libSQL indexes; src/protos/journal.proto and mcw.proto define canonical frames, evidence and IUs.',
 'Versioned memory API for journal imports, recall, artifacts, snapshots and graph reads; idempotent (producer,run,seq,hash) receipts; original Graffy journals remain authoritative.',
 'Helix records;Graffy protocol fixtures;authorization', 'AT-GRAFFY: Import real journal twice and resume partial tail; compare hashes/IUs/sequence; altered frame conflicts; authorized recall includes original evidence references.',
 'No duplication of Graffy executor; preserve unknown protobuf fields and distinctions between operational support and MCW evidence grades.', 'Graffy integration has not been built or run here.')
profile('FOUNDRY', 'Optional Foundry integration', 'Missing',
 'Helix Foundry local/README.md:203 and backend/local/integration.go:62 exclude API sources; connectors/documents/ontology/graph MCP available in source.',
 'Use supported local connector/document ingestion and versioned export manifests; read-only analytical queries; checkpoint/idempotency/conflict/integrity/history in Tinybrain.',
 'Telemetry-compliant user-managed Foundry;local MCP contract;real fixtures', 'AT-FOUNDRY: Import selected export via supported public interface, inspect provenance/edges, retry interrupted transfer, reconcile duplicates and deny deselected engagement.',
 'Hosted API event-source integration is a separate capability; never write Foundry internal SQL tables.', 'Current local stack includes analytics and several companion services; no verified generic file graph import or local event door.')


def classify(path, headings, text):
    """Conservative section grouping; all per-claim data remains reviewable."""
    p = path.lower()
    s = (' '.join(headings) + ' ' + text).lower()
    if 'telemetry' in s: return 'TELEMETRY'
    if 'graffy' in s: return 'GRAFFY'
    if 'foundry' in s: return 'FOUNDRY'
    if 'notification' in s or 'check_high_priority' in s: return 'NOTIFY'
    if 'map_to_cve' in s or 'cve mapping' in s: return 'CVEMAP'
    if 'graphql' in s: return 'GRAPHQL'
    if any(w in s for w in ['multi-factor', 'mfa', 'jwt token', 'authentication factor', 'biometric', 'session binding']): return 'MFA'
    if 'authorization' in p and '_docs/' not in p: return 'AUTH' if not any(w in s for w in ['audit', 'logging']) else 'AUDIT'
    if any(w in s for w in ['backup', 'recovery', 'restoration', 'migration', 'export/import', 'import_session', 'export_session']): return 'BACKUP'
    if any(w in s for w in ['predictive', 'causal correlation', 'machine learning', 'reinforcement learning', 'supervised learning']): return 'PREDICT'
    if any(w in s for w in ['embedding', 'semantic search', 'hybrid retrieval', 'vector search']): return 'SEMANTIC'
    if any(w in s for w in ['duplicate', 'deduplication', 'fuzzy', 'similar_memor']): return 'FUZZY'
    if any(w in s for w in ['saved search', 'search history']): return 'SAVED'
    if any(w in s for w in ['version tracking', 'version history', 'archive', 'archival']) and 'template' not in s: return 'HISTORY'
    if any(w in s for w in ['secure deletion', 'retention', 'cleanup_', 'cleanup ', 'delete memory', '**delete**']): return 'DELETE'
    if 'batch' in s or 'bulk' in s: return 'BATCH'
    if 'context snapshot' in s or 'context preservation' in s or 'summari' in s or 'context_summary' in s: return 'CONTEXT'
    if 'task progress' in s or 'task_progress' in s or 'milestone' in s or 'stage tracking' in s or 'progress percentage' in s: return 'TASK'
    if 'sdk' in s or 'ci/cd' in s or 'github actions' in s or 'gitlab' in s or 'jenkins' in s: return 'SDK'
    if any(w in s for w in ['cloud integration', 'aws integration', 'azure integration', 'google cloud', 'siem', 'threat intelligence feeds', 'misp', 'opencti', 'taxii']): return 'REMOTE'
    if 'dashboard' in s or 'visualization' in s or 'graph exploration' in s: return 'DASH'
    if 'rest api' in s or 'http status' in s or 'rate limit' in s or re_endpoint(text): return 'REST'
    if 'performance' in s or 'latency' in s or 'entries/second' in s or 'searches/second' in s or 'scalab' in s: return 'PERF'
    if any(w in s for w in ['authentication', 'permission', 'access control', 'rbac', 'abac', 'collaboration']): return 'AUTH'
    if 'audit' in s or 'access tracking' in s: return 'AUDIT'
    if any(w in s for w in ['encrypt', 'archive extraction', 'unsafe artifact', 'input validation', 'secret', 'filesystem permissions', 'injection vulnerabilities']): return 'SECURITY'
    if any(w in s for w in ['mcp tools', 'mcp protocol', 'mcp server initialization', 'tool discovery', 'json-rpc', 'stdio']): return 'MCP'
    if 'claude-plugin' in p or 'ai-integration' in p or any(w in s for w in ['cursor', 'cline', 'roo ', 'jetbrains', 'vs code', 'ai assistant']): return 'CLIENT'
    if 'security-pattern' in p or 'template' in p or 'template' in s: return 'TEMPLATE'
    if 'reverse' in p or any(w in s for w in ['disassembl', 'decompil', 'fuzzing', 'sandbox', 'debugger', 'ghidra', 'binary ninja', 'radare', 'yara', 'wireshark', 'malware analysis', 'binary analysis', 'protocol analysis']): return 'REVERSE'
    if 'categories' in p or 'content type' in s: return 'MEM'
    if 'mitre' in p or any(w in s for w in ['dataset', 'data sources', 'cve', 'cwe', 'att&ck', 'query_nvd', 'query_attack', 'query_owasp']): return 'DATASET'
    if 'insight' in p or any(w in s for w in ['correlation', 'pattern recognition', 'statistical', 'dependency', 'risk assessment', 'compliance', 'reporting']): return 'ANALYSIS'
    if 'intelligence' in p or any(w in s for w in ['osint', 'humint', 'sigint', 'geoint', 'masint', 'techint', 'finint', 'cybint']): return 'INTEL'
    if 'relationship' in s or 'knowledge graph' in s or 'graph traversal' in s: return 'GRAPH'
    if 'search' in s or 'retrieval' in s: return 'SEARCH'
    if 'session' in s: return 'SESSION'
    if 'memory' in s or 'finding' in s or 'evidence' in s: return 'MEM'
    if any(w in s for w in ['install', 'configuration', 'docker', 'container', 'binary', 'cli', 'kubernetes', 'single executable']): return 'CLI'
    return 'DOCS'


def re_endpoint(text):
    return any(text.startswith(m) for m in ('GET /', 'POST /', 'PUT /', 'DELETE /', 'PATCH /'))
