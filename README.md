<h1 align="center">
  <img src="docs/assets/tinybrain-mark.png" width="112" height="112" alt="TinyBrain mark, a mint brain shaped like an open notebook"><br>
  TinyBrain
</h1>

<p align="center"><strong>A local-first security knowledge, intelligence and evidence platform for security engineers, analysts and their AI tools.</strong></p>

<p align="center">
  <a href="https://github.com/rainmana/tinybrain/actions/workflows/ci.yml?query=branch%3Amain"><img alt="Go tests on main" src="https://github.com/rainmana/tinybrain/actions/workflows/ci.yml/badge.svg?branch=main"></a>
  <a href="https://github.com/rainmana/tinybrain/actions/workflows/v4.yml?query=branch%3Amain"><img alt="Six native v4 builds on main" src="https://github.com/rainmana/tinybrain/actions/workflows/v4.yml/badge.svg?branch=main"></a>
  <a href="LICENSE"><img alt="TinyBrain code license, MIT" src="https://img.shields.io/badge/license-MIT-237565"></a>
  <a href="https://github.com/rainmana/tinybrain/stargazers"><img alt="GitHub stars" src="https://img.shields.io/github/stars/rainmana/tinybrain?style=flat&amp;color=f2b746"></a>
</p>

<p align="center">
  <a href="https://github.com/rainmana/tinybrain/releases/latest"><img alt="Download the stable release" src="https://img.shields.io/github/v/release/rainmana/tinybrain?style=for-the-badge&amp;label=Stable&amp;color=237565"></a>
  <a href="#try-the-v4-beta"><img alt="Try v4 beta.1" src="https://img.shields.io/badge/v4_preview-beta.1-394979?style=for-the-badge"></a>
</p>

<p align="center"><a href="#project-checklist">Feature checklist</a> · <a href="v4/README.md#mcp-stdio">Connect Codex or Claude Code</a> · <a href="#star-history">Star history</a></p>

TinyBrain helps a responder preserve the original evidence, an analyst record what it supports or contradicts, and a colleague or program independently verify the bytes. Security research and engagement work are the product focus. Today the HelixDB notebook supplies provenance, revision history and continuity. Typed findings, remediation and retest, control mappings and source-backed intelligence are the next layer. [Security roadmap and evidence](docs/v4/SECURITY_ROADMAP.md)

## Choose a version

