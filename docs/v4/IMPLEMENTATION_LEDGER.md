# Persistent implementation ledger

The [v4 release milestone](https://github.com/rainmana/tinybrain/milestone/1) tracks the remaining work against the original scope. The next priorities are [read-only legacy migration](https://github.com/rainmana/tinybrain/issues/3) and [schema upgrades and recovery](https://github.com/rainmana/tinybrain/issues/4). Record each implementation result here and link its build and acceptance evidence from the corresponding issue.

## Development on `v4/development`

The owner authorized continued local implementation and a new remote v4 branch. The Rust implementation lives in [the v4 directory](../../v4/README.md). It uses embedded Rust Helix v3.7.0 with a compile-time exclusion for its query telemetry. The source preparation script checks upstream commit `5be60bdaa13ea8890ae35b65a0780ec8cce80dc8` and patched Git tree `a7c7e3b97d5797686fcddb48d52bf6cb03533839`. A clean second preparation produced the same tree. The application version is `4.0.0-dev.1`.

The [native Actions workflow](../../.github/workflows/v4.yml) builds the real release binary on Linux, macOS and Windows runners for both x64 and ARM64. Each job checks the host triple and pinned Helix tree, then runs the evidence, stdio MCP, isolation and restore fixture. Successful jobs upload a target-specific ZIP, its checksum and the build and test record. The [Actions runs](https://github.com/rainmana/tinybrain/actions/workflows/v4.yml) identify which targets passed at each commit. Linux CI also traces the network-denied test processes. Windows uses owner-and-SYSTEM NTFS permissions, a no-delete-share directory handle and a process-lifetime lock keyed by file identity. macOS uses advisory directory locks and exclusive rename. A trusted local parent is required.

### Legacy migration inventory

The native `migration inspect` command implements the SQLite dry-run inventory for S12 and part of AT-MIGRATION. The bundled SQLite reader inspects a private copy of a closed legacy file. HelixDB continues to store v4 engagement data. The command compares the 16 ordinary v3 tables and their required column shapes against the embedded [Go schema](../../internal/database/schema.sql). It reports source hashes, counts, additional schema objects, missing parent references and cross-session relationships. Source access requires a standalone database. Unknown layouts, PocketBase collection databases and SQLite sidecars produce explicit errors.

The [acceptance fixture](../../v4/scripts/test-local.py) inspects a [database created through the v3 Go executable](../../v4/tests/fixtures/baf594f-v3.sqlite.gz) with two sessions, two notes and one cross-session relationship. The producing binary matches the SHA-256 in the [legacy probe](evidence/legacy-probe.json) at `baf594f`. The fixture also checks an extended schema with 1,002 memory entries, a missing session and a missing relationship endpoint, repeatable output, WAL refusal and preservation of the original files. Follow-up work includes PocketBase fixtures, record mapping, resumable writes to Helix and independent verification of the destination. [Usage](../../v4/README.md#inspect-a-legacy-v3-sqlite-database) · [Issue #3](https://github.com/rainmana/tinybrain/issues/3)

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
