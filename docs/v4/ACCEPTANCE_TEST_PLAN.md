# Acceptance and verification plan

Status: planned v4 tests. **No v4 application feature is Verified.** Executed phase-zero diagnostics and the passing legacy suite are listed separately in [IMPLEMENTATION_LEDGER.md](IMPLEMENTATION_LEDGER.md) and [HELIX_CAPABILITY_VALIDATION.md](HELIX_CAPABILITY_VALIDATION.md). They do not satisfy the product tests below by inheritance.

## Traceability and state rules

[TEST_CONTRACTS.md](TEST_CONTRACTS.md) defines the proposed AT-family contracts. [requirements-to-tests.json](requirements-to-tests.json) maps every stable claim ID to those contracts; [test-contracts.json](test-contracts.json) is the machine-readable test catalog. Detailed per-tool contracts and original discovered schemas are in [MCP_TOOL_AUDIT.md](MCP_TOOL_AUDIT.md). Composite family cases must be split into specific executable cases as implementation proceeds, preserving parent requirement links. These are not thousands of executed tests.

Allowed implementation states are Uninvestigated, Missing, Partial, Implemented but unverified, Verified, Blocked, and Deliberately superseded with documented rationale. A real implementation starts Missing/Partial, advances to Implemented but unverified only when its behavior exists, and becomes Verified only with a passing relevant target receipt. Receipt fields: requirement IDs, test IDs, source/build/lockfile hashes, OS/architecture/tool versions, fixture hashes/licenses, exact invocation/configuration, expected and actual data, exit/result, log references, timestamp and limitations. Failed, skipped, filtered-out and blocked tests are not passes. Mocks may test local logic but cannot verify storage, client or network integration.

No operation is passing merely because it returns success or does not throw. Assertions inspect actual IDs, bytes, graph edges, counts, versions, access denials and remote effects. Inspect state after failures and process restart. Release docs only advertise behaviors with compatible receipts on the actual supported target. Explicitly approved supersessions retain original claims and rationale.

## Current security and evidence cases

[Product acceptance cases](product-acceptance.json) refine existing requirement and AT IDs without changing historical phase-zero statuses. The migration rehearsal compares the recovered graph with records read independently from the input database. Each native CI run retains a per-target JSON receipt under `recovery-rehearsal-<target>`. A passing case covers its named input and surface. Native blob ingestion, enterprise grants and full security parity require separate evidence.

## Test layers and fixtures

