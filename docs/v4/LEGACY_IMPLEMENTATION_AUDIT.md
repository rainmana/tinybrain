# Legacy implementation audit

Audit target: Tinybrain `baf594fc245f28ed1890d4bc105adfef007d5965`, checked out locally on `v4/phase-zero-audit`. Published documentation revision: `3c697329479f22e6700ceab8f75c0ffe20f3595f`. Audit date: November 28, 2026, America/Boise. No application code has been changed.

## Result

The current implementation has a real SQLite-backed memory core and executable MCP persistence tests. It does not implement the full published security platform. Some important gaps return plausible data rather than evidence-backed results. The rewrite must retain useful interface contracts while replacing storage entirely with HelixDB and correcting those behaviors.

The published site, current README, historical reports and `docs/IMPLEMENTATION_PARITY.md` disagree. For example, the parity document says REST and the dashboard are deferred, but `internal/app/http.go` implements a limited REST API and statistics page. Conversely, the site still describes PocketBase administration, full collection CRUD, GraphQL and real-time subscriptions. None of those broader claims follows from that HTTP implementation. PocketBase will not remain a v4 dependency.

## Independent evidence

| Evidence | Result | What it establishes |
|---|---|---|
| `go test -json ./...`, Go 1.25.14/Linux x86_64 | Six packages passed; two packages have no tests | Existing tests pass, including the real stdio assessment flow and restart test. 113 test/subtest pass events are an accounting detail, not 113 independent product capabilities. |
| `go vet ./...` | Exit 0 | Static checks on existing Go code; not proof of feature parity. |
| `tools/probe_legacy.py` against a newly built binary and disposable SQLite database | Create/read/restart content assertions passed | Actual v3 persistence, discovery and selected calls, not mocks. |
| Same probe: two synthetic sessions | Unscoped search returns both; cross-session relationship is accepted | Sessions are organizational labels, not security boundaries. |
| Same probe: unknown `CWE-999999` | Stored `CVE-2023-0000`, source `nvd`, confidence 0.5 | Mapping is fabricated even without an imported source record. |
| Same probe: `generate_embedding` | Eight FNV-derived values | Implementation agrees with the placeholder source; no language embedding model. |
| Same probe: resources/prompts | JSON-RPC method-not-found | These MCP surfaces are absent. |
| Same probe: OWASP query | `status=not_implemented` inside a successful tool-content envelope | Feature is explicitly incomplete, but protocol error semantics are inconsistent. |

Receipts: [environment.json](evidence/environment.json), [legacy-tests.jsonl](evidence/legacy-tests.jsonl), [legacy-probe.json](evidence/legacy-probe.json), [legacy-tools.json](evidence/legacy-tools.json), [legacy-network.trace](evidence/legacy-network.trace). The trace covers only the synthetic MCP probe; it is not a complete dependency/telemetry audit. Network downloader tests using local fixtures do not prove live feed integration.

## Findings and required corrections

