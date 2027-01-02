<h1 align="center">
  <img src="docs/assets/tinybrain-mark.png" width="112" height="112" alt="TinyBrain mark, a mint brain shaped like an open notebook"><br>
  TinyBrain
</h1>

<p align="center"><strong>A local notebook for security research. Keep the evidence behind a decision and find it again when the facts change.</strong></p>

<p align="center">
  <a href="https://github.com/rainmana/tinybrain/actions/workflows/ci.yml?query=branch%3Amain"><img alt="Go tests on main" src="https://github.com/rainmana/tinybrain/actions/workflows/ci.yml/badge.svg?branch=main"></a>
  <a href="https://github.com/rainmana/tinybrain/actions/workflows/v4.yml?query=branch%3Amain"><img alt="Six native v4 builds on main" src="https://github.com/rainmana/tinybrain/actions/workflows/v4.yml/badge.svg?branch=main"></a>
  <a href="LICENSE"><img alt="TinyBrain code license, MIT" src="https://img.shields.io/badge/license-MIT-237565"></a>
  <a href="https://github.com/rainmana/tinybrain/stargazers"><img alt="GitHub stars" src="https://img.shields.io/github/stars/rainmana/tinybrain?style=flat&amp;color=f2b746"></a>
</p>

<p align="center">
  <a href="https://github.com/rainmana/tinybrain/releases/latest"><img alt="Download the stable release" src="https://img.shields.io/github/v/release/rainmana/tinybrain?style=for-the-badge&amp;label=Stable&amp;color=237565"></a>
  <a href="#try-the-v4-beta"><img alt="Try v4 beta.8" src="https://img.shields.io/badge/v4_preview-beta.8-394979?style=for-the-badge"></a>
</p>

<p align="center"><a href="#try-the-v4-beta">Download Beta 8</a> · <a href="#new-in-beta-8">What’s new</a> · <a href="#workflows-you-can-replay">Workflows</a> · <a href="#project-checklist">Features</a> · <a href="#connect-an-ai-client">Codex &amp; Claude Code</a> · <a href="#offline-reference-data">Reference data</a> · <a href="#star-history">Star history</a></p>

