# HelixDB capability validation

Audit date: November 28, 2026 (America/Boise). Target: **HelixDB v3.7.0**, commit `5be60bdaa13ea8890ae35b65a0780ec8cce80dc8`, Linux x86_64. The source-built Rust embedded SDK is a viable candidate. It is **not yet eligible for distribution under this project's zero-telemetry requirement**.

## Source and SDK reality

The [release](https://github.com/HelixDB/helix-db/releases/tag/v3.7.0), [pinned source](https://github.com/HelixDB/helix-db/tree/5be60bdaa13ea8890ae35b65a0780ec8cce80dc8) and [current embedded documentation](https://docs.helix-db.com/database/helix-db/start-here/local-development/embedded-database) were inspected. Source and official page hashes are recorded in `evidence/repository-pins.json`, `evidence/helix-release.json` and `evidence/official-pages.json`.

This version uses a SlateDB-based engine with native graph operations, Tantivy text indexing and vector indexes. It must not be implemented from older LMDB/HQL examples. Rust SDK `sdks/rust` declares package `helix-db` version 3.0.0 and has an `embedded` feature that includes the `db` crate. The published crates.io 3.0.0 package inspected during this audit lacks that feature; the live official documentation instead specifies a source-tag dependency. The SDK README in the source tag is stale relative to the live embedded guide. Pin an exact reviewed source revision and lockfile rather than relying on the package's version string alone.

The source repository selects Rust **1.97.1**. The diagnostic compiled with `rustc 1.97.1 (8bab26f4f 2026-07-14)` and the repository lockfile. Cargo fetched build dependencies during setup; application runtime checks were separately network-denied. This is not an offline reproducible-build or cross-platform certification. Current Go embedded bindings inspected in the official SDK return `ErrNativeBindingsUnavailable`; they are not an alternate verified embedded implementation.

Actual Rust APIs used: `Client::open(HelixDbSource::Disk { root, database })`, `Client::open_reader`, `Client::close`, typed `QueryRequest::read/write`, DSL graph/filter/index operations and `Client::cypher`. The root directory must exist before opening. Tinybrain initialization must create it with restrictive permissions. The standalone server exposes `/v2/query`, `/v2/cypher`, `/v2/sql`, `/healthz`, `/readyz` and diagnostics; its presence does not make embedded calls HTTP calls.

## Executed diagnostics

The fixture has two contrasting Observation nodes, an Artifact node and a `DERIVED_FROM` edge with an asserted property. Original text is literal synthetic evidence; vectors are deliberately hand-authored numeric fixtures, not model embeddings. No user data was accessed.

| ID | Actual operation and assertions | Outcome and limits |
|---|---|---|
| HP-01 | Build source SDK and run upstream `embedded_client_query_executes_against_in_memory_db` test. | Passed one selected test; 59 filtered out. Establishes embedded query linkage, not all upstream tests. |
| HP-02 | Open disk database, write three nodes and one edge, create equality/text/vector indexes, poll operation completion; Cypher graph read checks exact text/artifact key; filter count is exactly one. | Passed. Demonstrates native graph, filter and index APIs on this engine. Does not benchmark planner index selection or large graphs. |
| HP-03 | FTS `alpha` returns only `obs-a`; nonexistent token returns no hits. Cosine query `[1,0,0]` returns `obs-a`, `[0,1,0]` returns `obs-b`. | Passed on actual persisted nodes, with contrasting results. No semantic-language claim or ANN quality claim. |
| HP-04 | Invalid batch tries to change an edge property and mutate reserved `$label`; assert error and original property unchanged. Read-only handle rejects a write; forbidden node count stays zero. | Passed. Proves this rejected batch has no effect and this read-only handle refuses mutation. It does not establish rollback under every mid-commit/storage fault or authorization isolation. |
| HP-05 | Close process, launch a separate process against the same disk tree, repeat exact graph/filter/text/vector assertions. | Passed. Persistent data and indexes survive graceful close/restart. |
| HP-06 | Separate create run calls `std::process::exit(17)` after acknowledged writes/index completion/assertions, without `Client::close` or Rust destructors; a new process repeats assertions. | Exit 17 as intended; recovery passed. This is abrupt-process recovery after completed operations, not random kill-point, kernel crash or power-loss durability. |
| HP-07 | Close database, copy complete tree to a fresh path, compare every copied file hash before opening, repeat graph/search assertions on restored path. | Passed. Establishes a quiesced directory-copy mechanism for this fixture. No Tinybrain CAS, production backup command, hot snapshot, encryption or concurrent backup test exists yet. |
| HP-08 | Every engine run executed under seccomp denial of non-Unix socket creation and observed with `strace -f -e trace=network`. A separate IPv4-socket attempt proves denial is active. | All engine assertions passed; no Internet socket or `connect` attempts observed. Unix socketpairs used by Tokio are allowed. This is a runtime diagnostic with telemetry disabled, not proof telemetry code is absent. |

Receipts: [helix-probe-runs.json](evidence/helix-probe-runs.json), [create](evidence/helix-create.log), [restart](evidence/helix-restart.log), [abrupt exit](evidence/helix-crash.log), [recovery](evidence/helix-recovery.log), [copied-store restore](evidence/helix-restore.log), [copy hashes](evidence/helix-copy-hashes.json), [upstream test build](evidence/helix-build.log), [probe build](evidence/helix-probe-build.log), [network denial control](evidence/helix-network-denial-check.log). All five network traces are stored alongside those logs. Binary and probe SHA-256 values are in the run manifest.

## Reproduction

Use a disposable checkout at the exact engine commit, install its pinned toolchain and retain its Cargo.lock. From this Tinybrain repository root, copy `docs/v4/probes/helix_phase_zero.rs` to the Helix checkout's `sdks/rust/examples/helix_phase_zero.rs`. Set `HELIX_CHECKOUT` to that checkout. Commands below are diagnostic setup, not Tinybrain installation instructions:

```sh
HELIX_TELEMETRY_LEVEL=off DO_NOT_TRACK=1 cargo test \
  --manifest-path "$HELIX_CHECKOUT/Cargo.toml" --locked -p helix-db \
  --features embedded --lib embedded_client_query_executes_against_in_memory_db
HELIX_TELEMETRY_LEVEL=off DO_NOT_TRACK=1 cargo build \
  --manifest-path "$HELIX_CHECKOUT/Cargo.toml" --locked -p helix-db \
  --features embedded --example helix_phase_zero
python3 docs/v4/tools/run_helix_probe.py \
  --binary "$HELIX_CHECKOUT/target/debug/examples/helix_phase_zero"
```

Run Cargo from the Helix checkout or explicitly select its pinned toolchain; a manifest path alone does not select the working-directory toolchain. Linux runner requires Python 3, `strace` and `libseccomp`; it creates and retains new temporary directories and rewrites diagnostic receipts. Runtime environment opt-outs here prevent diagnostic traffic. They are expressly insufficient for v4's release requirement. The probe source is diagnostic code, not speculative v4 scaffolding.

## Supported in source versus still unverified

| Concern | Evidence / status | Required follow-up |
|---|---|---|
| Embedded disk storage | SDK APIs and diagnostics above; **Verified only for the specified fixture/target**. | Build telemetry-free variant and rerun; validate production initialization, limits and platforms. |
| Transactions | Native write batches; invalid-batch no-effect probe passed; source transactional storage. | Verify isolation, durable acknowledgment, cancellation/unknown outcomes, constraint failures and injected storage faults. |
| Writer ownership / concurrent readers | Source writer fencing and read-only refresh semantics. | One writer owner; test two processes and stale-reader visibility. Do not claim concurrent independent writers or instant reader freshness. |
| Query mechanisms | Typed DSL/operation-tree JSON and Cypher exercised. SQL and HTTP endpoints inspected. | SQL/HTTP are **Implemented but unverified** here; only expose required safe application queries. |
| Equality/text/vector indexes | Creation/completion and queries exercised. | Rebuild/cancel/delete index, tenant predicates, malformed dimensions, scale, generation swaps and corruption tests. |
| Schema migrations | Dynamic graph properties/index APIs exist; no Tinybrain schema runner. | **Missing** application migrations with durable manifest and compatibility checks. |
| Backup / restore | Complete closed-tree copy succeeds for fixture. | **Missing** product backup manifest/CAS integration; hot backup **Uninvestigated**. |
| Encryption at rest | No verified native capability established. | **Uninvestigated**; use evaluated OS facilities and explicitly state what remains exposed. |
| Platforms / packaging | Actual Linux x86_64 source build only. | macOS/Windows, ARM, release binary, installer and license/SBOM **Uninvestigated**. |
| Profile B private server | Source HTTP router and SDK support remote requests. Router alone has no demonstrated auth/TLS enforcement. | **Blocked for release** pending actual configured target and gateway/server authentication/TLS/schema tests. |
| Profile C cloud | Official cloud path is optional and account-backed. | **Blocked for verification**: no configured target; no account created, upload or fallback attempted. |

## Absolute release blockers

`crates/db/Cargo.toml:14` unconditionally depends on `helix-metrics`. `crates/db/src/lib.rs:2973` starts embedded query telemetry; `QueryTelemetry::Disabled` and environment settings are runtime suppression. The metrics crate contains identity/event transport and the endpoint `https://telemetry.helix-db.com/v1/events`. No supported build feature in the inspected tree removes that dependency. The selected release itself adds telemetry attribution/query counting. A compliant release needs a reviewed exclusion/removal patch or an upstream equivalent; dependency/source/binary checks must establish absence, not just silence.

`LICENSE` and SDK package metadata say Apache-2.0; `crates/metrics/Cargo.toml:7` says AGPL-3.0. Resolve the exact-tree license conflict before selecting a distributable dependency. No conclusion about the license of every engine file is inferred from that single crate declaration.

## Foundry reality

Inspected [Helix Foundry source](https://github.com/HelixDB/helix-foundry/tree/750f616a1b4ef53c918438bed1980b2987c51cc5). `local/README.md:203` and `backend/local/integration.go:62` explicitly support local MCP discovery, connectors, documents, ontology, loading, graph reads and Ask, while **API sources and cloud administration are unavailable locally**. Local MCP is documented at `http://localhost:8081/mcp`; actual token/audience contracts must be tested, not guessed from the URL. Hosted event-source endpoints are not a local fallback.

The local compose stack includes application/API components, ontology agent, SeaweedFS, MySQL, Helix and sample connector infrastructure; it is an independent optional service, not a Tinybrain dependency. Source documents automatic model-provider selection from available API environment variables before local-provider alternatives, so this audit did not start it. `local/README.md:14,155–159` describes site analytics through Databuddy and bundled Helix telemetry; `local/compose.yaml:293` defaults Helix telemetry to `basic`. An off switch does not satisfy the user's no-dormant-telemetry requirement for a bundled package.

No Foundry server or real connector was run. Candidate route is a supported document/file or connector ingestion path, followed by ontology and graph validation. A generic provenance-preserving graph import, incremental synchronization, read-only analytical token, round-trip export and conflict recovery remain **unverified**. Do not write its internal tables or advertise local API event sources. Any external user-managed integration must disclose its independent behavior; no telemetry-bearing stack will be distributed by this proposal.
