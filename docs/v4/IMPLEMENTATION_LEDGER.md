# Persistent implementation ledger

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