**Two reviewers cite the same evidence and reach opposite conclusions.** TinyBrain shows you [how each review used the same citation](#new-in-beta-8). Keep both reviews, verify the originals and hand the investigation to another person or AI client without copying a chat transcript.

Work offline from a terminal or connect an AI client over [MCP](#connect-an-ai-client). The v4 notebook runs locally with embedded HelixDB. No account, model or separate database server is required.

TinyBrain is free to use and modify under the [MIT license](LICENSE). Imported datasets keep their own licenses.

## Choose a version

| Version | Best for | Get started |
| --- | --- | --- |
| **[Beta 8](https://github.com/rainmana/tinybrain/releases/tag/v4.0.0-beta.8)** · v4 prerelease | A local HelixDB notebook. [Compare decisions](#new-in-beta-8), [track source changes](#offline-reference-data) and recheck evidence when switching AI clients. | [Six native downloads](#try-the-v4-beta) · [CLI and MCP guide](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md) |
| **[v3.0.1](https://github.com/rainmana/tinybrain/releases/tag/v3.0.1)** · stable | The Go and SQLite application with its dashboard, HTTP API and MCP tools. | [Run v3](#run-stable-v3) · [v3 guide](https://github.com/rainmana/tinybrain/blob/v3.0.1/README.md) |

> [!IMPORTANT]
> **Upgrading?** Keep the original notebook and executable. Make and verify a backup with your current version. [Restore a working copy with Beta 8](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/RELEASE.md#restore-a-working-copy). To roll back, reopen the untouched original or restore the previous backup with the old executable.
>
> **[Moving from Beta 7 to Beta 8?](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/RELEASE.md#upgrade-from-beta7)** The search library update removes a [cache dependency flagged by RustSec](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/RELEASE.md#package-inventory-and-remaining-warnings). [Rehearse the upgrade](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#rehearse-the-beta-7-upgrade) with disposable data first. On a restored copy, compare familiar searches and original bytes before adding new work.
>
> **[Coming from Beta 6?](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/RELEASE.md#upgrade-from-beta6)** Check your inbox history on the restored copy before recording outcomes. Beta 6 cannot read inbox reviews that contain a new outcome. Keep exported reports separately from the notebook backup.

<details>
<summary><strong>Upgrading from an earlier beta</strong></summary>

- [Beta 5](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/RELEASE.md#upgrade-from-beta5) cannot read a review with a research link and can reject an entire page containing one. Check an existing item and its revision on both copies before adding links.
- [Beta 4](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/RELEASE.md#upgrade-from-beta4) datasets are ready to search on the restored copy. The old executable cannot manage saved searches, subscriptions or inbox items.
- [Beta 3](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/RELEASE.md#upgrade-from-beta3) notebooks open without conversion.
- [Beta 2](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/RELEASE.md#upgrade-from-beta2) users should leave compression off for the first comparison.
- [Beta 1](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/RELEASE.md#upgrade-from-beta1) cannot open schema 2. Saving the first native original advances the working copy to that schema. A dataset import can trigger this change before indexing finishes.

</details>

## Try the v4 beta

Choose a **Beta 8** ZIP, check its SHA-256 and extract it. The CLI and the MCP server share one executable. The version check below should print `tinybrain 4.0.0-beta.8`. [Checksums](https://github.com/rainmana/tinybrain/releases/download/v4.0.0-beta.8/SHA256SUMS) · [System requirements](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/RELEASE.md#installation-requirements) · [Known warnings](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/RELEASE.md#package-inventory-and-remaining-warnings)

| System | Intel or AMD x64 | ARM64 |
| --- | --- | --- |
| Linux | [Linux x64 ZIP](https://github.com/rainmana/tinybrain/releases/download/v4.0.0-beta.8/tinybrain-x86_64-unknown-linux-gnu.zip) | [Linux ARM64 ZIP](https://github.com/rainmana/tinybrain/releases/download/v4.0.0-beta.8/tinybrain-aarch64-unknown-linux-gnu.zip) |
| macOS | [Intel Mac ZIP](https://github.com/rainmana/tinybrain/releases/download/v4.0.0-beta.8/tinybrain-x86_64-apple-darwin.zip) | [Apple silicon ZIP](https://github.com/rainmana/tinybrain/releases/download/v4.0.0-beta.8/tinybrain-aarch64-apple-darwin.zip) |
| Windows | [Windows x64 ZIP](https://github.com/rainmana/tinybrain/releases/download/v4.0.0-beta.8/tinybrain-x86_64-pc-windows-msvc.zip) | [Windows ARM64 ZIP](https://github.com/rainmana/tinybrain/releases/download/v4.0.0-beta.8/tinybrain-aarch64-pc-windows-msvc.zip) |

**Keep data outside the app folder.** Extract each version into its own folder. Before removing a previous copy, check for a notebook named `assessment` beside the executable. Earlier ZIP examples used that location. Keep a verified backup of any notebook you find there.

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

The restored session includes the **Shift change** snapshot. A snapshot captures selected work. A portable backup copies the whole notebook, including stored original files. [Backup guide](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#backup-and-restore)

</details>

<a id="in-development"></a>
<a id="in-the-current-source-build"></a>
<a id="in-development-after-beta-6"></a>
<a id="in-development-after-beta-7"></a>

## In development after Beta 8

**Installation checks on six platforms.** The [release workflow](docs/v4/RELEASE_READINESS.md#check-the-downloaded-zip) unpacks the whole ZIP on fresh runners. It exercises CLI and read-only MCP access, upgrades a Beta 8 backup, removes the new app and checks the original notebook and client settings.

**Recover a file save after a crash.** If the receipt never arrived, [check the notebook and retry](v4/README.md#recover-an-interrupted-file-save) with the same ID, source and bytes. A committed file needs no second copy. If only the file landed, supply its known SHA-256 to reuse it. TinyBrain verifies both the input and the stored file before accepting the retry.

**Smaller notebook backups.** The [development build](v4/RELEASE.md#upgrade-from-beta8) compresses new engine tables and write-ahead logs with Zstandard. The Beta 8 downloads above still use uncompressed writes by default. Both versions accept `TINYBRAIN_SST_COMPRESSION=zstd` and `TINYBRAIN_SST_COMPRESSION=none`. This setting affects future writes, including compaction. Original file attachments stay byte-for-byte intact.

| 10,000 synthetic notes on Linux x64 | Uncompressed backup | Zstandard backup | Reduction |
| --- | ---: | ---: | ---: |
| Short notes padded to 256 bytes | 141.04 MiB | 37.22 MiB | 73.6% |
| Same length with twelve identifiers per note | 235.26 MiB | 109.29 MiB | 53.5% |

All four restores reproduced every note. Search was slower with compression. Median time in a running MCP client rose from 87 to 111 ms for padded notes and from 124 to 161 ms for notes with identifiers. File counts stayed close to 5,700 in every backup. These are single runs on a shared host. [See the measurements](docs/v4/IMPLEMENTATION_LEDGER.md#compression-and-retained-tables-after-beta-8) or [repeat the comparison](docs/v4/RELEASE_READINESS.md#compare-compression-and-table-retention).

**100,000 notes restored and checked.** Every original matched byte for byte in four Linux x64 runs. Backup size varied with cleanup. At the default 512 KiB table target, the latest run used 332.64 MiB at 100,000 notes and 80.05 MiB after a 16-minute pause and 256 more notes. Using smaller tables helped some interrupted writes but cost more space as the notebook grew. [See why we kept the default](docs/v4/IMPLEMENTATION_LEDGER.md#how-much-work-do-unfinished-tables-repeat) or [repeat the comparison](docs/v4/RELEASE_READINESS.md#measure-repeated-work-inside-a-compaction).

**Faster bursts of notes.** We added the same 8,192 notes to four copies of a 100,256-note notebook. The new build took 19.5% and 24.5% less time in the two Linux comparisons. Every new original survived backup and restore. [See the timing and cleanup tradeoffs](docs/v4/IMPLEMENTATION_LEDGER.md#resumed-merges-and-sustained-writes-after-beta-8).

## New in Beta 8

**[Download Beta 8](#try-the-v4-beta)** to try the comparison below. Both reviews use synthetic evidence. You can run the whole example offline without a model.

### Compare two reviews of the same evidence

In this example, the first review attributes two reports to build 17 because their titles match. Sam checks the labels. The web report says 17 and the PDF says 18. Both reviews cite the same two records. Where do they disagree?

On Linux or macOS, run the [quickstart above](#save-a-note-and-find-it-again) from the extracted directory. Check that `./tinybrain --version` reports `tinybrain 4.0.0-beta.8`. Use the [two-report example](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#review-a-hypothesis-across-findings) to record both reviews without calling a model. Compare them in the same shell.

<!-- quickstart-compare -->
```sh
./tinybrain --data-dir "$D" research compare --target hypothesis --id one-build \
  --before 1 --after 2 --markdown
```

| Finding revision | Model | Sam | Change |
| --- | --- | --- | --- |
| `pdf-title@1` | Supports | Contradicts | Reversed |
| `web-title@1` | Supports | Supports | Unchanged |

[The comparison](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#compare-two-decisions-side-by-side) rechecks both originals and shows each reviewer's reasons. It leaves both decisions intact. Use JSON or read-only MCP `compare_research` for a client. The comparison includes private notes.

### Follow the evidence into the next review

- [x] **[Find the decision](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#search-an-engagement-and-verify-a-handoff)** · Run `research search --text "Build 17"` across findings, hypotheses, timeline reports and inline observations. Keep a result’s `research` reference to verify that exact record later. Use [finding search](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#find-and-verify-a-decision) to see which retests passed and still await closure.
- [x] **[Save a baseline](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#save-a-research-search-and-compare-reviews)** · Run `research save-search` before handing off. When another reviewer weighs in, `research diff-search` shows added, changed and removed matches. A claim can leave a human-only search if its latest review has the `model` role. The human review remains in the notebook.
- [x] **[Recheck a source](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#cite-a-source-for-a-decision)** · January’s build register supports Sam’s decision. February’s edition questions the PDF label. Cite the January record with `research cite-source`, then compare the exact bytes with `research check-source`. [Find decisions that cited changed or missing records](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#find-decisions-affected-by-a-source-update) with `research source-impact`.
- [x] **[Switch AI clients](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#resume-work-in-another-ai-client)** · Save a snapshot with the selected tasks, evidence and decisions. Keep its `handoff` receipt separately. After a restart or restore, `session recall` or read-only MCP `recall_handoff` verifies the originals and flags newer revisions.
- [x] **[Check before each prompt](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#require-fresh-evidence-before-a-turn)** · Pin a reviewed handoff. The optional Codex hook can block a submission if a selected decision changes or an original fails verification. A wrapper can withhold launch for single-request clients. The check sends no prompt to TinyBrain. Enforcement depends on the client running it.

[Beta 8 release notes](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/RELEASE.md#new-in-beta-8) · [Search upgrade and dependency warnings](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/RELEASE.md#package-inventory-and-remaining-warnings) · [Feature parity and testing](docs/v4/PARITY_STATUS.md)

## New in Beta 7

**Close the alert and keep the finding open.** In the [offline checklist walkthrough](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#import-custom-reference-data), February adds “Record the reviewer”. Alex finds a restore log with no reviewer field. In March, two saved searches flag the removal of that requirement. Alex closes the duplicate alert. Sam checks the original log and confirms the field is still missing.

- [x] **[Save the evidence](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#save-and-verify-a-reassessment-report)** · Export one page from the [reassessment queue](#new-in-beta-6) with `datasets reassessment-report` or read-only MCP `reassessment_report`. Both comparisons point to the same 19 bytes in February’s checklist. Save the private JSON and keep its digest separately.
- [x] **[Record a conclusion](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#record-a-reassessment-outcome)** · With `datasets review-inbox-item`, choose `unchanged`, `revise` or `inconclusive`. TinyBrain checks the evidence and item revision before saving the review. Sam records `unchanged` and resolves the remaining March alert. The finding keeps its original revision.
- [x] **[Recheck a saved report](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#verify-the-evidence-behind-a-reassessment)** · Run `datasets verify-reassessment-report` against the retained notebook or a restored copy. Use `--text` for the cited byte ranges or `--outcomes` to see which items have a decision and which still need attention.
- [x] **[Review the history](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#read-the-inbox-history)** · Find the original numbered reviews by author, conclusion, research record or report digest. TinyBrain verifies the comparisons and evidence links for each result. The summary omits notes and search terms.

Run this in the same shell at the end of the walkthrough. Both March alerts are closed. The February investigation still needs attention.

```sh
"$TB" --data-dir "$D" datasets inbox-history --text
```

```text
This page | 3 scanned | 3 items | 1 open | 0 unreviewed | 4 reviews
Outcomes | 1 unchanged | 0 revise | 0 inconclusive
```

Counts cover one page. For a handoff, [count reviews across the notebook](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#count-reviews-across-the-notebook) on a quiet notebook or a restored copy. Keep each report export, its digest and the underlying evidence if you need to verify the selection later.

## Workflows you can replay

| Question | Try this in Beta 8 |
| --- | --- |
| **What changed while I was away?** | [Save a research search](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#save-a-research-search-and-compare-reviews) before handing off. On return, check added, changed and removed results. Compare revisions to see whose assessment changed and which originals they cited. |
| **Was the review finished before handoff?** | [Find every decision for a report](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#read-the-inbox-history) by its SHA-256 digest. Check the status at review time alongside the current status. An inconclusive review may have led to a later resolution. |
| **Did the export really miss the maintenance window?** | The log says 12:11. The window ended at 12:10. A later clock check puts the export at 12:09. [Compare the two timelines](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#reconstruct-an-evidence-timeline), then [reproduce the original report](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#reproduce-a-timeline-report) with the evidence available at the time. |
| **What if a model disagrees with a human retest?** | [Record both assessments](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#record-competing-assessments) on the same finding revision. Compare the captures, confidence and reasoning side by side. The original retest and any later closure remain in the history. |
| **Can I still check a citation after the code moves?** | [Pin a source range](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#pin-a-finding-to-source-lines) to a commit and a saved copy of the file. Recover the cited lines after a refactor. TinyBrain verifies the whole file and the selected bytes. |
| **Which version of the guidance did we use?** | [Compare NVD and CISA KEV](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#compare-a-cve-across-sources) by CVE ID, check the cited [CWE definitions](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#check-an-id-against-a-cwe-edition) and save the lookup pin. Replay it against those same editions after a refresh. |
| **Can another reviewer pick up where I stopped?** | [Save a handoff](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#capture-a-context-snapshot) with evidence hashes, the next check and explicit omissions. [Resume the session](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#start-and-resume-a-session) from a verified backup, including outstanding tasks. |

**What survives a restore?** In a [Linux rehearsal](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/IMPLEMENTATION_LEDGER.md#read-the-inbox-history-across-a-notebook), synthetic reviews of ATT&CK ICS 20.0 and 20.1 produced two decisions on one report. The test restored the notebook and removed the subscription, saved searches and exported file. Both the CLI and MCP still found the decisions by report digest. One was `unchanged` and one was `inconclusive`.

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

With a client connected to the completed [checklist walkthrough](#new-in-beta-7) notebook, try this handoff.

> Use `inbox_history` to find the reviews that cited revision 1 of the `reviewer-field` finding. Follow every page, including empty ones. Who reviewed it, what did they conclude and which investigation is still open? Cite each item ID and review number. Replay the checklist changes with `diff_inbox_item` before quoting the wording.

Use `--allow-write` only when you want the client to store observations or update work. Inbox decisions stay in the CLI. [MCP setup and tool reference](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#mcp-stdio) · [Compare reviews on synthetic evidence](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/LOCAL_MODEL_REVIEW.md)

**Switching clients?** Each Beta 8 ZIP includes the optional [v4 skill](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/skills/using-tinybrain-v4/SKILL.md) for verified handoffs. Give an approved client the [separately saved receipt](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#leave-a-receipt) and try this prompt.

> Call `recall_handoff` with the receipt. If verification fails, stop. Which tasks or decisions have changed since the snapshot? Show the saved and current revisions separately, cite the originals and flag anything that still needs a human decision.

> [!WARNING]
> Notebooks, backups and reports contain plaintext. Use private, encrypted storage and keep independent copies of originals. Read-only access still lets a client send retrieved data to its provider. Use a separate notebook for material you have approved for that client.

## Project checklist

[Research and handoffs](#new-in-beta-8) · [Reports and review history](#new-in-beta-7) · [Reassessment queue](#new-in-beta-6) · [Searches and subscriptions](#new-in-beta-5) · [Reference data](#offline-reference-data) · [Storage](#new-in-beta-3) · [Findings and reports](#new-in-beta-2) · [Roadmap](#still-planned)

<a id="core-features-in-v4-beta2"></a>

<a id="core-features-in-v4-beta3"></a>

<a id="core-features-in-v4-beta4"></a>

<a id="core-features-in-v4-beta5"></a>

<a id="core-features-in-v4-beta6"></a>

<a id="core-features-in-v4-beta7"></a>

### Core features in v4 beta.8

- [x] **Sessions and tasks** · Start and resume sessions, update tasks and reopen previous revisions. [Save a handoff](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#capture-a-context-snapshot) with evidence hashes and explicit omissions.
- [x] **Search and history** · Find text or binary observations, check their provenance and [append attributed notes](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#attributed-annotations) without losing earlier interpretations.
- [x] **Backup and recovery** · Verify every file against a SHA-256 manifest and restore into a new directory.
- [x] **Legacy import** · [Bring over supported records](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#import-legacy-sessions-into-helixdb) from closed v3 SQLite and v2 PocketBase databases, including sessions, entries, relationships, snapshots, task progress and supported local attachments.
- [x] **Offline operation** · Work with local files and HelixDB using the CLI. Native CI exercises Linux, macOS and Windows on both x64 and ARM64.

### New in Beta 2

- [x] [Batch capture](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#store-observations-in-batches) stores up to 32 observations in a single request, with a 1 MiB combined limit. Retry an interrupted submission using the original IDs.
- [x] [Original files](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#store-a-native-original-file) stream from a path or stdin. Verify a file, recover its bytes or check the notebook for missing and unreferenced files.
- [x] [Findings and retests](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#track-an-evidence-linked-finding) preserve the evidence behind each decision. [Competing assessments](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#record-competing-assessments) keep each reviewer's attribution, confidence and citations.
- [x] [Assets and components](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#link-findings-to-assets-and-components) connect findings to affected versions. [Source citations](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#pin-a-finding-to-source-lines) pin a revision, path, line range and optional symbol.
- [x] [Hypothesis reviews](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#review-a-hypothesis-across-findings) compare supporting and contradicting evidence across findings.
- [x] [Evidence timelines](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#reconstruct-an-evidence-timeline) retain late arrivals, corrections and withdrawals. Inspect the event order at an earlier revision.
- [x] [Reproducible reports](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#reproduce-a-timeline-report) preserve the selected events and original JSON. [Versioned templates](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#edit-and-pin-a-report-template) reproduce the text of an earlier handoff or evidence register.
- [x] **Faster backup copies** · Four workers sync files concurrently. TinyBrain checks the staged copy before publishing it.

### New in Beta 3

- [x] **[Review without growing the notebook](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#compare-individual-and-batched-reads)** · Look up a note, search from an MCP client or make a backup. Readers keep checkpoints in memory and leave the notebook files unchanged.
- [x] **[Read up to 32 originals at once](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#read-observations-in-batches)** · Use `observation get-batch` or the read-only MCP tool `read_artifacts` for up to 1 MiB of inline originals. Get verified bytes in request order. A missing or invalid entry fails the whole request.
- [x] **[Check a write after a timeout](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#check-a-write-after-a-query-deadline)** · A write can finish before its confirmation arrives. The CLI and MCP explain how to check what was saved before retrying. [Storage errors](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#recover-from-a-storage-error) also identify the affected component.
- [x] **[Resume interrupted storage work](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#resume-an-interrupted-write)** · When TinyBrain combines storage tables, it saves progress in smaller steps. The next writer can reuse completed tables after checking that the work is still valid.
- [x] **[See where disk space goes](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#measure-backup-storage-and-try-compression)** · Run `verify-backup PATH --storage` to inspect tables, logs, metadata and originals. Opt into Zstandard for new tables and write-ahead logs. Original files keep their exact bytes. Compression is off by default.

**How does a larger notebook behave?** In a [Beta 8 Linux run](docs/v4/IMPLEMENTATION_LEDGER.md#delayed-sync-and-paired-search-on-beta-8), TinyBrain verified all 10,000 synthetic originals after restore. Median search time was 78 ms with a running MCP server and 189 ms including launch. The backup used 142.77 MiB for 2.44 MiB of input. These measurements cover one host and 100 paired searches with the OS cache intact.

<details>
<summary><strong>What changed on disk? Linux measurements from development builds</strong></summary>

**How quickly could writing resume?** In a [Linux comparison](docs/v4/IMPLEMENTATION_LEDGER.md#recovery-after-an-interrupted-local-compaction), Beta 2 paused for about 28–29 seconds in seven of twelve trials. All 96 follow-up writes on the development build took under half a second each. In an [earlier 1,200-round test](docs/v4/IMPLEMENTATION_LEDGER.md#reuse-completed-tables-across-short-writes), the final backup measured 198 MB with table reuse, down from 1.56 GB in the previous run for the same number of originals and revisions. Beta 3 also [splits large merges into smaller tables](docs/v4/IMPLEMENTATION_LEDGER.md#finish-large-merges-across-short-writes).

**What changed for a review of 320 notes?** We restored the same notebook twice per build on Linux x64 and verified every original. Here’s how many engine metadata files the reads added after MCP startup.

| How the client asked | Development build `dev.2` | Development build `dev.3` |
| --- | ---: | ---: |
| 320 individual requests | 640 | 0 |
| 10 requests of 32 notes | 20 | 0 |

Batching still saves round trips. Each request sees a fresh snapshot, so another process can add a note between calls. [Repeat the comparison](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#compare-individual-and-batched-reads)

**How much space does compression save?** In a shared Linux test, each notebook held 4,096 synthetic observations of 256 bytes each. These are measured backup sizes from one run per setting.

| Input | Uncompressed | Zstandard |
| --- | ---: | ---: |
| Short text | 67.03 MB | 18.41 MB |
| Mixed text and binary | 56.15 MB | 15.52 MB |
| Pseudorandom bytes | 37.05 MB | 26.26 MB |

In the mixed test, median read time rose from 49.7 ms to 77.6 ms. The [published Beta 8](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#measure-backup-storage-and-try-compression) defaults to uncompressed writes. A separate [100,000-record exercise](https://github.com/rainmana/tinybrain/pull/51) verified backups and restored samples at five milestones. Backup size varied as the engine reclaimed files. [Method and limits](docs/v4/IMPLEMENTATION_LEDGER.md#storage-accounting-and-table-compression-after-beta-2)

**How much room does a backup need?** Two [paced runs](docs/v4/IMPLEMENTATION_LEDGER.md#paced-ingestion-and-backup-headroom) stored the same 19,200 originals on Linux x64. Both ended with 71 active tables. The final backups held 6,880 payload files at 8 records/s and 12,030 at 16 records/s. Checkpoints still referenced many older tables. Use [`verify-backup --storage`](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#measure-backup-storage-and-try-compression) to check the remaining file and manifest limits on your own backup.

</details>

## New in Beta 4

**Keep the edition behind a decision.** Import a reference file, cite the exact record you used and compare it with a later edition. [Beta 4](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.4/v4/RELEASE.md#new-in-beta-4) adds offline imports to the CLI and read-only queries to MCP. A new notebook starts empty. You choose which files to bring in and when to update them.

### Offline reference data

**In every ZIP** · Import local files, verify their digests, search records and compare editions. Check the origin of each file separately. Treat imported text as untrusted and review explicit links before drawing conclusions.

- [x] Preview an import without opening a notebook. List, search and compare snapshots from the CLI or a read-only MCP client.
- [x] [Compare NVD and KEV by CVE ID](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#compare-a-cve-across-sources). Keep historical claims, disagreements and byte citations together.
- [x] [Review an NVD update](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#preview-an-nvd-refresh) in the CLI or MCP. Use the review ID to prevent publishing a different selection.
- [x] [Check CWE definitions against a specific edition](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#check-an-id-against-a-cwe-edition). Follow explicit relationships and replay a lookup across NVD, KEV and CWE after an update.
- [x] [Read OWASP Top 10 2025](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#import-owasp-top-10-2025) and follow each explicit CWE link to its cited definition in a selected MITRE edition.
- [x] [Import NIST CSF 2.0](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#import-nist-csf-20) and follow the hierarchy, implementation examples and withdrawal history.
- [x] [Bring your own control mappings](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#map-internal-controls) in JSON. Search explicit claims from either end in the CLI and read-only MCP.
- [x] [Import local STIX 2.1](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#import-a-stix-bundle) for ATT&CK Enterprise, Mobile, ICS or custom collections. Inspect markings, revocations, earlier versions and missing references.
- [x] [Import RSS 2.0 notifications](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#import-an-rss-feed) with publisher dates, source links and byte citations.
- [x] Resume NVD or [custom JSON Lines](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#define-a-local-catalog) imports from verified checkpoints, even after restoring a backup.
- [x] [Import a plain-text collection](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#import-a-literal-text-collection) with the Big List of Naughty Strings example.

**Optional tools** · The [Beta 8 source tree](https://github.com/rainmana/tinybrain/tree/v4.0.0-beta.8/v4/scripts) includes [Python 3.11+ helpers](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md) for NVD, TAXII and RSS downloads and for converting OWASP ASVS and control mapping CSVs. These scripts are separate from the native ZIPs. Only an explicit `--fetch` enables network requests in the feed helpers.

- [x] [Check NVD freshness and sync modified records](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#check-for-updates). Review conflicting timestamps and compare with the previous selection.
- [x] [Stage TAXII 2.1 updates](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#apply-later-additions) from a selected HTTPS collection. Keep the original object bytes and compare observed versions.
- [x] [Check an RSS feed for updates](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#check-for-a-new-rss-edition) with HTTP validators and review the result offline.
- [x] [Convert OWASP ASVS 5.0.0](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#convert-owasp-asvs-500) from its English CSV and look up requirements by level or section.
- [x] [Convert control mapping CSVs](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#prepare-a-mapping-csv) into JSON and check the source and target IDs against your chosen editions.

<details>
<summary><strong>Examples and answers for working with reference data</strong></summary>

**Can I import the whole CVE history?** [Load NVD CVE JSON 2.0 by year](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#import-resumable-feeds). If an import stops, completed years remain searchable. Every result points to the original bytes and keeps the publisher’s status, available CVSS scores and explicit CWE links. The [Linux rehearsal](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#check-a-complete-import) imported 450,194 records from 25 annual files. Counts change as NIST revises the files.

**What would an update change?** [Preview an NVD refresh](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#preview-an-nvd-refresh) before switching editions. See which CVEs would disappear, roll back or show conflicting versions. Check the original bytes on both sides and use the review ID to publish only the selection you reviewed.

**Do NVD and CISA cite the same weakness?** [Compare both editions in one lookup](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#compare-nvd-and-kev) with `datasets lookup-cve CVE-2026-152070` or the read-only MCP tool `lookup_cve`. Follow each CWE reference back to the exact record. Save the returned `pin` to replay both sides after an update. A missing source and a checked catalog with no match give different answers.

**What did that CWE mean in the edition I used?** [Import a MITRE CWE catalog](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#check-an-id-against-a-cwe-edition) and add `--cwe-snapshot-id cwe-5.1` to the lookup. Each cited ID gets its definition, status and mapping guidance when available. A retired ID keeps its original entry. A missing ID stays unresolved.

**Did OWASP actually map that CWE?** [Check the 2025 Top 10](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#check-owasp-top-10-mappings) in either direction. A03 mentions CWE-477 in its overview, but its explicit list links to CWE-447 using a label MITRE assigns to CWE-477. TinyBrain preserves the published link and both labels so you can inspect the disagreement.

**Who linked this control to a framework outcome?** [Check a mapping](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#check-a-control-against-nist-csf) to read the original control, the NIST CSF outcome and the reviewer's explanation together. Each has its own citation. Missing IDs stay visible, and updating the framework leaves earlier answers reproducible.

**Did the publisher change that notice?** [Compare two RSS snapshots](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#compare-two-local-feeds). The example follows a maintenance notice through a change of date, headline and URL. Search by category or publication time and check the exact XML behind either version. Older items stay available even after they fall off the feed.

**What changed in ATT&CK?** [Compare two ATT&CK editions](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#check-a-published-edition) or [try a custom STIX bundle](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#try-a-custom-bundle). In the ICS 20.0 snapshot, `--unresolved-only` finds 12 records pointing to four missing objects. In 20.1, all 12 resolve. TinyBrain keeps both editions so you can see what was available when a decision was made.

**What if a TAXII download stops halfway through?** [Resume a TAXII 2.1 collection](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#resume-a-taxii-collection) at the last verified page. Review the bundle offline, then import only the bytes you approved. When an update revokes an object, you can still read the version that informed the earlier decision. [Try a local example](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#try-it-offline) without a server.

**Can I reproduce an answer after an update?** [Pin your NVD files](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#keep-an-nvd-lookup-reproducible) and ask `datasets lookup-nvd CVE-1999-0001` or the read-only MCP tool `lookup_nvd`. TinyBrain checks the relevant year and subsequent modified files. Save the returned `set_id` to repeat the lookup later, even after a correction or rejection.

**Which edition did I check?** [Import a CISA KEV catalog](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#search-a-local-cisa-kev-snapshot) from a local file, then ask the CLI or a read-only MCP client about a CVE. Each result carries the edition, origin and digest. Keep the next edition under a new ID and you can reproduce an earlier lookup after an update or a backup restore. A missing ID means only that the selected file has no matching row.

From the Beta 8 source tree, try the [three-record sample](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/tests/kev/README.md) from the 2026.12.18 edition or [rehearse a full import](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/tests/kev/README.md#rehearse-the-full-edition) with your own copy of that edition.

**Can I bring my own standard?** [Import a checklist or a JSON catalog](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#import-custom-reference-data) with your own record IDs, types and named links. For example, find every requirement that references one internal policy. A new edition gets a separate snapshot. `datasets diff` shows which records changed, including across KEV editions.

</details>

## New in Beta 5

**Which relationships changed?** In an [ATT&CK ICS comparison](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/IMPLEMENTATION_LEDGER.md#inbox-replay-with-publisher-data), one course of action changed between 20.0 and 20.1. Thirteen relationships cited that record. TinyBrain could still show both editions and their citations after the reviewer removed the subscription and restored a backup.

- [x] [Search across up to eight snapshots](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#search-across-editions) with `datasets search-across` or MCP `search_datasets`. Check exact IDs and explicit links separately from text mentions.
- [x] [Trace a relationship](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#trace-dataset-relationships) with `datasets trace` or MCP `trace_datasets`. Follow up to three steps in either direction. For example, trace an internal control to a NIST CSF outcome and then to its parent category. Check who supplied each link and which records are missing.
- [x] [Save a search or trace](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#save-a-search-and-check-for-changes). Compare a new edition against the original to see which answers appeared, changed or disappeared. Keep the original query for replay.
- [x] [Subscribe to a source](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#monitor-a-source) with up to eight saved queries. See which checks are due and refresh explicitly against the last accepted edition. The optional [RSS and TAXII helpers](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#refresh-from-rss-or-taxii) can sync reviewed updates.
- [x] [Review changes in an inbox](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#review-an-intelligence-inbox). Add `--inbox` when subscribing to keep one item per changed query. Open a comparison, record a decision and link a local observation. Later refreshes leave the earlier citations intact.

The native tools run offline. You choose when to refresh. An MCP client can list open items with `list_inbox` and replay a comparison with `diff_inbox_item`. Use the CLI to record decisions. [Inbox retention and access](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#retention-and-access)

## New in Beta 6

**One finding, two reasons to look again.** In the [offline checklist walkthrough](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#import-custom-reference-data), one search watches the whole checklist and another watches only the reviewer requirement. Both lead back to the finding Alex cited in February.

Run this in the walkthrough notebook after the [second search changes](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#check-other-saved-searches). The walkthrough uses the native ZIP, a POSIX shell and Python 3.

```sh
"$TB" --data-dir "$D" datasets reassessment-queue
```

The result groups both changes under `reviewer-field` revision 1. Alex can replay the original addition and the later removal, resolve one inbox item and leave the other open. The finding stays unchanged.

- [x] **[Cite a decision](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#link-a-review-to-research)** · Link an inbox note to a finding revision, hypothesis review or saved timeline report. Start from that decision to find earlier reviews, including closed ones.
- [x] **[Check a recurring change](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#find-decisions-to-revisit)** · Use `datasets inbox-impact` to find earlier changes to the same record or relationship in a saved query. Each example includes instructions to replay both comparisons.
- [x] **[Look across searches](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md#check-other-saved-searches)** · Add `--across-queries` to connect a changed relationship to an earlier review of the record it references. TinyBrain requires the exact record in the same imported snapshot. Two unrelated changes that only point to a common unchanged record cannot trigger a match.
- [x] **[Review the queue](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#reassess-earlier-decisions)** · Start from all open changes or filter by subscription, search or decision. Each page groups its reasons by the exact research record. Follow `next_after` until it is null, even on an empty page. A decision can have more reasons on later pages.

The queue runs offline in the CLI and read-only MCP. A match suggests what to check. The reviewer decides whether the evidence changes the conclusion.

## Still planned

TinyBrain v4 currently assumes one trusted OS account.

- [ ] Add more [offline reference datasets](https://github.com/rainmana/tinybrain/issues/9), [richer search](https://github.com/rainmana/tinybrain/issues/8) and more of the documented reporting and import workflows.
- [ ] Repeat the [recovery and search checks](docs/v4/RELEASE_READINESS.md#reproduce-the-linux-recovery-and-search-checks) on physical slow storage and larger notebooks. Verify acknowledged writes after power loss.
- [ ] Add access grants, retention controls and audit history before supporting shared notebooks.
- [ ] [Sign and notarize macOS packages](docs/v4/SECURITY_ROADMAP.md#maintenance-backlog), then test an optional installer that keeps notebooks and client settings intact.

[Security roadmap](docs/v4/SECURITY_ROADMAP.md) · [Tracking issue](https://github.com/rainmana/tinybrain/issues/15) · [Feature parity matrix](docs/v4/FEATURE_PARITY_MATRIX.md) · [Implementation evidence](docs/v4/IMPLEMENTATION_LEDGER.md)

## Run stable v3

Extract the archive for your operating system and architecture from the stable release. Run `tinybrain serve` (on Windows, `.\tinybrain.exe serve`) to open the API and dashboard. Visit <http://127.0.0.1:8090/_/>. For an MCP client, configure the extracted executable as the command with no arguments. By default v3 stores the notebook in `~/.tinybrain/memory.db`. [Stable packages](https://github.com/rainmana/tinybrain/releases/tag/v3.0.1) · [v3 setup and configuration](https://github.com/rainmana/tinybrain/blob/v3.0.1/README.md)

## Documentation and development

- [v3 documentation](https://rainmana.github.io/tinybrain/) and [tagged user guide](https://github.com/rainmana/tinybrain/blob/v3.0.1/README.md)
- [Beta 8 CLI and MCP guide](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/README.md), [release notes](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/RELEASE.md#new-in-beta-8) and [upgrade from Beta 7](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/RELEASE.md#upgrade-from-beta7)
- [Build from source](v4/README.md#build), [configure MCP](v4/README.md#mcp-stdio) and [check release readiness](docs/v4/RELEASE_READINESS.md)
- [v4 scope and acceptance criteria](docs/v4/SPECIFICATION.md) and [milestone issues](https://github.com/rainmana/tinybrain/milestone/1)
- [Report a bug](https://github.com/rainmana/tinybrain/issues) and [TinyBrain license](LICENSE)

## Star history

<a href="https://www.star-history.com/?repos=rainmana%2Ftinybrain&amp;type=date">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/chart?repos=rainmana%2Ftinybrain&amp;type=date&amp;theme=dark">
    <img src="https://api.star-history.com/chart?repos=rainmana%2Ftinybrain&amp;type=date" alt="TinyBrain GitHub stars over time" width="660">
  </picture>
</a>
