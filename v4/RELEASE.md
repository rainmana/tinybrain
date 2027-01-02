# Tinybrain 4.0.0-beta.9.dev.3

**Development build after [Beta 8](https://github.com/rainmana/tinybrain/releases/tag/v4.0.0-beta.8) for one trusted local OS account.** Use a disposable notebook or restore a working copy from a verified backup. Keep the original notebook, backup and executable together for rollback.

[Install or remove](#install-and-remove-a-zip-build) · [Upgrade from Beta 8](#upgrade-from-beta8) · [Start a notebook](README.md#local-cli) · [Compare two checklists](README.md#import-custom-reference-data) · [Upgrade from Beta 7](#upgrade-from-beta7) · [Beta 6](#upgrade-from-beta6) · [Beta 5](#upgrade-from-beta5) · [Beta 4](#upgrade-from-beta4) · [Beta 3](#upgrade-from-beta3) · [Beta 2](#upgrade-from-beta2) · [Beta 1](#upgrade-from-beta1) · [Installation](#installation-requirements) · [Known warnings](#package-inventory-and-remaining-warnings)

Use private, encrypted storage. Engagements, backups and report exports contain plaintext. Keep a separate copy of irreplaceable originals. The MCP server starts read-only. A client can still send what it reads to its model provider. Connect only clients authorized for the entire notebook, including marked material in STIX bundles.

The ZIP includes the guides, the optional v4 skill and the per-turn helper. For scripts, fixtures and source documentation, check out the commit in `build.json` and run the examples from `v4/`.

## Smaller notebooks in development

The CLI and MCP server now use Zstandard for new engine tables and write-ahead logs. The change applies on the first write, even on an existing notebook. Set `TINYBRAIN_SST_COMPRESSION=none` before launching either process to retain Beta 8’s default for new writes. See [compression settings](README.md#measure-backup-storage-and-try-compression) for the effects on older data, memory and read latency.

During a resumed merge, SlateDB can now skip input before the last saved key. During a burst of MCP observation writes, Tinybrain can defer up to three cleanup scans. This can temporarily retain more files. The [backup limits](README.md#measure-backup-headroom-during-ingestion), formats and recovery steps stay the same.

## Interrupted file saves in development

[Retry an original](README.md#recover-an-interrupted-file-save) with the same ID, source and bytes. A committed acquisition no longer needs space for a second file. If a crash left a complete file without a receipt, supplying the original's known SHA-256 also avoids a second copy. The CLI verifies both byte streams and refuses damaged evidence. Leave room for the database commit. Backup format and schema are unchanged by this improvement.

## New in Beta 8

A model says two reports came from build 17. Sam finds build 18 on the PDF. A month later, the build register calls that label into question. [Try the example](README.md#review-a-hypothesis-across-findings) to see where the reviewers disagreed and which decision needs another look.

<a id="finding-search-in-development"></a>
<a id="research-search-in-development"></a>
<a id="saved-research-searches-in-development"></a>
<a id="decision-comparisons-in-development"></a>

### Compare decisions across reviews

- [Find a passing retest awaiting closure](README.md#find-and-verify-a-decision) with `finding search`. Check a particular revision and its cited originals with `finding verify`.
- [Search across findings, hypotheses, timeline reports and inline observations](README.md#search-an-engagement-and-verify-a-handoff) with `research search`. Filter attributed records by human, model or software. Keep the returned reference to recheck that exact record with `research verify` after a later review or restore.
- [Save a search](README.md#save-a-research-search-and-compare-reviews) with `research save-search --name NAME`. Its baseline travels with the notebook backup. Run `research diff-search NAME` to see added, changed and removed matches on demand.
- [Compare two revisions](README.md#compare-two-decisions-side-by-side) of one finding or hypothesis with `research compare --markdown` or read-only MCP `compare_research`. Tinybrain verifies the evidence on both sides. The comparison includes private notes.

<a id="decision-sources-in-development"></a>
<a id="source-updates-in-development"></a>

### Trace a decision back to a source

[Link a local dataset record to a finding revision or hypothesis review](README.md#cite-a-source-for-a-decision) with `research cite-source`. The citation records the exact edition, record and reviewer’s explanation. Use `research sources` to list citations and `research check-source CITATION_ID --against CANDIDATE` to compare one with a later edition. This detailed check includes the private note.

[Find the decisions affected by a source update](README.md#find-decisions-affected-by-a-source-update) with `research source-impact --snapshot-id ORIGINAL --against CANDIDATE` or read-only MCP `research_source_impact`. Each changed or missing record lists supporting and contradicting citations together. The lookup verifies both editions and cited evidence, omits private notes and leaves decisions and inbox items untouched.

<a id="agent-handoffs-in-development"></a>

### Resume work in another AI client

[Keep a native snapshot’s `handoff` receipt](README.md#resume-work-in-another-ai-client) separately. Run `session recall` or read-only MCP `recall_handoff` to recheck selected originals and see which tasks, findings or hypotheses advanced. Earlier native snapshots gain a receipt when read. It establishes a baseline from that point forward. Imported legacy snapshots retain their original fields.

Use `mcp --expect-engagement-id UUID` to refuse a different notebook at startup. The optional [v4 skill](skills/using-tinybrain-v4/SKILL.md) explains how to select evidence and review changes. Tinybrain never imports chat transcripts automatically.

<a id="per-turn-recall-in-development"></a>

### Require fresh evidence before a turn

The optional [Python 3.11+ helper](clients/turn_recall.py) runs read-only `session recall` with a separately pinned digest. The check fails if a selected task or decision advances, the notebook differs, an original is missing or someone substitutes a receipt. It works offline without an MCP server. Extracting the ZIP leaves client settings untouched.

[Run the check before each request](README.md#require-fresh-evidence-before-a-turn). For a single-request client, `run` withholds launch on failure. For interactive Codex on a POSIX shell, install and approve a synchronous prompt hook in a dedicated profile. The hook returns only counts and fixed guidance. It covers only submissions the client sends to it. It cannot enforce checks on internal model steps or guarantee how a model uses the evidence.

<a id="citation-replay-in-development"></a>

### Recheck older reports and search results

[Reassessment report verification](README.md#save-and-verify-a-reassessment-report) groups citations for the same inbox item into one comparison and still checks the originals on every request. Keep existing Beta 7 reports and their independently saved digests. You can verify them on the restored copy after closing an item or recording an outcome.

The [search library update](#package-inventory-and-remaining-warnings) removes the dependency flagged for unsoundness. Three maintenance warnings remain. [Compare a familiar search on both copies](#upgrade-from-beta7) before adding new work.

## New in Beta 7

In the [offline checklist walkthrough](README.md#import-custom-reference-data), two March alerts flag the same removal from a checklist. Alex resolves the duplicate. Sam checks the original restore log, sees that the reviewer’s name is still missing and records why the finding stands. Both alerts close while February’s investigation stays open.

| Question | What to do |
|---|---|
| Which evidence prompted the review? | [Export a page of reasons](README.md#save-and-verify-a-reassessment-report) for one finding revision, hypothesis review or saved timeline report. Use `datasets reassessment-report` or read-only MCP `reassessment_report`. The examples cite byte ranges in the retained originals. |
| Can I reproduce it after the alert closes? | Run `datasets verify-reassessment-report` with the export and its separately retained digest. Add `--text` to inspect the verified evidence. Verification replays the selected comparisons against retained history, even on a restored copy. |
| Did the conclusion change? | [Record an outcome](README.md#record-a-reassessment-outcome) with `datasets review-inbox-item`. Choose `unchanged`, `revise` or `inconclusive` independently of the inbox status. The CLI verifies the report and the item's revision, then links the review to the exact research record. The research itself stays intact. Verify the file with `--outcomes` to see which items still need review. |
| What should I follow up on? | [Read the inbox history](README.md#read-the-inbox-history) with `datasets inbox-history --text`. Filter by reviewer, research, outcome or report digest. Use JSON or read-only MCP `inbox_history` to [count reviews across the notebook](README.md#count-reviews-across-the-notebook). Each page counts only its own results. |

**Keep the full export and a trusted copy of its digest separately.** Notebook backups omit external reports. History can find a decision by digest without the export. Replaying the selected evidence requires the file, retained inbox items, linked research and originals. Verification cannot establish authorship, publisher identity or whether the report covers every relevant change.

## New in Beta 6

In the [offline checklist walkthrough](README.md#import-custom-reference-data), February adds a reviewer requirement and March removes it. Two saved searches flag the removal. The queue shows one finding with two reasons to check it again.

| Question | How to investigate |
|---|---|
| Which decision did we make? | [Cite a finding revision, hypothesis review or saved timeline report](README.md#link-a-review-to-research) with `datasets review-inbox-item`. Use `datasets list-inbox --status all` with the same research filters to find reviews that cited it, including closed ones. |
| What changed again? | [Check an inbox item](README.md#find-decisions-to-revisit) with `datasets inbox-impact` or MCP `inbox_impact`. Find earlier changes to the same record, starting point or relationship in that saved query. Replay both comparisons from their pins. |
| Did another search catch this? | [Check other searches](README.md#check-other-saved-searches) with `--across-queries` or MCP `across_queries: true`. Both comparisons must cite the same record in the same imported snapshot. At least one must show a change to that record or its search result. |
| Where should we start? | [Open the reassessment queue](README.md#reassess-earlier-decisions) with `datasets reassessment-queue` or MCP `reassessment_queue`. Each page groups reasons from open changes by the exact research record cited. Follow `next_after` until it is null, even on an empty page. |

The queue is a live, read-only view. It needs no migration or index rebuild. Check the earlier review and replay the examples before acting. Resolving or dismissing an inbox change removes its reasons from future reads. The cited research stays unchanged.

## New in Beta 5

Try the [checklist walkthrough](README.md#import-custom-reference-data) offline. The February checklist adds “Record the reviewer”. Compare it with January, check the exact wording and link your review to an observation about the restore log.

- [Search across selected datasets](README.md#search-across-editions) with `datasets search-across` or MCP `search_datasets`. Choose up to eight snapshots and inspect per-edition counts and byte citations for an exact ID or text query.
- [Trace explicit relationships](README.md#trace-dataset-relationships) with `datasets trace` or MCP `trace_datasets`. Follow up to three steps from one record, check who supplied each link and see where a referenced record is missing.
- [Save a search or trace](README.md#save-a-search-and-check-for-changes) once, then compare its original results with a new local edition using `datasets diff-search`. You choose which comparisons to remember.
- [Monitor one source](README.md#monitor-a-source) against up to eight saved queries. See when a check is due and compare each new edition with the last one you accepted. Refreshes are explicit. The optional [RSS and TAXII helpers](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#refresh-from-rss-or-taxii) require `--fetch` for network access.
- [Review changes in an inbox](README.md#review-an-intelligence-inbox) by adding `--inbox` when subscribing. Each query whose results change creates a separate item. Replay both editions, record a decision and link an observation. Items retain search terms and review notes even after you remove the subscription and saved search. To remove an item, resolve or dismiss it first, then explicitly delete it.

Saved queries, subscriptions and inbox items belong to one engagement. MCP clients can inspect them and replay comparisons. Only the CLI can change them, even if the MCP server allows other writes.

## New in Beta 4

Every native ZIP includes the offline import commands and read-only MCP queries. You supply the files. No publisher datasets are preloaded. The binary includes NIST CSF Core IDs for validation.

| What you want to check | Where to start |
|---|---|
| What did each source say about a CVE? | [Import annual NVD feeds](README.md#import-resumable-feeds), a [CISA KEV snapshot](README.md#search-a-local-cisa-kev-snapshot) and a [MITRE CWE edition](README.md#check-an-id-against-a-cwe-edition). [Compare the claims](README.md#compare-a-cve-across-sources) with `datasets lookup-cve` or MCP `lookup_cve`. Save the returned pin to repeat that selection. |
| What changed in a refresh? | Resume interrupted NVD and JSON Lines imports. [Preview a proposed NVD set](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#preview-an-nvd-refresh) and use its review ID to ensure only the reviewed selection becomes active in your notebook. [Compare RSS 2.0 editions](README.md#import-an-rss-feed) without following item links or downloading enclosures. |
| Which relationships did the publisher supply? | [Check OWASP Top 10 2025](README.md#check-owasp-top-10-mappings) against a selected CWE XML snapshot. [Search STIX 2.1](README.md#import-a-stix-bundle) by external ID or relationship source, including versioned MITRE ATT&CK collections. |
| How does an internal control relate to a framework? | [Import your controls as a JSON catalog](README.md#map-an-internal-requirement). [Check attributed mappings](README.md#check-a-control-against-nist-csf) against specific editions of NIST CSF 2.0 or OWASP Top 10. |

A matching SHA-256 identifies the bytes you selected. Authenticate their origin separately and treat imported text as untrusted data. An imported link records a source's claim. Review its citations, unresolved IDs and disagreements before drawing conclusions. Tinybrain does not certify compliance, infer missing links or enforce STIX sharing rules.

**Optional feed helpers and CSV converters require the matching source checkout and Python 3.11+.** The [reference data guide](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md) covers the offline OWASP ASVS 5.0.0 and mapping CSV converters, plus separate NVD, RSS and [TAXII 2.1](README.md#resume-a-taxii-collection) helpers. Only `--fetch` enables network requests in those helpers. Keep private acquisition caches separately from notebook backups. The ZIP contains neither the scripts nor their test files.

## Notebook and storage

The [batch reader](README.md#read-observations-in-batches), [backup storage reports and optional compression](README.md#measure-backup-storage-and-try-compression) and [interrupted write recovery](README.md#resume-an-interrupted-write) from Beta 3 remain available. Check the [deadline](README.md#check-a-write-after-a-query-deadline) and [storage error](README.md#recover-from-a-storage-error) guidance before repeating an uncertain write.

- [Store 1–32 observations together](README.md#store-observations-in-batches) with `observation put-batch` or the write-enabled MCP tool `store_observations`. The entire request can contain 1 MiB of decoded originals. A conflict rejects the whole batch. If the reply is lost, retry with the same IDs, sources and bytes.
- [Stream a local original](README.md#store-a-native-original-file), verify its digest, reconcile files with their acquisition records and restore them from a portable v3 backup. Existing inline observations still work.
- [Track a finding](README.md#track-an-evidence-linked-finding) across remediation, retests and review. Preserve competing assessments and cite assets, components and [source locations](README.md#pin-a-finding-to-source-lines).
- [Review a hypothesis](README.md#review-a-hypothesis-across-findings) using the exact decisions that support or contradict it. [Reconstruct a timeline](README.md#reconstruct-an-evidence-timeline) before and after a correction.
- [Reproduce a report](README.md#reproduce-a-timeline-report) over 2–16 selected events. [Edit and pin a template](README.md#edit-and-pin-a-report-template) for a [handoff](templates/handoff.json) or [evidence register](templates/evidence-register.json). A template can omit facts. Keep the complete JSON and a trusted digest separately. Reports without templates retain JSON v1. A pinned template produces JSON v2 and verified plain text.

Allow extra disk space for database maintenance and verified backup copies. Storage use can fluctuate as the engine compacts data, and a new write after an interruption can pause during recovery. [Measure a disposable notebook](README.md#measure-a-local-notebook) before large imports.

## Upgrade from beta.8

Use the [working copy procedure](#restore-a-working-copy) with the Beta 8 executable as `OLD` or `$old`. Check a familiar search and compare its original bytes on both copies. There is no schema conversion. The working copy can contain a mix of compressed and uncompressed tables after the first write. [Rehearse the change](README.md#rehearse-the-beta-8-upgrade) with synthetic data before using your own notebook.

To roll back, keep any new work separately and reopen the untouched original with Beta 8, or restore its original backup to an unused directory. Switching compression off will not undo writes or decompress existing files.

## Upgrade from beta.7

Follow the [working copy procedure](#restore-a-working-copy) with [Beta 7](https://github.com/rainmana/tinybrain/releases/tag/v4.0.0-beta.7) and this build. Set `OLD` or `$old` to the Beta 7 executable in place of Beta 3. Keep the pre-upgrade backup, original notebook and Beta 7 executable. Compare the engagement ID and a familiar `context-snapshot show` result on both copies. The new result adds a `handoff` receipt alongside the original snapshot. Save the receipt privately and [verify it](README.md#resume-work-in-another-ai-client) before continuing.

This build upgrades the full-text search library. Before making new writes, compare a familiar search and the original bytes on both copies. The [index upgrade test](README.md#rehearse-the-beta-7-upgrade) covers reading an old index, appending to a working copy and searching again after restart and restore.

Keep new writes on the restored copy. To roll back, preserve those changes separately and restore the pre-upgrade backup with Beta 7 in another unused directory. [Rehearse the upgrade](README.md#rehearse-the-beta-7-upgrade) with synthetic evidence first.

## Upgrade from beta.6

**Keep the original notebook, [Beta 6 executable](https://github.com/rainmana/tinybrain/releases/tag/v4.0.0-beta.6) and a verified backup.** Beta 6 cannot read an inbox review containing a reassessment outcome. Make new writes only on the restored copy.

1. Follow the [working copy procedure](#restore-a-working-copy) with Beta 6 as the old executable and this build as the new one.
2. Before recording a review, run `datasets reassessment-queue` on both copies with the same filters and compare the results. For a known change, compare `datasets inbox-item ITEM_ID` and its `revision_id`. The history needs no migration or index rebuild.
3. On the restored copy, try [reading history](README.md#read-the-inbox-history) and [verifying a report](README.md#save-and-verify-a-reassessment-report) before you record an outcome. These checks leave the notebook unchanged.

To roll back, preserve new work separately and restore the pre-upgrade backup with Beta 6 in another unused directory. You can [rehearse the upgrade](README.md#rehearse-the-beta-6-upgrade) on disposable data first.

## Upgrade from beta.5

Use [Beta 5](https://github.com/rainmana/tinybrain/releases/tag/v4.0.0-beta.5) to back up and verify your notebook. Follow the [working copy procedure](#restore-a-working-copy) with Beta 5 as the old executable. Before adding links, compare a known item on both copies with `datasets inbox-item ITEM_ID`. The review history and `revision_id` should agree. Earlier notes and retry guards remain valid.

The reassessment queue needs earlier reviews that cite research. A Beta 5 notebook with only observation links starts with an empty queue. On the restored copy, [link a review to research](README.md#link-a-review-to-research) when the evidence supports it. The next lookup can use that link to check later open changes.

**Keep the original and backup for rollback.** Beta 5 cannot read a review containing the new research field. It will reject an item or list page containing such a review. Use this build only on the restored copy. For rollback, restore the original backup separately with Beta 5.

## Upgrade from beta.4

Keep [Beta 4](https://github.com/rainmana/tinybrain/releases/tag/v4.0.0-beta.4) and use it to create and verify a backup. Follow the [working copy procedure](#restore-a-working-copy) with your Beta 4 executable in place of Beta 3. This build can search and trace the datasets in the restored copy without a schema conversion or reimport.

Compare a known lookup on the two copies. Use `datasets list` to select the same snapshots and check their SHA-256 digests. Then try [tracing a control mapping](README.md#trace-dataset-relationships) on the new copy. Beta 4 cannot display or manage saved queries, subscriptions or inbox items. Keep new writes on the restored copy and retain the original and its verified backup for rollback.

## Upgrade from beta.3

Keep [Beta 3](https://github.com/rainmana/tinybrain/releases/tag/v4.0.0-beta.3) installed. Follow the [working copy procedure](#restore-a-working-copy) before importing any reference data. Opening a Beta 3 notebook requires no schema conversion. Importing a dataset stores a native original and can advance an older notebook to schema 2, even before indexing finishes.

**Keep the updated copy with the executable that wrote it.** Beta 3 lacks the dataset readers needed to verify or resume these imports. Keep the untouched original and the verified Beta 3 backup for rollback.

## Upgrade from beta.2

Use the [working copy procedure](#restore-a-working-copy) with the Beta 2 executable as the backup writer. Set `TINYBRAIN_SST_COMPRESSION=none` on the candidate for the first comparison. Older readers can add checkpoint files, so keep each version on its own copy.

## Upgrade from beta.1

**Preserve the original Beta 1 notebook and its verified backup.** Use the [working copy procedure](#restore-a-working-copy) with the Beta 1 executable as the backup writer. The first native original, including one stored by `artifact put`, `kev import` or a dataset import, advances that copy to schema 2. Beta 1 cannot open it or restore its v3 backup. Inline `observation put` and `observation put-batch` preserve the existing schema.

## Restore a working copy

1. Check each ZIP against the `SHA256SUMS` for its build. Extract this build separately. Run each executable with `--version`. Check the original version and confirm that this build reports `4.0.0-beta.9.dev.3`. The examples use a Beta 3 original. For a different version, set `OLD` or `$old` to the executable that last wrote your notebook.
2. Stop the CLI and all MCP processes using the original directory. Choose two **unused** paths in a private parent directory. The backup and working copy must be outside the original. Allow space for both.
3. Set the old executable path and original notebook path in the commands below. Use the original executable to create and verify the backup. Verify it with this build, then restore it into the new directory. Stop on any failure.

On Linux or macOS, start in the directory containing the new executable.

<!-- quickstart-upgrade-unix -->
```sh
(
  set -eu
  OLD="$HOME/beta3/tinybrain"
  SOURCE="$HOME/field-notes"
  BACKUP="$HOME/field-notes-before-dev"
  COPY="$HOME/field-notes-dev"
  "$OLD" --data-dir "$SOURCE" backup --into "$BACKUP"
  "$OLD" verify-backup "$BACKUP"
  ./tinybrain verify-backup "$BACKUP" --storage
  ./tinybrain --data-dir "$COPY" restore --from "$BACKUP"
  ./tinybrain --data-dir "$COPY" doctor
  ./tinybrain --data-dir "$COPY" session list
)
```

On Windows, use PowerShell from the directory containing the new executable.

<!-- quickstart-upgrade-windows -->
```powershell
$old = "$env:USERPROFILE\beta3\tinybrain.exe"
$source = "$env:USERPROFILE\field-notes"
$backup = "$env:USERPROFILE\field-notes-before-dev"
$copy = "$env:USERPROFILE\field-notes-dev"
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

For a new notebook, follow the [local CLI example](README.md#local-cli). To practice on disposable data, see the [Beta 7](README.md#rehearse-the-beta-7-upgrade), [Beta 6](README.md#rehearse-the-beta-6-upgrade), [Beta 5](README.md#rehearse-the-beta-5-upgrade), [Beta 4](README.md#rehearse-the-beta-4-upgrade), [Beta 3](README.md#rehearse-the-beta-3-upgrade), [Beta 2](README.md#rehearse-the-beta-2-upgrade) or [Beta 1](README.md#rehearse-the-beta-1-upgrade) rehearsal.

## Upgrade from alpha.4

Use the same separate-copy procedure with your alpha.4 executable as the backup writer. This build also includes the native sessions, revisioned tasks, frozen context snapshots and attachment verification added in Beta 1.

## Upgrade from alpha.3

Restore a verified alpha.3 backup to a new directory with `tinybrain --data-dir NEW_DIR restore --from BACKUP`. Point your MCP client at the beta executable and the restored engagement. It uses the snapshots and tasks already stored in HelixDB.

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
| Linux x64 and ARM64 | CI runs on Ubuntu 24.04. Use a glibc system with `libgcc_s.so.1`. The locally tested Beta 8 x64 executable imports glibc symbols through 2.38. Check your executable before using an older distribution. |
| macOS Intel and Apple silicon | CI runs on macOS 15. Use the ZIP for your architecture. The build links to system frameworks including Security, CoreFoundation and IOKit. |
| Windows x64 and ARM64 | CI runs on Windows Server 2025 x64 and Windows 11 Arm. If Windows reports a missing `VCRUNTIME140.dll`, install the current Visual C++ v14 Redistributable for the executable's architecture. [Microsoft downloads](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist) |

## Install and remove a ZIP build

1. Choose the ZIP for your [OS and CPU](#installation-requirements) and the `SHA256SUMS` from the same trusted release. Compare the full digest for that exact filename before extraction. Stop on a mismatch. Checksums detect changes to a file. They cannot authenticate the publisher by themselves.
2. Extract the entire ZIP into a **new**, version-specific folder under your account. The CLI and MCP server share a single executable. No Rust toolchain, database service or administrator installation is required.
3. From that folder, run the version check below. Expect `tinybrain 4.0.0-beta.9.dev.3` for this build. Start a [disposable notebook](README.md#local-cli) or [restore a working copy](#restore-a-working-copy). Store notebooks, exports and backups outside the app folder.

| System | Check the download (replace `FILE.zip`) | Extract into a new folder | Check the version |
| --- | --- | --- | --- |
| Linux | `sha256sum FILE.zip` | `unzip FILE.zip -d tinybrain-new` | `./tinybrain --version` |
| macOS | `shasum -a 256 FILE.zip` | `ditto -x -k FILE.zip tinybrain-new` | `./tinybrain --version` |
| Windows PowerShell | `Get-FileHash -Algorithm SHA256 FILE.zip` | `Expand-Archive -LiteralPath FILE.zip -DestinationPath tinybrain-new` | `.\tinybrain.exe --version` |

macOS Developer ID signing and notarization are pending. Follow local security policy if the OS blocks launch. Changing system security settings is outside this procedure.

**Upgrading or rolling back.** Keep the prior executable and original notebook together as a known pair. Record your client's current command and engagement ID. Test the new release on a restored copy, then update any absolute paths in your MCP or per-turn settings. To roll back, preserve new work separately and point the client back to the previous executable and untouched notebook.

**Removing a copy.** Close MCP clients and stop any writers. Check the app folder for notebooks, downloaded evidence, custom templates, exports or client settings you added. Older examples created an `assessment` notebook beside the executable. Back up and verify any such data before moving it. Remove only the unpacked application files. Update or disable client entries that refer to the removed executable or helper.

## What you can try

- Capture, list, retrieve and search observations. The CLI and MCP stdio server can return the original bytes and verify their digest. Each inline artifact supports up to 1 MiB.
- Keep attributed, revisioned annotations on an observation. MCP reads are available by default. Writes require the explicit write option.
- Back up and restore a closed engagement. The backup is plaintext. Keep a trusted copy on protected storage.

## What the release workflow checks

After the native builds, a separate job for each platform downloads the ZIP on a fresh hosted runner. It verifies the checksum, runs the platform extractor above and hashes every extracted file. The app launches outside the install folder with a restricted environment and separate fresh and existing profiles. The test checks CLI search, read-only MCP, rejection of a different engagement ID, a Beta 8 backup upgrade, removal and rollback. It compares the notebooks, backups and a sample client configuration before and after removal. Hosted runners include system libraries and developer tools. These checks leave signing, Gatekeeper and minimum OS compatibility to separate tests.

All six native runners exercise the CLI and MCP executable extracted from the ZIP. The workflow also runs three synthetic evidence reviews. These scripted checks test the workflow and its grading logic. They do not measure model judgment.

Each runner checks a 32-item batch with 1 MiB of decoded originals through an abrupt stop, retry and verified restore. It also stops the MCP process immediately after 32 individually acknowledged writes. It retries a stored observation, rejects changes to the source or bytes and checks that the write-ahead log stays unchanged. It independently hashes every backup file and verifies every original and full-text hit after restore. The [verification guide](README.md#verification-and-scope) explains what this covers.

Each native job exercises the root README quickstart against the published Beta 3 ZIP and the candidate ZIP. Linux and macOS also rehearse a session handoff, backup, restore and resume. They run the two-review example and check that only the PDF citation changes sides. They run the [checklist examples](README.md#import-custom-reference-data) through two changes to the same requirement, verify both reasons in the queue, record an outcome and compare history totals over multiple pages. Windows runs the PowerShell walkthrough.

Each runner [tests the Beta 8 upgrade](README.md#rehearse-the-beta-8-upgrade). Release assembly checks the package and test hashes, default compression, explicit uncompressed writes, mixed restores and rollback. Linux also exercises interrupted writes and paired searches with Zstandard enabled.

Each runner [rehearses the Beta 7 upgrade](README.md#rehearse-the-beta-7-upgrade) with a native snapshot and search index created by the published Beta 7 executable. It checks recall and an identical retry, compares five searches through the CLI and read-only MCP, adds a document to a restored copy and repeats the searches after restart and restore. Beta 7 then restores the original backup separately.

Each runner tests the [per-turn helper](README.md#require-fresh-evidence-before-a-turn) with synthetic prompts and checks that failed verification prevents client launch. Before assembling the downloads, the workflow checks that each result covers the exact target, ZIP, executable, helper and test scripts. The optional Linux rehearsal with a real Codex client runs separately and stops before inference.

Each runner rehearses [the Beta 3 upgrade](README.md#rehearse-the-beta-3-upgrade) with original files, batched observations and a pinned report. It takes the source offline, restores the backup, imports a KEV sample and restores a second backup. The CLI and read-only MCP server must agree on the recovered data. Beta 3 then restores the untouched backup separately.

Each runner [upgrades a reviewed inbox item](README.md#rehearse-the-beta-5-upgrade) from the published Beta 5 ZIP. The candidate replays its revision guard on a restored copy, checks all three kinds of research links and rejects damaged originals. Beta 5 then restores the initial backup independently.

Each runner [restores a Beta 6 queue](README.md#rehearse-the-beta-6-upgrade) and checks that a finding and hypothesis with the same ID stay distinct. The [rehearsal](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/scripts/rehearse-reassessment.py) verifies byte citations after closure, rejects a modified report even with a recalculated digest, records outcomes on separate items and compares restored CLI and MCP history. Beta 6 then restores the untouched backup independently.

Each runner [checks the published Beta 4 ZIP](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/tests/fixtures/v4.0.0-beta.4-SHA256SUMS) before using it to create a backup. The [upgrade rehearsal](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/scripts/rehearse-across.py) uses the packaged executable to restore a working copy, reproduce the original control lookup, search six local formats and trace relationships through a mapping into NIST CSF. The checks include replay after a second restore, rejection of a damaged feed and independent rollback with Beta 4. Each runner also rehearses inbox review and replay after deletion of a saved search, guarded subscription refreshes, interrupted TAXII updates, conditional RSS imports, NIST CSF mappings and OWASP Top 10 relationships offline. These use controlled inputs. Live publisher availability and client sharing policies are outside their scope.

The [Beta 2 upgrade](README.md#rehearse-the-beta-2-upgrade) starts with a backup created by the published executable. Each runner takes the source offline, verifies a native file, frozen task, annotations and a pinned report in the restored copy, checks that reads leave files unchanged and writes new data with compression enabled. It then restores the original backup with Beta 2. Separate checks cover mixed compression, simultaneous writers and paced ingestion.

Each runner checks the published Beta 1 ZIP against its pinned checksum before launching it. The upgrade test uses a native notebook and a second notebook with imported PocketBase files. It compares the live notebook and a restored copy, advances a task beyond its frozen snapshot, adds a new original and reproduces a report after a v3 restore. It checks that Beta 1 refuses the upgraded schema and restores the unchanged Beta 1 backup.

Before assembling the release, the workflow checks the Beta 1 through 8 upgrade receipts against the candidate binary, ZIP, published baseline and rehearsal inputs. Beta 7 has separate receipts for handoffs and search. Assembly also checks the per-turn receipt against the packaged helper and executable, target, ZIP and test inputs. The receipts stay in the native Actions artifacts, outside the release ZIP.

The workflow exercises upgrades from alpha.2 through alpha.4 and recovery after an interrupted import. Release pull requests and tags also exercise alpha.1. Linux runs the acceptance suite with Internet socket denial and network tracing. The Windows and macOS results cover native execution without that Linux-specific control.

## Package inventory and remaining warnings

`build.json` identifies the commit, target and executable digest. `sbom.cdx.json` lists compiled packages, including host build dependencies, Rust standard library and identified native libraries. `notices/index.json` maps them to upstream notices. Platform-provided libraries and external build tools are outside the inventory. The macOS bindings retain upstream's Apple SDK licensing note.

[The RustSec receipt](evidence/rustsec.json) covers the lockfile at the recorded advisory database revision. The audit found no vulnerability or unsoundness matches. It skips registry yank status.

- **Search.** Tantivy 0.27.0 uses `lru 0.18.5`. The old `0.16.4` dependency affected by [RUSTSEC-2026-0253](https://rustsec.org/advisories/RUSTSEC-2026-0253.html) has left the lockfile.
- **Storage and configuration.** Updating `object_store` to 0.14.3 removed `humantime`. Moving SlateDB to Figment 0.11.0 replaced the old YAML parser and removed `unsafe-libyaml`.
- **Remaining maintenance warnings.** Helix and Foyer depend on `bincode`. Helix, SlateDB and `object_store` use `chrono`. Foyer uses the `paste` macro. The recorded advisories list no patched versions for these three packages.
