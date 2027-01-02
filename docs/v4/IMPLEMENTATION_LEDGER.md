# Persistent implementation ledger

The [v4 release milestone](https://github.com/rainmana/tinybrain/milestone/1) tracks the remaining work against the original scope. The [local roadmap](SECURITY_ROADMAP.md#local-priorities) lists the current priorities. Record each implementation result here and link its build and acceptance evidence from the corresponding issue.

## Development on `v4/development`

The owner authorized continued local implementation and a new remote v4 branch. The Rust implementation lives in [the v4 directory](../../v4/README.md). It uses embedded Rust Helix v3.7.0 with a compile-time exclusion for its query telemetry. The original source preparation script checked upstream commit `5be60bdaa13ea8890ae35b65a0780ec8cce80dc8` and patched Git tree `a7c7e3b97d5797686fcddb48d52bf6cb03533839`. A clean second preparation produced the same tree. The package version for the second alpha is `4.0.0-alpha.2`. Its migration commands and compatibility with alpha.1 engagements are documented in the [tagged alpha notes](https://github.com/rainmana/tinybrain/blob/v4.0.0-alpha.2/v4/ALPHA.md). Alpha.3 adds source-attributed assessments, context snapshots and task progress. See the [tagged alpha.3 upgrade instructions](https://github.com/rainmana/tinybrain/blob/v4.0.0-alpha.3/v4/ALPHA.md#upgrade-from-alpha2).

The [native Actions workflow](../../.github/workflows/v4.yml) builds the real release binary on Linux, macOS and Windows runners for both x64 and ARM64. Each job checks the host triple and pinned Helix tree, then runs the evidence, stdio MCP, isolation and restore fixture. Successful jobs upload a target-specific ZIP, its checksum and the build and test record. The [Actions runs](https://github.com/rainmana/tinybrain/actions/workflows/v4.yml) identify which targets passed at each commit. Linux CI also traces the network-denied test processes. Windows uses owner-and-SYSTEM NTFS permissions, a no-delete-share directory handle and a process-lifetime lock keyed by file identity. macOS uses advisory directory locks and exclusive rename. A trusted local parent is required.

### Alpha.4

Alpha.4 packages the four read-only MCP tools for finding and retrieving imported tasks and snapshots. The native workflow checks existing engagements and backups created by published alpha.3 binaries. It compares MCP results with the source records and the original CLI, including task status filters and a page continued by offset. [Tagged upgrade instructions](https://github.com/rainmana/tinybrain/blob/v4.0.0-alpha.4/v4/ALPHA.md#upgrade-from-alpha3) · [Packaged upgrade test](../../v4/scripts/test-alpha3-upgrade.py) · [Release tracker](https://github.com/rainmana/tinybrain/issues/15)

### Legacy migration inventory

The native `migration inspect` command implements the SQLite dry-run inventory for S12 and part of AT-MIGRATION. The bundled SQLite reader inspects a private copy of a closed legacy file. HelixDB continues to store v4 engagement data. The command compares the 16 ordinary v3 tables and their required column shapes against the embedded [Go schema](../../internal/database/schema.sql). It reports source hashes, counts, additional schema objects, missing parent references and cross-session relationships. Source access requires a standalone database. Unknown layouts and SQLite sidecars produce explicit errors.

The [acceptance fixture](../../v4/scripts/test-local.py) inspects a [database created through the v3 Go executable](../../v4/tests/fixtures/baf594f-v3.sqlite.gz) with two sessions, two notes and one cross-session relationship. The producing binary matches the SHA-256 in the [legacy probe](evidence/legacy-probe.json) at `baf594f`. The fixture also checks an extended schema with 1,002 memory entries, a missing session and a missing relationship endpoint, repeatable output, WAL refusal and preservation of the original files. The session import below covers the first destination record type. [Usage](../../v4/README.md#inspect-a-legacy-v3-sqlite-database) · [Issue #3](https://github.com/rainmana/tinybrain/issues/3)

The PocketBase dry run covers the five base collections bootstrapped by the [historical Tinybrain v2 module](https://github.com/rainmana/tinybrain/tree/ff724f1999a97d86f0f2c0ea336752cdf1e26297/v2.0/internal/database) with PocketBase 0.22.0. The [versioned fixture](../../v4/tests/fixtures/ff724f1-pb022.sqlite.gz) originated from that bootstrap and records saved through PocketBase's DAO with invented notebook data. The [fixture generator](../../v4/tests/fixtures/generate-pocketbase.go) runs PocketBase's system migrations before Tinybrain's collection bootstrap. Copy it into the historical `v2.0` module and run `go run generate-pocketbase.go` to create a fresh `fixture.db` with the same cases. PocketBase assigns fresh IDs and timestamps. The retained database excludes disposable application settings. The native acceptance suite checks collection IDs and counts, both orphaned reference types, cross-session links, field metadata, and original bytes. Memory-entry file verification is covered below. Other catalog formats remain open. [Usage](../../v4/README.md#inspect-a-legacy-pocketbase-database)

### Resumable legacy session import

`migration import-sessions` creates a dedicated Helix engagement bound to the source digest. Original session IDs map deterministically to indexed lookup keys. The public CLI uses the original ID. Each native transaction stores session records, ownership links and the checkpoint together. A fresh read-only handle checks every source row and link before a success receipt. The [native acceptance test](../../v4/scripts/test-local.py) compares public CLI results to SQLite for both historical fixtures, kills the writer during a 1,002-session import, resumes it, and checks source preservation, changed-source refusal, isolation and backup restoration. This covers the session portion of S12, AT-MIGRATION and AT-BATCH. The following sections cover memory entries, relationships and their source-attributed assessments. [Usage and rollback](../../v4/README.md#import-legacy-sessions-into-helixdb) · [Issue #3](https://github.com/rainmana/tinybrain/issues/3)

`migration import-entries` extends a source-bound, completed v3 session import, including an engagement created with the first alpha. It stores the original fields and content digest with each Helix node and links the entry to its session. The native fixture tests a real v3 database and a hard-killed 1,002-entry import, including binary and invalid UTF-8 content, orphan refusal, idempotent retry and backup restoration.

For Tinybrain v2 on PocketBase 0.22, the same command reads single and multiple file fields from the memory collection. It binds the content hashes and file metadata to the import and keeps verified bytes in an engagement-local content-addressed directory. The [file fixture](../../v4/tests/fixtures/ff724f1-pb022-entry-files.zip) contains a sanitized SQLite database and three files uploaded with PocketBase's `RecordUpsert` form, including the original local storage sidecars. Run the fixture generator with `--entry-files` to produce a fresh equivalent. The acceptance suite compares exported files to the originals, interrupts and resumes a 1,002-entry import, and verifies backup and restore. Files from other collections remain open. [Usage](../../v4/README.md#pocketbase-file-attachments) · [Issue #3](https://github.com/rainmana/tinybrain/issues/3)

`migration import-relationships` reads the directed endpoints from either legacy layout. It retains each original relationship row as an engagement-owned Helix node, including rows with one or two missing endpoints. Resolved sources and targets are linked in their original direction and verified through their owning sessions. The native suite compares historical v3 and PocketBase records, interrupts and resumes a 1,002-relationship import, and checks self-links, reverse and parallel relationships, cross-session ownership, both missing roles, backup and restore. [Usage and receipt counts](../../v4/README.md#import-relationships-between-legacy-entries) · [Issue #3](https://github.com/rainmana/tinybrain/issues/3)

### Source-attributed assessments from imported records

For requirement `TB4-BACKUP-EBC5128339` and acceptance contract `AT-MIGRATION`, the development CLI reads priority and confidence from Helix memory entries and strength from imported relationships. The source database digest, table, field and original row ID identify the origin of each value for both supported layouts. Alpha.2 engagements and restored backups already contain these fields. Assessments in other collections and legacy tables remain open under [migration issue #3](https://github.com/rainmana/tinybrain/issues/3). [Read contract](../../v4/README.md#read-assessments-from-a-legacy-record)

### Legacy context snapshots

The CLI imports and reads the original snapshot fields for both supported layouts. This covers legacy creation times (`TB4-CONTEXT-2D2AE98AC2`), stored v3 memory summaries (`TB4-CONTEXT-8E511F895C`) and links to the owning session (`TB4-CONTEXT-A3DDF60C26`). [Import and read commands](../../v4/README.md#import-legacy-context-snapshots)

For `AT-MIGRATION` and `AT-BATCH`, the native CLI tests compare every column and owning session in the historical PocketBase fixture and a [v3 SQLite fixture](../../v4/tests/fixtures/baf594f-v3-context-snapshots.sqlite.gz). The v3 executable built from `baf594f` created two sessions, stored a notebook entry in each and called `create_context_snapshot` through MCP. The uncompressed database SHA-256 is `3d5baaaf580e0f5e2908cd2b34d5673cb7a709864179e2ef480d3df6e5a49877`. A separate 1,002-snapshot test interrupts and resumes migration, checks retry counts and reads the restored backup with the source offline. A custom PocketBase file field exercises filename preservation and receipt reporting. [Native acceptance fixture](../../v4/scripts/test-local.py) · [Migration tracker](https://github.com/rainmana/tinybrain/issues/3)

### Legacy task progress

The CLI preserves the original task ID and session, including the recorded stage (`TB4-TASK-A924256DA7`), percentage (`TB4-TASK-7E70666B92`), notes (`TB4-TASK-9B9877DC28`) and nullable lifecycle timestamps (`TB4-TASK-C82BCB2283`, `TB4-TASK-DCA39A1C39`). Native task editing remains open under [issue #7](https://github.com/rainmana/tinybrain/issues/7). [Usage](../../v4/README.md#import-legacy-task-progress)

For `AT-MIGRATION` and `AT-BATCH`, the native suite reads real task rows from both layouts. The executable built at `baf594f` created same-named tasks in the two notebook sessions through MCP and completed one of them. The [retained SQLite fixture](../../v4/tests/fixtures/baf594f-v3-task-progress.sqlite.gz) has uncompressed SHA-256 `5fbfa6835c5806e1230ffb25562dca94505f146ff0b52233409dba1c934499c9`. A separate 1,002-task PocketBase import exercises interruption, retry, fractional percentages, custom status and file fields, and a task and snapshot with the same ID in different sessions. The [packaged alpha.2 upgrade test](../../v4/scripts/test-alpha2-upgrade.py) checks both layouts in live and restored engagements, then reads the migrated records and previously imported files with the legacy source moved away. [Migration tracker](https://github.com/rainmana/tinybrain/issues/3)

### Read migrated snapshots and tasks over MCP

The read-only stdio tools `get_context_snapshot(snapshot_id)` and `get_task_progress(task_id)` accept the documented legacy names and arguments (TB4-CONTEXT-A5B5C65B05 and TB4-TASK-BD2B8AB627). Each uses the CLI's engagement-scoped lookup and returns the v4 structured record with its original fields, owning session and source database digest. [Client examples](../../v4/README.md#mcp-stdio)

For AT-MCP, AT-CONTEXT and AT-TASK, the native process suite compares both tools against source rows from v3 SQLite and v2 PocketBase 0.22. It also checks discovery, missing records, unexpected arguments, a replaced engagement directory and a restored backup with the same ID in both record types. Native record creation remains open. [Acceptance tests](../../v4/scripts/test-local.py) · [Session continuity tracker](https://github.com/rainmana/tinybrain/issues/7)

### List migrated snapshots and tasks by session

The read-only MCP tools `list_context_snapshots` (TB4-CONTEXT-5D41ACECBD) and `list_task_progress` (TB4-TASK-27F3E0AFB4) take the original session ID, limit and offset. Tasks also support an exact status filter. The reader verifies the session's engagement, follows its Helix ownership edges and returns complete records. Alpha.3 stores and backups already contain those edges. Looking up the creation time and status requires reading the selected session's stored payloads in batches on every call. SQLite rowids were never imported, so equal creation times sort by the original record ID. [MCP list examples](../../v4/README.md#mcp-stdio)

The native AT-MCP, AT-CONTEXT and AT-TASK cases cover exact status filtering before pagination, matching and empty sessions, tied creation times, a restored database, and UUID checks if the engagement path is replaced. [Acceptance tests](../../v4/scripts/test-local.py) · [Issue #7](https://github.com/rainmana/tinybrain/issues/7)

### Create native tasks in an existing session

The post-alpha.4 write-enabled MCP tool `create_task_progress` validates the owning session and stores the task and ownership edge together. An optional session-scoped request ID makes exact retries idempotent. Native records use a separate Helix node label so the migration checkpoint covers only imported rows. The CLI getter and the read-only MCP get/list tools expose native records alongside the original imports. The native process tests exercise disabled writes, default and invalid inputs, duplicate names, retry conflicts, mixed pagination, later import and restore. This covers the creation part of AT-TASK. [Usage](../../v4/README.md#create-a-task-in-an-existing-session) · [Task tracker](https://github.com/rainmana/tinybrain/issues/7)

### Update and reopen tasks

The write-enabled MCP tool `update_task_progress` appends a Helix revision and advances the task's current state in one transaction under the engagement writer lock. A caller can guard an edit with the revision it read and link a local observation. The default MCP server exposes paginated history. Imported rows retain all of their source fields, and an exact retry of native task creation retrieves the original creation receipt after an edit. Current state is visible through MCP and the CLI getter.

The native acceptance fixture checks exact name matching beyond 100 rows, same-name ambiguity, stale revisions, invalid transitions, evidence digests and progression through completion and reopening. It compares every version after restart and restore. The alpha.4 upgrade test uses the published binary for each target to create live engagements and backups from both supported legacy layouts. [Usage](../../v4/README.md#update-and-reopen-a-task) · [Upgrade test](../../v4/scripts/test-alpha4-upgrade.py) · [Task tracker](https://github.com/rainmana/tinybrain/issues/7)

### Start and resume sessions

The CLI and MCP can create an active native session in an initialized notebook, discover sessions by type or status, and resume a session with its first task and snapshot pages. Native and imported sessions share the ownership edge used by existing tasks and snapshots. The migration checkpoint counts imported rows and remains valid after creating a native session during an interrupted import. The native acceptance suite exercises both entry points, isolated engagements, retries, pagination, restart and restore. The packaged alpha.4 upgrade test mixes old and new sessions in live imports and restored backups from SQLite and PocketBase. [Walkthrough](../../v4/README.md#start-and-resume-a-session) · [Session tracker](https://github.com/rainmana/tinybrain/issues/7)

### Observation discovery by source and digest

The CLI command `observation list` and the read-only MCP tool `list_observations` cover part of AT-SEARCH, including exact matching (TB4-SEARCH-34EF5D1AA8), acquisition metadata filters (TB4-SEARCH-CF2C8F6DC0), source-aware retrieval (TB4-SEARCH-BE76B36FC2) and deterministic pagination (TB4-SEARCH-50652130D3). With a digest, Helix selects matching Artifact nodes and traverses incoming `CAPTURED_AS` edges. It applies source and cursor predicates before sorting and limiting the observation metadata. These queries use the existing schema-1 graph. Large-store performance has not been measured.

The [native process tests](../../v4/scripts/test-local.py) look up duplicate binary captures, intersect filters, check literal Unicode sources, resume after intervening inserts, compare live and restored results, and check the read-only MCP session's engagement boundary. The CLI examples and cursor semantics are in the [observation guide](../../v4/README.md#finding-captured-evidence).

### Attributed observation history

The `annotation put`, `annotation list` and `annotation history` commands and their MCP equivalents implement named analyst and AI interpretations of an observation (TB4-DOCS-C8A245483A, partial AT-MEM and AT-HISTORY). Helix stores an Observation → HAS_ANNOTATION → Annotation → HAS_REVISION → AnnotationRevision graph. One write batch publishes the revision, its link and the annotation's latest revision number under the existing engagement writer lock. Equal retries return the original digest. The captured artifact and its original-text index remain independent of interpretation text.

The [process-level fixture](../../v4/scripts/test-local.py) recomputes revision hashes, races competing edits, paginates, reopens the database, and compares restored history. It exercises scope isolation, read-only MCP discovery and write denial. Author and kind are caller assertions. Authenticated authorship, archival and history of other record types remain open. Existing schema-1 stores acquire the optional nodes and edges on first annotation. On Linux, the [compatibility check](../../v4/scripts/test-annotation-upgrade.py) exercised both a live store and a backup produced by the release-profile binary at `46ba7dc`. The [results](../../v4/evidence/annotation-upgrade.json) include both executable hashes and confirm the original bytes and acquisition metadata survived the first annotation.

| Requirement from the phase-zero matrix | Implemented behavior and verification boundary |
|---|---|
| TB4-DOCS-E459EE8896, persistent local database | Initialize a private directory and persist its schema/UUID in Helix. A separate process retrieves original binary bytes and the same digest. Linux x86_64. |
| TB4-DOCS-67F9082797, transactional writes | Write observation, source, original artifact and native edge in one engine batch. Same ID/source/bytes is idempotent. Conflicting retries preserve the first record. Two independent CLI writers competing for one ID leave exactly one original. A power-loss durability guarantee remains open. |
| TB4-DOCS-3ACD6C6D70, original artifacts survive derived analysis | Retrieval follows the persisted graph edge and checks the length and SHA-256. UTF-8 text indexing keeps original bytes intact. Supported inline size is 1 MiB. Further analysis adapters and large-artifact CAS remain open. |
| TB4-SEARCH-B0A87C9C17, native full-text search | Native Helix text and unique equality indexes. Contrasting records, no-hit results and separate engagements are exercised on the real CLI. Pagination of ranked full-text results, hybrid ranking and saved searches remain open. |
| TB4-DOCS-24C26141E5 and TB4-DOCS-5A533E5EFB, MCP results and discovery | Actual rmcp stdio process with structured results and schema discovery. Read-only launch and optional immutable writes, original bytes and scope rebinding have executable cases. Legacy aliases, resources/prompts and remote transports remain open. |
| TB4-BACKUP-7D73B39524, backup and restoration | Quiesced new-path backups with a complete engine file manifest. Verify twice and restore original bytes, graph retrieval and FTS in a fresh process. A corrupt file or symlink fails verification and an unsuccessful restore leaves its destination absent. |
| TB4-DOCS-F5AFB4A9B2, isolation | Private directories, shared/exclusive OS locks and persisted engagement identity checks. Separate engagement tests cover CLI and MCP. Same-UID malicious processes, remote authentication and user-specific grants have no coverage here. |
| TB4-TELEMETRY-799CDD714C, zero telemetry | The upstream metrics crate is excluded from the resolved normal/build graph. Binary marker inspection and network-denied local workflows are executable checks. Separate packaging, native/transitive source review, other targets and optional integrations still require their own receipts. |

The development verifier records exact build hashes and runtime outcomes in [debug evidence](../../v4/evidence/linux-debug.json) and [optimized build evidence](../../v4/evidence/linux-release.json). The [patched engine replay](../../v4/evidence/engine/helix-probe-runs.json) covers graph, vector and text retrieval, invalid-batch rollback, restart, abrupt exit, restore and read-only refusal using the original phase-zero fixture. These narrower results supplement the frozen discovery matrix.

**Decisions in this increment.** Start with Linux and a single exclusive writer operation per engagement. Store bounded original evidence directly in Helix to make the first provenance transaction atomic. Require a private user-owned directory and an explicit path. Read-only MCP is the default. Use an explicit write flag and recheck scope before issuing a writer open. A persistent multi-client owner service, larger evidence storage, permission grants and other platforms remain future slices. The first backup format covers schema 1's engine tree and rejects additional root content.

**Dependency findings.** B-01's specific Helix query-telemetry path and B-02's AGPL-declared metrics crate are excluded from this Linux dependency graph. The patched source preserves upstream defaults for standalone Helix consumers. The [host dependency inventory](../../v4/evidence/dependencies.tsv) records Cargo-declared licenses and flags missing fields. The root Helix license accompanies the patch. On the updated lockfile, a targeted scan of 9,692 Rust source and build-script files in 389 host packages matched the feature-gated Helix transport starter and a documentation link in tracing. The patterns covered the Helix starter and endpoint and seven common telemetry service domains. Binary inspection and runtime tracing cover the compiled product separately. Complete release notices, native libraries and a reproducible installer remain outstanding.

The first candidate lockfile had 22 RustSec vulnerability matches. Compatible compression, transport, URL and TLS updates and exclusion of an unused duplicate object-store client removed all 22 from the final lockfile. The latter client brought in an old XML parser. Production database code uses SlateDB's re-exported object store. The [final advisory scan](../../v4/evidence/rustsec.json) retains every warning with its host dependency path. Five packages are unmaintained. Tantivy 0.26 requires `lru ^0.16.3`, which is affected by the panic-safety advisory RUSTSEC-2026-0253. The patched versions start at 0.18.2. Review the dependency and validate index compatibility before a production release. The scan covers locked Rust packages against the recorded database commit. Native libraries and registry yank status have separate verification needs.

**Alpha distribution.** The build packages the executable reported by Cargo and runs acceptance against an extracted copy. CLI and MCP initialization must match the manifest version. The CycloneDX inventory uses the compiler messages from that release build, including host build dependencies. Each archive carries the Rust library notices, crate notices, four identified bundled C library versions, pinned advisory receipt and [preview scope and recovery notes](../../v4/ALPHA.md). The collector verifies the six target archives together and emits one checksum manifest. The macOS bindings include upstream's SDK licensing note.

**Backup finding.** Opening and closing a Helix reader added two engine manifest files to a newly initialized engagement in a controlled [before/after test](../../v4/evidence/readonly-open.json). Early backup verification opened the payload and made a following restore fail its hash check. Verification now reads archive files directly. Only restore opens a copied engine. The test verifies twice before restoring to cover the regression.

Next work includes schema migration/recovery, larger artifacts, archival and revision history for other record types, persistent owner lifecycle, richer legacy-compatible sessions/MCP tools and pinned dataset ingestion. The phase-zero report below is preserved as historical evidence.

## Phase-zero baseline

Last audit date: November 28, 2026, America/Boise. Branch: `v4/phase-zero-audit`. Base Tinybrain commit: `baf594fc245f28ed1890d4bc105adfef007d5965`. Changes are local audit documents, generators and disposable diagnostic probes. No production v4 code, migration, push, PR, publication or deployment has occurred.

## Completed phase-zero work

| Work | Evidence / outcome | Scope limit |
|---|---|---|
| Read supplied specification and incorporate PocketBase replacement clarification | `SPECIFICATION.md`; architecture/decisions | Full rewrite deferred until architecture is presented per §4; PocketBase never a v4 runtime dependency. |
| Discover/capture published documentation and supplemental sources | Site sitemap + exhausted in-scope link frontier: 62 URLs, 35 successful pages, 27 broken targets. Source/section/requirement indexes and hashes generated. | No claim about undiscoverable pages. Claim rows include schema/workflow details and are not a feature completion count. |
| Independently inspect current v3 and historical storage | `LEGACY_IMPLEMENTATION_AUDIT.md`, source pins | Source coverage is stronger than broad marketing claims; named external adapters still need real fixtures/targets. |
| Run current v3 suite | `go test -json ./...`: six packages passed, two without tests; 113 test/subtest pass events. `go vet ./...`: exit 0. | No transfer of legacy results to v4. No claimed live provider/IDE tests. |
| Execute additional v3 MCP probe | `legacy-probe.json` and schemas: real persist/restart, 53 names, unsafe cross-session behavior and fabricated CVE/hash embeddings reproduced. | Disposable SQLite data only. Full dependency telemetry audit was not performed for v3. |
| Inspect and compile current pinned Helix | Source v3.7.0 / Rust 1.97.1; one selected upstream embedded SDK test passed. | Source SDK differs from registry release. Unmodified telemetry-bearing tree is diagnostic-only. |
| Run real disk Helix probe | Graph/filter/equality/text/vector data assertions, read-only refusal, rejected-batch no-effect, separate restart, abrupt exit/recovery and closed-tree copy/restore passed. Logs/traces/hashes in evidence. | Narrow Linux fixture; no language model, scale, power-loss, product CAS or production migration proof. |
| Validate diagnostic network denial | Deliberate IPv4 socket creation gets EPERM. Five engine runs pass without Internet socket/connect attempts in strace. | Unix IPC allowed. Runtime telemetry off is not source exclusion. |
| Inspect Foundry/Graffy/MCW and candidate datasets | Pinned source commits; Foundry local capability boundary, Graffy journal/IU contracts, dataset rights/format catalog. | No Foundry/Graffy adapter runtime, user accounts or full datasets imported. |
| Produce requested phase-zero review | Nine primary documents, MCP/rights/test catalogs and machine-readable traceability | Architecture proposed; no v4 feature Verified. Review must adjudicate final scope and composite claim cases. |

## Reproduction and retained targets

The execution workspace contains `/workspace/tinybrain` and pinned reference checkouts under `/workspace/references/`. They are conveniences, not hidden build dependencies of the proposed application. Reference identities are recorded in `evidence/repository-pins.json`; Tinybrain docs source is `3c697329479f22e6700ceab8f75c0ffe20f3595f`, historical PocketBase branch source is `ff724f1999a97d86f0f2c0ea336752cdf1e26297`.

For current Go audit: use Go 1.25.14, run `go test -json ./...`, `go vet ./...`, build `./cmd/tinybrain`, then invoke `tools/probe_legacy.py --binary <built-path> --output <receipt-directory>`. The local environment helper `/workspace/tinybrain-cloud/env.sh` selects the installed Go toolchain; it is not required outside this workspace.

For Helix: follow `HELIX_CAPABILITY_VALIDATION.md`. Local toolchain directories are `/workspace/.toolchains/rustup` and `/workspace/.cache/tinybrain/cargo`; set `RUSTUP_HOME` and `CARGO_HOME` to those paths when using that installation. Build receipts are retained. Run manifest records the actual disposable database paths and binary/probe hashes. Downloaded compiler/dependency setup used network; all recorded engine probe runtime was network-denied.

For documentation: `python3 docs/v4/tools/build_inventory.py --docs-checkout /workspace/references/tinybrain-docs`, then `python3 docs/v4/tools/build_audit_contracts.py`, then `python3 docs/v4/tools/validate_audit.py`. Generators are local except the explicitly invoked site-capture utility. Do not alter source pins silently. Preserve existing requirement IDs when manually splitting/reclassifying reviewed claims; the current deterministic key is original claim text plus family, so use an explicit ID alias/migration if changing a family after approval.

## Next work and blockers

1. Record the architecture review outcome against D-07–D-15; retain explicit compatibility/supersession decisions and original source claims.
2. Make B-01/B-02 concrete: a minimal telemetry-exclusion source change, exact remaining license inventory, dependency/build artifact audit and the same disk/network probes. A dormant off-by-default telemetry crate is not a solution. Any upstream contact/public fork requires separate authorization.
3. Start S1–S3 only with truthful state labels: application initialization/ownership/schema, engagement/evidence isolation, then real CLI/MCP vertical behavior. Do not create broad placeholder APIs.
4. Build candidate-specific dataset fixtures and explicit model/client/platform matrices; preserve unresolved licenses and unavailable targets as Blocked.
5. For every slice, update requirement/test IDs, actual target/build receipts and limitations. No mocks-only Verified transitions or undocumented database fallback.

Current blockers are detailed in `DECISIONS.md` B-01–B-07. The architecture review is requested by the user's specification, not a new automatic permission policy. Local reversible investigation is already authorized; pushes, publication and public deployment are not.

### Native context snapshots

A fresh or imported session can capture caller-supplied context, selected task revisions, verified local observation digests and explicit omissions through the CLI or MCP. AT-CONTEXT coverage compares the original capture after a later task edit, process restart and backup restore. It also checks cross-session task and foreign evidence rejection, read-only clients, and matching and conflicting retries. The alpha.4 package upgrade checks capture in an imported session alongside its original snapshots in both legacy layouts. [Snapshot walkthrough](../../v4/README.md#capture-a-context-snapshot) · [Acceptance fixture](../../v4/scripts/test-local.py) · [Session tracker](https://github.com/rainmana/tinybrain/issues/7)

### Security direction, attachment receipts and portable recovery

Reviewed merged `6e22a46`, the remaining milestone, historical evidence and current executable against the security platform mission. The [security roadmap](SECURITY_ROADMAP.md) tracks foundation, legacy compatibility, security parity and new capabilities independently. CodeGraph traced the imported-file binding to entry import, backup and restore. The [local artifact design](ARCHITECTURE.md#local-artifact-storage-and-compatibility) preserves that binding and specifies a separate versioned path for future native originals.

For `TB4-MEM-64F845196A`, development build `4.0.0-alpha.4.dev.5` adds a read-only `memory-entry verify-file` receipt. The CLI resolves the owning entry in Helix and streams the stored file through SHA-256. The process suite compares successful live/restored receipts and exercises corrupt and missing files. Existing raw exports keep their original bytes. Native large-file ingestion and multi-user grants remain open. [CLI](../../v4/README.md#verify-an-imported-attachment) · [Process tests](../../v4/scripts/test-local.py)

For `TB4-BACKUP-1A73249FB2` and `TB4-BACKUP-0E9E9E8020`, the Linux x64 rehearsal ran the checksum-verified public alpha.4 executable and the optimized development binary with Internet sockets denied. Each run killed the old task importer after a real commit. The candidate resumed, then imported zero new tasks on retry. From historical-format fixtures with added review tasks, the independent comparison matched **1,009 SQLite rows and 1,008 PocketBase rows** across all five supported record types in both live and restored notebooks. Three PocketBase references returned all **1,200,006 bytes** and their recorded file metadata. The original source trees retained their hashes. Backup v1 and portable v2 restored into fresh directories with the live notebooks moved away. This evidence covers the controlled fixtures. Other tables, other file collections, power-loss fault injection and customer-specific schemas remain separate gates. [Machine-readable Linux receipt](../../v4/evidence/linux-recovery-rehearsal.json) · [Rehearsal](../../v4/scripts/rehearse-recovery.py) · [Acceptance mapping](product-acceptance.json)

The refreshed RustSec database at `b6bd079d7ce4` identified three advisories in the previously locked `serde_json` 1.0.151 (RUSTSEC-2026-0649, RUSTSEC-2026-0650 and RUSTSEC-2026-0659). The candidate requires 1.0.157 and adds no package. Re-scanning the updated lockfile returned zero vulnerability matches. Five maintenance warnings and the existing Tantivy/lru unsoundness warning remain. [Pinned audit receipt](../../v4/evidence/rustsec.json)

### Single-user local beta candidate

Version `4.0.0-beta.1` packages the merged #35 notebook and recovery behavior. It uses the same engagement schema and reads the existing v1/v2 portable backups. The release branch exercises the published alpha.1–4 executables on all six native runners. Its collector also checks the intended tag against the manifest version before a tag is created. The application remains scoped to one trusted local OS account. [Release notes](../../v4/RELEASE.md) · [Beta evidence and remaining general-release work](https://github.com/rainmana/tinybrain/issues/15)

### Local streaming originals after beta.1

The development CLI streams stdin or an explicit regular file, hashes in 64 KiB chunks, syncs the staged bytes, publishes the digest exclusively and verifies before committing the acquisition and its engagement edge in Helix. It preserves separate acquisitions of identical evidence. The first commit promotes only that engagement to schema 2. Historical v1/v2 backups stay readable. Portable v3 includes both the independent native and migrated file sets.

The Linux x64 process rehearsal interrupted a live stdin upload with the pipe open, rejected a competing writer, retried the original, checked an independent SHA-256 and restored the bytes from a portable backup. It also exercised checksum and source conflicts, corrupt and missing files, and adoption of a verified orphan supplied as a fixture for the publication-before-graph-commit state. A separate network-denied Linux run forced an OS file-size error after staging began. The beta.1 binary still made a v1 backup, and a subsequent retry with the writer committed all 262,144 bytes. Linux CI repeats this check against published alpha.4. Real full-volume and power-loss behavior still needs device testing. Reference-only backups, backend migration, shared access and retention decisions remain open. [Executable checks](../../v4/scripts/test-local.py) · [Acquisition walkthrough](../../v4/README.md#store-a-native-original-file) · [Storage tracker](https://github.com/rainmana/tinybrain/issues/6)


### Finding decisions and independent retest

The dev.2 CLI links each decision to a verified native acquisition in the engagement. Tests cover a failed retest and second remediation, distinct actors and acquisition IDs, a conflicting retry, a missing foreign acquisition, a damaged original, historical pagination, and full history after restore. Authenticated identities, typed asset relationships and broader analysis contracts remain tracked in [#10](https://github.com/rainmana/tinybrain/issues/10). [Finding guide](../../v4/README.md#track-an-evidence-linked-finding) · [Native executable tests](../../v4/scripts/test-local.py) · [Synthetic model review](LOCAL_MODEL_REVIEW.md)


### Competing assessments on finding decisions

A human, model or program can cite a local acquisition to support or contradict a particular decision revision. Each assessment preserves attribution, confidence, the verified original digest and any preceding assessment by the same actor on that decision. CLI and MCP share the engagement identity check, lock, append and history code. Acceptance covers independent assessment and lifecycle sequences, stale and repeated writes, a foreign or damaged original, read-only MCP, path rebinding and backup/restore. Authenticated actors and cross-finding claim relationships remain open in [#10](https://github.com/rainmana/tinybrain/issues/10). [Usage](../../v4/README.md#record-competing-assessments) · [Native acceptance](../../v4/scripts/test-local.py)

### Asset and component links on existing findings

Development build `4.0.0-beta.1.dev.4` adds engagement-owned subject IDs, a current link for each finding and subject pair, and evidence-linked revisions. Names are descriptive. An operator associates existing findings by ID and can withdraw a mistaken link. A link has its own history and cites the acquisition used to make each decision. The CLI and read-only MCP expose finding discovery, subject discovery, lookup from either endpoint and revision history.

In a Linux x64 rehearsal, the dev.3 package created a finding and an assessment. Two concurrent attempts to add the same link produced one revision. After withdrawal, dev.3 backed up the engagement. The new build restored the original finding, assessment and both link decisions. Clean Codex CLI and Claude Code profiles using scripted providers followed a component back to its finding and read its link history. The single-user deployment trusts local actor labels. General graph searches, alias resolution and repository identities remain open. [CLI and MCP examples](../../v4/README.md#link-findings-to-assets-and-components) · [Native test cases](../../v4/scripts/test-local.py) · [Graph traversal](https://github.com/rainmana/tinybrain/issues/8) · [Evidence-linked analysis](https://github.com/rainmana/tinybrain/issues/10)

### Repository revisions and code locations on existing findings

Development build `4.0.0-beta.1.dev.5` extends [finding relationships](https://github.com/rainmana/tinybrain/issues/10) and [typed traversal](https://github.com/rainmana/tinybrain/issues/8) with repository IDs and code subjects. The engagement owns each repository. The first link creates the repository if needed and connects the location to both repository and source acquisition in the same Helix write. A separate citation supports each revision of the finding link. Commit and symbol attribution comes from the contributor. TinyBrain verifies the saved original and exact range. Following a symbol across commits, validating Git ancestry and importing external tool output automatically remain open.

The [native process test](../../v4/scripts/test-local.py) `verify_code_locations` checks inclusive line ranges beyond the first MiB, CRLF and an unterminated final line, altered bytes outside the cited range, invalid paths, foreign acquisitions, two findings at one location, withdrawal, exact filters, restore and read-only MCP. The [receipt validator](../../v4/scripts/check-receipts.py) requires `verified_source_locations_and_history`. Linux x64 [debug](../../v4/evidence/linux-debug.json) and [optimized](../../v4/evidence/linux-release.json) runs passed with zero Internet socket or connection attempts. The first debug run timed out resuming the 1,002-entry migration. The full rerun used the original 45-second limit and passed. An additional Linux x64 run compared the CLI digests with MCP bytes on four pages of eight total ranges from one byte to exactly 1 MiB.

On Linux x64, CodeGraph 1.6.7 identified [lines 122–138 of the merged source](https://github.com/rainmana/tinybrain/blob/7f7a1ac34b597746a59c17ec9ae9bebb9cdca709/v4/src/artifacts.rs#L122-L138). The dev.4 package created the finding, assessment, component and file acquisition. Concurrent identical requests in dev.5 saved one code link. After its withdrawal the dev.4 writer backed up the engagement. Dev.5 restored both revisions and returned the exact original function bytes. Keep a rollback copy for older readers that cannot decode the new subject kind. Fresh Codex CLI and Claude Code profiles retrieved a synthetic range through stdio MCP using scripted providers. The first Codex run did not discover the tools. A new profile passed without a server change. [Source walkthrough](../../v4/README.md#pin-a-finding-to-source-lines) · [Model review guide](LOCAL_MODEL_REVIEW.md)

### Competing reviews across finding decisions

Development build `4.0.0-beta.1.dev.6` adds engagement-owned hypotheses with a fixed claim and an append-only sequence of reviews. Each review identifies the author, role, stance, confidence, rationale and supporting or contradicting decisions. The decision references pin the finding revision, acquisition and SHA-256. A review supersedes only the last opinion with the same actor ID and role. No review changes the underlying finding. This covers the attributed hypothesis portion of [AT-PREDICT](TEST_CONTRACTS.md) and the scoped reverse lookup in [#8](https://github.com/rainmana/tinybrain/issues/8). Predictions, causal inference, authenticated principals and reproducible analytical reports remain outside this increment. [Analysis tracker](https://github.com/rainmana/tinybrain/issues/10) · [Example and semantics](../../v4/README.md#review-a-hypothesis-across-findings)

The [native process fixture](../../v4/scripts/test-local.py) `verify_hypotheses` tests a proposal before remediation, a review using both lifecycle revisions, reordered and conflicting retries, foreign decisions, corrupted originals, restored histories, reverse pagination and read-only versus write-enabled stdio MCP. The [receipt validator](../../v4/scripts/check-receipts.py) requires `hypothesis_reviews_and_citation_verification`. The first local MCP test exposed a parameter decoding error for valid authors. Separating the opinion and citation arguments in the input schema corrected it. The test also rejects unknown fields on reviews and on individual citations.

Linux x64 [debug](../../v4/evidence/linux-debug.json) and [optimized](../../v4/evidence/linux-release.json) acceptance runs passed with zero Internet socket or connection attempts. The [recovery rehearsal](../../v4/evidence/linux-recovery-rehearsal.json) matched both historical layouts. Additional Linux x64 runs verified the README example and a six-page history of 22 reviews by three actors. Sixteen decisions referencing one acquisition produced one verified original. Concurrent identical proposals created a single first review. The dev.5 writer backed up an engagement containing new reviews, and dev.6 recovered the original findings, assessment, component, pinned source and both reviews. Fresh Codex CLI and Claude Code profiles with scripted providers each discovered, appended, retrieved and verified a review. These exercises check the client protocol and persistence. They do not measure live model judgment.

### Evidence timelines and earlier views

Development build `4.0.0-beta.1.dev.7` records attributed points and intervals from an acquired original or an exact finding decision. Each edit advances the event revision and the engagement's timeline sequence. Corrections and withdrawals preserve earlier views. This implements the temporal comparison portion of [AT-ANALYSIS](TEST_CONTRACTS.md) and the time filters and deterministic pagination for this query in [#8](https://github.com/rainmana/tinybrain/issues/8). The sequence covers the timeline alone. Causal inference, statistical analysis, report reproduction and general graph queries remain open. [Analysis tracker](https://github.com/rainmana/tinybrain/issues/10) · [Walkthrough](../../v4/README.md#reconstruct-an-evidence-timeline)

The [native process test](../../v4/scripts/test-local.py) checks all six relations, offset equivalence, ties, exclusive ends, pre-epoch ordering, late evidence, retries, corrections, withdrawal, reinstatement, engagement isolation, damaged originals and history after restore. The Linux x64 [debug](../../v4/evidence/linux-debug.json) and [optimized](../../v4/evidence/linux-release.json) builds passed with zero Internet socket or connection attempts. The [interrupted migration rehearsal](../../v4/evidence/linux-recovery-rehearsal.json) matched live and restored data on both historical layouts. The [dependency audit](../../v4/evidence/rustsec.json) retains five unmaintained packages and the existing `lru` warning.

Additional Linux x64 checks ran the README example and read 48 events across ten pages after 11 intervening corrections. Concurrent identical submissions produced one revision. A backup written with dev.6 retained both timeline revisions, earlier findings, assessments, source links and a hypothesis when restored with dev.7. Fresh Codex CLI and Claude Code profiles used scripted local providers to list, compare, read and verify events over stdio MCP. These checks exercise the protocol and persistence. They do not measure model judgment.

### Reproducible timeline reports

Development build `4.0.0-beta.1.dev.8` implements the timeline report portion of [AT-ANALYSIS](TEST_CONTRACTS.md). An explicit sequence and 2–16 selected events define the scope. Each report pins the event revisions, citations, acquisition receipts, input digest, versioned method and output digest. Read-only MCP supports discovery, inspection and verification. The CLI also supports creation, export and checking a file on stdin. Reverse lookup by event ID follows pinned revisions even after withdrawal. Templates, report imports, graph and statistical analyses remain open. [Search tracker](https://github.com/rainmana/tinybrain/issues/8) · [Analysis tracker](https://github.com/rainmana/tinybrain/issues/10) · [Walkthrough](../../v4/README.md#reproduce-a-timeline-report)

The [executable suite](../../v4/scripts/test-local.py) compares the exact JSON with an independent Python encoding. It checks both digests, event order, all selected pairs, basis counts, distinct acquisitions of identical bytes, old decisions, retry conflicts, backup and restore, damaged evidence, modified exports, MCP input validation and engagement isolation. Both Linux x64 [debug](../../v4/evidence/linux-debug.json) and [optimized](../../v4/evidence/linux-release.json) builds passed with zero Internet socket or connection attempts. Both historical layouts matched in the [interruption rehearsal](../../v4/evidence/linux-recovery-rehearsal.json). The [RustSec audit](../../v4/evidence/rustsec.json) retains five unmaintained packages and the existing `lru` memory-safety warning.

Additional Linux x64 runs verified the README example across both build profiles and all 120 comparisons in a 16-acquisition report. A concurrent writer initially exhausted the test's short retry window. Retrying busy responses with bounded backoff returned the same digest to both processes and created one report. After a dev.7 timeline correction and backup, dev.8 reproduced the original bytes from the restored engagement. Codex CLI and Claude Code used fresh profiles and scripted providers to list, read and verify the saved analysis. These checks measure client integration and reproducibility. They do not assess the accuracy of model judgments or event timestamps.

### Editable, pinned timeline report templates

Development build `4.0.0-beta.1.dev.9` implements the timeline portion of [AT-TEMPLATE](TEST_CONTRACTS.md). The handoff and evidence register are editable JSON definitions in each native ZIP. Edits append attributed revisions. Each templated report pins one revision, includes the definition and records the digest of its plain text. Rendering rechecks the original evidence and reproduces the report before writing text. Read-only MCP exposes definitions and history. Reverse lookup follows a template across edits. Reports created without templates retain the v1 encoding. [Walkthrough](../../v4/README.md#edit-and-pin-a-report-template) · [Analysis tracker](https://github.com/rainmana/tinybrain/issues/10) · [Search tracker](https://github.com/rainmana/tinybrain/issues/8)

The [executable suite](../../v4/scripts/test-local.py) edits, instantiates, exports and reimports both starters. It checks conflicting edits, bad digests, malformed or unresolved fields, literal tags in evidence, output limits, engagement isolation, MCP, backup recovery and damaged originals. Linux x64 [debug](../../v4/evidence/linux-debug.json) and [optimized](../../v4/evidence/linux-release.json) builds passed with zero Internet socket or connection attempts. Both historical layouts matched in the [interruption rehearsal](../../v4/evidence/linux-recovery-rehearsal.json). The [RustSec audit](../../v4/evidence/rustsec.json) retains five unmaintained packages and the existing `lru` memory-safety warning.

Additional Linux x64 checks covered all 30 fields at the 16 KiB input limit and 12 revisions across four MCP pages. Both profiles reproduced identical JSON and plain text. Concurrent retries created one revision. After a dev.8 timeline correction and backup, dev.9 restored both report formats and reproduced the first rendering. Codex CLI and Claude Code inspected historical revisions and verified the pinned report using scripted providers. These checks do not evaluate model judgment. Editing requires a trusted local user. Templates can omit facts, so retain the full JSON and a trusted digest. Templates for other workflows and external report imports remain open.
### Beta 2 candidate and Beta 1 rollback

The `4.0.0-beta.2` candidate collects the changes through [#46](https://github.com/rainmana/tinybrain/pull/46). It targets one trusted local account. Before the first `artifact put`, keep a protected backup made with Beta 1. That first successful write changes the working copy to schema 2. Beta 1 cannot open that copy or restore its portable v3 backup. [Upgrade and rollback guide](../../v4/RELEASE.md#upgrade-from-beta1) · [Release tracker](https://github.com/rainmana/tinybrain/issues/15)

The [upgrade exercise](../../v4/scripts/test-beta1-upgrade.py) covers part of [AT-BACKUP, AT-CLIENT and AT-MIGRATION](TEST_CONTRACTS.md). It checks the published ZIP against the [Beta 1 manifest](../../v4/tests/fixtures/v4.0.0-beta.1-SHA256SUMS) before running the old writer. On [Linux x64](../../v4/evidence/linux-beta1-upgrade.json), a native notebook and one containing three imported PocketBase attachments both passed. The live notebook and restored copy retained the session, task history, frozen snapshot, observation, annotations and imported bytes. After adding a native original, the recovered v3 copy reproduced the report JSON and text. The previous binary rejected the new schema and v3 restore, then restored the unchanged pre-upgrade backup. The shell walkthrough also passed with spaces in the paths and stopped when repeated with the same backup destination.

The [native workflow](../../.github/workflows/v4.yml) repeats the upgrade on packaged executables. [Release assembly](../../v4/scripts/assemble-release.py) checks each [receipt](../../v4/scripts/upgrade_evidence.py) against the previous ZIP hash, candidate ZIP and executable, scripts, template and fixture. A local negative check rejected 27 changed records and a substitution between executable and ZIP receipts. The [Linux debug](../../v4/evidence/linux-debug.json) and [optimized](../../v4/evidence/linux-release.json) suites passed under Internet socket denial with no Internet socket or connection attempts. Both layouts matched in the [interrupted alpha.4 rehearsal](../../v4/evidence/linux-recovery-rehearsal.json). The [RustSec refresh](../../v4/evidence/rustsec.json) found no vulnerability matches, five unmaintained dependencies and the existing `lru` memory-safety warning. Dependency versions match the published Beta 1 lockfile.

The optional [local measurement procedure](../../v4/README.md#measure-a-local-notebook) exercises a single client on disposable observations. Small correctness runs passed with both versions. This is partial AT-PERF coverage. It establishes no production capacity, speed or memory guarantee. Publication requires a separate tagged build. Shared access, application-level encryption and wider security feature parity remain open.

### Local writer shutdown and acknowledged writes

Development build `4.0.0-beta.2.dev.1` follows the [Beta 2 candidate](https://github.com/rainmana/tinybrain/commit/feb7a22e0bfb97837a8542620d60dfe1fbdb8dad). In a disposable instrumented build, the slowest single-observation calls spent seconds in `close_after`. Restoring only the default compaction worker polling interval reproduced a delay over seven seconds. The [local writer](../../v4/src/store.rs) keeps the embedded disk settings and changes the manifest, compaction coordinator and worker polling intervals to 50 ms. Initialization, CLI and MCP commands, native originals and imports share this path. The engagement lock still covers close. This changes no reader, write-ahead log, retention, schema or backup setting.

The [native exercise](../../v4/scripts/test-local.py) kills the MCP server after 32 success replies, reopens the notebook and verifies the restored bytes, IDs, digests and full-text results. The [Linux debug](../../v4/evidence/linux-debug.json) and [optimized](../../v4/evidence/linux-release.json) runs passed with Internet sockets denied and no Internet connection attempts. [Local checks](../../v4/scripts/check-receipts.py) and [package assembly](../../v4/scripts/assemble-release.py) require [all 32 results](../../v4/scripts/writer_evidence.py). Latency has no pass threshold. A separate Linux exercise stopped the process at varying delays during 36 requests. Six writes had committed without a reply. Retrying identical IDs and bytes recovered all 36 originals through a backup and restore. These are process tests. Power loss remains untested.

The [Beta 1 upgrade and rollback](../../v4/evidence/linux-beta1-upgrade.json) passed for native and mixed notebooks. Both historical layouts passed [interrupted alpha.4 import recovery](../../v4/evidence/linux-recovery-rehearsal.json). The [lockfile audit](../../v4/evidence/rustsec.json) found no vulnerability matches and retained five unmaintained dependencies and the `lru` warning.

The [local notebook benchmark](../../v4/README.md#measure-a-local-notebook) now records each backup’s file count and manifest size. A faster burst can increase the number of recent files that must be copied before maintenance reclaims older files. The current portable backup limits still apply. The 1,000-record exercise covers only part of [AT-PERF](TEST_CONTRACTS.md). Larger notebooks, sustained imports, simultaneous clients and power-loss testing remain open under [#15](https://github.com/rainmana/tinybrain/issues/15).

### Portable backup sync and immutable retries

[Issue #15](https://github.com/rainmana/tinybrain/issues/15) tracks the follow-up to [#48](https://github.com/rainmana/tinybrain/pull/48). Development build `4.0.0-beta.2.dev.2` keeps the existing backup formats, storage retention, file limits and exclusive writer lock. [Backup and restore](../../v4/src/backup.rs) queue already-written handles to four workers with one pending slot each. All file syncs must succeed before the second inventory and publication. [Inline observation retries](../../v4/src/store.rs) now check the graph link, stored size, digest, source and exact bytes with a fresh reader under the exclusive lock after verifying the engagement. A miss still requires a writer recheck. This path applies only to immutable observations.

The [native process test](../../v4/scripts/test-local.py) compares the WAL file set and hashes across a successful retry and rejected source and content changes. It independently hashes the full backup payload before restore. [Receipt checks](../../v4/scripts/writer_evidence.py) require those results. [Debug](../../v4/evidence/linux-debug.json) and [optimized](../../v4/evidence/linux-release.json) acceptance passed with Internet sockets denied and no connection attempts. On this host the previous debug build took 132 seconds to import 1,002 entries. The optimized PocketBase fixture also exceeded 45 seconds under syscall tracing. Only the local strace launcher increases migration import timeouts. Native package tests retain their original budgets. The [Beta 1 upgrade](../../v4/evidence/linux-beta1-upgrade.json), [interrupted alpha.4 recovery](../../v4/evidence/linux-recovery-rehearsal.json) and rollback checks passed. The [dependency audit](../../v4/evidence/rustsec.json) retained five unmaintained dependencies and the `lru` warning with zero vulnerability matches.

In a separate Linux trace, all 138 payload files received a sync in each direction. Injecting an I/O error into restore prevented publication and left the input verifiable. The subsequent restore succeeded. A 72-trial interruption exercise recovered all 144 originals, including a new write after every retry. Thirteen writes had committed before the client saw a reply. Another exercise stopped processes as new compaction files appeared. It restored all 41 originals, but two subsequent new writes took over nine seconds. The engine can still need time to recover interrupted work. These checks cover process termination and a simulated sync error. They do not establish power-loss safety or a latency bound.

The [notebook exercise](../../v4/README.md#measure-a-local-notebook) supports `--retries` on disposable data. Initial comparisons used the same verified 7,297-file backup of 1,000 synthetic observations. Each executable restored it twice in a balanced order, backed up the result and retried ten distinct IDs per run. The new build reduced median backup and retry time in this local sample. Timings depend on host load, storage and file age. The file count and manifest limits still constrain large bursts. Further AT-PERF capacity work remains open.

### Bounded inline observation ingestion

[Issue #15](https://github.com/rainmana/tinybrain/issues/15) tracks capacity, latency and recovery. Development build `4.0.0-beta.2.dev.3` adds [`observation put-batch` and the write-enabled `store_observations` tool](../../v4/README.md#store-observations-in-batches). The [shared writer](../../v4/src/store/ingest.rs) accepts 1–32 distinct IDs and at most 1 MiB of original bytes across a request. An existing ID must match the original source and bytes. Under one engagement lock, a reader can confirm an exact retry. On a miss the writer rechecks every item and submits all new originals and links in a single Helix write. Separate requests commit independently. There is no new storage format, retention setting or dependency.

The [native acceptance case](product-acceptance.json) covers malformed and oversized requests, duplicate IDs, late conflicts, write permissions, directory replacement, mixed existing and new items, abrupt process termination after acknowledgment, unchanged WAL on retry, and verified backup and restore. [Receipt validation](../../v4/scripts/writer_evidence.py) requires the batch evidence on each target. The [debug](../../v4/evidence/linux-debug.json) and [optimized](../../v4/evidence/linux-release.json) Linux runs passed with Internet sockets denied and no connection attempts. The [Beta 1 upgrade and rollback](../../v4/evidence/linux-beta1-upgrade.json) and [interrupted alpha.4 import rehearsal](../../v4/evidence/linux-recovery-rehearsal.json) passed. The [lockfile audit](../../v4/evidence/rustsec.json) found zero vulnerability matches, five unmaintained packages and the existing `lru` warning.

A separate Linux exercise stopped the MCP process at varying delays during 36 requests for 32 new originals each. Before retry, a fresh reader saw zero new originals in 22 trials and all 32 in 14. Eleven of those 14 batches had no success reply. After identical retries the previous development build verified and restored the backup, read all 1,152 originals and checked their bytes and digests. Eight races between pairs of overlapping batches each produced one complete winner. These are process tests on synthetic data. They do not establish power-loss safety.

The [notebook exercise](../../v4/README.md#measure-a-local-notebook) now measures store requests separately from total ingestion time and can pace incoming records. On a shared Linux x86-64 host, two runs used `--records 257 --reads 100 --retries --records-per-second 2` on the same optimized executable. Individual requests took 132.45 seconds overall and produced 4,932 files in the first backup. With `--batch-size 16`, including a final one-item batch, the run took 128.90 seconds and produced 394 files. Median backup times across three copies were 3.92 and 0.69 seconds respectively. The client waits for a batch to fill, so individual records can wait longer.

With pacing disabled, 1,000 individual writes of 256 bytes each took 440.59 seconds, with 13,760 files in the first backup. Two runs using `--batch-size 32` on the same corpus took 13.78 and 7.68 seconds, with 689 and 686 files respectively. Each exercise verified three backups and restores, then checked 100 sampled originals, full-text searches and retries. The results depend on host load, compaction and file age. A separate growing notebook reached 25,000 records. Its verified backup contained 11,598 files, a 1,475,531-byte manifest and about 1.18 GB of data. That run verified 100 sampled reads and searches after restoring with the live directory offline. Storage overhead is still substantial. The complete AT-PERF and interruption recovery goals remain open.

### Beta 2 release build

`v4.0.0-beta.2` contains the application code from [the merge of #50](https://github.com/rainmana/tinybrain/commit/57b4a77377f17e29052e927593c2fb2c3a154bc2) with release version metadata, [upgrade guidance](../../v4/RELEASE.md) and refreshed evidence. Verify the [published ZIP](https://github.com/rainmana/tinybrain/releases/tag/v4.0.0-beta.2) against its SHA-256 manifest. An earlier development candidate used the same version string.

The [debug](../../v4/evidence/linux-debug.json) and [optimized](../../v4/evidence/linux-release.json) Linux runs passed under Internet socket denial with no connection attempts. The [Beta 1 upgrade and rollback](../../v4/evidence/linux-beta1-upgrade.json) and [interrupted alpha.4 import](../../v4/evidence/linux-recovery-rehearsal.json) passed with the release executable. The [dependency audit](../../v4/evidence/rustsec.json) reports zero vulnerability matches, five unmaintained dependencies and the existing `lru` warning. Storage growth, compaction recovery and power-loss testing remain open.

### Storage accounting and table compression after Beta 2

The [tag build](https://github.com/rainmana/tinybrain/actions/runs/49945163745) uses commit [ea58966](https://github.com/rainmana/tinybrain/commit/ea58966c7b4f9b09c49248948b6064dc35c43b1c). All six native jobs passed the upgrade and recovery checks. The [published downloads](https://github.com/rainmana/tinybrain/releases/tag/v4.0.0-beta.2) matched the tagged packages and [pinned checksums](../../v4/tests/fixtures/v4.0.0-beta.2-SHA256SUMS). The Linux x64 ZIP passed the upgrade walkthrough and scripted local MCP checks with Codex CLI and Claude Code. The changes below are for `4.0.0-beta.3.dev.1`. The [storage report](../../v4/README.md#measure-backup-storage-and-try-compression) counts bytes during verification. New writes can use Zstandard. The default, backup limits, retention and compaction scheduling are unchanged.

The [Linux debug](../../v4/evidence/linux-debug.json) and [optimized](../../v4/evidence/linux-release.json) exercises checked the size breakdown against an independent inventory, killed a writer after a compressed batch, restored 32 originals and verified search and retry behavior under Internet socket denial. [Package validation](../../v4/scripts/writer_evidence.py) requires evidence that a deliberately repetitive 1 MiB batch used fewer table and WAL bytes than the original payload. The [Beta 2 compatibility test](../../v4/scripts/test-beta2-storage.py) alternates writers and readers across a live notebook, verified backup and restored copy.

A separate comparison on shared Linux x64 used the same optimized build for both modes. Each run wrote 4,096 synthetic 256-byte observations in groups of 32. Text records used the [notebook exercise](../../v4/scripts/benchmark-notebook.py) fixture. Binary records used 256 bytes of SHAKE256 output per ID. The mixed case alternated them. Each receipt was checked. A locally built Beta 2 restored each backup, read 100 sampled originals with the live notebook offline and checked 100 searches on the text and mixed runs. Both writers appended records after restore.

| Corpus | Uncompressed backup | Zstandard backup | Uncompressed median read | Zstandard median read |
| --- | ---: | ---: | ---: | ---: |
| Text | 67,027,358 B | 18,405,821 B | 72.8 ms | 104.7 ms |
| Mixed | 56,154,250 B | 15,515,931 B | 49.7 ms | 77.6 ms |
| Binary | 37,053,105 B | 26,264,016 B | 113.7 ms | 52.5 ms |

These are single observations per mode. Host load, write pacing and engine cleanup affect both file inventory and latency. In a separate growing notebook with compression enabled, 10,000 text originals occupied 2.56 MB. The verified backup used 49.46 MB including 23.92 MB of tables and 16.54 MB of engine manifests. All 100 sampled originals and searches matched after restore. At 25,000 records the verified backup contained 14,548 files and used 257.04 MB. Table files totaling 23.68 MB were still present under the same names, out of 23.92 MB at 10,000 records. Compression leaves substantial metadata overhead. Neither logical size nor a table's age indicates that it is safe to delete.

At a controlled rate of two records per second, 257 records in batches of 16 produced 390 files with either setting. The first backup used 2,565,858 bytes uncompressed and 962,099 bytes with Zstandard. By the third backup each held 398 files, totaling 2,603,258 and 1,000,427 bytes respectively. The [benchmark](../../v4/scripts/benchmark-notebook.py) verified all three backups and restores per mode, then checked 100 reads, searches and retries.

The [interruption exercise](../../v4/scripts/rehearse-compaction.py) stopped the writer near table creation 12 times per mode. With uncompressed and compressed writes respectively, all 60 and 59 originals survived retry, backup and restore. The longest subsequent fresh writes took 30.10 and 8.77 seconds. Another run observed a wait near 30 seconds in both modes. In a disposable diagnostic build with worker heartbeats every two seconds and a six-second timeout, 20 stops per mode yielded maximum waits of 6.01 and 3.46 seconds. A shorter timeout can reclaim a busy worker's job prematurely, so this build retains SlateDB's 10-second heartbeat and 30-second timeout. The stop trigger cannot guarantee an exact compaction phase. Slow disks, checkpoint lifetimes, large index reads, sustained workloads and power loss still need testing.

### Fewer reader checkpoints per operation

Development build `4.0.0-beta.3.dev.2` adds [ordered batch reads](../../v4/README.md#read-observations-in-batches) to the CLI and read-only MCP server. It shares a managed checkpoint within a request. [Backup and restore](../../v4/src/backup.rs), native artifact commands, imported attachment reads and import preflight checks now reuse the reader that checks the owner. These changes keep the existing storage formats, process locks, checkpoint lifetime and cleanup schedules. Ordinary individual reads can still add engine manifests.

Two restores of the same synthetic notebook were compared on shared Linux x64 using the local optimized binary. The [read benchmark](../../v4/scripts/benchmark-reads.py) used 320 padded 256-byte notes, verified every result and counted engine manifests added after MCP initialization. The individual run used 320 calls and added 640 files totaling 1,606,400 bytes. Groups of 32 used 10 calls and added 20 files totaling 50,200 bytes. No existing manifest disappeared in either run. Total time inside client requests was 15.79 seconds and 1.18 seconds respectively. The individual case ran first. Host load and caching affect the timings. A 33-record run also checked a final single-record group.

A separate small notebook with one observation gained 20 engine manifests across five backups on `4.0.0-beta.3.dev.1` and 10 on this build. Repeated verification left both the source and backup unchanged. The [native fixture](../../v4/scripts/test-local.py) compares a reversed batch with all 32 original receipts and bytes after writer termination, backup and restore. It also checks missing IDs, input limits, identity substitution and a new write between calls. [Package assembly](../../v4/scripts/writer_evidence.py) checks the measured manifest counts in addition to the recovery evidence. These checks exercise the pinned engine with short requests. A long-running reader may need to renew its checkpoint.

The [README exercise](../../v4/scripts/test-readme.py) uses disposable homes with spaces in their paths and both the published Beta 2 and candidate binaries. The Linux x64 walkthrough verified the saved digest, the search result and the handoff after restore. Separate Codex CLI and Claude Code processes used fresh client profiles, synthetic records and scripted loopback providers to call `read_artifacts`. These runs test tool integration without evaluating model behavior.

The [Linux debug](../../v4/evidence/linux-debug.json) and [optimized](../../v4/evidence/linux-release.json) suites passed with Internet sockets denied and no Internet connection attempts. Both recorded two new engine manifests for a 32-item read and two for a backup. The [Beta 1 upgrade and rollback](../../v4/evidence/linux-beta1-upgrade.json), mixed-table test against published Beta 2 and [interrupted alpha.4 import](../../v4/evidence/linux-recovery-rehearsal.json) passed. The [pinned RustSec review](../../v4/evidence/rustsec.json) still lists five unmaintained dependencies and the existing `lru` warning with zero vulnerability matches.

### Private checkpoints for local reads

Development build `4.0.0-beta.3.dev.3` keeps the managed reader’s checkpoint manifests in memory under the TinyBrain engagement lock. This covers ordinary CLI and MCP reads, immutable observation retries, preflight and post-import verification, file reads, backup checks and the private restore stage. A fresh caller sees a new snapshot. The [reader store](../../v4/src/store/reader.rs) can only create numbered manifest versions in memory. TinyBrain writers still persist changes through the existing Helix disk configuration. No migration, rewriting of old files or manual deletion is involved.

The [SDK patch](../../v4/patches/helix-embedded.patch) exposes an embedded client constructor for the existing custom object store API. The [preparation script](../../v4/scripts/prepare-helix.py) checks the same Helix commit and the new patched tree `00ea727cbcc2b5acab4938e3894a4ec45c2bbe1b`. A second clean preparation reproduced the tree. The [engine probe](../../v4/evidence/engine/helix-probe-runs.json) passed creation, restart, process exit before closing the client, recovery and restore under Internet socket denial. The pinned dependency versions are unchanged.

The [native checks](../../v4/scripts/test-local.py) hash every notebook file around successful and rejected reads and compare the backup payload and restored files. The fixture holds a verified file stream open, checks that a writer is excluded, kills the reader and checks the files and the next write. The [Beta 2 comparison](../../v4/scripts/test-beta2-storage.py) checks both codecs in a notebook that the published binary can reopen. It also corrupts the latest manifest of a disposable restore and requires diagnosis, retrieval and backup to fail without changing the files or publishing a copy.

On shared Linux x64 the [read comparison](../../v4/scripts/benchmark-reads.py) checked 320 synthetic 256-byte originals on two restores. With the optimized build, 320 single requests and ten groups of 32 each added zero manifests and removed zero manifests. Both inventories had identical paths and SHA-256 before startup and after shutdown. The previous development build added 640 and 20 manifests respectively. Request time totaled 9.04 seconds for individual reads and 1.28 seconds for groups in this run. These timings include other work on the host. A 33-record run checked an uneven final group. A larger run verified 4,096 originals individually and in 128 groups. Both inventories were unchanged across the full MCP sessions. On a separate single-record notebook, 20 doctor checks, 20 CLI reads, 20 MCP reads including server startup and five backups added 132 manifests on `dev.2` and zero on `dev.3`.

A Linux exercise held a verified 2 MiB file stream open on the debug build for 620 seconds, past the pinned engine’s ten-minute checkpoint lifetime. Concurrent Beta 2 reads added 24 manifests. File hashes stayed unchanged after those reads while the stream remained open. A Beta 2 writer was refused during the stream and succeeded after it finished. The candidate saw the new record, and Beta 2 restored the backup and reproduced the original bytes. A separate run with owner write permission removed verified CLI and MCP reads and a backup. In both debug and optimized builds, 12 forced stops of a batch reader under its shared lock left the notebook files unchanged. Alternating Beta 2 and candidate writers succeeded after every stop, and the Beta 2 restore retained all 45 originals.

The [interruption rehearsal](../../v4/scripts/rehearse-compaction.py) can now inspect the crashed notebook before retrying. In 12 stops per codec on the optimized build, no reply arrived. With compression off, 11 originals were already visible. With Zstandard, 10 were visible. Inspection left file hashes unchanged in all 24 cases. Identical retries created the three missing records and no duplicates. Both restores verified every original, 54 and 53 respectively.

A separate 12 stops per codec without inspection recovered all 60 and 50 originals. The longest immediate retries took 0.21 and 0.17 seconds respectively, while the longest following writes took 30.04 and 30.07 seconds. The pinned SlateDB coordinator leaves running jobs with their assigned worker on restart and waits for the heartbeat timeout before reclaiming them. The trigger observes table filenames and cannot prove which job was active. The current build preserves the timeout. Slow devices, power loss and safe recovery of work owned by a stopped process remain open.

The [debug](../../v4/evidence/linux-debug.json) and [optimized](../../v4/evidence/linux-release.json) Linux runs passed with Internet sockets denied and zero connection attempts. The [interrupted alpha.4 import](../../v4/evidence/linux-recovery-rehearsal.json), [Beta 1 upgrade and rollback](../../v4/evidence/linux-beta1-upgrade.json) and mixed-table comparison with published Beta 2 passed. The [RustSec receipt](../../v4/evidence/rustsec.json) records no matching vulnerabilities, five unmaintained packages and the existing `lru` warning.

### Recovery after an interrupted local compaction

Development build `4.0.0-beta.3.dev.4` lets the next [local writer](../../v4/src/store.rs) reschedule a job left by a stopped process. A reader or an identical retry can finish without opening a writer. That can leave recovery until the next fresh write. Use the same ID, source and bytes to [retry a lost reply](../../v4/README.md#resume-an-interrupted-write).

The [SlateDB patch](../../v4/patches/slatedb-local-worker.patch) applies to commit `747f75d851c0105a204ef1b113597e62b752f82b`. [Source preparation](../../v4/scripts/prepare-helix.py) for `dev.4` checked the patched tree `aa0c1d4ebd19ccb0530c5b06c86aae00ce7990f8` alongside the existing Helix tree. [Package assembly](../../v4/scripts/assemble-release.py) checks the recorded revision and patch identity for all three SlateDB crates. The storage format, compaction thresholds, ten-second heartbeat and 30-second timeout are unchanged.

The [restart test](../../v4/src/store/compaction_tests.rs) captures a worker claim during real compaction output. Only the exclusive embedded writer released that claim at startup. It kept the job ID, inputs and resume context. Both the default configuration and a coordinator without an embedded worker left the original claim intact. The test passed 20 consecutive times on Linux x64.

In a separate Linux test, a candidate writer stayed suspended for 33 seconds after two new table names appeared. Both the candidate and Beta 2 refused a competing write, diagnostics and backup before and after the wait. File hashes stayed unchanged during the pause. After the writer resumed, Beta 2 added a record and restored the candidate backup. All five originals matched. This depends on [every process honoring the notebook lock](THREAT_MODEL.md#reader-snapshots-and-maintenance).

The [Linux interruption rehearsal](../../v4/scripts/rehearse-compaction.py) now accepts `--beta2-zip`. The initial comparison timed one fresh write after each retry and missed the delay in all 24 trials. An unfinished job can block a later flush as level zero fills. The paired test now times eight fresh writes per copy. It interrupts the published Beta 2 writer, checks that both copies have identical file hashes and runs the two recoveries in parallel. Both binaries must agree on which retries created records. Each must also restore the candidate backup and reproduce every original with the source offline.

On a shared Linux x64 host, the optimized build ran with `--inspect-before-retry --stops 6` and the published Beta 2 ZIP per setting. Only the candidate uses the compression option. Each row covers 48 fresh writes per binary. Times include CLI startup and shutdown.

| Candidate setting and raw timings | Beta 2 writes over 20 s | Slowest Beta 2 write | Slowest candidate write | Originals restored by each build |
| --- | ---: | ---: | ---: | ---: |
| [Off](../../v4/evidence/compaction/4.0.0-beta.3.dev.4-none.json) | 3 | 29.349 s | 0.414 s | 67 |
| [Zstandard](../../v4/evidence/compaction/4.0.0-beta.3.dev.4-zstd.json) | 4 | 29.048 s | 0.378 s | 57 |

The seven long waits occurred on the fourth or fifth fresh write. Ten interrupted originals were visible before retry. Both binaries created only the other two. Inspection left the files unchanged. In separate runs interrupting the candidate, 24 immediate retries recovered 109 originals. The longest following write took 0.43 seconds. With inspection first, 22 of another 24 interrupted originals were visible. All 114 originals matched after restore.

A separate Linux check interrupted Beta 2 with a running job and used `strace` to delay every candidate `fsync` by 20 ms during retry and eight fresh writes. All 534 delayed calls succeeded across the two compression settings. Both builds restored all 12 originals per setting. This simulates latency only. No flush failed.

The stop trigger watches for two new table names. It cannot establish the exact compaction phase. Timing varies with host load and the state of the notebook. These observations set no latency guarantee. Slow devices, sustained mixed workloads and power loss still need separate tests.

The [Linux debug](../../v4/evidence/linux-debug.json) and [optimized](../../v4/evidence/linux-release.json) suites passed with Internet sockets denied and zero connection attempts. [Engine replay](../../v4/evidence/engine/helix-probe-runs.json), [interrupted alpha.4 import](../../v4/evidence/linux-recovery-rehearsal.json), [Beta 1 upgrade and rollback](../../v4/evidence/linux-beta1-upgrade.json) and mixed-table compatibility with Beta 2 passed. The [RustSec receipt](../../v4/evidence/rustsec.json) has zero vulnerability matches, five unmaintained packages and the existing `lru` warning.

### Local storage errors and safe retries

Development build `4.0.0-beta.3.dev.5` changes recovery from local I/O errors. A file can become visible before its parent directory sync succeeds. Retrying the creation inside the engine can then report a name conflict and lose the original error. In a Linux experiment a retry limit of three per operation still left some manifest and log writers retrying after 15 seconds. The [local writer](../../v4/src/store/writer.rs) now retains the first disk write failure for the current handle, rejects subsequent mutations and waits for close before reporting the outcome. The writer, compactor and garbage collector disable the automatic object store retries. A [reader](../../v4/src/store/reader.rs) can retry temporary errors twice. These limits apply to returned errors. They cannot interrupt a system call blocked inside the operating system.

The [Helix patch](../../v4/patches/helix-embedded.patch) passes the retry limit to reader options. A clean checkout reproduced the patched tree `e77028d8db33de2bb97f4ed3204f2f1ae11d40d7`. Changing the reader configuration file in a disposable checkout caused source verification to fail. [Release assembly](../../v4/scripts/assemble-release.py) now verifies the source revisions and patched trees in the inventory for both Helix crates and all three SlateDB crates. The disk profile, file syncs, local GC boundary policy, heartbeat, schema and backup formats stay the same.

In a side-by-side test on shared Linux x64, each case started with a stopped Beta 2 writer with a running compaction. Three byte-identical copies were opened in parallel. `strace` returned `EIO` on every `fsync` of the selected directory. The harness checked lock exclusion at ten seconds and stopped processes still waiting at 15 seconds.

| Directory | Published Beta 2 | Previous development build (`dev.4`) | Optimized `dev.5` |
| --- | --- | --- | --- |
| Compaction metadata | Reported another client | Reported another client | Error in 0.63 s |
| Manifest | Reported an existing checkpoint | Stopped after 110 injected errors | Error in 0.56 s |
| Write-ahead log | Stopped after 123 injected errors | Stopped after 124 injected errors | Error in 0.23 s |
| Storage tables | Stopped after 17 injected errors | Stopped after 34 injected errors | Error in 1.02 s |

Each `dev.5` process identified the affected component after one failed sync. None of the twelve processes issued a success receipt under the fault. After removing it, `dev.5` retried both outstanding IDs and added eight new originals. Beta 2 restored all 13 records in each of the twelve cases. These are single runs with tracing overhead. There is no elapsed-time guarantee.

The [Linux fault test](../../v4/scripts/test-storage-errors.py) exercises a failed manifest read and six write failures. It checks a full disk before publishing the manifest, four directory sync failures after publication, and a full disk during a write-enabled MCP request. The client can still read through the same session. The test compares the observed count before retry with the new receipt and verifies every byte after a backup and restore with the source offline. Debug and optimized runs passed with compression off and with Zstandard. File hashes stayed unchanged after the failed read and failed staging-file sync. A failed table directory sync left the record visible. The exact retry created no duplicate.

Separate tests temporarily removed read permission on a manifest and restored it after the first denied open. Five successive reads recovered without file changes in each profile. Removing write permission from the log directory returned a storage error. The retry worked after restoring permission. Eight debug tests used a full 32-record, 1 MiB batch across the same four directory failures and two compression settings. Before retry, six cases contained zero new records and two contained all 32. Beta 2 reproduced every original from all eight restored backups.

The optimized reader comparison verified 320 originals individually and in ten batches with every file hash unchanged. A suspended writer held its lock for 33 seconds. In a separate 12 forced stops near table creation, 11 originals were visible before retry. Retrying created only the missing one and the restore contained all 54 originals. These exercises use disposable local files. They do not simulate loss of power, controller caches or a device that stops responding.

The [Linux debug](../../v4/evidence/linux-debug.json) and [optimized](../../v4/evidence/linux-release.json) suites passed under Internet socket denial with zero connection attempts. The [engine replay](../../v4/evidence/engine/helix-probe-runs.json), [interrupted alpha.4 import](../../v4/evidence/linux-recovery-rehearsal.json), [Beta 1 upgrade and rollback](../../v4/evidence/linux-beta1-upgrade.json) and mixed-table Beta 2 exercise passed. The [RustSec review](../../v4/evidence/rustsec.json) found no vulnerability matches. It retains five unmaintained package warnings and the existing `lru` warning.

### Checking a write after a deadline

Development build `4.0.0-beta.3.dev.6` explains [how to check an uncertain write](../../v4/README.md#check-a-write-after-a-query-deadline). Helix can apply a transaction before its 30-second durability wait expires. The caller can therefore see an error and no receipt even though the record is present after reopen. [The writer](../../v4/src/store/writer.rs) preserves the engine error for the CLI and gives MCP clients the recovery step in the outer message. The same [operation classification](../../v4/src/store.rs) selects the lock and the advice. The existing local storage failure takes precedence. Read-only operations, wait limits, schemas, backups and automatic retry settings are unchanged.

On Linux x64 the [storage test](../../v4/scripts/test-storage-errors.py) with `--deadlines` delays successful write-ahead log directory syncs by 33 seconds each. It runs CLI observation and MCP task updates on separate disposable notebooks. The previous `dev.5` package returned only the engine deadline diagnostic in both cases. The candidate passed with compression off in debug and Zstandard in the optimized build.

| Operation | Observed after the deadline | Recovery check |
| --- | --- | --- |
| Save an inline observation | Original bytes visible despite the missing receipt | Exact retry returned `created: false`. Both originals matched after restore. |
| Update a task at revision 0 | Same MCP process could read revision 1 | A new client rejected the stale edit. The history matched after restore with the source offline. |

A separate Linux exercise delayed log syncs on new sessions, imports, artifacts and annotations. The session index timed out before record creation. The session list was empty and retrying with the original request ID succeeded. The entry import kept two previously imported sessions and resumed with two new entries. The artifact and annotation were already recorded and their exact retries returned existing records. Beta 2 restored all four backups. An initialization with eight delayed syncs succeeded and the notebook reopened.

Two larger checks used the optimized Linux binary. After a deadline on a full 32-record, 1 MiB batch, all 32 originals were visible and an identical retry created none. A timed-out task update referencing an observation appeared at revision 25 on the second page. Retrying from revision 24 was rejected. Beta 2 restored and verified every batch byte, both pages of history and the cited observation.

The first native run exposed a dependency on the process creation mask. The Unix CLI sets `umask` to `077` before starting its workers. The Rust test calls the store directly. Under `022` the temporary directory could be created with group or other access and the existing ownership check refused it on reopen. [Unix staging](../../v4/src/platform/unix.rs) now requests `0700` at creation. Tracing initialization, backup, restore and legacy inspection on Linux x64 confirmed private directory creation under masks `000`, `022` and `077`. Opening a restored directory changed to `0755` was still refused. The Windows ACL policy is unchanged.

These tests measure responses to delayed syncs on a running system. Storage may take longer to close than the query deadline. A successful read after reopening does not prove survival through power loss.

All eight Rust tests passed in debug and optimized builds. The [debug](../../v4/evidence/linux-debug.json) and [optimized](../../v4/evidence/linux-release.json) Linux suites passed with Internet sockets denied and zero connection attempts. The [interrupted alpha.4 import](../../v4/evidence/linux-recovery-rehearsal.json), [Beta 1 upgrade and rollback](../../v4/evidence/linux-beta1-upgrade.json), mixed tables with Beta 2 and engine replay passed. The [RustSec check](../../v4/evidence/rustsec.json) found no vulnerability matches and retained the five unmaintained-package warnings and the `lru` warning.

### Package cleanup and concurrent backups

The [package tests](../../v4/scripts/upgrade_packages.py) allow five retries with a total of 1.55 seconds of scheduled backoff when Windows reports a sharing violation deleting a temporary `tinybrain.exe`. This addresses a [Windows ARM64 failure](https://github.com/rainmana/tinybrain/actions/runs/50210927815/job/154854971799) after the alpha.3 checks finished. The process holding the handle was not identified. The [cleanup tests](../../v4/scripts/test-package-cleanup.py) cover failed assertions, persistent locks and errors on other files. The Windows jobs also open a file without delete sharing and close its handle on the first retry.

The [concurrent backup exercise](../../v4/README.md#race-writers-and-restore-a-live-backup) runs against the candidate package and the pinned Beta 2 release. In a Linux x64 run of `4.0.0-beta.3.dev.6` with Internet sockets denied, 23 pairs of identical batches each had one creator. Each pair of task edits produced one revision and one conflict. The midpoint backup restored 96 observations and 11 revisions. After the two MCP writers were stopped, the final backup restored all 184 observations and 23 revisions. Both versions reproduced the task histories and their citations with the live directory offline. Reading the restores left all file hashes unchanged with the candidate. Beta 2 added four and six manifests respectively.

These changes affect the verification scripts and native workflow. The CLI, storage format and published Beta 2 packages are unchanged.

### Reuse completed tables across short writes

Development build `4.0.0-beta.3.dev.7` fixes two ways a short write could lose compaction progress. The worker could release a job before its ten-second heartbeat saved the tables it had finished. On the next open, the coordinator also cleared saved progress when it approved a resubmitted job.

On clean shutdown, the exclusive local worker stops its executor and reads the progress reports still in its queue. It saves completed tables in the same conditional update that releases the job. A conflict triggers another ownership check. On restart, the coordinator validates the job against the current manifest before preserving the saved work. Shared workers and coordinators without an embedded worker keep their previous behavior. [Source preparation](../../v4/scripts/engine_sources.py) checks the patched SlateDB tree `b2225393d01aad9ddd6eb515f2d4c609fb128acb`.

The [regression test](../../v4/src/store/compaction_tests.rs) pauses a real merge before the first heartbeat. The old worker saved no tables. Saving the reports alone still failed the test because the next writer replaced those tables. With both changes, the manifest referenced the same table IDs and handles after restart and all 256 values matched. The test also checks the default worker. It passed 12 consecutive debug runs on Linux x64 and passed in the optimized suite.

#### Backup sizes in the same workload

The [contention exercise](../../v4/README.md#race-writers-and-restore-a-live-backup) ran for 1,200 rounds on Linux x64 with Internet sockets denied. The [earlier run](https://github.com/rainmana/tinybrain/issues/15) used the `dev.6` package. The [new run](../../v4/evidence/compaction/4.0.0-beta.3.dev.7-contention.json) used the local [optimized executable](../../v4/evidence/linux-release.json) with `--built-binary --rounds 1200 --receipt run.json`. Each run used one uncompressed writer and one Zstandard writer. Which writer wins, the timing of compaction and the files still awaiting collection can vary. These are individual measurements.

| Build | Backup | Total bytes | Table files | Table bytes | Extra copies | Bytes in extra copies |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `dev.6` | Midpoint | 597,571,699 | 2,291 | 550,283,571 | 258 | 493,427,481 |
| `dev.7` | Midpoint | 153,567,615 | 2,054 | 66,472,817 | 29 | 17,858,254 |
| `dev.6` | Final | 1,559,252,137 | 3,388 | 1,492,576,430 | 842 | 1,408,730,742 |
| `dev.7` | Final | 198,330,758 | 2,157 | 83,947,565 | 8 | 9,464,142 |

Each extra copy matched an earlier table by digest and byte comparison. The final backup was 87% smaller in this run. Beta 2 restored 4,808 originals and 600 revisions at the midpoint and 9,600 originals and 1,200 revisions at the end. Both readers reproduced the original bytes, revision history and citations with the source offline. The new reader left every restored file unchanged.

A separate inspection used the pinned SlateDB decoder on the retained engine metadata. In the final backup, 75 tables across 39 jobs appeared under the same IDs in released jobs, later worker claims, finished output and retained manifests. One job still spanned 745 workers. It ended the exercise with three saved tables across four ranges and work pending. A worker can still stop before it reports a finished table. The engine protects ongoing jobs, active manifests and checkpoints during garbage collection. Table age and the newest level-zero table also limit collection. Identical bytes alone cannot establish which files are safe to remove. This change leaves retention, backup contents and existing files under the same rules.

#### Recovery checks

The [interruption exercise](../../v4/scripts/rehearse-compaction.py) stopped the candidate three times each with [uncompressed](../../v4/evidence/compaction/4.0.0-beta.3.dev.7-none.json) and [Zstandard](../../v4/evidence/compaction/4.0.0-beta.3.dev.7-zstd.json) writes. Six more trials stopped Beta 2 and compared both binaries on matching copies with [compression off](../../v4/evidence/compaction/4.0.0-beta.3.dev.7-beta2-none.json) and [on](../../v4/evidence/compaction/4.0.0-beta.3.dev.7-beta2-zstd.json) for the candidate. All retries, follow-up writes and restores passed. Injected storage errors and delayed syncs passed the CLI and MCP checks. Physical power loss and slow devices still need separate testing.

Linux x64 [debug](../../v4/evidence/linux-debug.json) and optimized acceptance, [engine replay](../../v4/evidence/engine/helix-probe-runs.json), [alpha.4 recovery](../../v4/evidence/linux-recovery-rehearsal.json), [Beta 1 upgrade and rollback](../../v4/evidence/linux-beta1-upgrade.json) and mixed tables with Beta 2 passed. The [RustSec scan](../../v4/evidence/rustsec.json) reported no vulnerability matches, five unmaintained packages and the existing `lru` warning.

### Finish large merges across short writes

In `4.0.0-beta.3.dev.8` the [local writer](../../v4/src/store.rs) asks SlateDB to start a new output table after roughly 512 KiB of encoded blocks. A worker that closes after finishing a table can save its position inside a large key range. The previous 256 MiB target often required finishing the whole range first. This changes the output size for compaction only. It leaves input flush thresholds, retention, locking, the number of parallel ranges and the notebook and backup formats unchanged.

#### Controlled restart test

The [native test](../../v4/src/store/compaction_tests.rs) merges four interleaved inputs into one key range. It pauses each writer after 1 MiB of encoded output to make the stopping point independent of machine speed. After each pause, the test checks that the exclusive worker saved additional tables and retained the previous ones. The final manifest must reuse those same table handles and all 1,024 values must match within four sessions. The test also verifies that a worker without exclusive access leaves the progress unsaved before its first heartbeat.

In a separate Linux x64 comparison with the same input and cutoff, targets of 256 MiB, 2 MiB and 1 MiB saved no tables on the first stop. The 512 KiB target completed in four sessions using five tables. Targets of 256 KiB and 128 KiB took three sessions but produced eight and sixteen tables respectively. The 512 KiB target gave the fewest files among the settings that finished.

#### Mixed writes and backup costs

Each [contention run](../../v4/README.md#race-writers-and-restore-a-live-backup) used the same test script, Beta 2 archive and 1,200 rounds on Linux x64 with Internet sockets denied. The local optimized binaries ran separately. The 2 MiB experiment used the same development version as the 512 KiB build. The receipts distinguish them by executable digest. Only the 512 KiB build matches the [dev.8 release profile](https://github.com/rainmana/tinybrain/blob/86abaf65240bbcd6186e099649844710296ce313/v4/evidence/linux-release.json).

| Output target and receipt | Final backup bytes | Payload files | Table files | Table bytes | Extra byte-identical copies |
| --- | ---: | ---: | ---: | ---: | ---: |
| [256 MiB, dev.7](../../v4/evidence/compaction/4.0.0-beta.3.dev.7-baseline-256MiB.json) | 240,598,722 | 15,339 | 4,160 | 141,814,140 | 81 |
| [2 MiB experiment](../../v4/evidence/compaction/4.0.0-beta.3.dev.8-trial-2MiB.json) | 258,199,473 | 27,425 | 4,173 | 140,668,807 | 82 |
| [512 KiB, dev.8](../../v4/evidence/compaction/4.0.0-beta.3.dev.8-512KiB.json) | 232,831,457 | 16,210 | 4,180 | 109,765,978 | 78 |

| Target | Batch p50 / p95 (ms) | Edit p50 / p95 (ms) | Most workers on one job at midpoint / final | Pending jobs at midpoint / final |
| --- | ---: | ---: | ---: | ---: |
| 256 MiB | 464 / 673 | 382 / 593 | 36 / 520 | 0 / 2 |
| 2 MiB | 451 / 579 | 366 / 481 | 138 / 983 | 1 / 1 |
| 512 KiB | 433 / 583 | 339 / 476 | 101 / 21 | 0 / 0 |

For the last two columns, a separate inspection decoded the retained compaction records in each backup with the pinned SlateDB schema. It counted distinct worker IDs per running job and jobs still submitted, scheduled or running in the latest record. The two pending baseline jobs spanned 520 and 146 workers. The 2 MiB experiment's longest job eventually finished after 983 workers. In the 512 KiB final backup, the longest visible job finished with five tables. Four of them had been saved before completion.

The 512 KiB final backup used 871 more files and 7,767,265 fewer bytes than the baseline. Its midpoint backup was larger. Each sample covers only the engine history still present at that instant. Collection timing, the mix of compressed writes and other work on the host varied. These single runs cannot establish a latency guarantee or a bound on how many writers a job needs.

Beta 2 restored 4,808 originals and 600 revisions at the midpoint and 9,600 originals and 1,200 revisions at the end of each run. The candidate verified each original byte and both readers matched the live task history and citations. The final build passed twelve forced process stops, injected storage errors, delayed syncs, upgrade and rollback checks, and offline [debug](../../v4/evidence/linux-debug.json) and [optimized](../../v4/evidence/linux-release.json) acceptance. Physical slow devices and power loss still require separate testing.

### Paced ingestion and backup headroom

Two Linux x64 notebooks received the same 19,200 originals in batches of 16. The [8 records/s](../../v4/evidence/ingestion/4.0.0-beta.3.dev.8-8rps.json) and [16 records/s](../../v4/evidence/ingestion/4.0.0-beta.3.dev.8-16rps.json) runs averaged 8.00 and 15.97 records/s during writes, including pacing and response time. Each original contained 128 deterministic pseudorandom bytes followed by 128 zero bytes. Both runs used the same [dev.8 package from PR #59](https://github.com/rainmana/tinybrain/actions/runs/50543184241) with table compression off and Internet sockets denied. They ran concurrently on a shared host. [Reproduction steps](../../v4/README.md#measure-backup-headroom-during-ingestion)

#### What the backups held

The file limit is 50,000 payload files per backup. The separate 16 MiB limit applies to the backup manifest. Backup bytes include both the payload and that manifest. Each row counts physical tables once. Active tables appear in the latest engine manifest. The checkpoint column counts **additional** tables referenced by checkpoints in that manifest. Other tables can still be subject to age limits or needed for ongoing work.

| Limit (records/s) | Records | Backup bytes | File slots left | Active | Checkpoint only | Other | Tables gone since previous backup |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 8 | 4,800 | 47,328,185 | 46,997 | 41 | 649 | 34 | — |
| 8 | 9,600 | 93,723,845 | 45,352 | 37 | 1,050 | 356 | 35 |
| 8 | 14,400 | 135,370,449 | 44,902 | 51 | 1,080 | 479 | 626 |
| 8 | 19,200 | 138,201,176 | 43,120 | 71 | 1,052 | 587 | 655 |
| 16 | 4,800 | 55,894,767 | 45,350 | 33 | 669 | 31 | — |
| 16 | 9,600 | 110,105,827 | 42,913 | 37 | 1,373 | 75 | 0 |
| 16 | 14,400 | 182,766,998 | 40,292 | 51 | 2,093 | 108 | 0 |
| 16 | 19,200 | 226,350,395 | 37,970 | 71 | 2,088 | 745 | 87 |

Both final snapshots used 71 active tables. The faster run's backup included 5,150 more files. Of those, 2,670 were compaction records, 1,194 were tables, 836 were engine manifests and 450 were write-ahead logs. Active table sizes differed by only 1,188 bytes, while tables referenced only by checkpoints occupied an extra 53,492,864 bytes.

The final backup manifests had 15,914,173 and 15,256,515 bytes of headroom at 8 and 16 records/s respectively. An independent check decoded the referenced manifests with the pinned [SlateDB schema](https://github.com/HelixDB/slatedb/blob/747f75d851c0105a204ef1b113597e62b752f82b/schemas/manifest.fbs). It matched the table counts and sizes in all eight backups. The checkpoints listed creation and expiry times 15 minutes apart.

Each run spanned multiple 10-minute collection intervals. Tables must be at least five minutes old and pass further checks before collection. The last column compares table names in consecutive backups. These snapshots cannot tell us how often collection ran or how much space can safely be reclaimed. Leave all engine files in place.

#### How long recovery took

The writer paused for each backup. With the source offline, dev.8 restored every snapshot and read all originals in batches of 32. Each write p95 covers the 300 calls since the previous backup or start. Each read p95 covers the entire restored notebook. Both exclude pacing. Backup and restore times include CLI startup and exclude the separate read check.

| Limit (records/s) | Records | Backup (s) | Restore (s) | Write p95 (ms) | Read p95 (ms) |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 8 | 4,800 | 1.71 | 0.99 | 206 | 144 |
| 8 | 9,600 | 4.40 | 2.16 | 372 | 153 |
| 8 | 14,400 | 2.69 | 2.64 | 314 | 154 |
| 8 | 19,200 | 3.95 | 2.63 | 236 | 141 |
| 16 | 4,800 | 1.85 | 2.44 | 224 | 197 |
| 16 | 9,600 | 3.26 | 3.95 | 277 | 174 |
| 16 | 14,400 | 6.60 | 5.67 | 654 | 207 |
| 16 | 19,200 | 6.23 | 5.76 | 569 | 179 |

In 96,000 record comparisons across the eight restores, dev.8 matched the expected owner, ID, source, byte count, SHA-256 and original bytes. Every restored file kept its digest. Beta 2 verified all eight backups and restored the final copy from each run. Beta 2 added four reader manifests per restore. All original files matched, and the first and last records passed byte comparison. These runs measure one workload on one host. Physical slow devices and power loss still need testing.

### Beta 3 candidate

Version `4.0.0-beta.3` packages the storage and recovery changes above for a single trusted local OS account. The notebook schema, backup formats, default compression setting and dependency version numbers match Beta 2. The [pinned source patches](../../v4/scripts/engine_sources.py) update Helix and SlateDB behavior. Keep original notebooks and test [upgrades](../../v4/RELEASE.md#restore-a-working-copy) on separate copies.

The [Beta 2 rehearsal](../../v4/scripts/test-beta2-storage.py) now checks the upgrade in both directions. The published binary writes a native original, two annotation revisions, a task with a frozen earlier revision and a report with a pinned template. With the source offline, Beta 3 restores the v3 backup and reproduces the original file, history, report JSON and rendered text. It compares file hashes before and after reading. A compressed write changes only the working copy. Beta 2 restores the unchanged pre-upgrade backup after that copy goes offline. A separate notebook tests 17 originals with mixed compression and reads after a candidate backup is restored by Beta 2.

The [Beta 1](../../v4/evidence/linux-beta1-upgrade.json) and [Beta 2](../../v4/evidence/linux-beta2-upgrade.json) receipts cover the local Linux x64 release executable. The [native workflow](../../.github/workflows/v4.yml) repeats both tests against the packaged binary on each platform and runs the documented upgrade commands. [Release assembly](../../v4/scripts/assemble-release.py) checks each result against the published archive, candidate executable, ZIP, target and test inputs. A local executable receipt cannot satisfy a package check.

The [debug](../../v4/evidence/linux-debug.json) and [optimized](../../v4/evidence/linux-release.json) checks use a denied Internet socket as a positive control, then trace the CLI and stdio MCP processes. The [verifier](../../v4/scripts/network_evidence.py) rejects Internet socket or connection attempts and empty traces. These application receipts retain counts and the verifier digest. Raw traces stay in temporary storage. The [advisory review](../../v4/evidence/rustsec.json) retains five unmaintained packages and one `lru` warning. Physical power loss and slow devices remain untested.

The [local priorities](SECURITY_ROADMAP.md#local-priorities) put offline intelligence, search and documented workflows next, followed by physical recovery tests. Shared access, retention policy and auditing remain separate later work.

### Local CISA KEV editions

The first development build after [the Beta 3 candidate](https://github.com/rainmana/tinybrain/pull/61) adds [local JSON import, verification and search](../../v4/README.md#search-a-local-cisa-kev-snapshot). It stores the parser identity on the native acquisition in Helix. The file stays in the notebook’s existing original storage. Verification derives the manifest and search results from the same digest-checked buffer. The [source catalog](DATASET_CATALOG.md#local-kev-support) describes the supported format and rights.

The [packaged executable test](../../v4/scripts/test-local.py) uses a [pinned three-record sample](../../v4/tests/kev/README.md) and a synthetic second edition. It verifies input and ID conflicts, invalid dates and counts, changed and absent records, exact and literal searches, isolation, cursor reuse after restart and restore, corruption rejection and byte-for-byte export. Release assembly checks the sample digest reported by every native package. No relationship or withdrawal is inferred from an absent ID.

On Linux x64 the [debug](../../v4/evidence/kev/4.0.0-beta.4.dev.1-debug.json) and [optimized](../../v4/evidence/kev/4.0.0-beta.4.dev.1-release.json) builds each completed the [full edition rehearsal](../../v4/tests/kev/README.md#rehearse-the-full-edition) with Internet sockets denied. Both stopped after the original file appeared and before its acquisition committed. Reconciliation found one orphan and the reader found no snapshot. Retrying the same import adopted the file. The next identical import created nothing. The live CLI and restored MCP server returned the same 1,861 records across 19 pages, including 1,827 explicit CWE references. Each field matched the independent parse of CISA’s `2026.12.18` edition. Export reproduced the original 2,001,245 bytes and the reads left both notebooks unchanged.

A separate Linux x64 check opened a development backup using the published Beta 2 binary and the Beta 3 candidate from [#61](https://github.com/rainmana/tinybrain/pull/61). Each binary retrieved the sample through `artifact get`, added another original and made a second backup. The development binary restored each backup, reproduced the first KEV page and cursor and recognized the original import as a retry. Older builds have no KEV search command.

### Local catalogs, lists and edition comparison

The [Beta 3 prerelease](https://github.com/rainmana/tinybrain/releases/tag/v4.0.0-beta.3) comes from [#61](https://github.com/rainmana/tinybrain/pull/61). The [tag workflow](https://github.com/rainmana/tinybrain/actions/runs/50690231404) built the packages. Dataset commands first appeared in [#62](https://github.com/rainmana/tinybrain/pull/62).

Development version `4.0.0-beta.4.dev.2` adds [custom JSON catalogs, literal lines and edition comparisons](../../v4/README.md#import-custom-reference-data). The CLI previews a local file before import. A committed snapshot retains its original bytes and typed acquisition in the existing notebook. The CLI and read-only MCP can list snapshots, search for a record or explicit link and compare two editions. A change to a link counts as a change to the record. An absent ID says nothing about the reason for its absence.

The [native acceptance test](../../v4/scripts/test-local.py) covers dry runs without a notebook, malformed inputs, conflicting retries, duplicate lines, same-link matching, isolation, cursor scope, restore and corruption. It also compares two KEV snapshots. [Debug](../../v4/evidence/linux-debug.json) and [optimized](../../v4/evidence/linux-release.json) receipts record the checks. [Release assembly](../../v4/scripts/assemble-release.py) requires the dataset result for every package. The [README test](../../v4/scripts/test-readme.py) repeats both shell examples on Linux and macOS.

The first debug test run exposed a worker stack overflow during an MCP assessment write. The [dispatcher](../../v4/src/store.rs) now allocates the operation future on the heap for both reads and writes. The original assessment test runs with the default worker stack.

Additional Linux x64 checks ran with Internet sockets denied.

- The debug CLI returned 10,000 independently identified line records across 100 pages. A reordered list retained 9,949 records, added 49 and removed 51. The importer rejected 10,001 records and files larger than 4 MiB. Exact limits passed.
- The [debug](../../v4/evidence/kev/4.0.0-beta.4.dev.2-debug.json) and [optimized](../../v4/evidence/kev/4.0.0-beta.4.dev.2-release.json) builds repeated the [interrupted KEV rehearsal](../../v4/tests/kev/README.md#rehearse-the-full-edition). All fields of 1,861 records matched the publisher file after recovery.
- The [OWASP ASVS converter](../../v4/scripts/convert-asvs.py) produced 442 records from the [pinned English CSV](REFERENCE_DATA.md#convert-owasp-asvs-500). The [literal list example](REFERENCE_DATA.md#import-a-literal-text-collection) preserved all 742 lines, including 628 distinct values. Both original files and their attribution stayed local. The [converter tests](../../v4/scripts/test-asvs.py) use synthetic inputs.
- A notebook created with the Linux x64 build from #62 retained a KEV sample while the development build added ASVS and the line collection. The tagged Beta 3 executable and the #62 executable each restored a backup, returned all original files byte for byte, added another original and made the next backup. The development binary restored the final backup and reproduced the KEV page and cursor. The restored MCP pages matched every converted record and line.

These checks cover bounded copies of the identified files. The [source catalog](DATASET_CATALOG.md) and [update plan](REFERENCE_DATA.md#future-feed-updates) track larger feeds, source-specific semantics, acquisition and redistribution.

### Resumable NVD and JSON Lines imports

Development build `4.0.0-beta.4.dev.3` adds [annual NVD CVE JSON 2.0](REFERENCE_DATA.md#import-annual-nvd-feeds) and [custom JSON Lines](REFERENCE_DATA.md#define-a-local-catalog). The [ingestion code](../../v4/src/datasets/feed.rs) validates one record at a time, keeps a bounded in-memory ID index and saves blocks of up to 512 entries in Helix. A block, ownership edge and checkpoint commit together. A final write publishes the edition. An interrupted import can resume from the stored original without reopening the input path. Complete snapshots retain their own IDs and citations.

The [native acceptance test](../../v4/scripts/feed_checks.py) covers a restored partial import, duplicate and corrupt input, byte citations, cursor order, changed editions, read-only MCP and a 10,001-record custom catalog. [Release assembly](../../v4/scripts/assemble-release.py) checks the test script digest in each package. The separate [helper tests](../../v4/scripts/test-nvd-feed.py) exercise opt-in downloads, decompression limits, META validation and changed editions with synthetic inputs.

Additional Linux x64 checks ran with Internet sockets denied after staging the annual files.

- The [rehearsal receipt](../../v4/evidence/nvd/4.0.0-beta.4.dev.3-release.json) identifies each source by edition, byte size, META and original digest. The [rehearsal](../../v4/scripts/rehearse-nvd.py) verified all 25 originals, 450,194 records in total, and compared the first ten results per year across the CLI, MCP and staged bytes. This samples the projections. It does not check every projected field of all records.
- A synthetic JSON Lines preview rejected 200,001 records without creating a notebook. The 200,000-record file paused at 199,680 records, resumed without its input file and passed whole-file and final record citation checks.
- A full backup restored with the same 25 snapshot receipts. All restored indexes and originals verified. After expanding the annual archives again, every import returned `created: false`.
- A forced termination during the 2025 import left 7,680 records committed. The partial edition stayed out of dataset listings and search. Resume and verification returned all 45,775 records.
- One original from the 2002 file backed a plain artifact, a pending acquisition and a complete snapshot. Beta 3 and the build from [#63](https://github.com/rainmana/tinybrain/pull/63) each restored the backup, returned all three originals byte for byte, added a file and backed up again. The new build restored the result and reproduced KEV and NVD search pages. The pending acquisition resumed from 512 records. The two completed editions compared equal on all 6,771 IDs.

The following development build adds [updates between annual editions](REFERENCE_DATA.md#check-for-updates). NVD data stays outside the repository and release ZIPs. Single-edition searches require an explicit snapshot. The current view retains publisher claims and does not infer applicability to an installation.

### Pinned NVD history and modified feeds

Development build `4.0.0-beta.4.dev.4` adds [annual selection, modified feeds and exact lookup](REFERENCE_DATA.md#keep-an-nvd-lookup-reproducible). The CLI publishes an immutable [NVD set](../../v4/src/datasets/nvd_sets.rs) and its engagement ownership edge in one write after checking the selected inputs. The set ID is the digest of the manifest, including the engagement, previous set and publication time. Unchanged retries reuse the selection. The [lookup](../../v4/src/datasets/nvd_sets/lookup.rs) reads the relevant annual index and each modified index in turn. It orders claims by CVE modification time and exposes conflicting bytes at the newest instant.

[Native tests](../../v4/scripts/feed_checks.py) exercise CLI and MCP reads, stale and mismatched requests, a gap between change windows, explicit rebase, exact byte references and reproduction after backup and restore. [Helper tests](../../v4/scripts/test-nvd-feed.py) cover metadata comparisons, bounded acquisition, partial failures and identity changes. Release assembly checks the helper and native test digests.

On Linux x64 with Internet sockets denied after staging the inputs, the development build restored the backup made by the Linux package from [#64](https://github.com/rainmana/tinybrain/pull/64). The helper reused all 25 annual snapshots, containing 450,194 records, then added a 9,602-record modified file. Repeating both operations left the respective set IDs unchanged.

- The [read-only rehearsal](../../v4/scripts/rehearse-nvd-updates.py) verified 26 snapshots and compared 30 exact CLI and MCP results with single-snapshot records and citations. The [receipt](../../v4/evidence/nvd/4.0.0-beta.4.dev.4-release.json) identifies the binary, scripts, annual digests and modified edition.
- An independent streaming comparison identified 527 additional CVE IDs, 276 newer records and 8,799 byte-identical repeats. The combined files held 450,721 distinct IDs. These counts describe only the measured editions.
- An intentional rebase to those same annual files reported exactly 527 missing and 276 older records. A next-year identifier returned `year_not_covered` on the annual set. The previous set still reproduced its modified record, and resyncing reused the archived modified snapshot.

In a separate opt-in download test, the helper fetched an annual file and a modified file directly from NIST. Retrying the modified sync reused the completed file. Two local publishers then tried to append different synthetic windows to the same base. Exactly one advanced the revision. The winner's retry reused the result and the stale request failed.

The first rolling file cannot prove a continuous history across independently published annual files. [Window checks and rebase reports](REFERENCE_DATA.md#refresh-the-annual-files) support review of gaps. Automatic polling, deletion and relationships inferred from text remain outside this scope.

### Cited NVD and KEV comparisons

Development build `4.0.0-beta.4.dev.5` adds [one CVE lookup across two local sources](REFERENCE_DATA.md#compare-nvd-and-kev). The [reader](../../v4/src/datasets/cve.rs) resolves both editions inside the same engagement. Its pin preserves the NVD set and KEV acquisition, including the absence of either source. KEV citations use the original object bytes in publisher order. The response groups explicit CWE IDs with pointers to the claims, including historical and tied NVD versions. It writes no derived edges and makes no judgment about applicability.

The [native checks](../../v4/scripts/feed_checks.py) exercise both CLI and MCP with synthetic records. They cover two restored notebooks with different KEV files under the same acquisition ID, an empty selection, ambiguous editions, duplicate claims, tied versions, rejection, damage to each source and read-only replay after backup restore. [Package assembly](../../v4/scripts/assemble-release.py) verifies the test script digest.

The [Linux x64 rehearsal](../../v4/scripts/rehearse-cve.py) used the 25 annual files and one modified file from the previous rehearsal with the full 2026.12.18 KEV JSON edition. The [receipt](../../v4/evidence/nvd/4.0.0-beta.4.dev.5-release.json) contains aggregate counts and digests. MCP replayed one pin across 1,861 KEV IDs and checked the returned rows, 1,907 NVD citations and attributed CWE references against the originals. The CLI matched 20 sampled answers. An independent scan of the raw files agreed with the [CWE counts](REFERENCE_DATA.md#check-the-citations). This checks one pair of source selections. Coverage of other IDs, publisher authenticity and interpretation of differing CWE assignments remain separate questions.

### NVD refresh previews

Development build `4.0.0-beta.4.dev.6` adds a [read-only preview](../../v4/src/datasets/nvd_sets/preview.rs) in the CLI and MCP. The [helper](../../v4/scripts/nvd-feed.py) can stage imports. Review and publication share the selection checks. The optional review ID binds a publication to the reviewed base, proposed members and source receipts. Existing pins use the same manifest format. The preview compares one annual year at a time with the rolling indexes and recomputes totals on each page.

The [native tests](../../v4/scripts/feed_checks.py) cover changes between annual editions, stale and tied records, a resolved conflict, missing years, citation bytes, guarded retry, damaged originals, stale reviews, different source labels after a divergent restore and CLI/MCP pagination across backup restore. The [helper tests](../../v4/scripts/test-nvd-feed.py) include an unchanged reviewed selection and manually assigned acquisition IDs.

On Linux x64 with Internet sockets denied, the [rehearsal](../../v4/scripts/rehearse-nvd-preview.py) modeled returning to the same 25 annual files after the 9,602-record modified feed. The [receipt](../../v4/evidence/nvd/4.0.0-beta.4.dev.6-release.json) records nine pages, 527 removed IDs, 276 older records and 449,918 unchanged IDs. All 1,079 citations matched the original bytes. An independent streaming comparison agreed on every changed identifier, category and before/after row digest. MCP reproduced the first page. Preview left the active selection unchanged.

On a separate copy, the helper reused all 25 years and published the reviewed rebase. A mismatched review and reuse against the new base both failed. The earlier pin reproduced a removed record. Previewing and restoring the same modified feed added the 527 IDs and advanced the 276 records again. These results describe the saved editions only.

### Versioned CWE definitions

Development build `4.0.0-beta.4.dev.7` adds [CWE XML imports](REFERENCE_DATA.md#check-an-id-against-a-cwe-edition). The [native parser](../../v4/src/datasets/cwe.rs) preserves original bytes, edition details, mapping usage, status and explicit relationship views. It uses the quick-xml version already in the locked dependency graph. It checks identifiers, statuses, mapping usage and link structure without full XSD validation. An explicit [CWE snapshot](../../v4/src/datasets/cve.rs) adds cited definitions to CVE lookups. The existing response and pin remain unchanged when omitted.

[Synthetic native checks](../../v4/scripts/feed_checks.py) cover failed imports, offset-independent edition comparisons, explicit historical and current claims, deprecated entries, unknown IDs, grouping changes, source attribution after a divergent restore, damaged XML and read-only CLI and MCP replay. Separate unit tests cover namespace prefixes, XHTML, escaped characters, duplicate identifiers, size bounds and rejected XML markup. A local backup restored the full 5.1 XML alongside a sample KEV edition and reproduced a saved combined lookup. The [previous Linux x64 package](https://github.com/rainmana/tinybrain/pull/67) could still list acquisitions and replay its v1 pin after restore. Verifying the XML requires a build with the new reader.

On Linux x64 with Internet sockets denied, the [rehearsal](../../v4/scripts/rehearse-cwe.py) compared every returned entry with a separate Expat reader. The receipts cover [4.21](../../v4/evidence/cwe/4.0.0-beta.4.dev.7/4.21.json), [5.0](../../v4/evidence/cwe/4.0.0-beta.4.dev.7/5.0.json) and [5.1](../../v4/evidence/cwe/4.0.0-beta.4.dev.7/5.1.json). Each snapshot verified 15 pages, all record spans, projected fields and links. The 5.0 to 5.1 comparison detected two additions, no removals, 128 changed XML elements and 1,349 unchanged elements.

MCP replayed both pin formats over 1,861 KEV IDs and the same 25 annual NVD files and modified window used for the earlier comparison. The resulting 2,196 distinct CVE and CWE pairs referenced 221 different IDs. All resolved in the selected 5.1 edition. An independent scan of the original files agreed on every pair, resolution outcome and definition digest. Counts include historical claims. They do not establish the accuracy or applicability of a mapping.

### Local STIX 2.1 and MITRE ATT&CK

Development build `4.0.0-beta.4.dev.8` adds [local bundle imports](REFERENCE_DATA.md#import-stix-21). The [reader](../../v4/src/datasets/stix.rs) checks complete ATT&CK collections and accepts explicit metadata for custom bundles. The [projection](../../v4/src/datasets/stix/projection.rs) preserves status, versions, marking references and source byte citations. Markings describe the material. They do not restrict access. TAXII delivery, policy enforcement and automatic mapping to findings remain separate work.

[Native CLI and MCP checks](../../v4/scripts/feed_checks.py) cover a revoked object with history, a missing granular marking, an unresolved endpoint that appears in a later file, retries, invalid input, backup, restore and damaged originals. The Linux x64 executable ran the [synthetic review](../../v4/tests/stix/review.json) and the ICS 20.1 example offline. A second backup restored all six publisher files. Reading each original through the CLI reproduced all 133,345,870 bytes by SHA-256, and the missing-reference searches reproduced both ICS results. The [previous Linux x64 package](https://github.com/rainmana/tinybrain/pull/68) could still list acquisitions and replay an earlier CVE pin after the restore. STIX queries require the new reader.

With Internet sockets denied, the [publisher rehearsal](../../v4/scripts/rehearse-stix.py) checked 63,915 object citations and 373,121 reference occurrences across six files. The totals include both editions of each domain. Every page used the built CLI. The first page and an external ID query also ran through read-only MCP. The [source digests](REFERENCE_DATA.md#check-a-published-edition) identify the uncompressed input files.

| Domain | 20.0 objects | 20.1 objects | Added | Changed | Unchanged | Removed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Enterprise | [26,690](../../v4/evidence/stix/4.0.0-beta.4.dev.8/enterprise-attack-20.0.json) | [26,699](../../v4/evidence/stix/4.0.0-beta.4.dev.8/enterprise-attack-20.1.json) | 9 | 204 | 26,486 | 0 |
| ICS | [2,566](../../v4/evidence/stix/4.0.0-beta.4.dev.8/ics-attack-20.0.json) | [2,570](../../v4/evidence/stix/4.0.0-beta.4.dev.8/ics-attack-20.1.json) | 4 | 13 | 2,553 | 0 |
| Mobile | [2,684](../../v4/evidence/stix/4.0.0-beta.4.dev.8/mobile-attack-20.0.json) | [2,706](../../v4/evidence/stix/4.0.0-beta.4.dev.8/mobile-attack-20.1.json) | 22 | 7 | 2,677 | 0 |

All 12 missing references occurred in ICS 20.0. They cite four absent IDs in nested log source references. Those IDs are present in ICS 20.1. A reference resolving establishes only that the selected bundle contains the ID.

## Resumable TAXII 2.1 collections

The [source helper](../../v4/scripts/taxii-feed.py) stages one [Get Objects traversal](REFERENCE_DATA.md#resume-a-taxii-collection) for the existing `4.0.0-beta.4.dev.8` reader. The helper needs explicit authorization for each fetch. It binds saved pages to the request and previous page, checks source dates and continuations and runs the native dry run before issuing a review ID. A pinned offline import checks the ID before writing. The generated bundle retains each object's exact bytes. Raw page bodies and cursor tokens stay in the private acquisition cache outside notebook backups.

The [package rehearsal](../../v4/scripts/rehearse-taxii.py) exercises interruption, retry, a mismatched review ID, conflicting versions, a revocation and a previously missing relationship target. It restores both snapshots and compares CLI and read-only MCP results. The six native Actions jobs run the rehearsal with the packaged binary. Linux runs with Internet sockets denied.

The Linux x64 [offline rehearsal](../../v4/evidence/taxii/4.0.0-beta.4.dev.8/ics-update.json) simulated server pages using [two pinned ATT&CK ICS files](REFERENCE_DATA.md#check-a-published-edition). It excluded the collection wrapper in each file, paused and resumed each transfer, then checked every citation after the second import.

| Acquisition | Pages | Incoming objects | Distinct IDs | Earlier versions | Checked citations | Unresolved references |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| ICS 20.0 baseline | 11 | 2,565 | 2,565 | 0 | 2,565 | 12 |
| ICS 20.1 additions and changes | 16 | 16 | 2,569 | 12 | 2,581 | 0 |

Four IDs appeared, 12 changed and 2,553 stayed identical. The earlier snapshot still had all 12 unresolved references. These counts describe the two local files. A separate loopback HTTPS exercise used generated credentials and synthetic objects to check certificate validation, redirect refusal, interrupted transfers, truncated bodies and authenticated resume. No external TAXII service was tested.

## RSS 2.0 notifications

Development build `4.0.0-beta.4.dev.9` adds [local RSS imports](REFERENCE_DATA.md#import-rss-20). The [native reader](../../v4/src/datasets/rss.rs) preserves original XML, channel metadata, item dates, author, categories, source attribution and exact item citations. Search results use newest publication time first, ID for ties and undated notices last. The [optional helper](../../v4/scripts/rss-feed.py) checks a selected HTTPS URL on request. It supports conditional retrieval and a pinned offline import. Feed contents never initiate a request.

The [Linux x64 rehearsal](../../v4/evidence/rss/4.0.0-beta.4.dev.9/review.json) used the built executable with Internet sockets denied. The [two synthetic editions](../../v4/tests/rss/) have three notices each. The reader preserved all six item citations. The comparison found one addition, one correction, one absence and one unchanged item at a different offset. A mismatched review ID left the notebook untouched. A simulated HTTP 304 reused the snapshot. After restore, both originals matched and read-only MCP reproduced the CLI results.

The optional [scale run](../../v4/scripts/rehearse-rss.py) checked all 10,000 synthetic item IDs and byte citations across 100 pages. It included equal publication times and 1,000 undated items. Reversing the XML order left all 10,000 unchanged. The reader rejected 10,001 items without writing to the notebook.

A separate manual check retrieved the [RSS Advisory Board example](https://www.rssboard.org/files/sample-rss-2.xml) over HTTPS through an explicitly selected HTTP CONNECT proxy. The first response contained 4,206 bytes with SHA-256 `2e1e38968ee2da072fb0d08ade2654a1f18a274b6f43f13934a52bcfa993f605`. The next request returned HTTP 304. Offline imports reused one snapshot. All five IDs, UTC dates and item byte ranges matched an independent XML read. The previous Linux x64 build from [#70](https://github.com/rainmana/tinybrain/pull/70) could list the acquisition and retrieve the original. Reading the projected notices requires the RSS reader. The public sample is outside the repository and can change.

A temporary loopback HTTPS server verified invalid certificates, redirect refusal, a truncated body, invalid XML, inconsistent validators, an unchanged edition and a changed chunked response. The helper never followed an article URL. The tests do not cover authentication, Atom, RDF, delivery rules or acknowledgment state.

## NIST CSF 2.0 and framework mappings

Development build `4.0.0-beta.4.dev.10` adds [local CSF imports](REFERENCE_DATA.md#import-nist-csf-20) and [attributed control mappings](REFERENCE_DATA.md#map-internal-controls). Each mapping edition pins its source and target by namespace, edition and SHA-256. A lookup preserves the claim and cites each available endpoint. A resolved pair establishes that the IDs exist. It says nothing about equivalence or compliance.

The Linux x64 [synthetic rehearsal](../../v4/evidence/csf/4.0.0-beta.4.dev.10/review.json) ran with Internet sockets denied. The [package check](../../v4/scripts/rehearse-csf.py) verified 33 citations, two missing endpoints, a pair without a claim and refusal of a mismatched pin. Changing a framework pin marked all three claims changed even though their text stayed identical. The CSV helper left the notebook untouched. Backup and restore reproduced the originals and the CLI results through read-only MCP. The previous Linux x64 package from [#71](https://github.com/rainmana/tinybrain/pull/71) listed all six snapshots from the guide and retrieved all seven originals, including the CSV.

The optional scale run verified all 10,000 claim citations across 100 pages, with 5,000 resolved claims and 5,000 unresolved. The CLI rejected 10,001 claims before writing.

### Checking the publisher exports

For the [publisher rehearsal](../../v4/scripts/rehearse-csf-publisher.py), we ran the NIST Reference Tool's unmodified filter and JSON export functions offline against saved NIST service responses. We selected Active, All and Withdrawn separately, with no informative references. This checks local files from the same edition. It does not test the browser interface. The repository includes [134 current Core IDs](../../v4/src/datasets/csf-2.0-ids.txt) and synthetic examples. The original inputs stay outside the repository.

| Input | SHA-256 |
| --- | --- |
| [Core elements](https://csrc.nist.gov/extensions/nudp/services/json/csf/elements) | `ac6af89f9d9d553698462d66d58f79e18b6abbed6d7d913d74f2dfb112b5ddfb` |
| [Framework metadata](https://csrc.nist.gov/extensions/nudp/services/json/nudp/metadata) | `3c45e896fe3b0f733b9d94cbfe64b4314f78400a12dac92bda25b1a175036997` |
| [Reference Tool](https://csrc.nist.gov/extensions/csfpublic/main.js) | `5e932fb2afdeec244d553450257c9a7e7ee3a2cc650298fa7104e5a9626e26a3` |
| [CSWP 29, Appendix A](https://nvlpubs.nist.gov/nistpubs/CSWP/NIST.CSWP.29.pdf) | `3c31f46fee98cac0c4323453e5109291a213b4de7fef8c058af9bf67f717433c` |

All 134 current IDs, titles and descriptions agreed with Appendix A after normalizing whitespace, quotation marks and dashes. The [Linux x64 receipt](../../v4/evidence/csf/4.0.0-beta.4.dev.10/publisher.json) covers 1,190 rows and 3,495 byte citations across the three exports. The **All** selection retained the 497 Active rows unchanged and added 91 withdrawn entries. Restricting the selection to **Withdrawn** kept 14 current ancestors and omitted 134 withdrawal references. This changed the citations for 86 entries. Reversing and then separately shuffling each export's elements and relationships without modifying the objects produced zero changed rows in all six comparisons.

A separate check paired the 442-record OWASP ASVS 5.0.0 catalog with the Active export. One synthetic analyst claim linked `V8.1.1` to `PR.AA-05` for joint review. The claim and both endpoints matched their cited bytes. `V8.1.2` remained unknown. Neither publisher supplied the claim.

## OWASP Top 10 2025 and CWE links

Development build `4.0.0-beta.4.dev.11` adds [local English Top 10 imports](REFERENCE_DATA.md#import-owasp-top-10-2025). The [native reader](../../v4/src/datasets/top10.rs) checks all ten articles and each declared count before publishing one snapshot. Each file retains its own path, digest and byte range. Each mapping cites its own bullet. The optional [CSV converter](../../v4/scripts/prepare-mapping.py) accepts the resulting categories as endpoints for separately attributed control mappings.

The [synthetic check](../../v4/scripts/rehearse-top10.py) verified a shared ID, a missing definition, an ID mentioned only in the article, a truncated list, a mismatched destination, a CSV control mapping and a changed target edition. One article changed and nine stayed identical as later byte offsets moved. The Linux x64 [receipt](../../v4/evidence/top10/4.0.0-beta.4.dev.11/review.json) covers 20 category citations, 22 link citations and ten XML definition citations. Rejected imports left the notebook unchanged. The read-only MCP server reproduced the CLI results after restore.

### Comparing the publisher files

The [publisher rehearsal](../../v4/scripts/rehearse-top10-publisher.py) ran with Internet sockets denied. It checked the [English Markdown at revision 3a31f35](https://github.com/OWASP/Top10/tree/3a31f35346c3f4e90f350395124382fa53af2afe/2025/docs/en) against the local [MITRE 5.1 XML](REFERENCE_DATA.md#check-an-id-against-a-cwe-edition). The [receipt](../../v4/evidence/top10/4.0.0-beta.4.dev.11/publisher.json) records the commit, ten file digests and bundle digest. An independent reader verified every link and compared the resulting XML definitions with Expat. All three pages matched after restore.

| Category | A01 | A02 | A03 | A04 | A05 | A06 | A07 | A08 | A09 | A10 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Explicit CWEs | 40 | 16 | 6 | 32 | 37 | 39 | 36 | 14 | 5 | 24 |

All 249 distinct IDs were present. CWE 5.1 classified 246 as weaknesses and three as groupings. Three entries were deprecated and two obsolete. MITRE set mapping usage to `Discouraged` for 20 and `Prohibited` for seven. A direct ID match says nothing about suitability for classifying an observation.

In 55 cases the OWASP label differed from the MITRE name. [A03](https://github.com/OWASP/Top10/blob/3a31f35346c3f4e90f350395124382fa53af2afe/2025/docs/en/A03_2025-Software_Supply_Chain_Failures.md) mentions CWE-477 in its overview and lists CWE-447 with text matching MITRE's name for CWE-477. The declared list includes CWE-1357. The lookup retains 447 and 1357 and returns `unknown` for 477. [MITRE view 1450](https://cwe.mitre.org/data/definitions/1450.html) describes the first release candidate. The reader keeps that view separate from OWASP's list.

A second local comparison with [revision 5e9a5a6](https://github.com/OWASP/Top10/tree/5e9a5a6e220f0280e866913617bb6e594dec6a60/2025/docs/en) found changes in A06 and A10. The earlier bundle's SHA-256 was `9f278807a36c078c28891ed5c007b61cb9cace1ea4041e604b016feeab396b10`. All 249 pairs and labels stayed identical. Separate CLI checks reproduced all pairs and XML byte citations with CWE 4.21, 5.0 and 5.1. The previous Linux x64 binary from [#72](https://github.com/rainmana/tinybrain/pull/72) listed both datasets and retrieved the complete Markdown bundle. Reimporting it with the new reader verified all ten files.

## Beta 4 candidate

Version `4.0.0-beta.4` packages the [offline reference readers and MCP queries](../../v4/RELEASE.md#new-in-beta-4) for one trusted local account. Start with your own files. The optional Python fetchers and CSV converters need the matching source checkout. Dependency versions, storage defaults and backup formats match Beta 3. The [RustSec scan](../../v4/evidence/rustsec.json) found zero vulnerability matches, five unmaintained crates and one open memory-safety warning in `lru`.

### Rehearsing the upgrade

The published Beta 3 program created a notebook with a native original, revisions, a pinned report and a batch of text and binary observations. The [rehearsal](../../v4/scripts/test-beta3-upgrade.py) took the source offline, restored its backup with Beta 4 and checked the report, history and original bytes. It then imported a three-record KEV sample on the copy, removed the input file and restored a second backup. The CLI and read-only MCP server returned the same records. The original notebook and backup stayed byte-identical.

For [rollback](../../v4/RELEASE.md#restore-a-working-copy), Beta 3 restored its own retained backup. Later edits stay on the Beta 4 copy. The first native acquisition, including a dataset import, can advance a schema 1 copy to schema 2 before indexing finishes. Beta 1 cannot reopen that copy.

The Linux x64 [Beta 1](../../v4/evidence/linux-beta1-upgrade.json), [Beta 2](../../v4/evidence/linux-beta2-upgrade.json) and [Beta 3](../../v4/evidence/linux-beta3-upgrade.json) checks use the [optimized binary](../../v4/evidence/linux-release.json). The [native workflow](../../.github/workflows/v4.yml) repeats each upgrade with the matching published ZIP and the packaged candidate. [Release assembly](../../v4/scripts/assemble-release.py) checks the target, both archive digests, executable, test code, fixtures and outcomes for all three upgrades on all six platforms.

### Rechecking publisher files offline

The Linux x64 candidate reproduced all [249 OWASP Top 10 links and CWE 5.1 definitions](../../v4/evidence/top10/4.0.0-beta.4/publisher.json) and the [three NIST CSF export comparisons](../../v4/evidence/csf/4.0.0-beta.4/publisher.json) above. The [debug](../../v4/evidence/linux-debug.json) and [optimized](../../v4/evidence/linux-release.json) build records now include the digest of the compiled CSF Core ID list alongside the Rust source digests.

We also [reopened the earlier NVD notebook](../../v4/evidence/nvd/4.0.0-beta.4-release.json) without reimporting it. All 25 annual snapshot checks passed for the same 450,194 records and 3,080,099,054 original bytes. The CLI and MCP agreed on the first ten citations per year, 250 total. We verified the decompressed feeds against the saved digests. Notebook file paths, sizes and modification times stayed unchanged. These counts describe the [saved editions](REFERENCE_DATA.md#check-a-complete-import).

Reimporting [ATT&CK Enterprise, Mobile and ICS](#local-stix-21-and-mitre-attck) 20.0 and 20.1 reproduced the six earlier results, including 63,915 object citations and the three edition comparisons. The only differences in the rehearsal records were the version and binary digest. Four objects added in ICS 20.1 resolved the 12 references that lacked targets in ICS 20.0.

## Beta 4 release and cross-dataset search

[Beta 4](https://github.com/rainmana/tinybrain/releases/tag/v4.0.0-beta.4) packages the local reference readers through [#74](https://github.com/rainmana/tinybrain/pull/74). The [tagged workflow](https://github.com/rainmana/tinybrain/actions/runs/51495354055) built six native ZIPs from `8cf8c12`. The Linux x64 ZIP reproduced the candidate's NVD, OWASP Top 10 and NIST CSF checks. The [tagged guides](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.4/v4/README.md) describe the commands available in those downloads.

Development build `4.0.0-beta.5.dev.1` adds [search across explicitly selected editions](REFERENCE_DATA.md#search-across-selected-snapshots). Each query runs inside one engagement read. It scans at most eight snapshots and 1 GiB of input. It counts records by source before returning the requested page. Repeating a search rechecks the original files, including any edition that contributed zero hits. No search history or new on-disk index is created.

The [synthetic rehearsal](../../v4/scripts/rehearse-across.py) checks KEV, NVD, STIX, a custom JSON catalog, JSON Lines and a UTF-8 list. It independently derives record spans from the input bytes, including repeated literals and CRLF boundaries. The [Linux x64 result](../../v4/evidence/across/4.0.0-beta.5.dev.1/linux-release.json) covers five exact matches, seven literal matches, nine distinct citations, restored MCP replay and refusal of a changed query, a foreign cursor and a damaged final source. The native workflow runs this check on each packaged executable.

### Search after restoring a Beta 4 backup

The tagged Linux x64 binary imported six saved publisher files and created a verified backup. With the original notebook offline, the development build restored it and searched for the exact ID `CWE-20`. The CLI and read-only MCP returned the same 235 records in three pages of up to 80. All record and match citation ranges reproduced their digests. The notebook retained identical file hashes.

| Selected snapshot | Exact ID or link endpoint | Literal text `integrity` |
| --- | ---: | ---: |
| OWASP Top 10 2025, revision 3a31f35 | 1 | 1 |
| MITRE CWE 5.1 | 63 | 18 |
| CISA KEV, 1,861 entries | 122 | 41 |
| NVD annual file for 2002, 6,771 entries | 49 | 7 |
| NIST CSF 2.0, All | 0 | 22 |
| ATT&CK ICS 20.1 | 0 | 50 |

We checked the exact results against the KEV and NVD JSON directly and compared the other four with Beta 4's individual ID and target searches. Equal IDs in different editions retained separate citations. These are counts for the selected files. The NVD input covers only one year. Selecting three larger annual files totaling 1,277,327,500 bytes exceeded the input budget and returned an error without partial results.

During testing the debug MCP worker ran out of stack space in the existing NVD preview exercise. The scoped reader now dispatches dataset queries directly after validating the engagement ID. This avoids nesting the generic and dataset dispatch frames. The same preview and set checks passed again with the default Tokio worker stack.

## Trace relationships across selected datasets

Development build `4.0.0-beta.5.dev.2` adds [relationship tracing](REFERENCE_DATA.md#trace-dataset-relationships) to the CLI and read-only MCP server. A walk starts from an exact record in an explicitly selected edition. It follows incoming, outgoing or both kinds of links for one to three hops. Each result identifies the claim, its original direction and both endpoints. A missing record remains visible and ends that branch. Endpoints with identical strings in other catalogs stay separate.

The [offline rehearsal](../../v4/scripts/rehearse-across.py) uses the [published Beta 4 ZIP](../../v4/tests/fixtures/v4.0.0-beta.4-SHA256SUMS) to seed a notebook. The candidate restores a copy, checks the original mapping lookup and traces a fictional kiosk control into NIST CSF. The [Linux x64 receipt](../../v4/evidence/across/4.0.0-beta.5.dev.2/linux-release.json) records five links across three hops, a replay after a second restore and an independent rollback from the retained backup. The [OWASP rehearsal](../../v4/scripts/rehearse-top10.py) checks a separate path through a reviewer mapping, a category page, its exact bullet and a CWE definition. All six [native jobs](../../.github/workflows/v4.yml) exercise the packaged binary.

A separate offline Linux x64 boundary check used 15,625 JSON Lines records with 32 links each, including self-loops. The first and second pages matched the expected order, with 500,000 total links. Two editions of 125,000 isolated records each returned zero links. An extra one-record snapshot put each test over its respective limit. Both queries failed before returning any results. Notebook file hashes stayed unchanged.

### Relationship counts after restoring a Beta 4 backup

We used the [same six saved editions](#search-after-restoring-a-beta-4-backup) as the search test. A one-hop trace in both directions from MITRE CWE 5.1 record `CWE-20` returned 243 links across three pages. Search counts matching records. A trace counts explicit links, including multiple views within one CWE record.

| Claim source | Incoming | Outgoing |
| --- | ---: | ---: |
| OWASP Top 10 2025 | 1 | 0 |
| MITRE CWE 5.1 | 63 | 8 |
| CISA KEV | 122 | 0 |
| NVD 2002 | 49 | 0 |
| NIST CSF 2.0 and ATT&CK ICS 20.1 | 0 | 0 |

We independently enumerated the mapped bullets, XML relationships and JSON references and checked every returned byte range. Starting from one KEV entry whose only link referenced this CWE reached the same 243 links in two hops. Both queries agreed across CLI and MCP, including order and page boundaries. The test also verified separate citations for a CSF withdrawal reason and projection, matched a saved search pin and continuation from the [previous build](https://github.com/rainmana/tinybrain/pull/75), and checked that notebook file hashes stayed unchanged.

## Save and compare local dataset queries

Development build `4.0.0-beta.5.dev.3` adds [named searches and traces](REFERENCE_DATA.md#compare-a-saved-search). A save verifies the original replay pin and stores a query under its engagement in Helix. List, replay and comparison work through the CLI and read-only MCP. Save, explicit retention and guarded deletion are CLI operations. Reusing a deleted name creates a new saved ID. Optional history holds at most 20 comparison pins and counts, including the trace start status when applicable. This covers dataset queries under [#8](https://github.com/rainmana/tinybrain/issues/8). Other notebook searches still have no automatic history.

The [offline rehearsal](../../v4/scripts/rehearse-saved.py) compares each page with the independent original search or trace and checks cited byte ranges. It exercises identical IDs in separate editions, shifted offsets, a newly resolved target, a missing start, historical STIX versions and separate CSF projection evidence. It checks for unchanged notebook files after reads, rejects mismatched pins, corrupt originals and cross-engagement replay, and verifies deletion and bounded retention after reopening. The [native workflow](../../.github/workflows/v4.yml) runs it against each packaged executable.

The [Linux x64 rehearsal](../../v4/evidence/saved/4.0.0-beta.5.dev.3/linux-release.json) found two added records, one removed, one changed and two unchanged. The trace found one added edge, one removed, two changed and one unchanged. The removed record still existed in the later catalog but stopped matching the query. A second test changed only a prior STIX version and the formatting of a CSF projection. Both results kept identical primary citation digests and showed the differing secondary byte ranges.

### Replaying saved queries over publisher data

A separate offline Linux x64 check restored the [six-edition backup](#search-after-restoring-a-beta-4-backup). Both the original `CWE-20` search and one-hop trace reproduced the [previous build’s](https://github.com/rainmana/tinybrain/pull/76) pins and continued from its cursors. Substituting ATT&CK ICS 20.0 for 20.1 left all 235 matching records and 243 edges unchanged.

We then compared ICS 20.0 with 20.1 for a course of action whose modification time changed. The exact-ID search showed one changed record and ten unchanged references. The one-hop trace showed 13 changed edges because each cited the updated endpoint. No edge entered or left the walk. This distinction matters when reviewing a connected record. The count of changed edges includes changes to the evidence behind an endpoint. We verified returned record slices against both bundles and replayed the comparisons through read-only MCP after another backup and restore.

### Large comparison limits

A separate offline Linux x64 test used synthetic JSON Lines. The first trace compared one self-loop with 15,625 records containing 32 links each to the same start. It reported one changed edge and 499,999 additions. The first two pages had 200 distinct keys in order.

For the record test, three slots each held 166,666 matching records with identical IDs across slots. A fourth changed from one match to two. The comparison counted 499,998 unchanged, one changed and one added. A replacement with three matches in that fourth slot raised the total to 500,001. The comparison failed with an explicit limit error and no partial output. Both tests left notebook file hashes unchanged. Comparisons near the record limit took minutes on the shared test host while other suites ran.

## Monitor intelligence subscriptions

Development build `4.0.0-beta.5.dev.4` adds [local subscriptions](REFERENCE_DATA.md#monitor-a-source) for one source and up to eight saved searches or traces. Each accepted check records the verified edition and a local time. A change of edition replaces the last comparison summaries. Rechecking the same edition preserves those summaries without repeating the alert. The original saved queries and their optional history stay intact. The CLI manages subscriptions. Read-only MCP clients can inspect due checks and replay the last transition with both sets of citations.

The [native rehearsal](../../v4/scripts/rehearse-subscriptions.py) checks that an incompatible second query prevents the entire update. It exercises lost confirmations, stale guards, a damaged original, a source returning to an earlier edition, identical content under a new ID and a trace start disappearing and returning without any edges. The [Linux x64 receipt](../../v4/evidence/subscriptions/4.0.0-beta.5.dev.4/linux-release.json) records two added matches, one removal, one change and one unchanged match. Two relationships changed and one stayed the same. A separate eight-query test marked five queries as changed and left three unmarked. A ninth query exceeded the registration limit.

The [RSS rehearsal](../../v4/scripts/rehearse-rss.py) simulates an unreachable server, a truncated response, a changed document and a conditional 304. It checks the [result](../../v4/evidence/subscriptions/4.0.0-beta.5.dev.4/rss.json) after offline replay and restore. A separate run verified all 10,000 item citations across 100 pages in a synthetic feed. The [TAXII rehearsal](../../v4/scripts/rehearse-taxii.py) interrupts a two-page update after the first page. The [completed run](../../v4/evidence/subscriptions/4.0.0-beta.5.dev.4/taxii.json) extended the bundle from three objects to five, retained the original and revoked versions and kept the last comparison through an empty poll. Both helpers reject an attempt to count a completed cache as a fresh fetch. These checks use simulated transport. The [native workflow](../../.github/workflows/v4.yml) exercises all three rehearsals against each packaged binary.

The full debug suite exposed a stack overflow while appending a finding assessment over MCP. We reproduced it separately. Command dispatch now selects one future before polling it, keeping the shared dispatch frame off the worker stack while the operation runs. The isolated assessment, directory identity and subscription checks passed again with the default worker stack.

### Subscription replay with publisher data

An offline Linux x64 test used the [previous build](https://github.com/rainmana/tinybrain/pull/77) to save an exact-ID search and a one-hop trace on ATT&CK ICS 20.0. We restored its backup with the candidate and subscribed to both queries. Checking ICS 20.1 reproduced the [independent comparison](#replaying-saved-queries-over-publisher-data) of a course of action whose modification time changed. One record changed, ten references stayed unchanged and 13 relationships cited the edited endpoint. No relationships appeared or disappeared. We verified the returned byte ranges against both local bundles and reproduced the CLI results over read-only MCP after another restore. A retry and an unchanged check preserved the comparison. Checking 20.0 again reported the reverse transition. The original notebook files and saved results stayed unchanged.

### Subscription comparison limits

On Linux x64 a separate synthetic JSON Lines check tried a saved search with 500,001 results. Registration failed and the notebook still had no subscriptions. Starting at 499,999 matches and accepting a 500,000-match edition produced one addition, one change and 499,998 unchanged matches. A subsequent candidate with 500,001 matches failed without altering the previous status. Checks near this limit took minutes on the shared test host.

## Review retained intelligence changes

Development build `4.0.0-beta.5.dev.5` adds an [opt-in intelligence inbox](REFERENCE_DATA.md#review-intelligence-changes). A refresh commits the subscription state and one item per changed search or trace together. Each item has its own immutable query pin, pair of editions and change summary. It can outlive both the subscription and the saved query. Attributed decisions have a separate revision ID. A reviewer can cite an engagement observation by ID and verified SHA-256. The CLI manages decisions and guarded deletion of closed items. Authorized MCP clients can read the queue, inspect a review history and replay a change.

The [offline rehearsal](../../v4/scripts/rehearse-inbox.py) checks a record query, an isolated trace start and an unaffected query. The [Linux x64 receipt](../../v4/evidence/inbox/4.0.0-beta.5.dev.5/linux-release.json) records eight retained items through successive updates and reversals. One item acquired four reviews and a verified observation link before restore. The CLI and MCP reproduced its original changes after the live definitions were removed and their names reused. The test rejects stale decisions, cross-engagement reads and replay from a damaged original. A lost refresh confirmation followed by retry did not recreate a deliberately deleted item.

The [RSS rehearsal](../../v4/scripts/rehearse-rss.py) checks that an unreachable server or truncated response leaves no items, a valid change produces one and a conditional 304 preserves it. The [TAXII rehearsal](../../v4/scripts/rehearse-taxii.py) verifies an empty queue after an interrupted transfer and a reviewable revocation after resume. Both use simulated transport. [RSS result](../../v4/evidence/inbox/4.0.0-beta.5.dev.5/rss.json) · [TAXII result](../../v4/evidence/inbox/4.0.0-beta.5.dev.5/taxii.json) · [Native workflow](../../.github/workflows/v4.yml)

### Inbox replay with publisher data

A separate offline Linux x64 test created a subscription and two saved queries using the [previous build](https://github.com/rainmana/tinybrain/pull/78). After restore, the previous subscription’s guard still worked and retention stayed off. We enabled the inbox on a second subscription, then checked ATT&CK ICS 20.1 against 20.0. One course of action changed and ten references stayed the same. Thirteen relationships cited that changed endpoint. We linked a local observation, checked the reverse transition, removed both subscriptions and saved queries, and restored a new backup. The original comparisons still agreed across CLI and read-only MCP. We verified the cited slices directly against both bundles. The previous notebook’s file hashes stayed unchanged.

### Inbox boundaries and concurrent writers

A Linux x64 check alternated two synthetic editions across eight watched queries. Fourteen refreshes produced 112 distinct items in order. The test paged through all items and verified a name filter. One item accepted 32 full-size review notes with its last slot reserved for a closing decision. The open queue then held 111 items. Separately, five pairs of competing refreshes and five pairs of competing decisions each produced one successful writer. Every successful refresh published both changed queries and each reviewed item had one decision.

## Beta 5 release verification

[Beta 5](../../v4/RELEASE.md#new-in-beta-5) brings the features from [cross-dataset search](https://github.com/rainmana/tinybrain/pull/75) through the [review inbox](https://github.com/rainmana/tinybrain/pull/79) into the native ZIPs. Imports remain local. Subscriptions advance when the user explicitly refreshes them. A retained item preserves the query, both edition IDs and the review history for an independent replay.

### Restoring a Beta 4 notebook

The [Linux x64 upgrade](../../v4/evidence/linux-beta4-upgrade.json) used the published Beta 4 executable to import synthetic sources and make a backup. Beta 5 restored the backup in a separate directory, reproduced a control lookup and checked nine record citations. It followed five edges to depth three and replayed a paged trace after another restore. Beta 4 independently restored the initial backup and reproduced its original result. The source notebook and backup hashes stayed unchanged.

The [release collector](../../v4/scripts/assemble-release.py) now checks the [Beta 4 rehearsal](../../v4/scripts/rehearse-across.py) alongside the three earlier beta upgrades. It matches each result to a target, the published ZIP, the candidate ZIP and executable, and the scripts and fixtures used. An executable-only result cannot stand in for a packaged run. [Negative tests](../../v4/scripts/test-upgrade-evidence.py) cover mismatched inputs and missing checks.

### Replaying data and decisions

The Linux x64 release build reopened [25 annual NVD feeds](../../v4/evidence/nvd/4.0.0-beta.5-release.json) without reimporting them. The stored editions contained 450,194 records in 3,080,099,054 original bytes. The rehearsal verified all 25 file digests and sampled 10 records per edition through both the CLI and read-only MCP. It compared each citation, CVSS claim and numeric CWE reference to the original bytes. These totals describe a pinned notebook. The packages contain no NVD feed.

The [saved query](../../v4/evidence/saved/4.0.0-beta.5/linux-release.json), [subscription](../../v4/evidence/subscriptions/4.0.0-beta.5/linux-release.json) and [inbox](../../v4/evidence/inbox/4.0.0-beta.5/linux-release.json) rehearsals covered historical answers, retries, changed trace starts and replay after restore. The [RSS](../../v4/evidence/inbox/4.0.0-beta.5/rss.json) and [TAXII](../../v4/evidence/inbox/4.0.0-beta.5/taxii.json) tests used simulated transport. A separate offline run reproduced the ATT&CK ICS 20.0 to 20.1 results described above.

## Cite research in an inbox review

The development build after [Beta 5](https://github.com/rainmana/tinybrain/releases/tag/v4.0.0-beta.5) adds [research citations](REFERENCE_DATA.md#find-reviews-that-cite-a-research-record). Each attributed note can pin one exact research record alongside an optional observation. Helix stores an edge from the inbox item to the finding event, hypothesis review or timeline report in the same guarded write. A second citation of that record keeps both notes and one reverse lookup result.

The [Linux x64 rehearsal](../../v4/scripts/rehearse-inbox-links.py) used the published Beta 5 ZIP and a local test ZIP of the optimized development build. The [result](../../v4/evidence/inbox/4.0.0-beta.6.dev.1/research-links.json) records both ZIP digests. The test restored a notebook with a prior review and replayed its retry guard. All three research records shared an ID. It checked their digests independently, advanced each history, restored another backup and compared the CLI with read-only MCP. Damaging each cited original separately blocked verification. Deleting a closed item left the report export unchanged. Beta 5 independently restored the initial backup.

In a separate run, two reviewers competed to cite a finding at the same item revision. One review succeeded. The original review and diff remained reproducible, the reverse lookup returned one result and the original Beta 5 notebook and backup kept their file hashes.

## Find decisions to revisit after an intelligence change

The [impact lookup](REFERENCE_DATA.md#check-the-impact-of-an-inbox-change) in `4.0.0-beta.6.dev.2` compares a retained change with research cited on older items. It uses the complete record and relationship keys from the original comparison. It verifies the historical evidence and returns replay instructions for both editions of each example. The lookup creates no stored index or new associations.

The [offline test](../../v4/scripts/rehearse-inbox-impact.py) and its [Linux x64 result](../../v4/evidence/inbox/4.0.0-beta.6.dev.2/impact.json) cover four shared record changes, two edges and a trace whose starting record disappears and returns. A moved link retained its identity. Two notes citing the same finding produced one research entry. The test continued past an empty page, excluded a recreated saved query and rejected damage to either comparison or the cited research. Restored CLI and MCP results agreed and the files stayed unchanged.

Two additional offline checks used the Linux x64 build from [#81](https://github.com/rainmana/tinybrain/pull/81) to write earlier reviews. In a generated checklist, only the last four of 10,000 changed records changed again. The new lookup counted all four and replayed both sides of the first three. In the second check a synthetic reviewer cited a finding, a hypothesis and a report on a comparison of ATT&CK ICS 20.0 and 20.1. After restore we reversed the editions to repeat the change, then removed the subscription and saved queries. The lookup still found the changed record, trace start and 13 edges. We checked 16 example citations against the source files and verified the earlier finding revision after the live finding advanced.

## Find earlier reviews under other saved searches

In `4.0.0-beta.6.dev.3`, [checking other saved searches](REFERENCE_DATA.md#check-other-saved-searches) can connect a changed relationship to a previous review of one of its endpoints. Both comparisons must cite the same record in the same local snapshot. At least one must show a change to that record or its search result. The lookup uses retained comparisons and leaves the research, inbox and stored data format unchanged.

The [offline rehearsal](../../v4/scripts/rehearse-cross-query.py) and its [Linux x64 result](../../v4/evidence/inbox/4.0.0-beta.6.dev.3/cross-query.json) cover a changed mapping between two catalogs and a trace that shares four records with an older search. The test verified both citations for three examples, counted repeated references once and excluded a lookalike snapshot, simultaneous updates and pairs of indirect references. After restore, read-only MCP matched the CLI. File hashes stayed unchanged. Tampering with each of three editions and the linked evidence blocked the lookup.

Two additional Linux x64 checks used [#82](https://github.com/rainmana/tinybrain/pull/82) to write the original reviews. A second search changed only the final four of 10,000 previously changed checklist records. The lookup found all four and replayed three pairs. In a separate check, synthetic reviews cited a finding, hypothesis and report on ATT&CK ICS 20.0 and 20.1. After restore we reversed the editions and removed the saved searches and subscription. The record search found the earlier trace review and the trace found the earlier search review. Each direction returned two distinct snapshot and record pairs for the same ID. All eight citations matched the original bytes.

## Reassess earlier decisions across open inbox changes

The [reassessment queue](REFERENCE_DATA.md#reassess-earlier-decisions) in `4.0.0-beta.6.dev.4` uses both impact comparisons to group reasons by the exact research record cited. Each reason includes both item revisions, review numbers and paired replay instructions. A page scans at most eight candidate pairs. An open item with no earlier review consumes one scan. The queue uses the current inbox state and writes nothing.

The [offline test](../../v4/scripts/rehearse-reassessment.py) and its [Linux x64 receipt](../../v4/evidence/inbox/4.0.0-beta.6.dev.4/reassessment.json) cover a finding and a hypothesis with the same ID. Both had two reasons. Two citations of the same finding revision retained both review numbers in one reason. The test resumed after an empty page and after a partially scanned change closed. It rejected stale review revisions, mismatched cursors and damage to either comparison or the linked research. The restored CLI and read-only MCP results agreed. Reads preserved the file hashes.

Three additional Linux x64 checks used notebooks written by [#83](https://github.com/rainmana/tinybrain/pull/83). Seven reviews across two finding revisions and three open changes produced 21 reasons in the same order across different page sizes. Filtering to the second revision returned nine. A generated checklist matched the last four of 10,000 earlier changes and replayed three pairs. After restoring synthetic reviews of ATT&CK ICS 20.0 and 20.1, reversing the editions and deleting the saved searches and subscription, the queue returned a finding revision, hypothesis review and report with four reasons each. Four single-scan pages reproduced the combined result.

## Beta 6

[Beta 6](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.6/v4/RELEASE.md#new-in-beta-6) brings the research links, impact checks and queue together. Release assembly now checks [Beta 5 upgrade and rollback](../../v4/scripts/rehearse-inbox-links.py) against the published ZIP, candidate binary, test inputs and native target alongside the four earlier betas. The [Linux x64 rehearsal](../../v4/evidence/linux-beta5-upgrade.json) verified all three research record types and rejected damage to the original evidence. Keep a verified backup and the older executable. Beta 5 cannot display a review that contains a new research link.

Linux x64 receipts cover [same-query impact](../../v4/evidence/inbox/4.0.0-beta.6/impact.json), [cross-query impact](../../v4/evidence/inbox/4.0.0-beta.6/cross-query.json) and the [reassessment queue](../../v4/evidence/inbox/4.0.0-beta.6/reassessment.json). On notebooks written by [#84](https://github.com/rainmana/tinybrain/pull/84), Beta 6 returned the same 21 reasons across page sizes and replayed three pairs from the last four matches in a 10,000-change comparison. A restored notebook with synthetic reviews of ATT&CK ICS 20.0 and 20.1 preserved all eight checked citations after the saved searches and subscription were removed.

## Reproduce a reassessment after the queue changes

The [development build after Beta 6](REFERENCE_DATA.md#verify-the-evidence-behind-a-reassessment) can export one page for an exact finding revision, hypothesis review or saved timeline report. Each reason preserves two inbox revisions, review numbers, snapshot digests, replay pins and byte ranges. The verifier rebuilds the selected pairs from the retained history without rerunning the live queue. It can print a [verified text summary](../../v4/README.md#save-and-verify-a-reassessment-report). The JSON is an external file. Keep the evidence and a trusted copy of the digest separately.

The [offline rehearsal](../../v4/scripts/rehearse-reassessment.py) and [Linux x64 receipt](../../v4/evidence/inbox/4.0.0-beta.7.dev.1/reassessment.json) cover repeated citations, empty pages, restored MCP output, later reviews and closure. They reject incorrect byte ranges even after recalculating the digest, missing history, damaged originals and cross-engagement reuse. Additional tests check [trace starts and edges](../../v4/evidence/inbox/4.0.0-beta.7.dev.1/impact.json) and [target references in another search](../../v4/evidence/inbox/4.0.0-beta.7.dev.1/cross-query.json). The report does not assert that the selection is complete or that a conclusion should change.

The [Beta 6 upgrade check](../../v4/README.md#rehearse-the-beta-6-upgrade) starts with the published package. The Linux x64 run reproduced the original queue on a restored copy, verified the saved report after closure and restored the untouched backup with Beta 6. A separate restore with synthetic reviews of ATT&CK ICS 20.0 and 20.1 produced four reasons for one saved timeline report. All 48 cited ranges matched the original bytes, and the CLI and MCP returned identical reports.

## Record a reassessment outcome

The [CLI review](../../v4/README.md#record-a-reassessment-outcome) in `4.0.0-beta.7.dev.2` verifies a saved report and associates a conclusion with one current item at its exported revision. The decision retains the report digest and the exact research link. The research itself stays unchanged. [Checking outcomes](REFERENCE_DATA.md#record-a-reassessment-outcome) shows the original conclusion alongside the live inbox status. Several reasons for an item produce one row.

The [offline rehearsal](../../v4/scripts/rehearse-reassessment.py) and [Linux x64 receipt](../../v4/evidence/inbox/4.0.0-beta.7.dev.2/reassessment.json) cover all three conclusions, exact retries, stale revisions, a rehashed edit to a citation, later reviews and restored CLI and MCP reads. A finding and hypothesis with the same ID and sequence remained distinct. One report recorded an inconclusive review and an unchanged conclusion on different items. A later recommendation to revise the first decision left its original outcome visible.

A separate Linux x64 check used the [earlier development build](https://github.com/rainmana/tinybrain/pull/86) to create the notebook and export a report. The new build reproduced the report digest and accepted a review against that file. The old reader rejected the updated item. Restoring the untouched backup with the old executable reproduced the original queue.

A restored notebook with synthetic reviews of ATT&CK ICS 20.0 and 20.1 produced four reasons to revisit a saved timeline report. Those reasons covered two current inbox items. All 48 cited byte ranges matched the originals. Recording `inconclusive` for one item kept the other pending until the reviewer recorded `unchanged` for it. Both decisions linked back to the same timeline report after the subscription and saved searches had been removed.

## Read the inbox history across a notebook

In `4.0.0-beta.7.dev.3`, [inbox history](REFERENCE_DATA.md#read-the-inbox-history) replays retained changes, checks their linked evidence and shows the numbered reviews that match a selection. Review filters apply to one decision at a time. The item’s current status is independent of its earlier review statuses. The CLI can print a readable summary. Both the CLI and read-only MCP return page counts without notes or query terms.

The [offline rehearsal](../../v4/scripts/rehearse-reassessment.py) and [Linux x64 receipt](../../v4/evidence/inbox/4.0.0-beta.7.dev.3/reassessment.json) cover ordinary reviews, unreviewed items and all three outcomes. A search for a report digest continued through an empty page to two matching decisions. A later review by another actor did not inherit the first reviewer’s outcome. Damaged originals blocked both output formats. CLI and MCP results agreed after restore. A separate run used [#87](https://github.com/rainmana/tinybrain/pull/87) to write the decisions, then read the same history with this build.

The [checklist walkthrough](../../v4/README.md#count-reviews-across-the-notebook) counted three items, four reviews and one open investigation over two pages. In a larger Beta 6 notebook, reading one item at a time, eight at a time or changing page size mid-scan returned the same ten changes in order. All three runs counted seven reviews and three open, unreviewed items. File hashes stayed unchanged.

Another restored notebook used synthetic reviews of ATT&CK ICS 20.0 and 20.1. The CLI and MCP found both decisions by the same report digest after removal of the subscription, searches and exported file. The history preserved one unchanged and one inconclusive decision. A separate 10,000-change checklist comparison retained its counts and research revision. Neither read altered the notebook.

## Beta 7

[Beta 7](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.7/v4/RELEASE.md#new-in-beta-7) combines cited reassessment reports, revision-checked outcomes and inbox history. Release assembly checks [Beta 6 upgrade and rollback](../../v4/scripts/rehearse-reassessment.py) for each native ZIP alongside the five earlier betas. The checks bind the baseline ZIP, new executable, candidate package, native target and test inputs. The [Linux x64 rehearsal](../../v4/evidence/linux-beta6-upgrade.json) restored a Beta 6 notebook, verified the queue and decision history, rejected altered evidence and reproduced the original queue from the pre-upgrade backup. Beta 6 cannot read an inbox review that contains a reassessment outcome.

Linux x64 receipts cover [impact](../../v4/evidence/inbox/4.0.0-beta.7/impact.json), [cross-query comparison](../../v4/evidence/inbox/4.0.0-beta.7/cross-query.json) and [reports, outcomes and history](../../v4/evidence/inbox/4.0.0-beta.7/reassessment.json). In a separate restore from [#88](https://github.com/rainmana/tinybrain/pull/88), varying the page size preserved the same 21 reasons and ten history rows. A 10,000-change catalog matched the final four records. All 48 byte citations matched in a report with synthetic reviews of ATT&CK ICS 20.0 and 20.1. One MCP request exceeded the test client's 30-second timeout during concurrent builds and acceptance tests. After compilation finished, the same scenario completed the request in 15.76 seconds with the original timeout. This timing depends on workload and hardware.

## Replaying citations across a report

In `4.0.0-beta.8.dev.1`, [report generation and verification](../../v4/README.md#save-and-verify-a-reassessment-report) collect byte ranges for each distinct inbox item in one comparison after identifying the overlaps. The comparison still checks the retained originals, snapshot identities and full change counts. It renders only the requested changes and the trace start. A request holds up to eight pairs of three examples. Nothing is cached between requests.

The [cross-query rehearsal](../../v4/evidence/inbox/4.0.0-beta.8.dev.1/cross-query.json) checks 24 ranges against single-change replays. The examples skip different changes in the two searches. The [impact rehearsal](../../v4/evidence/inbox/4.0.0-beta.8.dev.1/impact.json) distinguishes a trace start from its first edge even when both have the same replay pin. The [reassessment rehearsal](../../v4/evidence/inbox/4.0.0-beta.8.dev.1/reassessment.json) covers altered evidence, closure, recorded outcomes and restored history.

A separate offline Linux x64 comparison used the tagged Beta 7 executable and a local optimized build on the same disposable notebooks. The report JSON matched byte for byte across 21 review pairs and two revisions. For the two larger cases below, the report, verification JSON, text and outcome views also matched exactly. All 48 byte ranges in the ATT&CK report matched the two originals.

| Report | Source file opens in Beta 7 | Source file opens in this build | Median time in Beta 7 | Median time in this build |
| --- | ---: | ---: | ---: | ---: |
| Synthetic catalog with 10,000 earlier changes and four matches at the end | 28 | 12 | 5.51 s | 2.35 s |
| Synthetic reviews of ATT&CK ICS 20.0 and 20.1 with four reasons across two queries | 48 | 32 | 12.14 s | 8.81 s |

The counts come from tracing opens of the original files by their SHA-256 names during one CLI export. Timings use three additional untraced exports per executable in alternating order. Other tests ran concurrently, so timings can vary. Large selections still need to parse the originals when finding overlaps.

## Finding search and historical verification

In `4.0.0-beta.8.dev.2`, [finding search](../../v4/README.md#find-and-verify-a-decision) checks the opening and latest decision evidence for each matching finding. A passed retest remains distinct from a human closure. The cursor binds the engagement, filters and last scanned ID. A page can be empty while more IDs remain. Each page reads live state. A saved research digest binds one specific decision and can be checked with `finding verify` even after later decisions. Both operations are read-only in the CLI and MCP.

The [offline rehearsal](../../v4/scripts/rehearse-finding-search.py) and [Linux x64 receipt](../../v4/evidence/findings/4.0.0-beta.8.dev.2/search.json) cover all five lifecycle states, time boundaries and distinct engagements with the same finding ID. After closure and restore, revision 5 still verified against the earlier digest. A changed opening or latest original blocked the matching page. Unrelated findings remained searchable. A separate rehearsal restored 41 findings created with the published Beta 7 executable. With scan limits of 1, 20 and 20, CLI and MCP returned the same IDs, including the same 14 Unicode substring matches. The restored copy reproduced the digest from a Beta 7 inbox review.

This [acceptance case](product-acceptance.json) covers part of [search and retrieval](SPECIFICATION.md#search-and-retrieval). It does not search all historical notes or provide a frozen result set. The [parity guide](PARITY_STATUS.md) lists the remaining work. Run `python3 docs/v4/tools/validate_audit.py --product-status` at the repository root to check current links to test scripts and evidence without updating the phase-zero receipt.

## Searching an engagement and verifying a handoff

The [development build after Beta 7](../../v4/README.md#search-an-engagement-and-verify-a-handoff) adds `research search` and `research verify` in the CLI and `search_research` and `verify_research` in read-only MCP. A search scans up to 20 IDs in one engagement across findings, hypotheses, timeline reports and inline observations. Each result has a reference to one immutable record. Later decisions can change live results while earlier references remain verifiable. Actor labels are self-reported. The search does not establish that an opinion is correct.

The [Linux x64 result](../../v4/evidence/research/4.0.0-beta.8.dev.3/search.json) and [offline rehearsal](../../v4/scripts/rehearse-research-search.py) check distinct records with the same ID in four categories. A human disputed a model proposal. After another model review, the second review still verified. A saved report reproduced its original selection after a timeline withdrawal. The test independently recomputed the four digests, rejected swapped references and a cursor from another engagement, checked restored MCP reads and rejected three altered originals without returning partial pages.

A separate offline check used the published Beta 7 executable to create 11 findings, 10 hypotheses, 4 reports and 16 observations. After backup and restore, CLI and MCP returned the same 41 records with scan sizes of 11, 10, 4 and 16 and again with 20, 1 and 20. All 41 references verified. Actor and literal text filters agreed and file hashes stayed unchanged. The [reviewer exercise](LOCAL_MODEL_REVIEW.md#hand-off-a-disputed-conclusion-after-scoring) uses synthetic records to illustrate how to check an opinion against the original files.

## Comparing a saved research search

In `4.0.0-beta.8.dev.4`, [saving a search](../../v4/README.md#save-a-research-search-and-compare-reviews) captures the complete ordered selection of research references and its filters in one engagement. Lookups and joins use record kind and ID together. The saved ID binds the original selection, engagement, name, filters and capture metadata. Repeating the request preserves it. A new baseline needs a new name.

The [rehearsal](../../v4/scripts/rehearse-research-search.py) and [Linux x64 result](../../v4/evidence/research/4.0.0-beta.8.dev.4/search.json) cover matching IDs in four record types. A query spanning 23 observations found its only hit after an empty first page. After a handoff, four initial matches became six. Two changed, two stayed the same and two were added. A separate human-only search lost a match when a model reviewed the same hypothesis. Both earlier and current references remained available for verification. A saved query with no initial matches detected its first result.

The CLI and read-only MCP returned the same comparisons after backup and restore. The test rejected stale pagination, mismatched saved IDs, a partial save and damage to evidence behind a changed or removed result. The test uses synthetic records in one trusted OS account. It does not verify shared access grants, authenticate actors or certify the underlying conclusions.

## Comparing two exact decisions

The [comparison guide](../../v4/README.md#compare-two-decisions-side-by-side) uses a fixed claim and two reports. Both reviewers cite the same decisions, yet only one treats the PDF as contradicting the claim. A third review moves from contradiction to uncertainty while retaining the same citation directions as the second. The CLI can print a side-by-side Markdown table or return JSON. Read-only MCP accepts the earlier and later references from a changed match.

The [offline rehearsal](../../v4/scripts/rehearse-research-search.py) for `4.0.0-beta.8.dev.5` checks exact finding events and hypothesis reviews against history and against [restored MCP results](../../v4/evidence/research/4.0.0-beta.8.dev.5/search.json). It keeps separate revisions and distinct findings that cite the same original. A reviewer reverses one citation while remaining uncertain. A later review leaves the earlier comparison reproducible. A mismatched digest or a damaged original on either side stops the comparison.

These checks cover the records and original bytes in one engagement. Names and roles are self-reported. The result cannot authenticate reviewers or decide which interpretation is correct.

## Checking a decision against a source edition

The [source citation guide](../../v4/README.md#cite-a-source-for-a-decision) connects a hypothesis review to one record in a build register. A citation belongs to the engagement and links to the selected review or finding event and the imported original. Retrying the same statement returns the existing ID. A different author, relationship or explanation produces a separate citation. The original decision and its digest stay intact.

The [offline rehearsal](../../v4/scripts/rehearse-research-search.py) checks a catalog containing three records. One changes, one moves within the file and one disappears from the next edition. It also pauses a JSONL import after 512 records and resumes before citing the last record. It checks that two interpretations of that record survive a restore. In a STIX bundle, removing a previous version changes the comparison even though the current object keeps the same digest and marking references. [Linux x64 receipt](../../v4/evidence/research/4.0.0-beta.8.dev.6/search.json)

Lists omit private explanations. A detailed check returns the attributed note and replays the exact decision and source originals. The test compares restored MCP results to the CLI and rejects a different namespace, mismatched digests and damage even outside a cited byte range. A caller chooses the comparison snapshot explicitly. The result describes evidence changes and leaves the interpretation to the reviewer.

## Finding decisions affected by a source update

The [reverse lookup](../../v4/README.md#find-decisions-affected-by-a-source-update) starts from a cited edition and follows its incoming citation edges. It compares each cited record with the same ID in a second, explicitly chosen edition. Each result shows all the decisions linked to one changed or missing record. A finding and a hypothesis with the same ID and revision stay separate. A group marks opposing interpretations only when the same decision has both supporting and contradicting citations for that record.

The [offline rehearsal](../../v4/scripts/rehearse-research-search.py) checks five citations across three records. One record moves without changing, one changes and one disappears. Two distinct decisions are affected. A second example preserves STIX markings and detects a change in version history. The [Linux x64 result](../../v4/evidence/research/4.0.0-beta.8.dev.7/search.json) covers restored MCP pages and rejected continuations when the citation set changes.

Every page verifies both editions and the exact decisions behind all citations, including unchanged records. A damaged original on another page invalidates the result. The comparison ID binds the engagement, both editions, the citation IDs and the changes. The read leaves private notes out of the result and makes no changes to decisions or the inbox.

## Recalling an agent handoff

In `4.0.0-beta.8.dev.8`, a [native context snapshot](../../v4/README.md#resume-work-in-another-ai-client) produces a receipt for the exact engagement, session and resolved capture. Recall checks the original task states, observation bytes and selected research references under one read lock. If a task, finding or hypothesis advances, the response separates its current revision from the capture. The [v4 skill](../../v4/skills/using-tinybrain-v4/SKILL.md) describes when to repeat the check.

The [offline rehearsal](../../v4/scripts/rehearse-handoff.py) terminates the writer after capture, compares MCP structured results, MCP text and CLI output, and replays the receipt after restore. A connected reader sees an opposing review on a later call and compares the two exact decisions. The [Linux result](../../v4/evidence/linux-beta7-upgrade.json) also covers failed checks for the wrong notebook, session or receipt and missing or altered originals on both sides of a revision.

The same rehearsal [upgrades a Beta 7 snapshot](../../v4/README.md#rehearse-the-beta-7-upgrade), compares its fields and retry result, and checks rollback with the published binary.
The [optional Linux client test](../../v4/scripts/rehearse-client-handoff.py) uses the Python MCP SDK as the writer and Codex in an isolated profile as the reader. The [client receipt](../../v4/evidence/research/4.0.0-beta.8.dev.8/clients.json) records versions, script, skill and executable hashes. The test drives the Codex app server directly with Internet sockets blocked.

The receipt establishes continuity from a trusted capture. A caller can still select incomplete evidence, provide inaccurate notes or omit a check. The protocol test cannot establish model behavior or enforcement by any particular client.

## Checking evidence before a client turn

The [optional client helper](../../v4/README.md#require-fresh-evidence-before-a-turn) uses the same `4.0.0-beta.8.dev.8` executable as the handoff rehearsal. It runs a fresh local recall with a separately pinned digest. Only counts and fixed guidance go into the hook response. The check sends no prompt to TinyBrain.

The [one-request rehearsal](../../v4/scripts/rehearse-turn-recall.py) verifies that a synthetic client receives its input only after a successful recall. The [Linux result](../../v4/evidence/research/4.0.0-beta.8.dev.8/turn-recall.json) covers changed task and finding revisions, a replacement receipt, a corrupted original, a different notebook and successful recall after restore. File hashes check that reads preserve the notebook.

The [offline Codex test](../../v4/scripts/rehearse-codex-turns.py) checks the synchronous hook outcome on six synthetic submissions. The [Linux client result](../../v4/evidence/research/4.0.0-beta.8.dev.8/codex-turns.json) records the client version, helper, executable and scenario hashes. Missing receipts, a swapped notebook and a missing helper blocked the turn. Verification succeeded after restoration and on a new thread after restart. A separate hook blocked inference on every submission. These tests cover client behavior when the hook runs. They cannot establish whether a model consults evidence or whether other clients honor hooks.

## Upgrading full-text search and replaying the Helix diagnostic

In `4.0.0-beta.8.dev.9`, the [Helix patch](../../v4/patches/helix-embedded.patch) selects Tantivy 0.27.0. The search cache and compactor now obtain the candidate file set from `IndexMeta::list_segment_files` and retain both index-level metadata files. The lockfile contains one `lru` version, 0.18.5. The [audit command](../../v4/scripts/audit-dependencies.py) rejected the preceding lockfile for [RUSTSEC-2026-0253](https://rustsec.org/advisories/RUSTSEC-2026-0253.html) with unsoundness warnings set to fail the audit. The [new receipt](../../v4/evidence/rustsec.json) records zero vulnerability and unsoundness matches at the same advisory database revision. Release assembly also rejects a receipt that reports either.

Updating `object_store` to 0.14.3 and [SlateDB's Figment dependency](../../v4/patches/slatedb-local-worker.patch) to 0.11.0 removed `humantime` and `unsafe-libyaml`. The [maintenance list](SECURITY_ROADMAP.md#maintenance-backlog) tracks the three remaining unmaintained packages. The audit covers locked packages and skips registry yank checks.

The [search rehearsal](../../v4/scripts/rehearse-search-upgrade.py) creates an index with the published Beta 7 executable. Separate CLI and MCP readers compare five queries on the old index and on a restored working copy. The test checks original bytes and digests, appends a third record, checks search after restart and another restore, and tests rollback from the preserved backup. The [Linux receipt](../../v4/evidence/linux-search-upgrade.json) binds the baseline ZIP, candidate executable and test sources. Native package checks also require the matching candidate ZIP digest. The fixture covers the tested text queries and does not establish compatibility for every possible index.

The [formatting replay](HELIX_CAPABILITY_VALIDATION.md#formatting-replay) preserves the original probe and both original result sets. The formatted source matches the pinned formatter's output byte for byte. Across ten new processes, the upstream build and the patched build reproduced the earlier graph, filter, text, vector, rollback and read-only assertions. Each deliberate exit returned 17. Tracing detected no Internet socket creation or connect attempts. The fresh patched result records the exact [product lockfile](../../v4/Cargo.lock) and [engine trees](../../v4/scripts/engine_sources.py).

## Beta 8 release checks

The [release workflow](../../.github/workflows/v4.yml) runs the [per-turn recall rehearsal](../../v4/scripts/rehearse-turn-recall.py) with the executable and helper extracted from each native ZIP. [Assembly](../../v4/scripts/assemble-release.py) checks the target, ZIP, executable, helper and test sources against that result before adding the package to `SHA256SUMS`. A missing check or a [local executable result](../../v4/evidence/research/4.0.0-beta.8/turn-recall.json) cannot satisfy the package check. These synthetic runs cover client dispatch under one trusted OS account. They make no inference requests.

On Linux and macOS the [README test](../../v4/scripts/test-readme.py) runs the [two-review example](../../README.md#new-in-beta-8) from the guides. It checks that the PDF citation changes sides and the web citation keeps the same stance. The [Beta 7 search upgrade](../../v4/evidence/linux-search-upgrade.json), [patched Helix diagnostic](../../v4/evidence/engine/formatted/helix-probe-runs.json) and [dependency audit](../../v4/evidence/rustsec.json) record the Beta 8 build inputs and results.

## Delayed sync and paired search on Beta 8

The [Beta 8 release](https://github.com/rainmana/tinybrain/releases/tag/v4.0.0-beta.8) contains six native ZIPs from [the tagged workflow](https://github.com/rainmana/tinybrain/actions/runs/52695635535). The following measurements use the public Linux x64 ZIP from `261607a` and the [published checksums](../../v4/tests/fixtures/v4.0.0-beta.8-SHA256SUMS). The [drivers and test procedure](RELEASE_READINESS.md#reproduce-the-linux-recovery-and-search-checks) came after the release. The shared [MCP test client](../../v4/scripts/mcp_test_client.py) now rejects an unexpected nonzero exit after a valid reply. The intentional stop tests still require abrupt termination.

### What survives an interrupted batch?

The [delayed sync result](../../v4/evidence/storage/4.0.0-beta.8/slow-storage.json) records four acknowledged originals and two independent interruptions of the same four-record batch. When the writer stopped at a write-ahead log directory sync, the reader saw the four earlier records. Retry created all four pending records. At a compacted table directory sync the reader saw eight records. Retry created none. Each copy accepted one further write and restored all nine searchable originals. Both outcomes are valid for a batch without a reply. Inspect before retrying. A running kernel retained the filesystem cache through both interruptions.

### How much did the notebook grow?

Each run wrote a fresh notebook using batches of up to 32 observations. Each observation contained 256 synthetic bytes. The [1,000-record run](../../v4/evidence/storage/4.0.0-beta.8/search-benchmark.json) used 32 requests and the [10,000-record run](../../v4/evidence/storage/4.0.0-beta.8/search-10000.json) used 313. To repeat the latter, change `--records` to `10000` and save the output separately. Both runs checked every restored original and the complete file inventory. SST compression was off.

| Originals | Write time | Backup size | Payload files | Backup time | Restore time | Peak child RSS |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000 | 10.29 s | 10.01 MiB | 626 | 1.33 s | 1.67 s | 240.6 MiB |
| 10,000 | 129.82 s | 142.77 MiB | 5,682 | 6.36 s | 6.16 s | 386.4 MiB |

The larger notebook stored 2.44 MiB of original bytes. The backup included 100.59 MiB in compacted tables and 24.38 MiB in the write-ahead log. The inventory counts all retained tables. Measure active tables, checkpoint retention and compaction at the next size before setting a capacity limit. The two runs cannot predict when a particular notebook will reach the 50,000-file backup limit.

### How much did starting a process cost?

Each cell gives p50 / p95 / p99 in milliseconds over 100 paired single-hit searches on a restored copy. The second column includes launching and initializing the server. The third measures the request within that same interval. The last uses a server that already answered one warmup query.

| Originals | Launch through first reply | First request alone | Reused server request |
| ---: | ---: | ---: | ---: |
| 1,000 | 164.4 / 241.8 / 296.7 | 55.6 / 90.0 / 131.9 | 54.5 / 94.1 / 174.4 |
| 10,000 | 189.1 / 278.2 / 313.0 | 82.4 / 118.2 / 135.6 | 78.4 / 102.6 / 144.0 |

The benchmark ran once per size on a shared Linux x64 host using OverlayFS, a four-CPU quota and a 16 GiB memory limit. It retained the OS cache and used one request at a time. The results describe this workload. Latency budgets, cold disk reads, concurrent clients, physical slow media and [power-loss recovery](RELEASE_READINESS.md#disposable-power-loss-trial) still need separate measurements.

## Compression and retained tables after Beta 8

Development build `4.0.0-beta.9.dev.1` selects Zstandard for new engine tables and write-ahead logs. [Set `TINYBRAIN_SST_COMPRESSION=none`](../../v4/README.md#measure-backup-storage-and-try-compression) before starting a writer to use Beta 8’s default. The notebook schema, backup format, 512 KiB compaction target, checkpoint lifetimes and cleanup settings are unchanged.

The [Beta 8 upgrade rehearsal](../../v4/evidence/linux-beta8-upgrade.json) used the published Linux x64 ZIP and a local optimized build. With the setting unset, all engine tables and WAL files together used 35,806 bytes after appending a repetitive 262,144-byte observation to the restored Beta 8 notebook. The next writer used `none`. The test found that entire second observation in a table file. Both versions restored separate copies of the mixed backup, checked original bytes and search results, and left the restored files unchanged. Beta 8 also restored its pre-upgrade backup.

The [uncompressed](../../v4/evidence/storage/4.0.0-beta.9.dev.1/slow-none.json) and [compressed](../../v4/evidence/storage/4.0.0-beta.9.dev.1/slow-zstd.json) Linux interruption tests gave the same outcomes. Four acknowledged records survived both process stops. The pending batch of four was absent after the stop during WAL directory sync and fully present after the stop during compacted table directory sync. Each retry and subsequent write produced the expected nine originals after restore. Neither exercise cuts power to the storage device.

### What changed at 10,000 observations?

The [paired storage exercise](RELEASE_READINESS.md#compare-compression-and-table-retention) ran once per row in the order shown on a shared Linux x64 host with OverlayFS, a four-CPU quota and a 16 GiB memory limit. Each fresh notebook received 313 MCP requests of up to 32 records. Each original was 256 bytes, for 2.44 MiB in total. The padded corpus matches the [Beta 8 run](#delayed-sync-and-paired-search-on-beta-8). The second corpus replaces most spaces with twelve synthetic hexadecimal identifiers per note, increasing the number of indexed terms. Within each pair the program and original bytes matched by SHA-256. All four runs recovered every original, its metadata and digest with the live directory offline.

| Corpus and raw result | Verified backup | Payload files | Writes | Backup | Restore | Peak child RSS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Padded, none](../../v4/evidence/storage/4.0.0-beta.9.dev.1/padded-none.json) | 141.04 MiB | 5,681 | 137.87 s | 12.06 s | 8.02 s | 320.2 MiB |
| [Padded, Zstandard](../../v4/evidence/storage/4.0.0-beta.9.dev.1/padded-zstd.json) | 37.22 MiB | 5,636 | 148.72 s | 10.80 s | 7.84 s | 342.4 MiB |
| [Identifiers, none](../../v4/evidence/storage/4.0.0-beta.9.dev.1/identifiers-none.json) | 235.26 MiB | 5,745 | 178.02 s | 10.17 s | 9.32 s | 388.4 MiB |
| [Identifiers, Zstandard](../../v4/evidence/storage/4.0.0-beta.9.dev.1/identifiers-zstd.json) | 109.29 MiB | 5,677 | 185.68 s | 8.09 s | 7.76 s | 374.7 MiB |

The backups were 73.6% and 53.5% smaller with Zstandard. The file counts fell by only 45 and 68. The 50,000-file limit and the 16 MiB backup manifest limit still apply. Compaction timing can change the inventory even with identical inputs. These measurements cover inline observations. A notebook dominated by original files or imported attachments can see much smaller savings.

### Which tables did the latest manifest reference?

The [decoder](../../v4/examples/active_tables.rs) inspected a restored copy after the timing and memory measurements. Each table column shows file count and MiB. Checkpoint-only tables appear in at least one directly referenced checkpoint manifest and are absent from the active set. The other tables can include compaction output in progress. The three groups add up to the verified `compacted` component before rounding. WAL and engine manifest bytes appear separately. The full backup also includes search, compaction metadata and the backup manifest.

| Corpus and setting | Active | Checkpoint only | Other | WAL | Engine manifests |
| --- | ---: | ---: | ---: | ---: | ---: |
| Padded, none | 46 / 19.68 | 721 / 76.65 | 7 / 2.50 | 24.38 MiB | 13.22 MiB |
| Padded, Zstandard | 26 / 3.89 | 695 / 13.45 | 5 / 0.42 | 3.83 MiB | 10.94 MiB |
| Identifiers, none | 74 / 34.08 | 766 / 131.05 | 8 / 4.12 | 38.31 MiB | 20.19 MiB |
| Identifiers, Zstandard | 50 / 15.39 | 711 / 56.43 | 5 / 2.04 | 13.16 MiB | 14.84 MiB |

All four write phases finished in under five minutes. These snapshots include recent history. Measure again across checkpoint expiry and garbage collection during a longer paced run before setting capacity targets. Never remove individual engine files from these results.

### What did reads cost?

Each cell gives p50 / p95 / p99 in milliseconds for 100 single-hit searches after reading all restored originals. The two readers alternated which went first for each term. The reused process had one warmup query. The fresh interval includes launch and initialization. The OS cache stayed live. The readers returned the same expected note for every pair and the restored file hashes were unchanged after the reads and inventory.

| Corpus and setting | Launch through first reply | Reused server request |
| --- | ---: | ---: |
| Padded, none | 208.3 / 284.9 / 373.3 | 86.9 / 113.5 / 154.1 |
| Padded, Zstandard | 260.0 / 379.0 / 416.3 | 110.5 / 177.3 / 270.8 |
| Identifiers, none | 253.9 / 359.3 / 424.2 | 123.6 / 176.0 / 214.1 |
| Identifiers, Zstandard | 325.1 / 438.2 / 491.6 | 161.2 / 235.5 / 431.7 |

Both compressed runs wrote and searched more slowly. Peak memory moved in different directions. The largest single child process peak excludes the decoder and cannot establish the memory needed by simultaneous scans. Recheck on representative hardware and workloads before setting performance budgets.

## Backup capacity and compaction at 100,000 notes

On the [same development build](#compression-and-retained-tables-after-beta-8), one growing notebook reached 100,000 synthetic observations. The restored copy reproduced **all 100,000 originals** in 3,125 batched reads. Each observation had the expected ID, source, bytes and digest. At every milestone, 100 fresh and 100 reused MCP searches found the expected notes. The [run log](../../v4/evidence/storage/4.0.0-beta.9.dev.1/capacity-100000.jsonl) includes all write and search timings. [Repeat the checks](RELEASE_READINESS.md#measure-a-growing-notebook-at-100000-records) on a disposable notebook.

### How much room was left?

| Observations | Backup MiB | Payload files | Files left | Manifest bytes left | Backup / restore seconds |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 10,000 | 37.69 | 5,630 | 44,370 | 16,072,507 | 6.4 / 5.6 |
| 25,000 | 111.94 | 10,610 | 39,390 | 15,426,301 | 14.4 / 11.3 |
| 50,000 | 196.24 | 13,933 | 36,067 | 14,982,914 | 17.9 / 15.0 |
| 75,000 | 203.97 | 13,267 | 36,733 | 15,050,330 | 15.9 / 12.3 |
| 100,000 | 196.67 | 11,268 | 38,732 | 15,280,725 | 19.1 / 15.2 |
| 100,256 after idle | 68.12 | 6,572 | 43,428 | 15,870,801 | 8.0 / 5.1 |

The tightest file and manifest margins came at 50,000 notes. The largest backup by bytes came at 75,000. A single final measurement would miss both. These are sampled values. The notebook held 24.41 MiB of original content at 100,000 notes. Long paths, individual attachment files, richer text and different write schedules can change which limit matters first.

The separate [backup boundary test](../../v4/evidence/storage/4.0.0-beta.9.dev.1/backup-limits.json) exercised the v1 format with one searchable original and 49,922 empty filler files. At **50,000 payload files and 16,777,216 manifest bytes** together, backup, verification, restore, original retrieval and search passed. The test then exceeded just the manifest limit by one byte, then just the file limit by one file. Backup, verification and restore rejected both cases. The failed copies left no published destination or staging directory.

### How much of the backup was active?

Each table cell gives file count / MiB. The active set comes from the latest manifest. Checkpoint-only tables are absent from that set and referenced by at least one direct checkpoint. Other tables can include ongoing work. The duplicate column counts extra byte-identical files **within** the first three columns. Each copy may still be referenced. Never delete individual engine files.

| Observations | Active | Checkpoint only | Other | Duplicate copies |
| ---: | ---: | ---: | ---: | ---: |
| 10,000 | 26 / 3.89 | 695 / 13.45 | 5 / 0.82 | 5 / 0.82 |
| 25,000 | 47 / 9.70 | 1,771 / 39.31 | 30 / 11.02 | 17 / 5.04 |
| 50,000 | 61 / 19.51 | 1,944 / 55.27 | 1,335 / 36.76 | 15 / 5.12 |
| 75,000 | 75 / 29.37 | 1,836 / 55.35 | 593 / 31.71 | 16 / 6.51 |
| 100,000 | 88 / 38.78 | 1,228 / 65.90 | 805 / 21.68 | 14 / 6.19 |
| 100,256 after idle | 96 / 38.88 | 8 / 0.11 | 0 / 0 | 0 / 0 |

After the 100,000-note writer closed, the live notebook had no writer for 960 seconds, including time spent checking the backup. Eight more batches then added 256 notes in 4.3 seconds. The next backup was **65.4% smaller**. Of the 2,121 table files at 100,000 notes, 2,033 disappeared and 16 new files appeared. The number of directly referenced checkpoints fell from 166 to two. The engine managed all cleanup. This measures the combined effect of time and further writes. Closing a notebook for 16 minutes does not guarantee the same reduction.

The remaining 6,572 files included 3,228 full-text index files and 3,177 write-ahead log files. Those logs took only 0.10 MiB. Check both limits with `verify-backup --storage` even when the backup looks small.

### What happened when workers changed?

The [job trace](../../v4/evidence/storage/4.0.0-beta.9.dev.1/compaction-jobs.json) follows the same output table ID for a single job from saved progress through a later running claim to finished output. The archive contained all 16,166 consecutive metadata versions. Of 1,043 jobs, 944 appeared under one running worker ID. Across 51 jobs, all 233 observed saved tables reached finished worker output. The latest records at 25,000 and 75,000 each showed one pending job. At 100,000 and after the last eight batches, none were pending.

One merge appeared under **807 distinct running worker IDs**. For 333 consecutive workers, the first visible set of output table IDs remained identical. The finished output included all 40 saved tables. Inspecting only the 100,000-note backup would have shown just 136 workers for that job. A change of worker can follow a clean shutdown. These observations cannot reveal progress inside a table, total writes to disk or the cost of repeating work. The engine can also omit terminal transitions. The next comparison should measure time spent reopening and repeating partial work against the file cost of smaller output tables.

### What did the writes and searches cost?

Each interval used one writable MCP process and requests of up to 32 notes. Write timing excludes the pauses for backup and restore. Each search pair used the same term with alternating order. The reused process had one warmup query. OS caches stayed live.

| Interval ending at | Write requests | Store seconds | Store p50 / p95 / max ms | Reused search p50 / p95 ms |
| ---: | ---: | ---: | ---: | ---: |
| 10,000 | 313 | 131.9 | 410 / 613 / 1,024 | 110 / 272 |
| 25,000 | 469 | 353.3 | 692 / 1,269 / 2,403 | 164 / 302 |
| 50,000 | 782 | 742.0 | 864 / 1,494 / 10,976 | 134 / 231 |
| 75,000 | 782 | 850.9 | 1,058 / 1,776 / 10,737 | 117 / 188 |
| 100,000 | 782 | 1,320.8 | 1,652 / 2,565 / 10,991 | 97 / 160 |

The final 25,000 writes took 55% longer than the preceding 25,000. The trace does not isolate a cause. Reading back all originals took 720.5 seconds. The other restores checked 100 evenly spaced originals. Each restore matched every payload hash against the manifest and offline source. Reading, searching and decoding left the restored files unchanged.

This was one shared Linux x64 host with a four-CPU quota, a 16 GiB memory limit and overlay storage. Internet sockets were denied. The corpus used padded 256-byte notes and Zstandard. Short tool builds and checks shared the host. A separate observer started during the first write interval and copied new compaction metadata about every four seconds. At each stop the [decoder](../../v4/examples/compaction_jobs.rs) reported the same record count and byte total as the verified backup. From 25,000 onward the ordered record hashes also matched the backup manifests. A separate copy of the 100,000-note payload was made during verification. The [optional observer](../../v4/scripts/trace-compactions.py) packages the collection procedure for repeat runs. Both diagnostics add I/O. Allow for machine and scheduling differences before setting latency or capacity budgets.

## Resumed merges and sustained writes after Beta 8

In the [100,000-note exercise](#backup-capacity-and-compaction-at-100000-notes), one merge ran under 807 worker IDs. The last worker kept the tables that earlier workers finished. The trace left two questions open. How much input did those workers read again? How much time does a writer spend on maintenance during a burst?

### Starting at the saved key

SlateDB opened each input at the start of its range. The engine could read blocks from earlier tables before it moved to the last saved key. The [updated patch](../../v4/patches/slatedb-local-worker.patch) uses that key as the inclusive lower bound for both new tables and sorted runs. The key must match the last row on disk and fall inside the original range. Otherwise the engine keeps the original range. The upper bound stays the same.

The last key can have multiple versions. Starting **after** that key could skip an older value. SlateDB still uses the sequence number to skip only the versions it already wrote. A [regression test](../../v4/src/store/compaction_tests.rs) splits versions of the same key across a restart. It reads the last block of the saved table and the first block of its successor to check both values and their order.

The other restart test uses four interleaved inputs. It pauses each worker after about 1 MiB of encoded output. A counter on the block decoder measures reads before the test retrieves the final values. Twelve repeats per build produced the same counts in this in-memory exercise.

| Writer | Saved tables at start | Previous decoded bytes | New decoded bytes |
| ---: | ---: | ---: | ---: |
| 1 | 0 | 2,154,656 | 2,154,656 |
| 2 | 1 | 2,163,884 | 1,640,732 |
| 3 | 2 | 2,163,884 | 1,117,580 |
| 4 | 3 | 2,163,884 | 586,124 |
| Total | | 8,646,308 | 5,499,092 |

The last writer decoded 72.9% fewer bytes. The four writers together decoded 36.4% fewer bytes. The final manifest kept every saved table, and all 1,024 values matched. Decoder counts do not measure disk traffic. The 512 KiB output target stays the same.

### Cleanup during a burst

An initial trial combined the narrower input range with removal of a scan that only logged old write-ahead log fences. The fences protect against stale writers. The engine still retains them. Store time increased in one trial and decreased in the other. A separate system call trace showed about 9,500 file metadata checks in the log directory during a single write on the large fixture.

Each new writer starts background cleanup. Starting it on every short request can repeat scans of the same directories. In `4.0.0-beta.9.dev.2`, one [MCP session](../../v4/src/mcp.rs) keeps a timer and a count. The first observation write starts normal cleanup. The [writer](../../v4/src/store/writer.rs) defers at most three consecutive scans. The next observation writer starts cleanup if two seconds elapsed since the last scheduled pass or the previous writer reported an error.

This schedule controls when cleanup starts. It cannot guarantee that a pass finishes before close. Old files can remain longer. CLI writes, imports and other MCP mutations keep their normal schedule. Each request still takes its own engagement lock and checks the identity. A writer still runs compaction, syncs and closes before it reports success. The server retains no open writer between requests.

### Time to append 8,192 notes

The [comparison](../../v4/evidence/storage/4.0.0-beta.9.dev.2/sustained.json) used four byte-identical copies of the [100,256-note seed](../../v4/evidence/storage/4.0.0-beta.9.dev.1/capacity-100000.jsonl). Each writer added the same 256 batches of 32 padded 256-byte notes with Zstandard. The reference was the optimized Linux executable from the earlier exercise. The second round reversed the order.

| Round | Writer | Store seconds | Writer CPU seconds | Request p50 / p95 ms | Backup MiB | Payload files | Pending merges |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | dev.1 | 141.14 | 217.98 | 514 / 834 | 125.38 | 11,078 | 0 |
| 1 | dev.2 | 113.65 | 146.89 | 417 / 653 | 125.13 | 11,078 | 1 |
| 2 | dev.2 | 123.65 | 149.29 | 452 / 749 | 122.29 | 11,028 | 0 |
| 2 | dev.1 | 163.70 | 230.48 | 602 / 979 | 122.28 | 11,039 | 0 |

Store time fell 19.5% in the first pair and 24.5% in the second. Across both pairs the store loop took 22.2% less time. The writer processes used 34.0% less CPU time. CPU time includes startup and shutdown, and sums work across threads.

The candidate backed up and restored all four notebooks at 108,448 notes. Every payload hash and every appended original matched. Each restore also passed 100 sampled reads and 100 paired searches. One candidate snapshot still had a pending job. Each trial captures only the history that the engine retained at that point.

These are two pairs on a shared Linux x64 host with four CPUs of quota and 16 GiB of memory. The OS cache stayed live. The comparison measures the combined changes. It cannot predict the speed of an individual merge or guarantee the same results on other workloads. [Repeat the comparison](RELEASE_READINESS.md#compare-sustained-writes-after-compaction-restarts).

### Checking another 100,000-note notebook

We also [grew a fresh notebook](../../v4/evidence/storage/4.0.0-beta.9.dev.2/capacity-100000.jsonl) from zero using the same notes as the [earlier run](#backup-capacity-and-compaction-at-100000-notes). Every backup restored with the source offline. Every payload hash matched. At 100,000 notes the reader checked every original byte for byte. At the other stops it sampled 100 originals. Each restore passed 100 paired searches.

| Notes | Backup MiB | Payload files | Compaction records | Pending jobs |
| ---: | ---: | ---: | ---: | ---: |
| 10,000 | 35.04 | 4,776 | 978 | 0 |
| 25,000 | 81.32 | 7,208 | 1,646 | 0 |
| 50,000 | 132.56 | 9,803 | 1,921 | 0 |
| 75,000 | 173.46 | 15,646 | 6,047 | 0 |
| 100,000 | 170.60 | 11,076 | 1,253 | 0 |
| 100,256 | 68.52 | 6,574 | 26 | 0 |

The largest snapshot used 31.3% of the file limit, up from 27.9% in the earlier run. File counts can fall even as the notebook grows. After 100,000 notes the writer stayed closed for 1,043 seconds during verification. Eight more writes then added 256 notes. The engine reclaimed older files. Both elapsed time and new writes matter. The Linux host shared CPU and disk with builds and acceptance tests, and the growth test ran at lower scheduling priority. Use the paired trials above to compare write times.

The [trace](../../v4/evidence/storage/4.0.0-beta.9.dev.2/compaction-jobs.json) captured 14,871 consecutive metadata versions across 1,043 jobs. All 166 saved output tables appeared under a later worker and in finished output. We saw no failed jobs. Two merges still spanned 431 and 403 running worker IDs. In the second, 355 consecutive workers started with the same visible set of saved tables. The trace cannot show work inside an unfinished table. Measuring that work would help decide whether smaller output tables justify the extra files.

## How much work do unfinished tables repeat?

The [previous trace](#checking-another-100000-note-notebook) showed long stretches where the saved table IDs stayed the same. That can happen when a worker closes before the next table finishes. To count repeated work directly, we [stopped a merge at known points](../../v4/examples/compaction_replay.rs).

### Repeated encoding in one range

Four interleaved inputs held 1,024 unique values of 2 KiB each. For each output target an uninterrupted merge returned 2,126,848 bytes of uncompressed data blocks. We then stopped three successive workers at the same byte budget and let a fourth finish. The [results](../../v4/evidence/storage/4.0.0-beta.9.dev.2/compaction-replay.json) count a block as repeated whenever the encoder returned the exact same bytes again.

| Target | Repeated bytes at 192 KiB per stop | At 384 KiB | At 640 KiB | Final tables |
| ---: | ---: | ---: | ---: | ---: |
| 512 KiB | 585,714 | 1,177,659 | 386,322 | 5 |
| 256 KiB | 585,714 | 386,322 | 380,091 | 9 |
| 128 KiB | 186,930 | 380,091 | 367,629 | 16 |

With a 384 KiB budget, the 512 KiB target saved no tables at the three stops. The 256 KiB target saved one per session and cut repeated bytes by 67.2%. At 192 KiB neither target saved a table. At 640 KiB both saved progress and the difference fell to 1.6%. Smaller tables help most when the change lets a worker finish a table before it stops.

Every trial kept all saved tables, produced the same set of blocks as its uninterrupted control and returned all 1,024 original values after reopening. The count excludes one blocked call per stop, metadata and checksums. This in-memory experiment isolates repeated encoding. It does not measure physical writes or predict how often the same budgets occur in a real notebook.

### Appending 8,192 notes with Zstandard

An [isolated build](../../v4/scripts/build-table-writers) produced three writers from the same source. Only the compaction target varied. The [driver](../../v4/scripts/benchmark-table-sizes.py) rotated the order over three rounds so each writer ran first, second and third. Each trial started with a fresh copy of the same aged seed for its workload. One MCP process added 256 batches of 32 notes.

- The [large notebook](../../v4/evidence/storage/4.0.0-beta.9.dev.2/table-sizes-large.json) started with [100,256 padded notes](../../v4/evidence/storage/4.0.0-beta.9.dev.2/capacity-100000.jsonl) written at 512 KiB. Its existing tables carried over into each trial.
- The [second notebook](../../v4/evidence/storage/4.0.0-beta.9.dev.2/table-sizes-identifiers.json) started with [32 notes](../../v4/evidence/storage/4.0.0-beta.9.dev.2/table-seed-identifiers.jsonl). Each note used the same 256 bytes with twelve more distinct words in place of padding. Both the starting size and content changed. Compare targets within a row group.

Store times appear in round order. The other columns show means across the three trials. CPU time includes writer startup and shutdown. The engine stores its own manifests in the notebook. Their combined size contributes to the backup, separate from the single backup manifest subject to the 16 MiB limit.

| Seed | Target KiB | Store seconds by round | CPU seconds | Active tables | Engine manifests MiB | Backup MiB | Payload files |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Large | 512 | 113.56 / 92.62 / 95.26 | 171.67 | 99.3 | 31.87 | 131.10 | 11,309 |
| Large | 256 | 157.63 / 123.21 / 78.01 | 171.64 | 114.0 | 32.66 | 133.46 | 11,235 |
| Large | 128 | 90.42 / 95.95 / 85.74 | 121.73 | 147.0 | 35.97 | 137.12 | 11,232 |
| Identifiers | 512 | 83.23 / 79.83 / 83.61 | 99.02 | 42.0 | 10.67 | 79.97 | 4,568 |
| Identifiers | 256 | 81.95 / 79.97 / 84.71 | 96.98 | 64.0 | 14.19 | 79.66 | 4,574 |
| Identifiers | 128 | 88.49 / 82.16 / 84.52 | 96.74 | 114.3 | 21.77 | 87.18 | 4,677 |

On the large seed, 128 KiB cut mean store time by 9.7% and writer CPU time by 29.1% relative to 512 KiB. It won two of three rounds on elapsed time and all three on CPU time. Backups grew 4.6%. The busiest merge visible in each 128 KiB snapshot had 34 to 56 workers, compared with 94 to 115 at 512 KiB. The 256 KiB target took 19.0% longer on average, with wide variation.

On the identifier workload, 128 KiB took 3.4% longer and backups grew 9.0%. Active table data stayed near 12.6 MiB. Engine manifests more than doubled as the active table count grew. The third 512 KiB snapshot had one pending job and an unusually large backup. At 256 KiB the mean times were nearly identical to 512 KiB, with a third more space used by engine manifests.

The regular release build backed up and restored all 18 notebooks. Every payload hash matched. Each restore reproduced all 8,192 additions, 100 sampled originals and 100 paired searches. No retained job showed a failure. Five snapshots had pending work. The largest payload count was 11,329 and the largest backup manifest used 1,504,304 bytes. These snapshots report only the history the engine kept. Linux x64 had a four-CPU quota and 16 GiB memory limit. OS caches stayed live. Internet sockets were denied. Three trials per setting on a shared host cannot establish a latency guarantee.

### Growing two fresh notebooks to 100,000 notes

The large append trials left most of the existing notebook intact. To measure the cost of smaller tables throughout the notebook, we started from zero and wrote the same padded notes at [128 KiB](../../v4/evidence/storage/4.0.0-beta.9.dev.2/table-growth-128.jsonl) and then [512 KiB](../../v4/evidence/storage/4.0.0-beta.9.dev.2/table-growth-512.jsonl). Each writer also handled its own backups and reads. Both restored every original byte for byte at 100,000 notes. Each of the six restores per run matched every payload hash and passed 100 paired searches.

| Notes | Backup MiB at 512 / 128 KiB | Payload files at 512 / 128 KiB | Active tables at 512 / 128 KiB |
| ---: | ---: | ---: | ---: |
| 10,000 | 39.27 / 40.39 | 5,658 / 5,664 | 26 / 46 |
| 25,000 | 126.77 / 141.91 | 14,375 / 14,146 | 39 / 97 |
| 50,000 | 254.96 / 299.18 | 16,872 / 19,089 | 57 / 167 |
| 75,000 | 330.04 / 390.25 | 21,672 / 23,450 | 86 / 244 |
| 100,000 | 332.64 / 519.99 | 18,495 / 29,602 | 96 / 310 |
| 100,256 | 80.05 / 70.62 | 9,659 / 6,813 | 104 / 306 |

The 128 KiB run spent 1,610.0 seconds writing through 100,000 notes, 6.5% more than the 1,511.6 seconds at 512 KiB. The backup at 100,000 notes grew 56.3%. Active tables occupied about 39 MiB in both notebooks. Most of the additional space came from retained engine manifests (202.14 vs 126.25 MiB), all table files including old versions (227.97 vs 158.73 MiB) and compaction records (53.59 vs 11.25 MiB).

Both runs paused writes for 960 seconds during verification and then added eight batches. The next backup at 128 KiB was smaller. It included 32 compaction records against 3,097 at 512 KiB. The engine can retire different amounts of history on different passes. Size while writing and size after cleanup can lead to different conclusions.

The [128 KiB trace](../../v4/evidence/storage/4.0.0-beta.9.dev.2/table-jobs-128.json) captured 12,609 consecutive records. The busiest merge spanned 168 worker IDs, with at most 32 consecutive workers starting with the same visible set of outputs. The [512 KiB trace](../../v4/evidence/storage/4.0.0-beta.9.dev.2/table-jobs-512.json) captured 15,398 consecutive records. Its busiest merge spanned 325 workers, with a stretch of 241 identical starts. The traces followed all 833 and 335 saved tables respectively into finished output. Neither showed a failed job or a pending job at the end. Worker counts do not measure repeated bytes.

**Decision. Keep 512 KiB as the default.** Smaller tables saved work at some stopping points and reduced CPU time on the large existing notebook. The gains did not carry over to growing a fresh notebook. The extra metadata and files consumed backup capacity during active writes. Each growth test ran once on a shared Linux host. Scheduling, cleanup and the observer's own I/O can affect both timing and storage. The next experiment should test a smaller first table only when a merge repeatedly closes without saving progress. [Repeat the experiments](RELEASE_READINESS.md#measure-repeated-work-inside-a-compaction).

## Recovering an interrupted original file save

On Linux x64, an exact retry of a 1,200,000-byte acquisition on `4.0.0-beta.9.dev.2` failed when strace returned `ENOSPC` for writes to `originals-v1/.incoming`. The committed original was intact. On `4.0.0-beta.9.dev.3` the same retry returned the original receipt with `created: false` and made no staging writes. A failed first save also cleans up an empty original directory when the parent sync or stage creation fails, so a schema 1 notebook remains readable by older backup tools.

The [offline Linux test](../../v4/scripts/test-original-publication.py) ran against the optimized development executable with Zstandard. It measured a peak of 37,228 KiB for the largest child process while saving a 128 MiB file, retrying from stdin, verifying and retrieving the file. That peak includes startup and the engine. It is one measurement on a synthetic input. The following [12 trials](../../v4/evidence/storage/4.0.0-beta.9.dev.3/original-publication.json) used a 135,424-byte input that ends partway through the third copy buffer.

| Failure point | Disk full, stdin | Process killed, file |
| --- | --- | --- |
| Notebook directory sync | Clean | — |
| Temporary file creation | Clean | — |
| Temporary file write | Clean | — |
| Temporary file sync | Clean | Staged |
| Rename | Clean | — |
| Originals directory sync | Orphan | Orphan |
| Write-ahead log directory sync | Orphan | Orphan |
| Receipt output | Committed | Committed |

Inspection preceded every retry. An unacknowledged log write can also be visible after interruption. The test accepts either complete state at that boundary. Backup refused staged files and orphans. With temporary file creation blocked, a retry with a known checksum recovered each published orphan and an exact retry without a checksum recovered each committed receipt. The test also rejected a corrupted orphan and conflicting input. Every trial restored two separate acquisitions from one verified file with the live notebook offline.

[Repeat the package checks](RELEASE_READINESS.md#reproduce-the-linux-recovery-and-search-checks) on the candidate. The fault injection leaves the OS running. Physical power loss, migration between storage providers and restoration under distinct access grants remain separate work.
