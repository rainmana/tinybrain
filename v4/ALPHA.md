# Tinybrain 4.0.0-alpha.4.dev.5

This development build lets you start a session in a fresh notebook, add and update tasks, save a snapshot with evidence hashes and omission notes, and reopen the session after restart or restore. The terminal and MCP support session creation, discovery, lookup and resumption. Public alpha.4 engagements can add native sessions alongside their imported records. Keep a backup made with your earlier version before upgrading. [Session walkthrough](README.md#start-and-resume-a-session) · [Snapshot walkthrough](README.md#capture-a-context-snapshot)

This development build also verifies imported memory-entry attachments with `memory-entry verify-file`. The local recovery rehearsal compares all supported record types and attachment bytes after resuming an interrupted published alpha.4 import. [Attachment receipt](README.md#verify-an-imported-attachment) · [Rehearsal and scope](README.md#rehearse-an-interrupted-migration)

Alpha.4 adds read-only MCP access to records imported with alpha.3. Call `list_context_snapshots` or `list_task_progress` with the original `session_id` to discover records. Task lists accept an optional status filter, and both lists support pagination. For an individual record, call `get_context_snapshot` with the original `snapshot_id`, or `get_task_progress` with the original `task_id`. Both return the same fields and attribution as the CLI. You can use an existing alpha.3 engagement or restore its backup without repeating the import. [MCP examples](README.md#mcp-stdio)

Alpha.3 introduced legacy context snapshots and task progress into local HelixDB engagements. Both imports work with v3 SQLite and v2 PocketBase 0.22. They preserve original fields, timestamps and owning sessions. You can also read the original priority, confidence and relationship strength from an existing alpha.2 import. Keep the legacy database and its storage directory for recovery.

Extract the ZIP for your platform and run `./tinybrain --version` (PowerShell users can run `.\tinybrain.exe --version`). The expected version for this build is `4.0.0-alpha.4.dev.5`.

## Upgrade from alpha.3

Point your MCP client at the alpha.4 executable and use the same engagement path. To open a backup, first restore it to a new directory with `tinybrain --data-dir NEW_DIR restore --from BACKUP`. Both workflows use the snapshots and tasks already stored in HelixDB.

Launch `tinybrain --data-dir ENGAGEMENT_DIR mcp`. Call `list_task_progress` or `list_context_snapshots` with the original session ID. Follow `next_offset` until it is null. Use a returned record ID with the corresponding getter. The default read-only session supports all four tools. Alpha.4 supports reading imported tasks. The development build can also create tasks and append progress revisions to native and imported tasks.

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

For a fresh engagement, first run `migration import-sessions` as described in the enclosed README. An existing alpha.1 session import or its restored backup is also ready for these commands. Set `SOURCE` to the original closed database and `D` to the engagement directory.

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

| Platform | Alpha build and runtime |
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
