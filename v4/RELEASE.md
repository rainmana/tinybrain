# Tinybrain 4.0.0-beta.4.dev.11

This development build follows [Beta 3](https://github.com/rainmana/tinybrain/releases/tag/v4.0.0-beta.3). It adds [resumable NVD CVE and JSON Lines](README.md#import-resumable-feeds), [CISA KEV](README.md#search-a-local-cisa-kev-snapshot) and [custom catalog and list](README.md#import-custom-reference-data) imports, edition comparisons and read-only MCP queries. The source checkout includes an [offline converter for the OWASP ASVS 5.0.0 English CSV](https://github.com/rainmana/tinybrain/blob/main/docs/v4/REFERENCE_DATA.md). No datasets are bundled. The CLI and MCP server work offline. Only the separate [NVD helper](https://github.com/rainmana/tinybrain/blob/main/docs/v4/REFERENCE_DATA.md#import-annual-nvd-feeds) with `--fetch` requests annual or modified files from NIST. Use `--sync` to pin matching annual snapshots already imported by an earlier build. The `datasets lookup-nvd` command and read-only `lookup_nvd` MCP tool accept a set ID to replay a result after updates.

Imports use the same native original storage as `artifact put`. Back up before writing. Earlier releases can preserve the original bytes. Use the development build for dataset queries.

[Preview an NVD refresh](https://github.com/rainmana/tinybrain/blob/main/docs/v4/REFERENCE_DATA.md#preview-an-nvd-refresh) with `datasets preview-nvd` or `preview_nvd` in read-only MCP. The source helper can stage imports with `--preview`. Publish with `--sync --review-id ID` to require the same starting set, proposed snapshots and attribution. Existing unguarded sync commands still work.

[Check OWASP Top 10 2025 mappings](README.md#check-owasp-top-10-mappings). Import ten English Markdown pages together with `datasets import-top10`. Use `datasets lookup-top10` or read-only MCP `lookup_top10` to compare OWASP's explicit links with a selected MITRE CWE XML edition. Each result retains the source wording and citations. The optional CSV helper accepts Top 10 categories as control mapping endpoints.

[Check controls against NIST CSF 2.0](README.md#check-a-control-against-nist-csf). Import a Core JSON export with `datasets import-csf` and separately attributed claims with `datasets import-mapping`. The CLI and read-only MCP tool `lookup_mapping` verify both selected editions before resolving any IDs. The source checkout includes an offline CSV helper. The binary contains the current Core ID list for validation. Bring your own framework text and mapping files.

[Import RSS 2.0](README.md#import-an-rss-feed) with `datasets import-rss`. The CLI and read-only MCP server can compare notices across editions, filter by category or publication time and cite each item in the original XML. The source checkout includes an optional HTTPS helper with conditional requests and a review ID for offline import. Links and enclosures are never fetched automatically. Use this build to read RSS records. Earlier readers can still preserve the original file.

[Import local STIX 2.1](README.md#import-a-stix-bundle) with `datasets import-stix`. Use `--attack` for a versioned MITRE collection or supply your own namespace, edition and license. CLI and MCP searches can filter external IDs and relationship sources. Markings are retained. Only use clients authorized for the complete file. The reader does not enforce sharing policies.

The source checkout includes an [opt-in TAXII 2.1 helper](https://github.com/rainmana/tinybrain/blob/main/docs/v4/REFERENCE_DATA.md#resume-a-taxii-collection). It can resume a collection, stage later additions and check a review ID before importing a bundle. Keep the private acquisition cache separately. Native ZIPs include the offline reader. The Python helper requires the source checkout.

[Import MITRE CWE XML](README.md#check-an-id-against-a-cwe-edition) with `datasets import-cwe`. Check publisher definitions, explicit links and mapping guidance in one local edition. Add `--cwe-snapshot-id ID` to `datasets lookup-cve` or `cwe_snapshot_id` to MCP `lookup_cve` to resolve cited IDs and save the combined selection. Earlier pins retain their two-source format. No publisher catalog is included.

[Compare a CVE across NVD and KEV](README.md#compare-a-cve-across-sources) with `datasets lookup-cve` or the read-only MCP tool `lookup_cve`. Save the returned pin to replay the source selection. This read adds no stored edges and requires no migration.

## Beta 3 baseline

**Beta 3 is a local CLI and stdio MCP prerelease for one trusted OS account.** It keeps the [Beta 2](https://github.com/rainmana/tinybrain/releases/tag/v4.0.0-beta.2) engagement schema, backup formats and retention rules. The embedded HelixDB notebook runs without a database server.

Use private, encrypted storage. Engagements, backups and report exports contain plaintext. Keep a separate copy of irreplaceable originals. The MCP server starts read-only, but an attached client can send what it reads to its model provider. Connect only clients approved for the data.

[Upgrade from Beta 2](#upgrade-from-beta2) · [Upgrade from Beta 1](#upgrade-from-beta1) · [Installation requirements](#installation-requirements) · [Known warnings](#package-inventory-and-remaining-warnings)

## New in Beta 3

Use [`verify-backup PATH --storage`](README.md#measure-backup-storage-and-try-compression) to inspect backup size and check the remaining file and manifest limits. To compress newly written tables and write-ahead logs, set `TINYBRAIN_SST_COMPRESSION=zstd` for the writer. Compression is off by default. Decompression can require additional CPU time and memory. Compare on a working copy first.

When a local writer closes normally, it now saves completed tables reported during [compaction](README.md#resume-an-interrupted-write). The next writer can reuse them after checking that the job is still valid. The worker now splits large outputs at roughly 512 KiB of encoded blocks. This lets a short write save part of a merge even when it cannot finish a whole key range. Backups may contain more files. Existing files remain subject to normal garbage collection.

[Write deadlines](README.md#check-a-write-after-a-query-deadline) now include recovery advice specific to the operation. If a task edit times out, read its revision history before deciding whether to send it again. If an observation times out, verify each ID and preserve the original source and bytes for an exact retry. A separate index timeout during setup identifies when the request stopped before creating a session, task or snapshot. These diagnostics leave the engine’s wait limits unchanged.

[Storage errors](README.md#recover-from-a-storage-error) now stop local write retries. A reader can retry a temporary I/O error twice. If a write fails, check storage health and verify the notebook before retrying. The record may already be visible. Check the history before repeating a mutable change.

[Recovery after an interrupted write](README.md#resume-an-interrupted-write) now uses the exclusive notebook lock. The next local writer reschedules work that the previous compaction worker left unfinished. Active workers keep the same heartbeat interval and timeout. If a write loses its reply, retry with the same ID, source and bytes. No conversion or manual cleanup is necessary.

This build also adds [batch retrieval](README.md#read-observations-in-batches) through `observation get-batch` and the read-only MCP tool `read_artifacts`. One request returns up to 32 hash-verified inline observations in order, with a combined 1 MiB limit. Backup, restore, file checks and import checks reuse a reader for related metadata queries. Single reads keep their existing CLI and MCP interfaces.

Readers now keep managed checkpoints in memory. Looking up an original, searching or backing up a notebook leaves its engine files unchanged. The notebook lock protects snapshots until the reader closes. Use TinyBrain for all access and keep external engine maintenance tools away from live notebooks. Older binaries can still add checkpoint files. This change prevents new growth from reads and leaves existing files in place.

## Also available from Beta 2

- [Store 1–32 observations together](README.md#store-observations-in-batches) with `observation put-batch` or the write-enabled MCP tool `store_observations`. The entire request can contain 1 MiB of decoded originals. A conflict rejects the whole batch. If the reply is lost, retry with the same IDs, sources and bytes.
- [Stream a local original](README.md#store-a-native-original-file), verify its digest, reconcile files with their acquisition records and restore them from a portable v3 backup. Existing inline observations still work.
- [Track a finding](README.md#track-an-evidence-linked-finding) across remediation, retests and review. Preserve competing assessments and cite assets, components and [source locations](README.md#pin-a-finding-to-source-lines).
- [Review a hypothesis](README.md#review-a-hypothesis-across-findings) using the exact decisions that support or contradict it. [Reconstruct a timeline](README.md#reconstruct-an-evidence-timeline) before and after a correction.
- [Reproduce a report](README.md#reproduce-a-timeline-report) over 2–16 selected events. [Edit and pin a template](README.md#edit-and-pin-a-report-template) for a [handoff](templates/handoff.json) or [evidence register](templates/evidence-register.json). A template can omit facts. Keep the complete JSON and a trusted digest separately. Reports without templates retain JSON v1. A pinned template produces JSON v2 and verified plain text.

Allow extra disk space for database maintenance and verified backup copies. Storage use can fluctuate as the engine compacts data, and a new write after an interruption can pause during recovery. [Measure a disposable notebook](README.md#measure-a-local-notebook) before large imports.

## Upgrade from beta.2

Keep Beta 2 installed and follow the [working copy procedure](#restore-a-working-copy) below. No schema conversion is required. Keep compression off for the first comparison. Older readers can add checkpoint files, so keep each version on its own copy.

## Upgrade from beta.1

**Preserve the original Beta 1 notebook and its verified backup.** The first successful `artifact put` advances that copy to schema 2. Beta 1 cannot open it or restore its v3 backup. Inline `observation put` and `observation put-batch` preserve the existing schema. In the procedure below, set the old executable path to Beta 1 and confirm `4.0.0-beta.1` for that binary.

## Restore a working copy

1. Check each ZIP against the `SHA256SUMS` for that build. Extract Beta 3 separately. Run each executable with `--version` and check for `4.0.0-beta.2` (or `4.0.0-beta.1`) and `4.0.0-beta.3` respectively.
2. Stop the CLI and all MCP processes using the original directory. Choose two **unused** paths in a private parent directory. The backup and working copy must be outside the original. Allow space for both.
3. Use the original executable to create and verify the backup. Verify it with Beta 3, then restore it into the new directory. Stop on any failure.

On Linux or macOS, extract the ZIP, open its directory and adapt these paths first.

<!-- quickstart-upgrade-unix -->
```sh
(
  set -eu
  OLD="$HOME/beta2/tinybrain"
  SOURCE="$HOME/field-notes"
  BACKUP="$HOME/field-notes-before-beta3"
  COPY="$HOME/field-notes-beta3"
  "$OLD" --data-dir "$SOURCE" backup --into "$BACKUP"
  "$OLD" verify-backup "$BACKUP"
  ./tinybrain verify-backup "$BACKUP" --storage
  ./tinybrain --data-dir "$COPY" restore --from "$BACKUP"
  ./tinybrain --data-dir "$COPY" doctor
  ./tinybrain --data-dir "$COPY" session list
)
```

On Windows, use PowerShell from the extracted Beta 3 directory.

<!-- quickstart-upgrade-windows -->
```powershell
$old = "$env:USERPROFILE\beta2\tinybrain.exe"
$source = "$env:USERPROFILE\field-notes"
$backup = "$env:USERPROFILE\field-notes-before-beta3"
$copy = "$env:USERPROFILE\field-notes-beta3"
& $old --data-dir $source backup --into $backup
if ($LASTEXITCODE) { throw "Backup failed" }
& $old verify-backup $backup
if ($LASTEXITCODE) { throw "Original backup verification failed" }
.\tinybrain.exe verify-backup $backup --storage
if ($LASTEXITCODE) { throw "Restore verification failed" }
.\tinybrain.exe --data-dir $copy restore --from $backup
if ($LASTEXITCODE) { throw "Restore failed" }
.\tinybrain.exe --data-dir $copy doctor
if ($LASTEXITCODE) { throw "Notebook check failed" }
.\tinybrain.exe --data-dir $copy session list
if ($LASTEXITCODE) { throw "Session check failed" }
```

Compare the engagement ID from `doctor` with the backup receipt. Use `session resume SESSION_ID` and check a known task, snapshot and original observation. If your notebook contains native files, run `artifact reconcile` and check that `clean` is true. For a saved report, compare `report export REPORT_ID` and `report render REPORT_ID` with your original JSON and text. If you imported PocketBase files, run `memory-entry verify-file ID FIELD NAME`. Only then point your MCP client at the new executable and the restored copy. Avoid alternating between writers.

**To roll back**, stop this build. Preserve new work separately with this build and keep its matching executable. Use the previous executable to reopen the untouched original or restore the pre-upgrade backup into another unused directory. Changes made after the backup stay in the new copy. There is no automatic merge or downgrade.

For a new notebook, follow the [local CLI example](README.md#local-cli). To practice on disposable data, see the [Beta 2](README.md#rehearse-the-beta-2-upgrade) or [Beta 1](README.md#rehearse-the-beta-1-upgrade) rehearsal.

## Upgrade from alpha.4

Use the same separate-copy procedure with your alpha.4 executable as the backup writer. This build also includes the native sessions, revisioned tasks, frozen context snapshots and attachment verification added in Beta 1.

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

All six native runners exercise the CLI and MCP executable extracted from the ZIP. The workflow also runs three synthetic evidence reviews. These scripted checks test the workflow and its grading logic. They do not measure model judgment.

Each runner checks a 32-item batch with 1 MiB of decoded originals through an abrupt stop, retry and verified restore. It also stops the MCP process immediately after 32 individually acknowledged writes. It retries a stored observation, rejects changes to the source or bytes and checks that the write-ahead log stays unchanged. It independently hashes every backup file and verifies every original and full-text hit after restore. The [verification guide](README.md#verification-and-scope) explains what this covers.

Each native job exercises the root README quickstart against the published Beta 2 ZIP and the candidate ZIP. Linux and macOS also rehearse a session handoff, backup, restore and resume. Windows runs the PowerShell walkthrough.

The [Beta 2 upgrade](README.md#rehearse-the-beta-2-upgrade) starts with a backup created by the published executable. Each runner takes the source offline, verifies a native file, frozen task, annotations and a pinned report in the restored copy, checks that reads leave files unchanged and writes new data with compression enabled. It then restores the original backup with Beta 2. Separate checks cover mixed compression, simultaneous writers and paced ingestion.

Each runner checks the published Beta 1 ZIP against its pinned checksum before launching it. The upgrade test uses a native notebook and a second notebook with imported PocketBase files. It compares the live notebook and a restored copy, advances a task beyond its frozen snapshot, adds a new original and reproduces a report after a v3 restore. It checks that Beta 1 refuses the upgraded schema and restores the unchanged Beta 1 backup. Release assembly requires matching `beta1-upgrade.json` and `beta2-upgrade.json` receipts in each native Actions artifact. The receipts stay outside the release ZIP and record its hash.

The workflow exercises upgrades from alpha.2 through alpha.4 and recovery after an interrupted import. Release pull requests and tags also exercise alpha.1. Linux runs the acceptance suite with Internet socket denial and network tracing. The Windows and macOS results cover native execution without that Linux-specific control.

## Package inventory and remaining warnings

`build.json` identifies the commit, target and executable digest. `sbom.cdx.json` lists compiled packages, including host build dependencies, Rust standard library and identified native libraries. `notices/index.json` maps them to upstream notices. Platform-provided libraries and external build tools are outside the inventory. The macOS bindings retain upstream's Apple SDK licensing note.

[The RustSec receipt](evidence/rustsec.json) covers the entire lockfile at the recorded advisory database revision. Dependency versions match Beta 1, including `serde_json` 1.0.157. The scan found zero vulnerability matches, five unmaintained crates (`bincode`, `chrono`, `humantime`, `paste` and `unsafe-libyaml`) and one memory-safety warning. It skips registry yank status.

[RUSTSEC-2026-0253](https://rustsec.org/advisories/RUSTSEC-2026-0253.html) concerns `LruCache::pop` when a key destructor panics. Tantivy 0.26.1 uses `lru` 0.16.4 with integer keys and `get` and `put` in its document-store reader. The warning remains open. Moving to a fixed version through Tantivy needs compatibility tests for existing indexes.
