<h1 align="center">
  <img src="docs/assets/tinybrain-mark.png" width="112" height="112" alt="TinyBrain mark, a mint brain shaped like an open notebook"><br>
  TinyBrain
</h1>

<p align="center"><strong>A local notebook for security work. Save evidence, pick up an investigation where you left off, and reproduce a report from its sources.</strong></p>

<p align="center">
  <a href="https://github.com/rainmana/tinybrain/actions/workflows/ci.yml?query=branch%3Amain"><img alt="Go tests on main" src="https://github.com/rainmana/tinybrain/actions/workflows/ci.yml/badge.svg?branch=main"></a>
  <a href="https://github.com/rainmana/tinybrain/actions/workflows/v4.yml?query=branch%3Amain"><img alt="Six native v4 builds on main" src="https://github.com/rainmana/tinybrain/actions/workflows/v4.yml/badge.svg?branch=main"></a>
  <a href="LICENSE"><img alt="TinyBrain code license, MIT" src="https://img.shields.io/badge/license-MIT-237565"></a>
  <a href="https://github.com/rainmana/tinybrain/stargazers"><img alt="GitHub stars" src="https://img.shields.io/github/stars/rainmana/tinybrain?style=flat&amp;color=f2b746"></a>
</p>

<p align="center">
  <a href="https://github.com/rainmana/tinybrain/releases/latest"><img alt="Download the stable release" src="https://img.shields.io/github/v/release/rainmana/tinybrain?style=for-the-badge&amp;label=Stable&amp;color=237565"></a>
  <a href="#try-the-v4-beta"><img alt="Try v4 beta.2" src="https://img.shields.io/badge/v4_preview-beta.2-394979?style=for-the-badge"></a>
</p>

<p align="center"><a href="#try-the-v4-beta">Download Beta 2</a> · <a href="#project-checklist">Features</a> · <a href="#connect-an-ai-client">Codex &amp; Claude Code</a> · <a href="#in-development">Beta 3 candidate</a> · <a href="#star-history">Star history</a></p>