| ID | Finding and source evidence | Consequence for v4 |
|---|---|---|
| L-01 | `memory_repository.go:2481–2547` hardcodes CVE mappings, including a generic CVE for unknown CWEs, with `source=nvd`. | Native joins must use real imported records. Preserve old mappings as attributed, unverified legacy claims; never silently relabel them as publisher facts. |
| L-02 | `memory_repository.go:1835–1938`: semantic search delegates to FTS/LIKE; embeddings are FNV-1a hash bytes. Cosine calculation and SQL embedding storage are real mechanics over inappropriate input. | Optional real local embeddings with model provenance. No fake semantic fallback. |
| L-03 | `SearchMemoryEntries:283–417` only scopes when `session_id` is provided. `GetMemoryEntry` takes an ID without principal context. Relationships permit endpoints from different sessions. | Enforce engagement capabilities in all application operations, including graph expansion, counts, diagnostics, exports and artifact reads. |
| L-04 | `ExportSessionData:811–887` independently limits memories, relationships, snapshots and tasks to 1,000. `ImportSessionData:890–967` generates new IDs/timestamps, imports memories/tasks, skips relationships/snapshots, warns and continues on row failures, and uses unchecked type assertions. | Never use this export as the lossless migration channel. New migration reads original storage and reports every record, link, orphan and unmappable field. |
| L-05 | `internal/database/schema.sql` has no immutable revisions, acquisition events, content hashes, blob store or complete local audit ledger. Updates overwrite fields; deletion cascades. | Separate original evidence, immutable revisions, derivations, statements, assessments and findings. |
| L-06 | `memory_repository.go:326–359,3068`: semantic/fuzzy are quoted FTS tokens joined with OR; exact is substring LIKE, accepting `%`/`_`; tags are parsed by the handler but `req.Tags` is not applied by the repository. Ordering uses mutable access time and lacks a unique tiebreaker. | Explicit search semantics, native FTS, actual fuzzy matcher, typed filters and stable cursor ordering; regression fixtures for each advertised mode. |
| L-07 | `memory_repository.go:2591–3030`: attack chains and impact/confidence/risk multipliers use hand-authored tag rules; compliance mapping uses preset logic. | Store these as named legacy heuristics or analyst statements. Do not infer causal chains, compliance certification or calibrated risk from tag co-occurrence. |
| L-08 | `security_data_downloader.go` has NVD/ATT&CK fetching and a simplistic OWASP heading parser; `security_update_service.go:200` lacks OWASP storage. `handleQueryNVD` ignores advertised component/CWE/severity/CVSS filters; ATT&CK handler only passes query/limit. | Dataset manifests, exact parser contracts and filter tests; explicit fetch, no automatic updates, no invented mappings. |
| L-09 | `http.go:25–43` exposes eight root and `/api` route patterns; `httpAuth` validates one optional static token, not username/password or JWT. No GraphQL route/dependency or SSE server. | Implement complete versioned REST/GraphQL contracts or obtain explicit review approval for a deliberate replacement. |
| L-10 | `http.go` dashboard shows statistics and links only. `app.go` enables HTTP in `serve` mode and allows configured non-loopback binding. No application RBAC/ABAC/ACL engine, MFA or multi-user identity. | Local dashboard with bundled assets; listener opt-in and shared authorization; non-loopback exposure must fail closed without TLS/authentication. |
| L-11 | `internal/mcp/server.go` ignores cancellation notifications, uses a fixed protocol version, does not centrally validate schemas, has no structuredContent/annotations/pagination, and logs malformed input lines. | Conformant transport adapter with bounded/redacted errors and schema validation; never leak evidence or secrets into logs. |
| L-12 | Discovered schema requires `session_id` + `task_name` for task update, while handler also accepts `task_id`; relationship and category aliases accepted by handlers are not fully described in schemas. | Generate schemas and examples from the same contract; preserve aliases explicitly. |
| L-13 | Schema categories/content types are narrower than `ENHANCED_MEMORY_CATEGORIES.md`; intelligence fields are mostly namespaced tags or session metadata. No real sensor/collector, disassembler, debugger, fuzzer, sandbox or SIEM implementation is in the current tree. | Preserve imports, categories and research workflows. Each tool adapter requires real-format fixtures. Imported payloads remain inert data. |
| L-14 | Hardcoded templates exist in `GetSecurityTemplates`; larger language/CWE/OWASP examples are documentation/data. No versioned editable template registry. | Treat educational examples as separately attributed content and official datasets as publisher snapshots; implement template lifecycle. |
| L-15 | `database.go:28` requests directories with mode 0755; no evidence encryption, key management, verified backup/restore or migration CLI. | Restrictive permissions, OS encryption guidance, real backup integrity tests and read-only legacy migration. No secure-erasure promise. |
| L-16 | Plugin manifests/four skills exist; Cursor/Cline/Roo rules are prompts. No VS Code/JetBrains plugin or advertised standalone Python/JavaScript SDK implementation is present. | Test actual client workflows; instructions are guidance, never authorization. Keep unsupported named integrations visible in the matrix. |
| L-17 | Site performance claims and historical “production ready” reports do not identify reproducible current measurements. Site corpus includes 27 broken internal links. | Re-measure real v4 builds and validate documentation examples; keep historical reports out of verification state. |

Source references above are repository-relative to the pinned v3 commit. They can be opened at `https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/<path>`; paths without a prefix above are under `internal/repository/` unless explicitly described as handlers, which are in `internal/app/server.go`.

## Migration archaeology

The historical `v2.0-pocketbase-clean` branch at `ff724f1999a97d86f0f2c0ea336752cdf1e26297` is not a reliable format identifier by its name. Its `go.mod` includes PocketBase 0.30.4, but its main MCP server opens `~/.tinybrain/memory.db` using `internal/database/database.go` and `mattn/go-sqlite3`. Separate PocketBase examples/setup scripts describe collection creation and unfinished handler wiring. Multiple built binaries in that branch are not executed or trusted as migration specifications.

Migration must inspect actual SQLite schema/columns and PocketBase `_collections` metadata, original record IDs and associated storage files. A PocketBase version label alone cannot determine the record layout. The implementation plan requires fixtures for both actual schema families, including a PocketBase export/database from a known supported version. No user's database was opened or altered in this audit.

Subsequent fixture work identified a separate [`v2.0/go.mod`](https://github.com/rainmana/tinybrain/blob/ff724f1999a97d86f0f2c0ea336752cdf1e26297/v2.0/go.mod) in that branch. It pins PocketBase 0.22.0. Its database client bootstraps five actual base collections, including `relationships.source_id` and `relationships.target_id`. The [implementation ledger](IMPLEMENTATION_LEDGER.md#legacy-migration-inventory) records the dry-run coverage for this layout.

## Coverage and remaining limits

All 35 reachable published pages and the supplemental sources in the inventory are indexed. The large claim ledger groups individual bullets and prose/code-only sections into reviewed implementation families; it is intentionally conservative and requires architectural review before becoming a release contract. Detailed third-party integration behavior remains unverified until each actual target can be exercised. No live NVD/TAXII/SIEM/cloud synchronization, actual IDE install, proprietary reverse-engineering tool, PocketBase migration or v4 product operation is certified here.

The passing legacy test suite establishes a useful baseline. It does not repair missing capabilities, establish truth of hardcoded intelligence or transfer its Verified status to v4.