| Layer | Real target and representative assertions |
|---|---|
| Units / useful properties | Schema/ID/hash normalization, query parser, ontology constraints, import chunk/checkpoint state machine, path containment and cursor ordering. Property tests check round-trip preservation, idempotence and parser limits; avoid tests that merely repeat constants. |
| Helix integration | Real pinned telemetry-free embedded engine with temporary disk stores. Store/query graph, FTS/vector/filter indexes; restart and crash boundaries; invalid writes leave no committed effects; writer fencing and reader visibility are measured. |
| MCP end to end | Spawn real binary over stdio; perform initialize/notifications/discovery/tool calls/resources/prompts where advertised, cancellation and pagination. Verify resulting Helix state from a separate session/process. Validate every schema/example and namespaced alias. No diagnostics on stdout. |
| CLI acceptance | Invoke installed binary with clean data/config directories; all documented commands, exit codes, JSON/text output, missing model/account, invalid input, path permissions, offline operation and persisted effects. |
| REST / GraphQL | Actual listening instance only when enabled; route/schema validation, status/error shapes, nested authorization, pagination, request/complexity limits, token lifecycle, origin/TLS configuration and database state. |
| Browser / client / SDK | Actual bundled dashboard and selected real Codex/Claude Code/IDE clients, clean profiles and version pins. Record visible graph/artifact results and network behavior. Compile/run every shipped SDK example. Unavailable proprietary/client targets remain Blocked. |
| Dataset parsers and imports | Small lawful original fixtures for each supported publisher/version, including real identifiers and conflicting versions. Separate parser tests from complete CLI→Helix→graph import tests; assert input/accepted/rejected counts, hashes and mappings. Import twice, interrupt/resume, reject malformed records with source locations. |
| Migration | Actual supported SQLite and PocketBase schema fixtures, >1,000 records, timestamps/IDs/relationships/snapshots/tasks, orphan and unknown fields. Hash source before/after; read-only lock modes; verify every destination row/edge independently and resume without duplication. |
| Backup / recovery | Separate restored directory/process; full node/edge/revision/CAS hash comparisons, integrity failures, missing blobs, corrupt manifests, interrupted copy and migration. A copied engine fixture alone does not cover this product workflow. |
| Authorization / security | Two unrelated engagements and at least reader/writer/admin/denied principals; all interfaces, graph paths, counts, caches, exports and artifact links. Hostile parsers/rendering, token replay/revocation, path/symlink attacks and logs. See TM-01–16. |
| Network / supply chain | Deny and observe runtime networking; no Internet/DNS/connect attempts in local workflows, including invalid operations and shutdown. Audit all direct/transitive source, assets, installers and bundled binaries for telemetry. Record source/license/SBOM and release artifact identities. |
| Optional integration | Actual private Helix/Foundry/cloud/adapter instance with known version/configuration; selected destination and scope, successful data round trip, duplicate/conflict/retry/recovery/disable and read-only boundaries. A local fake server only tests transport logic. |
| Performance | Correctness-checked real application workloads; raw samples, hardware/config/corpus provenance and distribution statistics as described in the implementation plan. No inherited performance claims. |

Synthetic fixtures use `.test` names and inert artifacts. Public datasets are pinned and licensed; no unauthorized target access or untrusted malware execution. Run tests against disposable paths/targets, never the user's live legacy database. A model-free, account-free local suite must remain sufficient to verify core functionality.

## Additional cross-cutting contracts

**AT-HELIX:** Run HP-style real persistence/graph/filter/index/query checks against the exact distributed telemetry-free dependency, then inject failures during WAL acknowledgment, index generation, metadata/CAS publication, disk-full and fencing. Assert the documented commit outcome, no dangling published reference, and deterministic operation-ID reconciliation. Test graceful and abrupt process restart separately from power-loss claims.

**AT-MIGRATION:** Dry-run reports all discovered schema families/records/edges/unknowns without modifying any source. Apply to a fresh Helix destination, interrupt/resume, compare original IDs or explicit ID map, timestamps, membership, attributed judgments, graph endpoints and original bytes. Unknown schema fails with a report; missing references are explicit orphans. Never use v3's capped session exporter as the only oracle.

**AT-NET:** Instrument actual release processes and children while running init, doctor, records, graph, all local search modes, local dataset import, backup/restore, Graffy recall and disabled integrations. Assert zero unexpected Internet/DNS attempts even if denied. Deliberately set upstream telemetry environment options to enabled to prove shipped code cannot activate. Packet/syscall traces complement source/build inspection; silence alone cannot satisfy absence of dormant telemetry.

**AT-CONTRACT-EVOLUTION:** Older supported clients use schema/version negotiation and explicit aliases; incompatible requests return a typed error, never a fabricated success. Import future/unknown extension fields losslessly or refuse clearly. Regenerate API docs and run example fixtures whenever a contract changes.

## Executable phase-zero checks

`python3 docs/v4/tools/validate_audit.py` checks source/requirement/test/tool coverage, legal states, required documents, local links and receipt consistency. `build_inventory.py` and `build_audit_contracts.py` regenerate the review artifacts from the pinned docs checkout and inspected contracts. `probe_legacy.py` runs the narrowly defined v3 executable probe. `run_helix_probe.py` runs the real engine diagnostics described in its validation document. These audit utilities do not constitute a v4 implementation or release test suite.