**What did we see, who checked it, and did the fix hold?** TinyBrain keeps the original bytes alongside the notes, decisions and retests that refer to them. Work from a terminal or connect an AI client over [MCP](#connect-an-ai-client). The v4 notebook runs locally with embedded HelixDB. No account, model or separate database server is required.

| When you need to… | In Beta 2 you can… |
| --- | --- |
| **Return to work tomorrow** | [Resume a session](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.2/v4/README.md#start-and-resume-a-session) with its tasks, or reopen a handoff that records the exact evidence and work still outstanding. |
| **Find the original** | Search notes by text, filter by source or SHA-256, and [recover the exact bytes](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.2/v4/README.md#finding-captured-evidence) behind a citation. |
| **Review a fix** | [Follow a finding](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.2/v4/README.md#track-an-evidence-linked-finding) from the first observation through remediation, a failed or passing retest, and independent review. |
| **Explain a changed conclusion** | Reconstruct the timeline as it stood before a correction and [reproduce the original report](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.2/v4/README.md#reproduce-a-timeline-report) with its pinned template. |

## Choose a version

| Version | Best for | Get started |
| --- | --- | --- |
| **[Beta 2](https://github.com/rainmana/tinybrain/releases/tag/v4.0.0-beta.2)** · v4 prerelease | The HelixDB evidence notebook, local CLI and stdio MCP server. | [Six native downloads](#try-the-v4-beta) · [Beta 2 guide](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.2/v4/README.md) |
| **[v3.0.1](https://github.com/rainmana/tinybrain/releases/tag/v3.0.1)** · stable | The Go and SQLite application with its dashboard, HTTP API and MCP tools. | [Run v3](#run-stable-v3) · [v3 guide](https://github.com/rainmana/tinybrain/blob/v3.0.1/README.md) |
| **Beta 3 candidate** · source build | Batch retrieval, reads that leave the notebook unchanged, optional compression and storage reports. | [What changed](#in-development) · [Upgrade from Beta 2](v4/RELEASE.md#upgrade-from-beta2) |

> [!IMPORTANT]
> **Upgrading from Beta 1?** Keep your original notebook and a verified backup. Restore a working copy in a new directory. The first successful `artifact put` upgrades that copy to schema 2, which Beta 1 cannot open. [Upgrade and rollback instructions](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.2/v4/RELEASE.md#upgrade-from-beta1)

## Try the v4 beta

Choose a ZIP, check its SHA-256 and extract it. The CLI and the MCP server share one executable. [Checksums](https://github.com/rainmana/tinybrain/releases/download/v4.0.0-beta.2/SHA256SUMS) · [Tested systems and runtime requirements](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.2/v4/RELEASE.md)

| System | Intel or AMD x64 | ARM64 |
| --- | --- | --- |
| Linux | [Linux x64 ZIP](https://github.com/rainmana/tinybrain/releases/download/v4.0.0-beta.2/tinybrain-x86_64-unknown-linux-gnu.zip) | [Linux ARM64 ZIP](https://github.com/rainmana/tinybrain/releases/download/v4.0.0-beta.2/tinybrain-aarch64-unknown-linux-gnu.zip) |
| macOS | [Intel Mac ZIP](https://github.com/rainmana/tinybrain/releases/download/v4.0.0-beta.2/tinybrain-x86_64-apple-darwin.zip) | [Apple silicon ZIP](https://github.com/rainmana/tinybrain/releases/download/v4.0.0-beta.2/tinybrain-aarch64-apple-darwin.zip) |
| Windows | [Windows x64 ZIP](https://github.com/rainmana/tinybrain/releases/download/v4.0.0-beta.2/tinybrain-x86_64-pc-windows-msvc.zip) | [Windows ARM64 ZIP](https://github.com/rainmana/tinybrain/releases/download/v4.0.0-beta.2/tinybrain-aarch64-pc-windows-msvc.zip) |

### Save a note and find it again

On Linux or macOS, start in the extracted directory. This example creates a fresh notebook under your home directory.

<!-- quickstart-unix -->
```sh
chmod +x ./tinybrain
./tinybrain --version
D=$(mktemp -d "$HOME/tinybrain-demo.XXXXXX")/notebook
./tinybrain --data-dir "$D" init
printf 'Nightly export finished at 12:11 UTC.\n' |
  ./tinybrain --data-dir "$D" observation put export-1 --source "Job log"
./tinybrain --data-dir "$D" search nightly
./tinybrain --data-dir "$D" observation get export-1
```

The search finds `export-1`. The last command verifies the digest and prints the original line. Retry the same write with identical bytes and source to get `created: false`. A different value under the same ID is rejected.

<details>
<summary><strong>Try it on Windows with PowerShell</strong></summary>

<!-- quickstart-windows -->
```powershell
.\tinybrain.exe --version
$D = Join-Path $env:USERPROFILE ("tinybrain-demo-" + [guid]::NewGuid())
.\tinybrain.exe --data-dir $D init
"Nightly export finished at 12:11 UTC." |
  .\tinybrain.exe --data-dir $D observation put export-1 --source "Job log"
.\tinybrain.exe --data-dir $D search nightly
.\tinybrain.exe --data-dir $D observation get export-1
```

</details>

<details>
<summary><strong>Hand off the investigation and resume it after a restore</strong></summary>

Continue in the same Linux or macOS shell. This example uses Python 3 to read the session ID from the CLI receipt.

<!-- quickstart-handoff -->
```sh
SESSION_ID=$(./tinybrain --data-dir "$D" session create --name "Export timing" --task-type general |
  python3 -c 'import json,sys; print(json.load(sys.stdin)["session_id"])')
./tinybrain --data-dir "$D" context-snapshot create --session-id "$SESSION_ID" \
  --name "Shift change" --observation-id export-1 \
  --context-data '{"next":"Check the job clock against the maintenance log"}' \
  --omission "Clock offset still unknown"
./tinybrain --data-dir "$D" backup --into "$D-backup"
./tinybrain verify-backup "$D-backup"
./tinybrain --data-dir "$D-restored" restore --from "$D-backup"
./tinybrain --data-dir "$D-restored" session resume "$SESSION_ID"
```

The restored session includes the **Shift change** snapshot. A snapshot captures selected work. A portable backup copies the whole notebook, including stored original files. [Backup guide](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.2/v4/README.md#backup-and-restore)

</details>

## Connect an AI client

Choose one command from the extracted directory in the same Linux or macOS shell. Both register the demo notebook in read-only mode.

```sh
codex mcp add tinybrain -- "$PWD/tinybrain" --data-dir "$D" mcp
```

```sh
claude mcp add --scope local --transport stdio tinybrain -- "$PWD/tinybrain" --data-dir "$D" mcp
```

Try this question with the demo notebook.

> Find the note about the nightly export. Quote the original line, give me its source and SHA-256, and tell me what we still need to verify.

Use `--allow-write` only when you want the client to store observations or update work. [MCP setup and tool reference](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.2/v4/README.md#mcp-stdio) · [Compare reviews on synthetic evidence](docs/v4/LOCAL_MODEL_REVIEW.md)

> [!WARNING]
> Notebooks, backups and reports contain plaintext. Use private, encrypted storage and keep independent copies of originals. Read-only access still lets a client send retrieved data to its provider. Use a separate notebook for material you have approved for that client.

## Project checklist

### Core features in v4 beta.2

- [x] **Sessions and tasks** · Start and resume sessions, update tasks and reopen previous revisions. [Save a handoff](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.2/v4/README.md#capture-a-context-snapshot) with evidence hashes and explicit omissions.
- [x] **Search and history** · Find text or binary observations, check their provenance and [append attributed notes](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.2/v4/README.md#attributed-annotations) without losing earlier interpretations.
- [x] **Backup and recovery** · Verify every file against a SHA-256 manifest and restore into a new directory.
- [x] **Legacy import** · [Bring over supported records](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.2/v4/README.md#import-legacy-sessions-into-helixdb) from closed v3 SQLite and v2 PocketBase databases, including sessions, entries, relationships, snapshots, task progress and supported local attachments.
- [x] **Offline operation** · Work with local files and HelixDB using the CLI. Native CI exercises Linux, macOS and Windows on both x64 and ARM64.

### New in Beta 2

- [x] [Batch capture](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.2/v4/README.md#store-observations-in-batches) stores up to 32 observations in a single request, with a 1 MiB combined limit. Retry an interrupted submission using the original IDs.
- [x] [Original files](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.2/v4/README.md#store-a-native-original-file) stream from a path or stdin. Verify a file, recover its bytes or check the notebook for missing and unreferenced files.
- [x] [Findings and retests](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.2/v4/README.md#track-an-evidence-linked-finding) preserve the evidence behind each decision. [Competing assessments](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.2/v4/README.md#record-competing-assessments) keep each reviewer's attribution, confidence and citations.
- [x] [Assets and components](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.2/v4/README.md#link-findings-to-assets-and-components) connect findings to affected versions. [Source citations](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.2/v4/README.md#pin-a-finding-to-source-lines) pin a revision, path, line range and optional symbol.
- [x] [Hypothesis reviews](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.2/v4/README.md#review-a-hypothesis-across-findings) compare supporting and contradicting evidence across findings.
- [x] [Evidence timelines](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.2/v4/README.md#reconstruct-an-evidence-timeline) retain late arrivals, corrections and withdrawals. Inspect the event order at an earlier revision.
- [x] [Reproducible reports](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.2/v4/README.md#reproduce-a-timeline-report) preserve the selected events and original JSON. [Versioned templates](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.2/v4/README.md#edit-and-pin-a-report-template) reproduce the text of an earlier handoff or evidence register.
- [x] **Faster backup copies** · Four workers sync files concurrently. TinyBrain checks the staged copy before publishing it.

## In development

**Beta 3 is ready for testing from [source](v4/README.md#build).** The downloads above still point to Beta 2. To try the candidate, keep the original and [restore a verified backup into a new directory](v4/RELEASE.md#upgrade-from-beta2). Both versions use the same notebook schema and backup formats.

- **[Review without growing the notebook](v4/README.md#compare-individual-and-batched-reads)**. Look up a note, search from an MCP client or make a backup. TinyBrain keeps the reader’s checkpoint in memory and leaves existing files alone.
- **[Read a group of originals](v4/README.md#read-observations-in-batches)** with `observation get-batch` or the read-only MCP tool `read_artifacts`. Receive verified bytes in request order using one reader. A missing or invalid entry fails the entire request.
- **[Check a write after a timeout](v4/README.md#check-a-write-after-a-query-deadline)**. A write can finish before its confirmation arrives. The CLI and MCP now explain how to check the result, from verifying the original bytes to reviewing a task’s revision history.
- **[Recover from disk errors](v4/README.md#recover-from-a-storage-error)**. A failed write identifies the affected storage component and warns when the record may already be visible. Check it before retrying.
- **[Resume after an interrupted write](v4/README.md#resume-an-interrupted-write)**. If a writer stops while it combines storage tables, the next writer can pick up the unfinished work as soon as it owns the notebook lock. In a [Linux comparison](docs/v4/IMPLEMENTATION_LEDGER.md#recovery-after-an-interrupted-local-compaction), Beta 2 paused for about 28–29 seconds in seven of twelve trials. All 96 follow-up writes on the development build took under half a second each.
- **[Reuse finished storage tables](v4/README.md#resume-an-interrupted-write)**. If a short write ends while TinyBrain is merging tables, it saves the progress the worker reported. The next writer can reuse those tables. Beta 3 [splits large merges into smaller tables](docs/v4/IMPLEMENTATION_LEDGER.md#finish-large-merges-across-short-writes) so work can carry over even when one key range takes several writes. In an [earlier 1,200-round Linux test](docs/v4/IMPLEMENTATION_LEDGER.md#reuse-completed-tables-across-short-writes), the final backup held the same number of originals and revisions in 198 MB, down from 1.56 GB in the earlier run.
- **[See where disk space goes](v4/README.md#measure-backup-storage-and-try-compression)** with `verify-backup PATH --storage`. Inspect the size of tables, logs, metadata and original files, plus remaining backup capacity.
- **[Opt into Zstandard](v4/README.md#measure-backup-storage-and-try-compression)** for new tables and write-ahead logs. Existing notebooks can mix compressed and uncompressed tables. Original files keep their exact bytes.

**What changed for a review of 320 notes?** We restored the same notebook twice per build on Linux x64 and verified every original. Here’s how many engine metadata files the reads added after MCP startup.

| How the client asked | Development build `dev.2` | Development build `dev.3` |
| --- | ---: | ---: |
| 320 individual requests | 640 | 0 |
| 10 requests of 32 notes | 20 | 0 |

Batching still saves round trips. Each request sees a fresh snapshot, so another process can add a note between calls. [Repeat the comparison](v4/README.md#compare-individual-and-batched-reads)

**How much space does compression save?** In a shared Linux test, each notebook held 4,096 synthetic observations of 256 bytes each. These are measured backup sizes from one run per setting.

| Input | Default | Zstandard |
| --- | ---: | ---: |
| Short text | 67.03 MB | 18.41 MB |
| Mixed text and binary | 56.15 MB | 15.52 MB |
| Pseudorandom bytes | 37.05 MB | 26.26 MB |

In the mixed test, median read time rose from 49.7 ms to 77.6 ms. Compression stays optional. A separate [100,000-record exercise](https://github.com/rainmana/tinybrain/pull/51) verified backups and restored samples at five milestones. Backup size varied as the engine reclaimed files. [Method and limits](docs/v4/IMPLEMENTATION_LEDGER.md#storage-accounting-and-table-compression-after-beta-2)

**How much room does a backup need?** Two [paced runs](docs/v4/IMPLEMENTATION_LEDGER.md#paced-ingestion-and-backup-headroom) stored the same 19,200 originals on Linux x64. Both ended with 71 active tables. The final backups held 6,880 payload files at 8 records/s and 12,030 at 16 records/s. Checkpoints still referenced many older tables. Use [`verify-backup --storage`](v4/README.md#measure-backup-storage-and-try-compression) to check the remaining file and manifest limits on your own backup.

### Offline reference data in source builds

**Which edition did I check?** [Import a CISA KEV catalog](v4/README.md#search-a-local-cisa-kev-snapshot) from a local file, then ask the CLI or a read-only MCP client about a CVE. Each result carries the edition, origin and digest. Keep the next edition under a new ID and you can reproduce an earlier lookup after an update or a backup restore. A missing ID means only that the selected file has no matching row.

This work follows the Beta 3 candidate. The [three-record sample](v4/tests/kev/README.md) lets you try it offline with a source build.

### Still planned

The focus after Beta 3 stays on a single practitioner's local notebook.

- [ ] Add more [offline reference datasets](https://github.com/rainmana/tinybrain/issues/9), [richer search](https://github.com/rainmana/tinybrain/issues/8) and more of the documented reporting and import workflows.
- [ ] Exercise recovery on physical slow storage, after power loss and with larger workloads.
- [ ] Add access grants, retention controls and audit history before supporting shared notebooks.

[Security roadmap](docs/v4/SECURITY_ROADMAP.md) · [Tracking issue](https://github.com/rainmana/tinybrain/issues/15) · [Feature parity matrix](docs/v4/FEATURE_PARITY_MATRIX.md) · [Implementation evidence](docs/v4/IMPLEMENTATION_LEDGER.md)

## Run stable v3

Extract the archive for your operating system and architecture from the stable release. Run `tinybrain serve` (on Windows, `.\tinybrain.exe serve`) to open the API and dashboard. Visit <http://127.0.0.1:8090/_/>. For an MCP client, configure the extracted executable as the command with no arguments. By default v3 stores the notebook in `~/.tinybrain/memory.db`. [Stable packages](https://github.com/rainmana/tinybrain/releases/tag/v3.0.1) · [v3 setup and configuration](https://github.com/rainmana/tinybrain/blob/v3.0.1/README.md)

## Documentation and development

- [v3 documentation](https://rainmana.github.io/tinybrain/) and [tagged user guide](https://github.com/rainmana/tinybrain/blob/v3.0.1/README.md)
- [v4 build and CLI guide](v4/README.md) and [MCP setup](v4/README.md#mcp-stdio)
- [v4 scope and acceptance criteria](docs/v4/SPECIFICATION.md) and [milestone issues](https://github.com/rainmana/tinybrain/milestone/1)
- [Report a bug](https://github.com/rainmana/tinybrain/issues) and [TinyBrain license](LICENSE)

## Star history

<a href="https://www.star-history.com/?repos=rainmana%2Ftinybrain&amp;type=date">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/chart?repos=rainmana%2Ftinybrain&amp;type=date&amp;theme=dark">
    <img src="https://api.star-history.com/chart?repos=rainmana%2Ftinybrain&amp;type=date" alt="TinyBrain GitHub stars over time" width="660">
  </picture>
</a>
