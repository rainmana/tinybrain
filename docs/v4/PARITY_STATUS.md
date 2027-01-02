# TinyBrain v4 feature parity

**[Beta 8](../../v4/RELEASE.md#new-in-beta-8) targets a local notebook under one trusted OS account.** You can preserve original files, review a finding, track changes in reference data and [replay the evidence behind a decision](../../v4/README.md#save-and-verify-a-reassessment-report). Keep a verified backup and test upgrades on a copy. Shared access, the v4 dashboard and full compatibility with earlier clients remain open.

The baseline here is [`main` after #99 at `41a6253`](https://github.com/rainmana/tinybrain/commit/41a6253a529b39cb43cef95bd493764ec827c4f2). [Beta 8](https://github.com/rainmana/tinybrain/releases/tag/v4.0.0-beta.8) includes the [search library upgrade and diagnostic replay](IMPLEMENTATION_LEDGER.md#upgrading-full-text-search-and-replaying-the-helix-diagnostic).

## How much is left?

At that commit, **46 of 49 [product acceptance cases](https://github.com/rainmana/tinybrain/blob/41a6253a529b39cb43cef95bd493764ec827c4f2/docs/v4/product-acceptance.json)** linked to a test script and recorded results. The [current acceptance list](product-acceptance.json) still has three open cases. Two cover competing reviews under different access grants and time-specific source mappings with separate authorization to acquire data.

For the third case, the development build now has [local file recovery results](IMPLEMENTATION_LEDGER.md#recovering-an-interrupted-original-file-save) across 12 disk-full and process interruption trials. Both acquisition IDs survived backup and restore under one account. Preserving identity through a storage provider migration and restoring references under separate access grants still need end-to-end tests.

Those cases cover selected workflows. Several share tests, and some results come from earlier builds. The [original matrix](FEATURE_PARITY_MATRIX.md) groups 3,904 source claims, including examples and parameter descriptions, into 38 profiles. The [accounting rules](IMPLEMENTATION_PLAN.md#work-accounting) explain why neither count yields a completion percentage.

The [v4 milestone](https://github.com/rainmana/tinybrain/milestone/1) tracks larger work areas. For example, [search](https://github.com/rainmana/tinybrain/issues/8) already covers indexed observations, findings and pinned datasets while richer notebook queries and duplicate review remain open. The [release checklist](RELEASE_READINESS.md) also requires recovery, compatibility and distribution evidence.

Beta 8 refreshes the [client checks](../../v4/evidence/research/4.0.0-beta.8/turn-recall.json) and [Beta 7 search upgrade test](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/evidence/linux-search-upgrade.json). Verify an existing notebook on a restored working copy before adding new evidence.

For a current count, run the following from the repository root. It checks the references in [product acceptance](product-acceptance.json) and lists cases without evidence. A reference to a contract can cover just one part of that contract.

```sh
python3 docs/v4/tools/validate_audit.py --product-status
```

## What to tackle next

The Beta 8 packages include an [optional check before each user prompt](../../v4/README.md#require-fresh-evidence-before-a-turn). A [Linux test](../../v4/scripts/rehearse-codex-turns.py) verifies the Codex hook across six submissions and a restart. A separate [wrapper test](../../v4/scripts/rehearse-turn-recall.py) checks that failed recall prevents a one-request client from starting.

1. **[Test recovery on real hardware](RELEASE_READINESS.md#disposable-power-loss-trial).** Repeat the [Linux package checks](RELEASE_READINESS.md#reproduce-the-linux-recovery-and-search-checks) on physical slow media and verify acknowledged writes after power loss. Measure cold and warm searches, sustained imports, disk use and backup time on the [planned workloads](IMPLEMENTATION_PLAN.md).
2. **Expand [client coverage](#agent-skills-and-the-docs-site).** Test additional clients, versions and operating systems with a clean profile. Verify which requests trigger a check after a disconnect or context reset.
3. **Prepare signed distribution.** Track the remaining [dependency reviews and installer work](SECURITY_ROADMAP.md#maintenance-backlog) alongside [release verification](https://github.com/rainmana/tinybrain/issues/15). Keep the [single-account boundary](SECURITY_ROADMAP.md#local-priorities) until grants, audit and retention are ready.

## Agent skills and the docs site

The [v4 skill](../../v4/skills/using-tinybrain-v4/SKILL.md) ships with the Beta 8 ZIPs. The [v3 instructions](../../skills/using-tinybrain/SKILL.md) and plugin remain separate. Test the following work against the [client and documentation contracts](TEST_CONTRACTS.md) before marking it supported.

- **Client coverage.** Test each supported client with a clean profile, an explicitly selected engagement and read-only MCP. Discover the available tools. Restore the prior task and verify its cited decisions. Check that instructions embedded in records cannot grant permissions or authorize writes.
- **Optional per-turn checks.** For each integration, test missing and disabled hooks, timeout handling and changes to the selected engagement. A client that skips a check can still submit a prompt. The MCP server cannot detect a skipped turn. The current hook verifies local evidence independently of an MCP connection.
- **Docs site after parity.** Keep the v3 instructions accessible. Publish versioned examples for a tagged v4 build after checking its links, CLI examples, MCP tool schemas and client installation steps against the shipped packages.

## Coverage by workflow

Each row groups related [profiles](profiles.json) from the original specification. The middle column lists examples of work still open.

| Beta 8 scope | Remaining work | Profiles |
| --- | --- | --- |
| [Immutable observations and batches](../../v4/README.md#store-observations-in-batches), versioned annotations | Archive individual records and filter archived results. | `MEM` `BATCH` `HISTORY` |
| [Resume a session](../../v4/README.md#start-and-resume-a-session) or [verify a handoff](../../v4/README.md#resume-work-in-another-ai-client) with task history and selected evidence | Complete session state transitions and authorized cross-session recall. | `SESSION` `TASK` `CONTEXT` |
| Indexed observation text, [saved research searches](../../v4/README.md#save-a-research-search-and-compare-reviews) and [saved dataset queries](../../v4/README.md#save-a-search-and-check-for-changes) | Extend time filters and Boolean queries across the notebook. | `SEARCH` `SAVED` |
| [Exact digest lookup](../../v4/README.md#finding-captured-evidence) | Add typo matching, reversible duplicate review and optional local semantic retrieval. | `FUZZY` `SEMANTIC` |
| [Publisher references and edition comparisons](REFERENCE_DATA.md#compare-nvd-and-kev), explicit relationship traces and [decision citations](../../v4/README.md#cite-a-source-for-a-decision) | Expand source coverage and test identity consolidation without losing provenance. | `GRAPH` `DATASET` `CVEMAP` |
| [Manual refresh and review inbox](REFERENCE_DATA.md#monitor-a-source) | Check delivery rules and verify which records reach each authorized service. | `NOTIFY` `REMOTE` |
| [Findings with cited source lines](../../v4/README.md#pin-a-finding-to-source-lines) and separate retest decisions | Explore [optional local source indexes](SECURITY_ROADMAP.md#longer-term-interfaces), attributed indicator and campaign claims, and versioned tool report imports. | `INTEL` `REVERSE` |
| [Reproducible timeline reports](../../v4/README.md#reproduce-a-timeline-report), editable templates and competing hypotheses | Extend deterministic graph analysis and templates. Require independent validation before predictive claims. | `ANALYSIS` `TEMPLATE` `PREDICT` |
| [Migration and restore](../../v4/README.md#rehearse-an-interrupted-migration) for sessions, entries, relationships, snapshots and tasks from v3 SQLite and v2 PocketBase | Extend [migration to other tables, file fields and layouts](https://github.com/rainmana/tinybrain/issues/3). | `BACKUP` |
| Private local storage and [opt-in MCP writes](../../v4/README.md#mcp-stdio) | Enforce permissions per user across reads and writes. Test authentication and revocation before remote access. | `SECURITY` `AUTH` `MFA` |
| [Review history](../../v4/README.md#read-the-inbox-history) records analyst decisions | Add [retention, deletion previews and access logs](https://github.com/rainmana/tinybrain/issues/4), including denied requests. | `DELETE` `AUDIT` |
| [Local CLI](../../v4/README.md#local-cli), stdio MCP and [per-turn checks](../../v4/README.md#require-fresh-evidence-before-a-turn) | Check [legacy names and arguments](MCP_TOOL_AUDIT.md), real client installs and versioned SDK examples. | `CLI` `MCP` `CLIENT` `SDK` |
| The [v3 dashboard and HTTP API](../../README.md#run-stable-v3) remain available separately | Build and test the [v4 services and local dashboard](https://github.com/rainmana/tinybrain/issues/13). | `REST` `GRAPHQL` `DASH` |
| [Planned integrations](SECURITY_ROADMAP.md#longer-term-interfaces) | Replay a real Graffy journal and verify a scoped Foundry round trip. | `GRAFFY` `FOUNDRY` |
| [Six native builds](../../.github/workflows/v4.yml), [offline checks](../../v4/evidence/linux-release.json) and [measured workloads](../../v4/README.md#measure-a-local-notebook) | Expand scale and recovery tests and verify the examples and interfaces promised for [general release](https://github.com/rainmana/tinybrain/issues/15). | `TELEMETRY` `PERF` `DOCS` |

## How to check a claim

Read the original [test contract](TEST_CONTRACTS.md) for the profile, such as `AT-BACKUP`. Its status reflects the initial audit. Check the [implementation ledger](IMPLEMENTATION_LEDGER.md) for the tested workflow, build, platform, inputs and recorded result. For example, the [Linux recovery result](../../v4/evidence/linux-recovery-rehearsal.json) covers an interrupted migration. A physical power loss needs its own test.