| Version | What you can use | Where to start |
| --- | --- | --- |
| **Stable v3.0.1** | The Go application stores sessions, notes, relationships and task progress in SQLite. Use MCP over stdio, or start the local dashboard and HTTP API. | [Stable downloads](https://github.com/rainmana/tinybrain/releases/tag/v3.0.1) · [v3 user guide](https://github.com/rainmana/tinybrain/blob/v3.0.1/README.md) |
| **v4.0.0-beta.1** | Start a session in an empty HelixDB notebook, update tasks, capture a handoff with original evidence and resume after restore. | [Beta downloads](https://github.com/rainmana/tinybrain/releases/tag/v4.0.0-beta.1) · [Beta usage guide](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.1/v4/README.md) |
| **Beta 2 candidate** | Preserve original files, review findings and reproduce timeline reports from pinned evidence. | [Upgrade and rollback](https://github.com/rainmana/tinybrain/blob/feb7a22e0bfb97837a8542620d60dfe1fbdb8dad/v4/RELEASE.md#upgrade-from-beta1) · [Candidate guide](https://github.com/rainmana/tinybrain/blob/feb7a22e0bfb97837a8542620d60dfe1fbdb8dad/v4/README.md) |

Development builds after the Beta 2 candidate can [store up to 32 observations together](v4/README.md#store-observations-in-batches) through the CLI or a write-enabled MCP client. They also shorten storage maintenance waits, check for previously committed observations on retry and sync backup files concurrently. [Measure a disposable notebook](v4/README.md#measure-a-local-notebook) or [review the restart check](v4/README.md#verification-and-scope).

The v4 CLI and MCP server work locally with embedded HelixDB. The build excludes the upstream telemetry component, and the Linux process suite checks offline operation. You can use the CLI without a model or cloud account. Engagements and portable backups are plaintext. Use OS-level storage protection appropriate to the evidence. Multi-user grants are still planned. [Build evidence and limits](v4/RELEASE.md)

Beta.1 updates `serde_json` to 1.0.157 for three RustSec advisories affecting JSON parsing. [Tagged dependency review](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.1/v4/RELEASE.md#what-was-checked)

## Run stable v3

Extract the archive for your operating system and architecture from the stable release. Run `tinybrain serve` (on Windows, `.\tinybrain.exe serve`) to open the API and dashboard. Visit <http://127.0.0.1:8090/_/>. For an MCP client, configure the extracted executable as the command with no arguments. By default v3 stores the notebook in `~/.tinybrain/memory.db`. [Stable packages](https://github.com/rainmana/tinybrain/releases/tag/v3.0.1) · [v3 setup and configuration](https://github.com/rainmana/tinybrain/blob/v3.0.1/README.md)

## Try the v4 beta

Download one ZIP and compare its SHA-256 with the corresponding entry in the release manifest. Each archive includes the CLI, MCP server, guide and component notices. [Checksums](https://github.com/rainmana/tinybrain/releases/download/v4.0.0-beta.1/SHA256SUMS) · [Tested systems and runtime requirements](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.1/v4/RELEASE.md)

| System | Intel or AMD x64 | ARM64 |
| --- | --- | --- |
| Linux | [Linux x64 ZIP](https://github.com/rainmana/tinybrain/releases/download/v4.0.0-beta.1/tinybrain-x86_64-unknown-linux-gnu.zip) | [Linux ARM64 ZIP](https://github.com/rainmana/tinybrain/releases/download/v4.0.0-beta.1/tinybrain-aarch64-unknown-linux-gnu.zip) |
| macOS | [Intel Mac ZIP](https://github.com/rainmana/tinybrain/releases/download/v4.0.0-beta.1/tinybrain-x86_64-apple-darwin.zip) | [Apple silicon ZIP](https://github.com/rainmana/tinybrain/releases/download/v4.0.0-beta.1/tinybrain-aarch64-apple-darwin.zip) |
| Windows | [Windows x64 ZIP](https://github.com/rainmana/tinybrain/releases/download/v4.0.0-beta.1/tinybrain-x86_64-pc-windows-msvc.zip) | [Windows ARM64 ZIP](https://github.com/rainmana/tinybrain/releases/download/v4.0.0-beta.1/tinybrain-aarch64-pc-windows-msvc.zip) |

On Linux or macOS, run these commands from the extracted directory. Choose a new notebook path under your home directory. The last command prints the original note.

```sh
chmod +x ./tinybrain
./tinybrain --data-dir "$HOME/field-notes" init
printf 'Quartz on page seven.\n' | ./tinybrain --data-dir "$HOME/field-notes" observation put page-7 --source "Field notebook"
./tinybrain --data-dir "$HOME/field-notes" observation get page-7
```

On Windows, run `.\tinybrain.exe --data-dir "$HOME\field-notes" init` in PowerShell. A v4 notebook has its own directory. To bring in an older notebook, use the importer with a closed v3 SQLite or v2 PocketBase database and a new destination. [Import guide for beta.1](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.1/v4/README.md#import-legacy-sessions-into-helixdb)

## Project checklist

### Available in v4 beta.1

- [x] Store original observation bytes with their source. Retrieve them by ID, verify their hash and search indexed text.
- [x] Append an annotation and reopen earlier revisions.
- [x] Back up a notebook, verify the manifest and restore it to a new directory.
- [x] Import sessions, memory entries, relationships, context snapshots and task progress from supported SQLite and PocketBase layouts. The PocketBase entry importer also copies local memory-entry attachments.
- [x] Find and read imported snapshots and tasks over MCP.
- [x] Build and exercise release binaries on Linux, macOS and Windows, each on x64 and ARM64.
- [x] Start and resume a native session. Create a task, update its progress and recover its revision history.
- [x] Save a named snapshot with selected task revisions, evidence hashes and a record of what you left out.
- [x] Register the Linux x64 package in fresh Codex CLI and Claude Code profiles and retrieve saved evidence.
- [x] Rehearse an interrupted migration from the published alpha on historical SQLite and PocketBase fixtures. Compare all five supported record types and original attachment bytes after restore. [Procedure and limits](v4/README.md#rehearse-an-interrupted-migration)

[Beta downloads and test evidence](https://github.com/rainmana/tinybrain/releases/tag/v4.0.0-beta.1) · [Compare model reviews on the same synthetic case](docs/v4/LOCAL_MODEL_REVIEW.md)

### In the Beta 2 candidate

The download links above still point to the published Beta 1. To try the candidate, use the [native builds](v4/README.md#github-actions-builds) and restore a verified backup into a new directory. **The first successful `artifact put` makes that copy unreadable by Beta 1.** [Keep a rollback copy](v4/RELEASE.md#upgrade-from-beta1)

- [x] Stream engagement-owned originals, verify hashes and restore files with acquisition records.
- [x] Link a finding to an original, preserve failed and passing retests, and record an independent reviewer's decision.
- [x] Preserve supporting and contradicting assessments of the same finding decision with each reviewer's attribution, confidence and evidence digest. [Example](v4/README.md#record-competing-assessments)
- [x] Link findings to assets and component versions, follow the links in either direction and review corrections. [CLI and MCP guide](v4/README.md#link-findings-to-assets-and-components)
- [x] Pin findings to a repository revision, file, line range and optional symbol. Retrieve the exact saved lines through the CLI or MCP. [Source example](v4/README.md#pin-a-finding-to-source-lines)
- [x] Compare findings in a hypothesis, preserve opposing reviews and verify the original evidence for each citation. [Review walkthrough](v4/README.md#review-a-hypothesis-across-findings)
- [x] Compare event times and reconstruct earlier timelines after late evidence, corrections or withdrawals. [Timeline walkthrough](v4/README.md#reconstruct-an-evidence-timeline)
- [x] Save an analysis of selected timeline events and reproduce its exact JSON after edits or restore. [Report walkthrough](v4/README.md#reproduce-a-timeline-report)
- [x] Edit and reuse timeline handoffs and evidence registers. Pin the template revision to reproduce the original text after edits. [Template guide](v4/README.md#edit-and-pin-a-report-template)

### Still planned

- [ ] Add intelligence relationships and interoperable report imports.
- [ ] Complete the wider v4 roadmap, including access controls, artifact retention, the dashboard and API, and performance verification.

[Beta checklist](https://github.com/rainmana/tinybrain/issues/15) · [Feature parity matrix](docs/v4/FEATURE_PARITY_MATRIX.md) · [Implementation evidence](docs/v4/IMPLEMENTATION_LEDGER.md)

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
