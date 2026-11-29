# Architectural decisions for review

The [implementation ledger](IMPLEMENTATION_LEDGER.md) records work after this review, including the compile-time Helix patch.

Phase-zero status: proposal prepared; no production v4 code, schema migration, publishing or push. The user explicitly clarified that **HelixDB replaces PocketBase**. This is a replacement architecture, not a PocketBase adapter deployment.

## Fixed by the request

| ID | Decision | Consequence |
|---|---|---|
| D-01 | HelixDB is authoritative for records, graph, retrieval metadata, audit and checkpoints. | No SQLite/PocketBase/PostgreSQL fallback. Legacy databases are read-only migration inputs. Filesystem CAS may store artifact bytes with authoritative Helix references. |
| D-02 | Local-first, no mandatory accounts/models/internet; absolutely no telemetry code or dormant subsystem. | Runtime opt-out is insufficient. Remote profiles/fetch are explicit and disabled by default. |
| D-03 | Original evidence, source claims, analyst judgments and AI interpretations remain distinct. | Immutable original bytes, attributed revisions, explicit finding review; no fabricated intelligence or semantic substitutes. |
| D-04 | Published documentation is the intended contract, within the specification's security boundaries. | Keep incomplete features visible. Active surveillance/exploitation promises become explicitly scoped research/import workflows; no claim of full active-tool parity. |
| D-05 | Independent engagement isolation, least privilege, real acceptance evidence. | No global-by-default search or cleanup; no Verified labels transferred from mocks or legacy tests. |
| D-06 | Graffy remains the execution owner; its journals retain their own authority. | Tinybrain provides a versioned memory contract and source-preserving indexes, not a new graph executor. |

## Recommended design, pending architectural review

| ID | Recommendation and evidence | Alternative / decision gate |
|---|---|---|
| D-07 | Rust modular monolith. Source-pinned Helix v3.7.0 embedded SDK compiled and real disk/graph/search diagnostics ran on Linux. | Reassess only if portability, license or telemetry exclusion fails. The source SDK's embedded feature is not present in crates.io `helix-db` 3.0.0. Do not silently use the registry package. |
| D-08 | One binary with a local owner process per active database, Unix socket/Windows named pipe; Helix embedded inside owner. | Simple exclusive CLI access also supported. Multiple independent writers are unsafe because upstream fences previous writers. Validate lock/peer identity/unknown commits before freezing lifecycle. |
| D-09 | Separate Helix database and CAS for each engagement, plus Helix control data. | Shared public reference store is optional. Benchmark per-engagement dataset copies vs authorized application federation; do not promise native atomic traversal across separate stores. Default initially to selected dataset imports within the engagement. |
| D-10 | Immutable evidence CAS plus transactional Helix metadata and staged manifests. | Inline small artifacts may simplify recovery. Choose threshold from measured storage/backup behavior, not an arbitrary marketing target. No atomic filesystem+database transaction is assumed. |
| D-11 | Keep MCP, CLI, REST, GraphQL and local dashboard in the plan; share application services/contracts. | No deletion of REST/GraphQL parity is proposed. Interface scope/schema changes need explicit compatibility entries. |
| D-12 | Preserve useful legacy names through explicit adapters; correct fake/unsafe behavior. | `semantic_search` errors when unavailable; `map_to_cve` uses actual dataset references; unscoped destructive operations denied. Document incompatibilities rather than emulate fabricated outputs. |
| D-13 | Optional Foundry projection through its supported local MCP connector/document interfaces. | Local API event sources are unavailable in the inspected source. Exact adapter route remains a runtime validation gate; no internal-table writes or guessed graph file API. |
| D-14 | Offline/quiesced backup first; restore into a new directory. | Hot backup, live replication and native encryption are unproven. OS volume encryption is deployment guidance, not a new Helix capability claim. |
| D-15 | Model-free core; explicitly provisioned local embeddings as an optional derived index. | Model, tokenizer, license, runtime and supported hardware remain to be selected with meaning-based fixtures. Synthetic vector diagnostics do not choose or validate a semantic model. |

## Blocking and unresolved decisions

| ID | Observation | Required resolution / owner action |
|---|---|---|
| B-01 — release blocker | Helix `db` depends unconditionally on `helix-metrics`; runtime disabling leaves telemetry code in the dependency graph. Foundry local distribution also includes analytics. | Prepare and review a minimal source-pinned telemetry-exclusion patch/fork or an upstream compile-time exclusion, then inspect the compiled artifact/dependency graph and rerun network-denied tests. No upstream issue/message or fork publication has been sent. Do not bundle current Foundry. |
| B-02 — release blocker | Root and SDK say Apache-2.0; `crates/metrics/Cargo.toml` says AGPL-3.0. | Resolve the discrepancy with authoritative licensing evidence for the exact shipped tree, including transitive packages. This is a metadata conflict, not a conclusion that all Helix is AGPL. Removing a crate requires license review of the remaining distributed tree as well. |
| B-03 — profile gate | Linux diagnostic is successful; macOS/Windows builds and release installation have not run. Upstream toolchain is Rust 1.97.1. | Choose supported platform/architecture matrix only after real CI builds, permissions, owner lifecycle, storage and offline runtime tests. |
| B-04 — durability gate | Graceful restart, abrupt process exit and copied-store probes are narrow fixtures. | Fault-inject commit/index/CAS/migration boundaries, writer fencing and disk failure; validate durable acknowledgments and recovery before promising production durability. |
| B-05 — integration gate | No actual private Helix, cloud or Foundry target has been exercised. Standalone Helix router alone does not establish TLS/authentication. | Validate a scoped target, authentication/TLS/schema behavior, supported ingestion and complete provenance-preserving round trip. Credentials/accounts are not needed for the local implementation slices. |
| B-06 — data distribution gate | Some candidate data rights remain unresolved; software/schema licenses do not automatically license records. | Pin source versions, retain notices, review per-source/per-file terms. Do not bundle unresolved datasets. Local import metadata can record unresolved rights without presenting redistribution as authorized. |
| B-07 — migration gate | Historical PocketBase branch mixes dependencies/scripts with a SQLite MCP entry point. | Identify actual collection/schema families and obtain reproducible lawful fixtures; read-only introspection must reject unknown formats explicitly. |

The first implementation slice should make the telemetry-free embedded dependency concrete and testable. The nine required phase-zero documents present the architecture for the review required by specification §4; they do not approve their own proposals. No irreversible implementation choice is taken here. The reviewed matrix and accepted decision IDs should be recorded in the implementation ledger before full v4 development.
