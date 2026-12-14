# Tinybrain 4.0.0-beta.1.dev.9

This development build adds [versioned templates for timeline reports](README.md#edit-and-pin-a-report-template). Start with the included [handoff](templates/handoff.json) or [evidence register](templates/evidence-register.json). Edit, export and reimport definitions through the CLI. Read-only MCP can inspect template revisions and verify the resulting reports. Reports created with a template use JSON v2. Earlier builds can read v1 reports only. Preserve a backup before upgrading.

The CLI supports [reproducible timeline reports](README.md#reproduce-a-timeline-report). Select 2–16 events at a timeline sequence. Each report pins the exact revisions, acquisition metadata, evidence hashes and calculation method. The CLI can export deterministic JSON and compare a previously saved file. The CLI and read-only MCP can list, inspect and reproduce saved reports. Report notes and source labels may contain sensitive information. Keep the receipt separately and preserve a backup containing the original files.

The CLI supports [evidence timelines](README.md#reconstruct-an-evidence-timeline). Record when an event occurred, correct or withdraw it, and compare what reviewers saw before and after a change. Each revision cites an acquired original or an exact finding decision. Read-only MCP supports timeline queries, history, comparison and citation verification. Use the CLI for edits. Earlier builds cannot display timelines. Keep a backup before upgrading.

The CLI also supports [evidence-backed hypotheses](README.md#review-a-hypothesis-across-findings). Reviewers can compare specific decisions from several findings, record disagreement and recheck the original files. Hypotheses have a separate history and never change finding status. Use the CLI for proposals. Read-only MCP supports discovery, history and verification. Appending a review through MCP requires `--allow-write`.

The CLI and MCP also support [repository and source references](README.md#pin-a-finding-to-source-lines). Use `finding locate` to pin a finding to a supplied source file, commit and line range. Use `finding source` or read-only MCP to verify and retrieve the selected bytes. Repository and symbol attribution comes from the contributor. Keep a backup before first use if you need dev.4 to read all subject and link pages.

You can also link findings to assets and versioned components. The CLI records evidence-backed links and withdrawals. Read-only MCP can discover findings and subjects, follow links and review their history. [Finding links](README.md#link-findings-to-assets-and-components) The CLI and MCP can read lifecycle and assessment histories. Assessment writes over MCP require the write option. It includes the streamed originals and portable v3 backups introduced in dev.1. Back up before the first native artifact write to retain a rollback copy for beta.1. [Native artifact guide](README.md#store-a-native-original-file)

The local notebook is for one practitioner working in a trusted local OS account. It supports the Rust CLI and stdio MCP server on Linux, macOS and Windows, on x64 and ARM64. Engagements and backups are plaintext. Shared access grants, a dashboard, remote artifact storage and threat intelligence relationships remain in development. The [CLI guide](README.md) covers supported commands and storage limits.

## New since alpha.4

Start a session in an empty engagement, create or revise a task, freeze context with the selected task revisions and evidence hashes, then resume after restart or restore. For a migrated PocketBase attachment, `memory-entry verify-file ID FIELD NAME` returns its source database, owner, length and independently recomputed SHA-256. The beta also includes the patched JSON parser described below.

## Upgrade from alpha.4

Check your platform ZIP against the release’s SHA256SUMS and run `tinybrain --version` (expected `tinybrain 4.0.0-beta.1.dev.9` for this development build). Stop writers and make a backup with your previous executable. Restore it into a **new** directory with `tinybrain --data-dir NEW_DIR restore --from BACKUP`. Point the beta CLI or MCP client at that directory, run `doctor`, and check your sessions and evidence before resuming work. The backup and original engagement remain available for rollback with the old version. Preserve any new beta work separately before rolling back. Fresh users can start with `init` and `session create`.

## Upgrade from alpha.3

Point your MCP client at the beta executable and use the same engagement path. To open a backup, first restore it to a new directory with `tinybrain --data-dir NEW_DIR restore --from BACKUP`. Both workflows use the snapshots and tasks already stored in HelixDB.

Launch `tinybrain --data-dir ENGAGEMENT_DIR mcp`. Call `list_task_progress` or `list_context_snapshots` with the original session ID. Follow `next_offset` until it is null. Use a returned record ID with the corresponding getter. The default read-only session supports all four tools. Alpha.4 supports reading imported tasks. Beta.1 can also create tasks and append progress revisions to native and imported tasks.

## Upgrade from alpha.2

Use the same closed source database and the engagement directory where you imported its sessions. A restored alpha.2 backup also works, including one containing PocketBase attachments. Set `SOURCE` and `D` to those paths.

```sh
./tinybrain migration import-context-snapshots "$SOURCE" --into "$D"
./tinybrain migration import-task-progress "$SOURCE" --into "$D"
./tinybrain --data-dir "$D" context-snapshot show "original-snapshot-id"
./tinybrain --data-dir "$D" task-progress show "original-task-id"
```

Rerun either import after an interruption. The receipt reports the records already committed, newly written and verified. For existing entries and relationships, their `show` commands now identify the original database, table and row for each assessment.

## Start with a fresh engagement or an alpha.1 import

To migrate a historical database into a fresh engagement, first run `migration import-sessions` as described in the enclosed README. An existing alpha.1 session import or its restored backup is also ready for these commands. Set `SOURCE` to the original closed database and `D` to the engagement directory.

```sh
./tinybrain migration import-entries "$SOURCE" --into "$D"
./tinybrain migration import-relationships "$SOURCE" --into "$D"
./tinybrain migration import-context-snapshots "$SOURCE" --into "$D"
./tinybrain migration import-task-progress "$SOURCE" --into "$D"
```

- **Memory entries** retain their original IDs, fields, content hashes and owning sessions. Use `memory-entry show ID` to inspect an entry.
- **PocketBase 0.22 attachments** are read from the local `storage` directory beside `data.db`. Add `--storage DIR` to `import-entries` if the storage tree was moved. Use the field and stored filename from `memory-entry show` with `memory-entry get-file ID FIELD NAME` to write the verified bytes to stdout.
- **Relationships** keep their direction and can connect different sessions. `relationship show ID` lists the original ID and owning session for each endpoint. If an entry is missing, the original reference survives and the receipt identifies how many source and target endpoints are missing.
- **Context snapshots** can be imported as soon as their sessions are present. Use `context-snapshot show ID` to read the original payload, timestamps, session ID and any stored memory summary.
- **Task progress** links each original task to its session. Use `task-progress show ID` to read the original stage, status, percentage, notes and timestamps.

Rerun the relevant import command with the same source bytes after an interruption. Use this build to read imported snapshots and tasks from a restored engagement. Assessments in other record types and file contents from collections other than memory entries still require the legacy installation. The enclosed README covers supported layouts, size limits and rollback.

## Installation requirements

| Platform | Beta build and runtime |
|---|---|
| Linux x64 and ARM64 | Built and tested on Ubuntu 24.04. The executables import glibc symbols through 2.38 and use the system `libgcc_s.so.1`. |
| macOS Intel and Apple silicon | Tested on macOS 15. The binaries use system frameworks including Security, CoreFoundation and IOKit. |
| Windows x64 and ARM64 | Tested on Windows Server 2025 x64 and Windows 11 Arm. The executable uses `VCRUNTIME140.dll`. If Windows reports it missing, install the current Visual C++ v14 Redistributable for the executable's architecture. [Microsoft downloads](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist) |

## What you can try

- Capture, list, retrieve and search observations. The CLI and MCP stdio server can return the original bytes and verify their digest. Each inline artifact supports up to 1 MiB.
- Keep attributed, revisioned annotations on an observation. MCP reads are available by default. Writes require the explicit write option.
- Back up and restore a closed engagement. The backup is plaintext. Keep a trusted copy on protected storage.

## What was checked

Each native runner executes the CLI and MCP acceptance suite on the binary extracted from its ZIP, including backup, restore and interrupted session, memory-entry, PocketBase file, relationship, context snapshot and task progress imports. Each runner opens live imports and restored backups made by the published alpha.3, then checks all four MCP tools against source records with the original database offline. This includes v1 backups from SQLite imports and v2 backups with three PocketBase attachments checked byte for byte. Each runner also extends an alpha.2 engagement and its restored backup for both legacy layouts. On release pull requests and tags, each runner also uses the published alpha.1 binary to create a session import and a v1 backup, then exercises both upgrade paths with the candidate ZIP. Linux also runs under Internet socket denial and a network syscall trace. The native targets are x64 and ARM64 for Linux (glibc), macOS and Windows (MSVC). Use trusted local storage. The release workflow produces a SHA-256 manifest for checking the downloaded ZIPs.

`build.json` identifies the source commit, target and executable digest. `sbom.cdx.json` inventories the packages Cargo compiled, including host build dependencies, the Rust standard library and the identified native libraries. `notices/index.json` maps packages to the enclosed upstream notices. The Rust library copyright document also covers its bundled dependencies. Platform-provided libraries and external build tools are outside this inventory. The macOS bindings retain upstream's Apple SDK licensing note.

`evidence/rustsec.json` records the advisory database revision, whole-lockfile results and dependency paths on Linux. This build updates `serde_json` from 1.0.151 to 1.0.157 for RUSTSEC-2026-0649, RUSTSEC-2026-0650 and RUSTSEC-2026-0659. The updated lockfile has zero vulnerability matches, five unmaintained dependencies and one unsoundness warning at the recorded database revision. Tantivy 0.26.1 uses lru 0.16.4 in its document-store reader with integer cache keys and calls get and put. The reported pop issue involves a panicking key destructor. The warning remains open in the lockfile. Upgrading this dependency through Tantivy requires testing existing search indexes. The scan skips registry yank status.
