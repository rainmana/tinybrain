# Tinybrain v4: phase-zero review

Start with the [feature parity guide](PARITY_STATUS.md) to see what [Beta 8](../../v4/RELEASE.md#new-in-beta-8) covers and what remains across all 38 feature profiles. See the [local release candidate checklist](RELEASE_READINESS.md) for the recovery, workload, client and distribution checks.

The Rust implementation on `main` serves security engineering and intelligence work. The [security roadmap](SECURITY_ROADMAP.md) distinguishes current capabilities, demonstrated legacy behavior and planned workflows. See the [build and usage guide](../../v4/README.md) and [implementation ledger](IMPLEMENTATION_LEDGER.md) for its verified scope. The material below records the phase-zero baseline.

HelixDB replaces PocketBase and the current SQLite store. **Recommended direction: Rust modular monolith, embedded Helix, separate engagement stores, immutable evidence files and shared CLI/MCP/HTTP application services.** Graffy retains its execution runtime and canonical journals. This directory is an audit and architecture proposal, not a v4 implementation or release.

## Findings that change the design

- The published platform is substantially broader than the current Go implementation. The audit captured all 35 reachable published pages, supplemental repository material and the supplied specification; the claim ledger includes source sections, parameters and examples, not just independent feature promises.
- Legacy persistence is real, but semantic embeddings are FNV hashes, an unknown CWE produces a fabricated CVE mapping, session search/relationships do not enforce engagement isolation, and session export/import cannot preserve a full database.
- Source-built Helix v3.7.0 passed real disk graph/filter/equality-index/text/vector diagnostics, separate-process restart, abrupt-process recovery and a closed-store copy/restore fixture under observed network denial. These checks establish a candidate foundation, not a finished backup, durability or semantic-retrieval product.
- **Release blockers:** embedded Helix unconditionally includes telemetry code; its metrics crate declares AGPL-3.0 while the repository/SDK declare Apache-2.0. Runtime telemetry opt-out is insufficient. Resolve exclusion and licensing before distribution.
- Foundry local interfaces support connectors/documents/ontology/graph in source, but exclude API event sources. Its local stack includes analytics; it is neither bundled nor required by this proposal. Actual integration remains unverified.

## Required review documents

| Document | Purpose |
|---|---|
| [Legacy feature inventory](LEGACY_FEATURE_INVENTORY.md) | Complete captured source frontier, revisions and claim-index methodology. |
| [Feature parity matrix](FEATURE_PARITY_MATRIX.md) | Stable claim IDs, legacy evidence, proposed v4 behavior, dependencies, tests, compatibility and limits; no implemented v4 claims. |
| [Legacy implementation audit](LEGACY_IMPLEMENTATION_AUDIT.md) | Independent source and executable findings, including historical PocketBase archaeology. |
| [Helix capability validation](HELIX_CAPABILITY_VALIDATION.md) | Exact engine version, real probe receipts, SDK/dependency reality and unresolved capabilities. |
| [Architecture](ARCHITECTURE.md) | Runtime/storage/ontology/provenance, interfaces, datasets, Graffy and optional destination design. |
| [Threat model](THREAT_MODEL.md) | Assets, trust boundaries, threats, controls, residual risks and acceptance gates. |
| [Acceptance test plan](ACCEPTANCE_TEST_PLAN.md) | Real-target test layers and requirements-to-tests traceability. |
| [Implementation plan](IMPLEMENTATION_PLAN.md) | Vertical slices and objective exit gates. |
| [Decisions](DECISIONS.md) | Fixed constraints, recommendations for review and blockers. |

Supporting material: [MCP tool audit](MCP_TOOL_AUDIT.md), [dataset catalog](DATASET_CATALOG.md), [test contracts](TEST_CONTRACTS.md), [implementation ledger](IMPLEMENTATION_LEDGER.md), and the original [specification](SPECIFICATION.md). JSON ledgers retain full per-claim and per-tool detail.

Review begins with D-07–D-15 in the decision document: Rust/source-pinned embedded Helix, owner-process lifecycle, engagement storage boundaries and public-reference sharing, evidence commit protocol, interfaces, compatibility, Foundry route, backups and optional model selection. The first development gate is a telemetry-free, license-resolved Helix build. Cross-platform packaging, full crash/durability tests, proprietary clients, live remote integrations and actual legacy migrations remain unverified.

The work is local on `v4/phase-zero-audit`. No production application code, user database, historical branch, remote repository or deployment was changed. Specification §4 requires presenting this proposal before irreversible implementation choices; full v4 development has not begun.
