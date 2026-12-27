# TinyBrain v4 feature parity

**[Beta 7](https://github.com/rainmana/tinybrain/releases/tag/v4.0.0-beta.7) supports a local notebook under one trusted OS account.** You can preserve original files, review a finding, track changes in reference data and [replay the evidence behind a decision](../../v4/README.md#save-and-verify-a-reassessment-report). Keep a verified backup and test upgrades on a copy. Shared access, the v4 dashboard and full compatibility with earlier clients remain open.

The baseline here is [`main` after #91 at `93b4e1b`](https://github.com/rainmana/tinybrain/commit/93b4e1bc17d28dda26f11c8a893418e9ab87dc82). That build adds [finding search and historical verification](IMPLEMENTATION_LEDGER.md#finding-search-and-historical-verification) and [reduces repeated reads during reassessment](IMPLEMENTATION_LEDGER.md#replaying-citations-across-a-report).

## How much is left?

At that commit, **38 of 41 [product acceptance cases](https://github.com/rainmana/tinybrain/blob/93b4e1bc17d28dda26f11c8a893418e9ab87dc82/docs/v4/product-acceptance.json)** linked to a test script and recorded results. The three broader cases still need end-to-end evidence for recovery when publishing files fails, competing reviews under different access grants, and time-specific source mappings with separate authorization to acquire data.

Those cases cover selected workflows. Several share tests, and some results come from earlier builds. The [original matrix](FEATURE_PARITY_MATRIX.md) groups 3,904 source claims, including examples and parameter descriptions, into 38 profiles. The [accounting rules](IMPLEMENTATION_PLAN.md#work-accounting) explain why neither count yields a completion percentage.

The [v4 milestone](https://github.com/rainmana/tinybrain/milestone/1) tracks larger work areas. For example, [search](https://github.com/rainmana/tinybrain/issues/8) already covers indexed observations, findings and pinned datasets while richer notebook queries and duplicate review remain open. The [release checklist](https://github.com/rainmana/tinybrain/issues/15) also requires recovery, compatibility and distribution evidence.

The [engagement search rehearsal](../../v4/evidence/research/4.0.0-beta.8.dev.3/search.json) adds one case in `4.0.0-beta.8.dev.3`, bringing the count to **39 linked cases out of 42**. It checks conflicting judgments within one account. The three broader cases remain open.

For a current count, run the following from the repository root. It checks the references in [product acceptance](product-acceptance.json) and lists cases without evidence. A reference to a contract can cover just one part of that contract.

```sh
python3 docs/v4/tools/validate_audit.py --product-status
```

## What to tackle next

The development build [searches an engagement](../../v4/README.md#search-an-engagement-and-verify-a-handoff) across findings, hypotheses, timeline reports and inline observations. Its [offline test](../../v4/scripts/rehearse-research-search.py) checks both CLI and MCP, including a human disagreement with a model proposal.

1. **Save a research search.** Keep the filters and exact references returned across all pages. Compare the reviewed set with a later search and show new, changed and missing results.
2. **Trace changes to the source.** Connect notebook results to the [source editions](REFERENCE_DATA.md#search-across-selected-snapshots) behind review decisions, and make competing reviews easier to find.
3. **Test recovery on real hardware.** Compare acknowledged writes and restored bytes after slow storage and abrupt power loss. Keep the [single-account boundary](SECURITY_ROADMAP.md#local-priorities) until grants, audit and retention are ready.

## Coverage by workflow

Each row groups related [profiles](profiles.json) from the original specification. The middle column lists examples of work still open.

| Baseline at #91 | Remaining work | Profiles |
| --- | --- | --- |
| [Immutable observations and batches](../../v4/README.md#store-observations-in-batches), versioned annotations | Archive individual records and filter archived results. | `MEM` `BATCH` `HISTORY` |
| [Resume a session](../../v4/README.md#start-and-resume-a-session) with task history and frozen snapshots | Complete session state transitions and authorized cross-session recall. | `SESSION` `TASK` `CONTEXT` |
| Indexed observation text, [finding search](../../v4/README.md#find-and-verify-a-decision) and [saved dataset queries](../../v4/README.md#save-a-search-and-check-for-changes) | Extend saved searches, time filters and Boolean queries across the notebook. | `SEARCH` `SAVED` |
| [Exact digest lookup](../../v4/README.md#finding-captured-evidence) | Add typo matching, reversible duplicate review and optional local semantic retrieval. | `FUZZY` `SEMANTIC` |
| [Publisher references and edition comparisons](REFERENCE_DATA.md#compare-nvd-and-kev), explicit relationship traces | Expand source coverage and test identity consolidation without losing provenance. | `GRAPH` `DATASET` `CVEMAP` |
| [Manual refresh and review inbox](REFERENCE_DATA.md#monitor-a-source) | Check delivery rules and verify which records reach each authorized service. | `NOTIFY` `REMOTE` |
| [Findings with cited source lines](../../v4/README.md#pin-a-finding-to-source-lines) and separate retest decisions | Add attributed indicator and campaign claims, plus versioned tool report imports. | `INTEL` `REVERSE` |
| [Reproducible timeline reports](../../v4/README.md#reproduce-a-timeline-report), editable templates and competing hypotheses | Extend deterministic graph analysis and templates. Require independent validation before predictive claims. | `ANALYSIS` `TEMPLATE` `PREDICT` |
| [Migration and restore](../../v4/README.md#rehearse-an-interrupted-migration) for sessions, entries, relationships, snapshots and tasks from v3 SQLite and v2 PocketBase | Extend [migration to other tables, file fields and layouts](https://github.com/rainmana/tinybrain/issues/3). | `BACKUP` |
| Private local storage and [opt-in MCP writes](../../v4/README.md#mcp-stdio) | Enforce permissions per user across reads and writes. Test authentication and revocation before remote access. | `SECURITY` `AUTH` `MFA` |
| [Review history](../../v4/README.md#read-the-inbox-history) records analyst decisions | Add [retention, deletion previews and access logs](https://github.com/rainmana/tinybrain/issues/4), including denied requests. | `DELETE` `AUDIT` |
| [Local CLI](../../v4/README.md#local-cli) and stdio MCP | Check [legacy names and arguments](MCP_TOOL_AUDIT.md), real client installs and versioned SDK examples. | `CLI` `MCP` `CLIENT` `SDK` |
| The [v3 dashboard and HTTP API](../../README.md#run-stable-v3) remain available separately | Build and test the [v4 services and local dashboard](https://github.com/rainmana/tinybrain/issues/13). | `REST` `GRAPHQL` `DASH` |
| [Planned integrations](SECURITY_ROADMAP.md#longer-term-interfaces) | Replay a real Graffy journal and verify a scoped Foundry round trip. | `GRAFFY` `FOUNDRY` |
| [Six native builds](../../.github/workflows/v4.yml), [offline checks](../../v4/evidence/linux-release.json) and [measured workloads](../../v4/README.md#measure-a-local-notebook) | Expand scale and recovery tests and verify the examples and interfaces promised for [general release](https://github.com/rainmana/tinybrain/issues/15). | `TELEMETRY` `PERF` `DOCS` |

## How to check a claim

Read the original [test contract](TEST_CONTRACTS.md) for the profile, such as `AT-BACKUP`. Its status reflects the initial audit. Check the [implementation ledger](IMPLEMENTATION_LEDGER.md) for the tested workflow, build, platform, inputs and recorded result. For example, the [Linux recovery result](../../v4/evidence/linux-recovery-rehearsal.json) covers an interrupted migration. A physical power loss needs its own test.
