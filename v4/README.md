# Tinybrain 4.0.0-beta.9.dev.3

**[In development after Beta 8](RELEASE.md#upgrade-from-beta8)** · [Start a notebook](#local-cli) · [Compression settings](#measure-backup-storage-and-try-compression) · [Resume in another client](#resume-work-in-another-ai-client) · [Require fresh recall](#require-fresh-evidence-before-a-turn)

Tinybrain keeps original evidence, decisions and reference material in a private local notebook. HelixDB replaces PocketBase as the v4 storage engine. The CLI and stdio MCP server can retrieve original bytes and verify their SHA-256 digest offline. This prerelease assumes one trusted OS account. Protect the plaintext notebook and backups, and connect only MCP clients authorized to read the entire engagement.

**Using an existing notebook?** Keep your original notebook, its executable and a verified backup. Follow the [Beta 8 upgrade guide](RELEASE.md#upgrade-from-beta8) or select your version in the [release notes](RELEASE.md). Run this build on a restored copy. Check familiar search results and original bytes there before recording new work. Keep exported reports and handoff receipts separately.

**Starting with the ZIP?** [Create a disposable notebook](#local-cli). With `jq`, you can [leave a receipt](#leave-a-receipt) for a second client, [recheck the selected evidence](#recheck-on-each-turn) and [try the optional per-turn check](#require-fresh-evidence-before-a-turn). The ZIP includes the [v4 skill](skills/using-tinybrain-v4/SKILL.md) and [Python 3.11+ helper](clients/turn_recall.py). You choose whether to enable them.

| What would you like to check? | Where to start |
|---|---|
| Why did two reviewers disagree? | [Follow a claim about two reports](#review-a-hypothesis-across-findings). [Find the decision](#search-an-engagement-and-verify-a-handoff), [save a baseline](#save-a-research-search-and-compare-reviews) and [compare the reviews](#compare-two-decisions-side-by-side). |
| Which conclusions rely on a changed source? | [Cite a record](#cite-a-source-for-a-decision) from a local edition. [Find the decisions affected by an update](#find-decisions-affected-by-a-source-update) without changing the earlier reviews. |
| How do I track work across a checklist update? | [Compare two checklists](#import-custom-reference-data), [monitor the source](#monitor-a-source) and [review changes](#review-an-intelligence-inbox). [Check for duplicate alerts](#check-other-saved-searches), [open the reassessment queue](#reassess-earlier-decisions) and [verify a report](#save-and-verify-a-reassessment-report). |
| Which reviews still need attention? | [Find passing retests awaiting closure](#find-and-verify-a-decision). For intelligence alerts, [record an outcome](#record-a-reassessment-outcome) or [count reviews across the notebook](#count-reviews-across-the-notebook). |
| What do the datasets say? | Supply local files to [search across editions](#search-across-editions), [trace explicit links](#trace-dataset-relationships) or [compare a CVE across sources](#compare-a-cve-across-sources). |

**Using examples with scripts or sample files?** The ZIP omits `scripts/`, `tests/` and `examples/`. Paths to these directories start at `v4/` in the matching source checkout. For a build from GitHub Actions, use the commit in the ZIP’s `build.json`. Set `TB` to the executable’s absolute path before changing directories. The [optional feed helpers and CSV converters](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md) require Python 3.11+. [Product scope](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/SECURITY_ROADMAP.md)

## Build

To build from source, install Git, Python 3, the Rust toolchain specified in `rust-toolchain.toml`, a native C/C++ build toolchain and CMake. On Windows use the MSVC build tools. From the repository’s `v4/` directory run

```sh
python3 scripts/prepare-helix.py
cargo build --release --locked
```

The preparation script fetches the [pinned Helix and SlateDB commits](https://github.com/rainmana/tinybrain/blob/main/v4/scripts/engine_sources.py). It applies both patches and verifies the resulting Git trees. The Helix patch disables query telemetry, exposes an embedded client constructor and passes the configured retry limit to readers. The SlateDB patch lets the local writer reuse finished tables during compaction. The next worker starts reading at the last saved key when the table metadata matches the last row. The two patches also select Tantivy 0.27.0 for full-text search and Figment 0.11.0 for configuration. The text cache and compaction code use Tantivy’s index metadata to list segment files.

For local clones, set `HELIX_GIT_SOURCE` and `SLATEDB_GIT_SOURCE` to their respective paths. Each clone must contain the pinned commit. Cargo fetches build dependencies on first use. After the initial build, you can run the preparation script again and use `cargo build --release --locked --offline`.

If an existing checkout differs from the pin, the script stops and names the affected directory. Move that directory (`.deps/helix` or `.deps/slatedb`) aside to preserve local edits. Rerun the preparation command.

On Windows use `python scripts/prepare-helix.py` and `target\release\tinybrain.exe`. Linux uses procfs and local advisory locks. macOS uses directory locks and exclusive rename. Windows uses an owner-and-SYSTEM ACL on NTFS, rejects reparse points and serializes opens by volume and file ID. Use a trusted local parent directory on each platform.

## GitHub Actions builds

Open **v4 native builds** for the commit you want. The matrix covers Linux, macOS and Windows on x64 and ARM64. Each runner checks the architecture and runs the CLI and MCP acceptance suite against the executable extracted from its native ZIP. Linux also denies Internet sockets, traces network calls and tests [file recovery](#recover-an-interrupted-file-save) after disk-full errors and process termination. Separate [install jobs](RELEASE.md#what-the-release-workflow-checks) unpack the whole ZIP on fresh runners and check upgrade, removal and rollback. The final job checks all six ZIPs against the same commit and package version, then stages them with a single `SHA256SUMS` in the **v4-release-assets** artifact. On Linux, use `sha256sum -c SHA256SUMS` in the extracted artifact directory. The ZIP includes the CLI guide, release notes, optional v4 skill and per-turn helper, report templates, licenses and notices, CycloneDX SBOM, advisory receipt and build results. V4 tags must match the package version. Publication is a separate release action. [Workflow runs](https://github.com/rainmana/tinybrain/actions/workflows/v4.yml)

Each native runner updates a task in a live import and a restored backup produced by the published alpha.4 binary, then reopens its original row and revision history. Each runner also checks the four snapshot and task MCP tools against live imports and restored backups made with the published alpha.3 binary. Both v3 SQLite and v2 PocketBase inputs are covered. Each runner also upgrades a live engagement and a backup made by the published alpha.2. It checks original tasks, context snapshots, memory entries and PocketBase files for the two supported source layouts. Pull requests from `release/v4.*` branches and builds of v4 tags also check upgrades from the published alpha.1 on each platform. Both an existing engagement and a restored alpha.1 backup must import the original entries, attachment bytes and directed relationships.

Each native job [tests the new compression default and an explicit opt-out on a Beta 8 copy](#rehearse-the-beta-8-upgrade). It also [recalls a snapshot and searches an index created by Beta 7](#rehearse-the-beta-7-upgrade). The checks cover retry, new writes on a restored copy, restart and rollback. The [Beta 6 upgrade](#rehearse-the-beta-6-upgrade) covers cited reports, outcomes and review history. The [Beta 5 upgrade](#rehearse-the-beta-5-upgrade) checks research links, both kinds of impact lookup and the reassessment queue. The jobs also check upgrades from [Beta 4](#rehearse-the-beta-4-upgrade), [Beta 3](#rehearse-the-beta-3-upgrade), [Beta 2](#rehearse-the-beta-2-upgrade) and [Beta 1](#rehearse-the-beta-1-upgrade). Release assembly checks the Beta 1 through 8 receipts against the candidate ZIP, its executable, the baseline ZIP hashes and the test inputs. It also verifies that the per-turn check ran with the helper and executable in that ZIP.

## Local CLI

Keep the extracted application separate from your notebooks and backups. Start in the [verified ZIP directory](RELEASE.md#install-and-remove-a-zip-build). These examples put a disposable notebook in your home directory. For a source build, replace the executable path with your release binary. Pick a **new** engagement path. The CLI refuses to overwrite an existing directory.

On Linux or macOS, use a shell with a private home directory.

<!-- quickstart-local-unix -->
```sh
TB="$PWD/tinybrain"
DEMO=$(mktemp -d "$HOME/tinybrain-demo.XXXXXX")
D="${DEMO:?}/assessment"
"$TB" --data-dir "$D" init
printf 'Observed quartz in the sample.\n' | "$TB" --data-dir "$D" observation put sample-1 --source 'Lab notebook, page 2'
"$TB" --data-dir "$D" observation show sample-1
"$TB" --data-dir "$D" observation get sample-1
"$TB" --data-dir "$D" search quartz
"$TB" --data-dir "$D" doctor
```

On Windows, use PowerShell.

<!-- quickstart-local-windows -->
```powershell
$TB = (Resolve-Path .\tinybrain.exe).Path
$D = Join-Path $env:USERPROFILE ("tinybrain-demo-" + [guid]::NewGuid())
& $TB --data-dir $D init
"Observed quartz in the sample." | & $TB --data-dir $D observation put sample-1 --source 'Lab notebook, page 2'
& $TB --data-dir $D observation show sample-1
& $TB --data-dir $D observation get sample-1
& $TB --data-dir $D search quartz
& $TB --data-dir $D doctor
```

Search should return `sample-1`. Save the path in `D` and the engagement ID from `doctor` to reopen this notebook or [bind an MCP client](#mcp-stdio). Before removing an older app directory, check for notebooks such as `assessment` and preserve any data stored there.

Each new `observation put` stores one Observation, one Artifact and a native `CAPTURED_AS` edge in one transaction. Stable IDs are scoped to the selected engagement. Retrying the same ID with identical bytes and source returns a receipt with `created: false`. Changing either returns a conflict. The original bytes can contain arbitrary binary data. The current inline limit is 1 MiB per artifact. A derived UTF-8 field supports native full-text search with a limit of 1–100 results. Source attribution is supplied by the caller. The recorded time is ingestion time.

If a write loses its reply, check `observation show` with the original ID. Retry with the same ID, source and exact bytes. If the record is visible, Tinybrain checks the original content and digest under the engagement lock and returns `created: false` without opening another writer. If the reader cannot find it, a writer checks again before inserting anything. After an abrupt stop the next new write can still pause while the engine recovers interrupted work. A timeout does not establish whether the write committed.

## Store observations in batches

Use `observation put-batch` to import small inline originals that belong together. The CLI reads one JSON object from stdin. A client launched with `mcp --allow-write` can pass the same object as the arguments to `store_observations`. Available since Beta 2.

The example adds one line of text (`Quartz` followed by a newline) and two binary bytes (`00 ff`) to the engagement above.

```sh
"$TB" --data-dir "$D" observation put-batch <<'JSON'
{"observations":[
  {"id":"page-8","source":"Field book","content_base64":"UXVhcnR6Cg=="},
  {"id":"sample-2","source":"Instrument log","content_base64":"AP8="}
]}
JSON
"$TB" --data-dir "$D" observation get page-8
```

- Supply **1–32 distinct IDs**. Each ID can contain 1–128 ASCII letters, digits, dots, hyphens or underscores. Provide a nonblank source of at most 2,048 UTF-8 bytes and standard base64 for each original. An empty original uses `""`.
- The **combined decoded limit is 1 MiB**, including retries. The CLI accepts at most 2 MiB of JSON. MCP applies its 2 MiB line limit to the entire JSON-RPC request. Use [native file storage](#store-a-native-original-file) for larger originals.
- A validation failure or a conflict anywhere in the request rejects the whole batch. Tinybrain checks existing observations and commits all new observations, artifacts and links in one HelixDB transaction under the engagement lock. The schema and backup formats stay the same.
- The response contains `engagement_id` and an `observations` array of single-write receipts in input order. Each receipt includes `observation_id`, `source`, `sha256`, `bytes` and `created`. A matching original returns `created: false` and keeps its original ingestion time.

If a reply is lost, retry the whole request with identical IDs, sources and bytes. Check every receipt before submitting the next batch. Separate requests commit independently. Keep the source material until you have verified a restored backup.

## Read observations in batches

Request several inline originals through one Helix reader. Run this after the [batch capture example](#store-observations-in-batches).

```sh
"$TB" --data-dir "$D" observation get-batch sample-2 page-8
```

The first item contains `AP8=` and the second contains `UXVhcnR6Cg==`. The [read-only MCP server](#mcp-stdio) accepts the same selection through `read_artifacts`.

```json
{"ids":["sample-2","page-8"]}
```

- Pass **1–32 distinct observation IDs**. The decoded originals must fit within **1 MiB combined**. Use `--` before the first ID on the CLI if an ID starts with a dash.
- Both interfaces return an `engagement_id` and an `observations` array in request order. Each item has the same fields as `read_artifact`, including `source`, `ingested_unix_ms`, `sha256`, `bytes` and `content_base64`. The digest covers the decoded bytes.
- A missing, duplicate or invalid ID, an integrity failure or excess data fails the whole request. No partial evidence is returned. The engagement lock lasts for one request, so a later request can see another process's newly committed observation.
- For raw bytes use `observation get ID`. Use `artifact get ID` for a file stored with `artifact put`. On Beta 2, use individual reads or `read_artifact`.

Since Beta 3, single and grouped reads keep the engine’s checkpoint metadata in memory. Searches, file checks and backup inspection use the same approach. Each request opens a fresh snapshot and releases the notebook lock before the next request. [Measure file changes](#compare-individual-and-batched-reads)

Use TinyBrain for all access to a live notebook. The directory lock keeps writers and their garbage collectors out while a reader needs its snapshot. An independent engine or cleanup tool can bypass the lock. Earlier TinyBrain versions, including Beta 2, can still add metadata files when reading. Existing engine files remain in place. Never delete them by hand.

## Store a native original file

Choose an engagement-local acquisition ID and identify the source. For example, an incident responder can preserve a supplied log export and later verify it independently of their analysis. Back up the engagement before its **first** native artifact write. That write advances an older engagement to schema 2. A KEV or dataset import can also store a native original, even before indexing finishes. Use this build to reopen the updated notebook or restore its v3 portable backup. To [roll back](RELEASE.md#restore-a-working-copy), use the previous executable with the untouched original or the pre-upgrade backup.

```sh
"$TB" --data-dir "$D" artifact put log-01 --source "Provided by the incident owner" --file incident.log
"$TB" --data-dir "$D" artifact verify log-01
"$TB" --data-dir "$D" artifact get log-01 > recovered.log
"$TB" --data-dir "$D" artifact reconcile
```

Omit `--file` to stream stdin. Supply `--sha256 HEX` if you know the expected lowercase SHA-256 before ingestion. Each original is read in 64 KiB chunks. The write holds the engagement lock until completion. Verified retrieval checks the entire file before emitting its first byte. Helix owns the acquisition ID, source, time, digest, length and engagement edge. Two IDs can point to one stored blob while retaining their separate provenance. An identical retry returns `created: false`. A changed source or different content for the same ID fails.

### Recover an interrupted file save

If the process stops or the disk fills before you see a receipt, keep the input and run `artifact reconcile`. This command inspects the notebook without changing it. A missing reply can mean the save already committed.

| What you find | What to do |
| --- | --- |
| `artifact verify log-01` returns the expected receipt | The file is committed. Repeating the same put checks both the supplied and stored bytes without writing another copy. |
| No receipt and a staged file | Make space for the full input and the database write. Retry the same ID and source with the full original. A partial copy cannot resume mid-file. |
| No receipt and an orphan digest | Check the original independently. Supply its known digest with `--sha256` on retry to reuse the published file without a second full copy. With no expected digest, a new ID still needs staging space. |
| Missing or corrupt committed file | Preserve the affected notebook and restore a trusted backup to a **new** directory. A retry will refuse to replace the damaged evidence. |

For an orphan, use the same acquisition ID and source as the interrupted command. Set `SHA256` from the trusted input. Tinybrain hashes both copies under the engagement lock before it records the acquisition. The database still needs free space.

```sh
"$TB" --data-dir "$D" artifact put log-01 --source "Provided by the incident owner" \
  --file incident.log --sha256 "${SHA256:?set the original lowercase SHA-256}"
"$TB" --data-dir "$D" artifact verify log-01
"$TB" --data-dir "$D" artifact reconcile
```

Unrelated orphans stay on disk. Portable backup refuses incomplete or inconsistent files. Check for `clean: true` and verify a fresh backup before discarding your input. Staging and blobs live in `originals-v1/`. PocketBase imports keep their `artifacts/` namespace. Shared users, encryption, remote providers and automatic retention are outside this local writer.

## Search a local CISA KEV snapshot

**What did this catalog say when I reviewed it?** Supply a local copy of CISA’s Known Exploited Vulnerabilities (KEV) JSON, a source label and a trusted lowercase SHA-256. TinyBrain makes no network requests. A matching hash confirms the bytes you chose. You remain responsible for authenticating their origin.

Back up your notebook before its first [native original](#store-a-native-original-file). From the source checkout’s `v4` directory, use the [three-record test sample](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/tests/kev/README.md) and the `TB` and `D` variables from [Local CLI](#local-cli).

```sh
"$TB" --data-dir "$D" kev import sample-kev --file tests/kev/sample.json \
  --source 'CISA KEV 2026.12.18, three-record test subset' \
  --sha256 1f498becbab4b429715b60eaa9e5ef5b2ed17f6fe474c35932956e23e463dd25
"$TB" --data-dir "$D" kev verify sample-kev
"$TB" --data-dir "$D" kev search sample-kev --cve CVE-2026-152070
"$TB" --data-dir "$D" kev search sample-kev --text Acronis --limit 1
"$TB" --data-dir "$D" artifact get sample-kev > recovered-kev.json
cmp tests/kev/sample.json recovered-kev.json
```

The exact lookup returns one record. The text search has two hits. Repeat the same query with `--after` and the returned `next_after` value to see the second hit. The final page has a null cursor. Omit both filters to page through the edition in ascending ASCII order by CVE ID. Page size defaults to 20 and accepts 1–100. Cursors survive a restart and restore. Changing the engagement, snapshot or filter invalidates them.

- **Exact IDs** use uppercase `CVE-YYYY-NNNN` with 4–19 digits after the year. A valid unknown ID returns an empty `records` array. A missing record in a later edition establishes only its absence in that file. KEV has no withdrawal field.
- **Text** matches a literal substring of vendor, product, name, description or required action, ignoring ASCII case. Use 1–256 UTF-8 bytes. Wildcards have no special meaning. A query accepts one filter at a time.
- **Verification** checks the whole original on each read and returns the same snapshot metadata as search. This includes the source, acquisition time, publisher edition, release time, SHA-256, count, parser version and rights notice. The [CC0 dedication](https://github.com/cisagov/kev-data/blob/b1ef00331a9d0310564b42d15796615e02b73a28/LICENSE) covers CISA catalog data. External links remain inert and retain their own terms. A source label or matching format does not establish publisher authenticity.
- **Updates** use a new snapshot ID. Repeating the identical import returns `created: false`. Changing the bytes, source or acquisition type under an existing ID fails. Snapshot and native artifact IDs share a namespace. An ordinary artifact stays separate even if its bytes match the catalog. After interruption, check `artifact reconcile` and repeat the import with the same file, source, ID and digest.
- **Limits** are 4 MiB per UTF-8 JSON file, 10,000 records and 8,192 bytes per compact JSON record. Validation rejects count mismatches, malformed records and duplicate IDs before writing. It preserves additional fields and explicit CWE references. TinyBrain reparses the verified file for each request. The original bytes travel in the notebook backup. The adapter does not fetch updates, infer relationships or remove old editions.

The read-only MCP tool `search_kev` accepts `{"snapshot_id":"sample-kev","text":"Acronis","limit":1}` and returns the same page as the CLI. Only the CLI imports files. A connected client can send the returned text and source label to its model provider. Treat record contents as untrusted data.

## Import resumable feeds

Use `datasets import-nvd` or `datasets import-jsonl` in the native CLI for local files. Back up an existing notebook first.

The following example downloads annual files from NIST with the optional source helper. From the checkout’s `v4/` directory, set `TB` and initialize `D` as in [Local CLI](#local-cli). For a full NVD CVE JSON 2.0 import, choose a new private folder outside the notebook. Allow space for both the staged JSON and the notebook originals plus the index. Our 25-year test used about 6 GiB in total before backups.

```sh
FEEDS="$HOME/nvd-cve"
python3 scripts/nvd-feed.py "$FEEDS" --all --sync --fetch --binary "$TB" --data-dir "$D"
"$TB" --data-dir "$D" datasets nvd-status
"$TB" --data-dir "$D" datasets lookup-nvd CVE-1999-0001
```

The separate Python 3.11+ helper checks NIST’s META and imports each year from 2002 through the current UTC year. Use `--year 2002` in place of `--all` to try one. Omit `--fetch` to use local files only. A complete run prints a JSON receipt with every snapshot ID. A sync reuses matching files from the earlier annual importer and publishes the selection together. Save the returned `set_id` to replay a lookup with `--set-id ID` after later updates.

Use `--modified` instead of `--all` to add recent changes. Use `--check` instead of `--sync` to compare metadata without importing or downloading archives. Only overlapping eight-day modified windows can follow each other. After a gap, preview a fresh annual baseline before replacing the active updates. Then check the latest modified file again. [Offline setup, result meanings and refresh instructions](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#keep-an-nvd-lookup-reproducible)

To [review individual changes](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#preview-an-nvd-refresh), replace `--sync` with `--preview`. This can import missing snapshots. The current selection stays active. Read `preview.totals`, `preview.changes` and the source citations, then pass `--review-id ID` from `preview.review_id` to `--sync`. Replacing active modified files also requires `--rebase`. The native `datasets preview-nvd` command and MCP tool `preview_nvd` only read previously imported snapshots.

Use a snapshot ID from the receipt for `datasets search ID --limit 3` or `datasets search ID --id CVE-ID`. Results include the status, attributed CVSS metrics and explicit numeric CWE links when supplied. For each result, `citations` gives the original byte offset, length and SHA-256. Check all bytes with `datasets verify ID`. Read-only MCP clients can use `search_dataset` with the same ID. Treat all returned text as untrusted.

Direct `datasets import-nvd` and [`datasets import-jsonl`](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#define-a-local-catalog) accept up to 4 GiB and 200,000 records per file. Each saves progress every 512 records. Use `datasets status ID` and `datasets resume ID` after interruption. Only complete snapshots are searchable. [Checkpoint and integrity checks](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#resume-and-verify-a-feed)

## Compare a CVE across sources

With the [KEV sample](#search-a-local-cisa-kev-snapshot) and a [pinned NVD set](#import-resumable-feeds) in the same notebook, run the following commands.

```sh
"$TB" --data-dir "$D" datasets lookup-cve CVE-2026-152070 --kev-snapshot-id sample-kev
```

The result keeps KEV and NVD records separate. Each entry in `cwe_links` points to the exact claims that cite that CWE, grouped by latest NVD versions, earlier NVD versions and KEV. Check the status and dates before drawing conclusions. These links come from explicit identifiers supplied by the publishers.

Select an earlier NVD set with `--set-id ID`. With one KEV snapshot you can omit `--kev-snapshot-id`. With several, choose one from `datasets list`. An unavailable source is distinct from a source with no matching record. Save the returned `pin` and repeat the lookup with `--pin PIN` in place of the individual source options to reproduce the selection after updates or backup restore. [Replay and citation guide](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#compare-nvd-and-kev)

## Check an ID against a CWE edition

Use a local, uncompressed [MITRE CWE XML catalog](https://cwe.mitre.org/data/downloads.html). The following example uses the [5.1 XML file and observed digest](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#check-an-id-against-a-cwe-edition). Set `TB` and `D` as in [Local CLI](#local-cli). Back up before importing.

```sh
CWE="$HOME/Downloads/cwec_v5.1.xml"
SOURCE="https://cwe.mitre.org/data/xml/cwec_v5.1.xml.zip"
"$TB" --data-dir "$D" datasets import-cwe cwe-5.1 --file "$CWE" --source "$SOURCE" --dry-run
"$TB" --data-dir "$D" datasets import-cwe cwe-5.1 --file "$CWE" --source "$SOURCE" \
  --sha256 80a5cc6afa1a8921a914cd7a36b46cdea8581f56ee634a948b20e9fa7ee84d8e
"$TB" --data-dir "$D" datasets search cwe-5.1 --id CWE-20
```

With NVD or KEV present, add `--cwe-snapshot-id cwe-5.1` to [a CVE lookup](#compare-a-cve-across-sources). Read `cwe_links[].resolution` for each cited ID. A result of `found` can be a grouping or view. Check the record’s `kind`, `status` and `mapping_usage` before interpreting it. A deprecated entry stays visible. An unknown ID has no record in this edition. Save the returned `pin` to reproduce the source choices. Without this option, existing lookups and pins keep their previous behavior.

## Check OWASP Top 10 mappings

Back up your notebook. Save and unpack the [OWASP Top 10 repository
ZIP at the tested revision](https://github.com/OWASP/Top10/archive/3a31f35346c3f4e90f350395124382fa53af2afe.zip)
outside the notebook. Set `PAGES` to its English Markdown directory. The CLI
reads ten fixed filenames and makes no network requests.

```sh
REV=3a31f35346c3f4e90f350395124382fa53af2afe
PAGES="$HOME/Downloads/Top10-$REV/2025/docs/en"
import_top10() {
  "$TB" --data-dir "$D" datasets import-top10 top-2025 \
    --directory "$PAGES" --commit "$REV" \
    --source "https://github.com/OWASP/Top10/tree/$REV/2025/docs/en" "$@"
}
import_top10 --dry-run
```

Check the ten file digests and 249 links against the
[verified inputs](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/evidence/top10/4.0.0-beta.4.dev.11/publisher.json).
The digest below covers the commit, filenames and exact Markdown bytes.
An edited file or line ending conversion will change it.

```sh
import_top10 --sha256 64d9d7c0f637d5f6f34cf3ec67e6101262b67093584777f360e1458bf635f6bf
"$TB" --data-dir "$D" datasets search top-2025 --target CWE-1357
```

The result is `A03:2025`. To read a cited definition alongside the OWASP
label, [import CWE 5.1](#check-an-id-against-a-cwe-edition) and run

```sh
"$TB" --data-dir "$D" datasets lookup-top10 top-2025 --cwe-snapshot-id cwe-5.1 --cwe CWE-447
```

Compare `link.label` with `definition.name`. These publishers use different
names for this ID. [Read the source and review the mapping](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#import-owasp-top-10-2025)
before drawing conclusions. You can also use a category as either endpoint
of an [attributed control mapping](#check-a-control-against-nist-csf).

## Import a STIX bundle

Back up your notebook. Choose the [STIX 2.1 JSON file for one ATT&CK domain](https://github.com/mitre-attack/attack-stix-data/tree/f59b03ecf828579d5f9e93683ce25b7e2e5fd9d7). Save the uncompressed file separately. This example looks up a mitigation by its external ID in ICS 20.1. Verify the file and source independently before writing.

```sh
STIX="$HOME/Downloads/ics-attack-20.1.json"
SOURCE="https://raw.githubusercontent.com/mitre-attack/attack-stix-data/f59b03ecf828579d5f9e93683ce25b7e2e5fd9d7/ics-attack/ics-attack-20.1.json"
"$TB" --data-dir "$D" datasets import-stix ics-20.1 --attack --file "$STIX" --source "$SOURCE" --dry-run
"$TB" --data-dir "$D" datasets import-stix ics-20.1 --attack --file "$STIX" --source "$SOURCE" \
  --sha256 3f6448369f9135ade84ff6437479441530d0b262f910dca991879a7146b524ff
"$TB" --data-dir "$D" datasets search ics-20.1 --external-id M0948
```

`--attack` checks a versioned Enterprise, Mobile or ICS collection and reads its edition from the file. For a custom bundle, replace `--attack` with `--namespace NAME --edition VERSION --license TERMS`. See the [offline example and supported fields](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#import-stix-21) for a synthetic bundle you can try from a source checkout.

**Check markings before sharing.** The CLI and read-only MCP tool `search_dataset` return markings, even on revoked records. The reader does not enforce dissemination policies or redact individual fields. Only use notebooks and clients authorized for the full input. References resolve within the selected bundle. Add `--unresolved-only` to a search to see objects with missing references. URLs and patterns remain inert.

## Import an RSS feed

With a backup of your notebook, try the synthetic RSS 2.0 example from `v4/` in a source checkout. For your own file, use a stable namespace for each feed and supply its source, edition and terms. The dry run verifies the XML and reports its SHA-256. Confirm the file independently before writing.

```sh
"$TB" --data-dir "$D" datasets import-rss rss.2 --file tests/rss/review-2.xml \
  --source https://example.invalid/feed.xml --namespace demo.rss --edition 2 --license MIT --dry-run
"$TB" --data-dir "$D" datasets import-rss rss.2 --file tests/rss/review-2.xml \
  --source https://example.invalid/feed.xml --namespace demo.rss --edition 2 --license MIT \
  --sha256 99862524a8ad12314ae0dddf50f397d5206d17c4e7e5bd4a7cd205ad3000ce8b
"$TB" --data-dir "$D" datasets search rss.2 --category Operations --published-since 2026-01-02T00:00:00Z
```

The query returns the postponed maintenance notice. The read-only MCP tool `search_dataset` accepts the same filters as `category`, `published_since` and `published_before`. Newest notices appear first. Undated items appear last and drop out of time-bounded searches. Treat embedded markup and links as untrusted text. TinyBrain keeps the complete original XML and cites each item by offset, length and SHA-256.

[Compare editions and check for updates](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#import-rss-20) with the separate Python 3.11+ helper in the source checkout. Only `--fetch` makes a request. For an offline exercise with a disposable notebook, run `python3 scripts/rehearse-rss.py --binary "$TB"`.

## Resume a TAXII collection

Use the [TAXII 2.1 guide](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#resume-a-taxii-collection) to stage one HTTPS collection, review it offline and import the reviewed bundle. The Python 3.11+ helper lives in the source checkout. Only `--fetch` contacts the selected endpoint. A later `--after` acquisition in a fresh directory retains prior versions. Keep the private cache outside the notebook and preserve it separately from backups.

Try the small offline example from `v4/` in the source checkout. It interrupts a simulated transfer, resumes, imports an update and checks the restored snapshots through read-only MCP. It uses a disposable notebook.

```sh
python3 scripts/rehearse-taxii.py --binary "$TB"
```

## Check a control against NIST CSF

Which part of a control register supports an outcome, and who made that
connection? Use [three local snapshots](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#map-internal-controls)
to keep the original control, framework and mapping independently reviewable.
The example below uses fictional text from the source checkout. Start in
`v4/` with an initialized notebook and `TB` and `D` from [Local CLI](#local-cli).

```sh
"$TB" --data-dir "$D" datasets import controls.1 --file tests/csf/controls.json \
  --source 'Demo kiosk register' \
  --sha256 8fd982ef9ac5b0ffa0a75188b78e278375b44ff2543350b9848330f1f2499a37
"$TB" --data-dir "$D" datasets import-csf csf.1 --file tests/csf/core-1.json \
  --source 'Synthetic Core example' --filters 'Active only' \
  --sha256 062811e158f3fa31cf7f3896a106f02b802ed89def96904f9b57162f0012c277
"$TB" --data-dir "$D" datasets import-mapping mapping.1 --file tests/csf/mapping.json \
  --source 'Demo review' \
  --sha256 acfc32d96338f2d279520d5abb6f607a43c0408e3c4b107abe9c5ed910183a12
"$TB" --data-dir "$D" datasets lookup-mapping mapping.1 \
  --from-snapshot controls.1 --to-snapshot csf.1 --source AC.1
```

One claim resolves to PR.AA-01. The other cites PR.AA-99, absent from this
edition. Add `--unresolved-only` to inspect just the gap. A query with no
matching assertion returns `unknown`. A resolved claim confirms the IDs
exist. It leaves the compliance decision to the reviewer.

For your own data, [export the NIST CSF 2.0 Core](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#import-nist-csf-20)
without informative references. Use `datasets import-csf --help` and preview
with `--dry-run`. The optional [CSV helper](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#prepare-a-mapping-csv)
reads the two verified editions and writes a mapping file for review.
It needs Python 3.11+ and the source checkout. The native CLI and read-only
MCP tools need only the notebook after import.

## Trace dataset relationships

With the [three kiosk snapshots above](#check-a-control-against-nist-csf),
follow the reviewer's links from control `AC.1` and see where the framework
places the outcome.

```sh
"$TB" --data-dir "$D" datasets trace \
  --snapshot-id controls.1 --snapshot-id mapping.1 --snapshot-id csf.1 \
  --start-snapshot controls.1 --id AC.1 --direction outgoing --depth 2
```

At depth 1, claim `m.1` points to `PR.AA-01`. Claim `m.2` points to
`PR.AA-99`, which is missing from this export. That branch stops. At depth
2, follow the `parent` link from `PR.AA-01` to `PR.AA`. Check `claim.citation`
for the record behind each step and `link.citation` for the separate CSF
projection. The reviewer supplied the mapping. The framework supplied the
hierarchy.

Try the same query with read-only MCP `trace_datasets` using
`{"snapshot_ids":["controls.1","mapping.1","csf.1"],"start_snapshot":"controls.1","id":"AC.1","direction":"outgoing","depth":2}`.
Pass the returned `pin` back as the arguments to repeat it after restore.
[Direction, resolution rules and limits](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#trace-dataset-relationships)

## Import custom reference data

These examples create their own input files. Use `TB` and a disposable notebook `D` from [Local CLI](#local-cli). Make sure `checklist.txt` and `policy.json` are unused names in the current directory. Back up before importing into an existing notebook.

### Compare two editions of a list

<!-- quickstart-catalog-list -->
```sh
printf 'Review backups\nCheck restore logs\n' > checklist.txt
preview_list() {
  "$TB" --data-dir "$D" datasets import-lines "$1" --file checklist.txt \
    --source 'Local checklist' --namespace operations --edition "$1" \
    --license Internal --kind task --dry-run
}
save_list() {
  "$TB" --data-dir "$D" datasets import-lines "$1" --file checklist.txt \
    --source 'Local checklist' --namespace operations --edition "$1" \
    --license Internal --kind task --sha256 "$2"
}
preview_list jan
save_list jan 5a381d67773f62c864e6a3e7465e9aa63947af38ed29f684014c7f808e97d84e
printf 'Check restore logs\nReview backups\nRecord the reviewer\n' > checklist.txt
preview_list feb
save_list feb 1086b42cf464032cee0ad3fa973d5e713ff87c821a4661d611022df676db211c
"$TB" --data-dir "$D" datasets list
"$TB" --data-dir "$D" datasets verify feb
"$TB" --data-dir "$D" datasets diff jan feb
"$TB" --data-dir "$D" datasets search feb --text reviewer
```

The diff reports one addition and two unchanged items. A UTF-8 line becomes one literal record, including blank, repeated and comment lines. LF and CRLF delimit entries. A final newline adds no extra entry. IDs combine the SHA-256 of the text without the delimiter, a dot and the occurrence number starting at 1. Reordering lines preserves their IDs. Editing a line produces a removal and an addition. Use JSON for stable IDs across edits.

### Map an internal requirement

<!-- quickstart-catalog-json -->
```sh
cat > policy.json <<'JSON'
{
  "format": "tinybrain.catalog.v1",
  "namespace": "operations",
  "edition": "2026.01",
  "license": "Internal",
  "records": [
    {"id": "B.1", "kind": "control", "text": "Retain a restore log.",
     "links": [{"relation": "reviewed_by", "target": "groups:operations"}]}
  ]
}
JSON
"$TB" --data-dir "$D" datasets import policy-jan --file policy.json \
  --source 'Operations handbook' --dry-run
"$TB" --data-dir "$D" datasets import policy-jan --file policy.json \
  --source 'Operations handbook' --sha256 2fa7ab3c01ab888966858ba426a99dda9d9686dce5d330eec87fc5272e2a88de
"$TB" --data-dir "$D" datasets search policy-jan --id B.1
"$TB" --data-dir "$D" datasets search policy-jan --kind control \
  --relation reviewed_by --target groups:operations
```

Both queries return B.1. A relation and target must match the **same** supplied link. These links have literal targets. To resolve references across specific editions, [import an attributed mapping](#check-a-control-against-nist-csf). Give your mappings stable IDs and document who maintains them. See [publisher formats and the OWASP ASVS example](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md) for other sources.

### Search across editions

With the two checklists and policy above, check where the restore log is
mentioned and then search for the exact target of a policy link.

<!-- quickstart-across -->
```sh
"$TB" --data-dir "$D" datasets search-across \
  --snapshot-id jan --snapshot-id feb --snapshot-id policy-jan --text restore
"$TB" --data-dir "$D" datasets search-across \
  --snapshot-id jan --snapshot-id feb --snapshot-id policy-jan --id groups:operations
```

The first query returns three independent citations. The second finds only
the policy link from B.1. In MCP use `search_datasets` with
`{"snapshot_ids":["jan","feb","policy-jan"],"id":"groups:operations"}`.
Save the returned `pin` and pass it back as arguments to check the same
inputs after restore. [Matching, pagination and limits](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#search-across-selected-snapshots)

### Save a search and check for changes

Use the January and February [checklists above](#compare-two-editions-of-a-list).
Save the January query once. Check what February adds to the review, then
run the original again.

<!-- quickstart-saved -->
```sh
"$TB" --data-dir "$D" datasets save-search --name reviews --history-limit 3 \
  search-across --snapshot-id jan --text review
"$TB" --data-dir "$D" datasets diff-search reviews --replace jan=feb --remember
"$TB" --data-dir "$D" datasets run-search reviews
```

February adds “Record the reviewer”. “Review backups” moved but its bytes
stayed the same, so it counts as unchanged. The final command still returns
just the January match. Check `saved.history` for the comparison pin and
counts. Without `--history-limit` and an explicit `--remember`, comparisons
leave no history.

Use `datasets list-searches` to see the names, query terms and replay pins in
this notebook. To save a walk, put `trace` and its selection and traversal
flags after `save-search --name NAME`. Use a new name to keep a new baseline.
Delete a definition and its history with
`datasets delete-search NAME --expect-saved-id SHA256` using the current
`saved_id` from the list. Old backups can still contain them. Authorize MCP
clients for the entire notebook, including saved terms and history.

[How to read changes, replay a comparison and manage history](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#compare-a-saved-search)

### Monitor a source

Continue with the saved `reviews` query above. A subscription checks each new
edition against the last one you accepted. These commands use Python 3 to
read the state ID from the JSON output. Keep the ID you saw before you
started a refresh so another check cannot silently overwrite your work.

The optional `--inbox` flag keeps a [review item](#review-an-intelligence-inbox)
for each changed query, including after you stop monitoring.

<!-- quickstart-subscriptions -->
```sh
"$TB" --data-dir "$D" datasets subscribe checklist --snapshot-id jan \
  --search reviews --interval-hours 168 --inbox
read_state_id() {
  "$TB" --data-dir "$D" datasets subscription-status checklist |
    python3 -c 'import json, sys; print(json.load(sys.stdin)["state_id"])'
}
state=$(read_state_id)
"$TB" --data-dir "$D" datasets refresh-subscription checklist \
  --snapshot-id feb --expect-state-id "$state"
state=$(read_state_id)
"$TB" --data-dir "$D" datasets diff-subscription checklist \
  --search reviews --expect-state-id "$state"
"$TB" --data-dir "$D" datasets list-subscriptions
```

Look for `reviews` in `changed_searches`. The diff shows the new checklist
item and its citation. The next check will compare against February.
`run-search reviews` still starts in January. A week after this check,
`due` becomes true. Run checks explicitly. The CLI and MCP never poll in
the background.

See [Monitor a source](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#monitor-a-source)
for how to check several saved queries together, recover a failed sync or
stop watching.

### Review an intelligence inbox

The checklist subscription above uses `--inbox`. This retains a separate
item for each changed search, including the query terms and the two edition
IDs. Items stay available after later refreshes, unsubscribe and deletion
of the saved search. Omit the flag to keep only the subscription’s latest
comparison.

In this disposable notebook, the new February item should be the only
one for `checklist`. Read its change, then link a local observation to your
review. The example uses Python 3 to extract the IDs.

<!-- quickstart-inbox -->
```sh
changes=$("$TB" --data-dir "$D" datasets list-inbox --subscription checklist)
printf '%s\n' "$changes"
item=$(printf '%s\n' "$changes" | python3 -c 'import json, sys; print(json.load(sys.stdin)["items"][0]["item_id"])')
revision=$(printf '%s\n' "$changes" | python3 -c 'import json, sys; print(json.load(sys.stdin)["items"][0]["revision_id"])')
"$TB" --data-dir "$D" datasets diff-inbox-item "$item"
printf 'The restore log has no reviewer field.\n' |
  "$TB" --data-dir "$D" observation put log-check --source 'Checklist review'
"$TB" --data-dir "$D" datasets review-inbox-item "$item" \
  --expect-revision-id "$revision" --status investigating \
  --author alex --role human --note 'Check how the reviewer is recorded.' \
  --observation-id log-check
"$TB" --data-dir "$D" datasets inbox-item "$item"
```

The diff cites the checklist text. The review separately records Alex’s
interpretation and the digest of `log-check`. Subsequent reviews append
to the item. Use the latest `revision_id` for each decision. Resolve or
dismiss an item to remove it from the open list. Use `list-inbox --status all`
to include closed items.

[Review states, evidence checks and deletion](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#review-intelligence-changes)

### Link a review to research

Continue in the disposable checklist notebook above. The
February checklist asks for a reviewer. A restore log records the outcome
but omits that field. Save the log, open a finding and cite its first
decision from the inbox.

<!-- quickstart-research -->
```sh
printf 'Restore completed at noon. Result OK.\n' |
  "$TB" --data-dir "$D" artifact put restore-log --source 'Example restore log'
"$TB" --data-dir "$D" finding open reviewer-field --asset backups \
  --title 'Restore log omits reviewer' --author alex --confidence high \
  --evidence restore-log
revision=$("$TB" --data-dir "$D" datasets inbox-item "$item" |
  python3 -c 'import json, sys; print(json.load(sys.stdin)["revision_id"])')
"$TB" --data-dir "$D" datasets review-inbox-item "$item" \
  --expect-revision-id "$revision" --status investigating \
  --author alex --role human --note 'Check whether a separate record names the reviewer.' \
  --target finding --target-id reviewer-field --target-revision 1
"$TB" --data-dir "$D" datasets list-inbox --status all \
  --target finding --target-id reviewer-field --target-revision 1
```

The last command finds every retained item that cited this decision,
including closed items and earlier reviews. A later retest gets a separate
revision. To check the source, open the item with `datasets inbox-item`
and replay the original change with `datasets diff-inbox-item`.

| `--target` | `--target-id` | `--target-revision` |
|---|---|---|
| `finding` | Finding ID | Lifecycle revision from `finding history` |
| `hypothesis` | Hypothesis ID | Review sequence from `hypothesis history` |
| `report` | Saved timeline report ID | Omit for an immutable report |

Each note can cite one research record and one observation. Additional
notes preserve earlier citations. A research link leaves the cited decision,
claim or report unchanged. [Keep your original backup](RELEASE.md#upgrade-from-beta5)
because Beta 5 cannot display reviews with these links.

### Find decisions to revisit

Continue in the same shell. The March checklist drops “Record the reviewer”.
Which finding did Alex cite when that requirement first appeared?

<!-- quickstart-impact -->
```sh
printf 'Check restore logs\nReview backups\n' > checklist.txt
preview_list mar
save_list mar 6458657403f65ef9cccb5ee591c6fec916d867496b001401ff41b35a7bf49271
state=$(read_state_id)
"$TB" --data-dir "$D" datasets refresh-subscription checklist \
  --snapshot-id mar --expect-state-id "$state"
march=$("$TB" --data-dir "$D" datasets list-inbox --subscription checklist --status new |
  python3 -c 'import json, sys; item, = json.load(sys.stdin)["items"]; print(item["item_id"])')
"$TB" --data-dir "$D" datasets inbox-impact "$march"
```

In `matches`, look for `reviewer-field` revision 1 under `research`.
The example pairs February’s `added` with March’s `removed`. To inspect
both citations, pass each `pin` to MCP `diff_inbox_item`. Alex’s link covers
the whole February comparison. Check the review note before deciding whether
the finding still applies. The lookup leaves the finding and inbox unchanged.

Tinybrain looks for the same record ID, trace start or relationship changing
again in the same saved query, source and snapshot position. It scans earlier
reviewed items with that search name, newest first, including closed items.
`--limit` controls items scanned per page (1–8, default 4). Pass `next_after`
back with `--after` until it is null, even if a page has no matches.

### Check other saved searches

Suppose a second search tracks only the instruction “Record the reviewer”.
Can someone following that search find Alex’s earlier finding? Continue
in the same shell with February as the new subscription’s starting point.

<!-- quickstart-cross-query -->
```sh
"$TB" --data-dir "$D" datasets save-search --name signoff \
  search-across --snapshot-id feb --text 'Record the reviewer'
state=$("$TB" --data-dir "$D" datasets subscribe approvals \
  --snapshot-id feb --search signoff --inbox |
  python3 -c 'import json, sys; print(json.load(sys.stdin)["state_id"])')
"$TB" --data-dir "$D" datasets refresh-subscription approvals \
  --snapshot-id mar --expect-state-id "$state"
signoff=$("$TB" --data-dir "$D" datasets list-inbox --subscription approvals |
  python3 -c 'import json, sys; item, = json.load(sys.stdin)["items"]; print(item["item_id"])')
"$TB" --data-dir "$D" datasets inbox-impact "$signoff" --across-queries
```

The match points to `reviewer-field` revision 1 under the earlier `reviews`
search. Both comparisons cite the exact same record in snapshot `feb`.
Replay `earlier.pin` and `current.pin` with MCP `diff_inbox_item` and compare
the earlier `after` citation with the current `before` citation.

Use `--across-queries` or MCP `across_queries: true` to scan reviewed items
from earlier refreshes under other search names. Each match requires a
shared snapshot ID and record ID. At least one comparison must change the
record or its search result. The other can cite it in a changed relationship
as the claim or a resolved endpoint. Check each example’s `role` and `side`
before drawing conclusions.

### Reassess earlier decisions

Which decisions deserve another look across all open inbox items? Continue
in the same shell. The read-only queue needs no starting item ID.

<!-- quickstart-reassess -->
```sh
queue=$("$TB" --data-dir "$D" datasets reassessment-queue)
printf '%s\n' "$queue"
```

Look for one finding, `reviewer-field` revision 1, with two `reasons`.
The March `reviews` change repeats the [same query](#find-decisions-to-revisit).
The `signoff` change [shares a February record](#check-other-saved-searches).
Check the examples’ replay pins and read the numbered reviews on the earlier
item before deciding what to do.

Suppose Alex confirms that both changes describe the same removal. Resolve
just the `signoff` item using the revision from the queue. If another review
has changed that revision, read the item again before acting.

<!-- quickstart-reassess-resolve -->
```sh
revision=$(printf '%s\n' "$queue" | python3 -c '
import json, sys
finding, = json.load(sys.stdin)["items"]
current, = (r["current"] for r in finding["reasons"] if r["current"]["item_id"] == sys.argv[1])
print(current["revision_id"])' "$signoff")
"$TB" --data-dir "$D" datasets review-inbox-item "$signoff" \
  --expect-revision-id "$revision" --status resolved --author alex --role human \
  --note 'Same removal as the March checklist. Continue the review there.'
"$TB" --data-dir "$D" datasets reassessment-queue
```

The finding stays unchanged. Its remaining reason points to the open
`reviews` item. Filter current changes with `--subscription` or `--search`,
or use the [research flags](#link-a-review-to-research) to focus on one decision.
Each page groups its reasons by exact research record. The same decision can
appear on later pages. Follow `next_after` with `--after` until it is null,
even after an empty page.

### Save and verify a reassessment report

Continue in the same shell after resolving `signoff` above. Alex wants
another reviewer to see why the remaining March change put
`reviewer-field` back on the queue.

<!-- quickstart-reassessment-report -->
```sh
out=$(mktemp -d ./review.XXXXXXXX) &&
"$TB" --data-dir "$D" datasets reassessment-report \
  --target finding --target-id reviewer-field --target-revision 1 \
  > "$out/reviewer-field.json" &&
digest=$(python3 -c 'import json, sys; print(json.load(sys.stdin)["sha256"])' < "$out/reviewer-field.json") &&
cat "$out/reviewer-field.json"
```

Look for one reason under `report.reasons`. In its first example, compare
`earlier.citations` and `current.citations`. Both point to the same bytes
in February’s checklist. One comparison added the instruction and the
other removed it. The finding itself stays unchanged.

Keep the top-level `sha256` separately (here in `$digest`). Save the whole
JSON response in private storage. To check the report again, use the original
engagement or a restored copy that retains both inbox items and their evidence.

<!-- quickstart-verify-reassessment-report -->
```sh
"$TB" --data-dir "$D" datasets verify-reassessment-report \
  --file "${out:?}/reviewer-field.json"
```

Look for `verified: true` and compare the returned digest with the one you
kept. Add `--expect-sha256` followed by that digest to require a match.
You can repeat this check after the March item closes. To read the
verified evidence as text, run the same command with `--text` added.
The summary shows the searches, editions, recorded states and byte
ranges. Keep the JSON for the full digests and replay pins.

You can check a report exported with Beta 7 using the same command and
the digest you already saved. When several examples cite the same inbox
item, this build collects their byte ranges together. Each request still
checks the retained originals. For a large comparison, use `--limit 1`
when generating the report to review one candidate pair at a time.

Read-only MCP can generate the same page with `reassessment_report` and
`{"target":"finding","target_id":"reviewer-field","target_revision":1}`.
File verification is CLI-only. Each response covers one page. Follow
`next_after` with the same filters until it is null, even if `report` is null.

### Record a reassessment outcome

Sam checks the restore log. The March checklist changed, but the log still
omits the reviewer. Sam resolves the remaining inbox item and records why
the finding stands. Continue in the same shell with the digest saved at
export and the March item's revision from the report.

<!-- quickstart-reassessment-outcome -->
```sh
file="${out:?}/reviewer-field.json"
revision=$(python3 -c '
import json, sys
reason, = json.load(sys.stdin)["report"]["reasons"]
print(reason["current"]["revision_id"])' < "$file")
"$TB" --data-dir "$D" datasets review-inbox-item "$march" \
  --expect-revision-id "$revision" --status resolved --author sam --role human \
  --note 'The restore log still omits the reviewer despite the checklist change.' \
  --reassessment-report "$file" --expect-report-sha256 "$digest" --outcome unchanged
"$TB" --data-dir "$D" datasets verify-reassessment-report \
  --file "$file" --expect-sha256 "$digest" --outcomes
```

Use `--reassessment-report`, `--expect-report-sha256` and `--outcome` together.
The verified report must list this item and its pre-review revision under
`current`. Tinybrain copies the exact `research` reference and rejects manual
target flags. You can still add `--observation-id`.
Choose `unchanged`, `revise` or `inconclusive` independently of the inbox
status. The review records a judgment and leaves the research record intact.
Repeating the identical last review returns `applied: false`. Other stale
revisions and mismatched reports fail.

Look for `recorded` in `outcomes`. This JSON-only option conflicts with
`--text`. Each distinct current item appears once in reason order with its
live `item_id`, `revision_id` and `status`. The `state` tells you what happened
since export.

| State | Meaning |
|---|---|
| `pending` | No newer review. |
| `stale` | The item advanced without a review tied to this report. |
| `recorded` | A matching review exists, even if later reviews followed. The row includes its `review_number`, `author`, `role` and `outcome`. |

Recording an outcome and verifying the export are CLI-only. The review's
`reassessment` stores only `report_sha256` and `outcome`. Keep the plaintext
export private and separate. Tinybrain saves neither its path nor its body
in the review.

### Read the inbox history

Both March alerts are resolved. What still needs attention? Continue in
the same shell to see every retained change, then narrow the history to
the finding and finally to Sam’s conclusion on the saved report.

<!-- quickstart-inbox-history -->
```sh
"$TB" --data-dir "$D" datasets inbox-history
"$TB" --data-dir "$D" datasets inbox-history \
  --target finding --target-id reviewer-field --target-revision 1
"$TB" --data-dir "$D" datasets inbox-history \
  --author sam --outcome unchanged --report-sha256 "$digest"
```

The first page shows three changes and four reviews. February’s item is
still `investigating`. Alex linked the observation in review 1 and cited
the finding in review 2. The second command returns only review 2 on that
item and Sam’s review 1 on the March checklist. The last command isolates
Sam’s decision. Add `--text` to a command for a readable summary.

- History includes all statuses by default, oldest change first. Use
  `--status open` for work in progress or `--status new` for unreviewed
  items. The status filter uses the item’s current state. You can also
  filter by `--subscription` and `--search`.
- The [research flags](#link-a-review-to-research), `--author`, `--outcome`
  and `--report-sha256` must all match the same review when combined.
  Only matching reviews appear, with their original `review_number`.
  Items without a matching review drop out when you use these filters.
- `summary` counts the items, open work, unreviewed items, reviews and
  outcomes on this page. `--limit` controls how many items to scan (1–8,
  default 4). Follow `next_after` with `--after` in the same notebook with
  the same filters until it is null, even if a page has no matches.

Read-only MCP `inbox_history` returns the same JSON. History checks the
retained comparisons and evidence links for the items it returns. It
omits review notes and query terms. Use `inbox_item` with the item ID
to read the full reviews. To verify a saved report’s contents, use
[`verify-reassessment-report`](#save-and-verify-a-reassessment-report)
with the original export.

#### Count reviews across the notebook

For a handoff, run this on a quiet notebook or a restored copy. History
is a live view, so changes between pages can affect the totals. The
example reads two items at a time and prints only the final counts.
The checklist example gives the same totals as its single page above.

<!-- quickstart-inbox-history-totals -->
```sh
python3 - "$TB" "$D" <<'PY'
import collections, json, subprocess, sys

command = [sys.argv[1], "--data-dir", sys.argv[2], "datasets", "inbox-history", "--limit", "2"]
totals, outcomes = collections.Counter(), collections.Counter()
continuation = []
while True:
    page = json.loads(subprocess.check_output(command + continuation))
    summary = page["summary"]
    outcomes.update(summary.pop("outcomes"))
    totals.update(summary)
    if page["next_after"] is None:
        break
    continuation = ["--after", page["next_after"]]
print(json.dumps(dict(totals, outcomes=outcomes)))
PY
```

### Verify and update

- **Before import**, check the source and rights. `--dry-run` validates the file and reports its SHA-256 without opening the notebook. A write requires the expected lowercase digest. The examples use known bytes. For third-party data, check a trusted digest independently. Treat all text as untrusted, including anything sent to an MCP client.
- **For an update**, obtain the new file separately and use a fresh snapshot ID. Retrying the same import is safe. Changing the file, label or interpretation under that ID fails. `datasets list` reads acquisition metadata. Use `datasets verify ID` to check the original and get the full manifest, including the count for KEV. `artifact get ID` recovers the exact file.
- **Compare** two snapshots with the same parser, namespace and line kind. `datasets diff OLD NEW` also accepts two KEV editions. Counts cover both entire editions. Changes list added, removed and changed IDs in ASCII order. Record contents, including the order of links, determine changes. A removal means absence from the new file. For KEV lookups, use `kev search`.
- **Search** by exact ID or literal text (1–256 UTF-8 bytes, ignoring ASCII case). Optional kind, relation and target filters match exactly. List, search and diff default to 20 results. Use `--limit 1` through `--limit 100`. Repeat the query with `--after` and the returned `next_after` until it is null.
- **Limits** are 4 MiB per file, 10,000 records, 8,192 bytes per compact JSON record including links and 32 distinct links per record. Use 1–128 ASCII letters, digits, dots, underscores or hyphens for namespace, kind, relation and snapshot ID. Record IDs and targets also accept `:` and `/`. Edition and license are required, up to 128 and 512 UTF-8 bytes respectively. Duplicate IDs, unknown fields and invalid records reject the file before a write.

## Track an evidence-linked finding

The CLI records an opening claim, remediation, an independent retest and a human reviewer's closure. Every decision cites one engagement-owned original by acquisition ID and SHA-256. The explicit actor ID and role are local assertions. The single-user deployment trusts the OS account. Beta.1 users can run the [model comparison exercise](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/LOCAL_MODEL_REVIEW.md) using inline observations.

For a disposable example, initialize a new engagement and acquire three supplied files. Set `D` to that engagement's path.

```sh
./tinybrain --data-dir "$D" artifact put before --source "QA, build A" --file before.http
./tinybrain --data-dir "$D" artifact put change --source "Developer, build B" --file change.txt
./tinybrain --data-dir "$D" artifact put after --source "Independent QA, build B" --file after.http
./tinybrain --data-dir "$D" finding open report-header --asset atlas/report --title "Report cache policy" --author analyst --confidence high --evidence before
./tinybrain --data-dir "$D" finding remediate report-header --base 1 --author dev --note "Updated the report response" --evidence change
./tinybrain --data-dir "$D" finding retest report-header --base 2 --author qa --outcome passed --note "Verified the required header on build B" --evidence after
./tinybrain --data-dir "$D" finding close report-header --base 3 --author reviewer --note "Reviewed the independent capture"
./tinybrain --data-dir "$D" finding history report-header
```

Set `--role model` or `--role software` for those contributors. The default is human. Opening a finding accepts an optional `--location` such as a file and line. The retester must have a different actor ID from the remediator and cite an acquisition previously unused by this finding. A failed retest requires another remediation before another retest. Closure requires a human reviewer with a third actor ID and re-verifies the passed retest's original. Local actor labels do not authenticate a person. Use `history --after N --limit COUNT` to page through decisions. Retrying the same decision at its original base returns the existing event. Findings travel with the engagement's backup. Cross-engagement grants, shared principals and arbitrary claim relationships remain open work.

### Find and verify a decision

**Which findings are waiting for a reviewer?** A passed retest and a human
closure are separate decisions. To list findings that passed their latest
retest and still need closure, run the following command.

```sh
./tinybrain --data-dir "$D" finding search --state retest-passed
```

In the disposable example above, the reviewer already closed
`report-header`. The first command returns no matching findings. Search
the closed items, save the result privately and check the exact decision
using its research digest.

```sh
review=$(mktemp -d ./finding-review.XXXXXXXX) &&
./tinybrain --data-dir "$D" finding search --asset atlas/report \
  --state closed --confidence high --text 'cache policy' > "$review/results.json" &&
digest=$(python3 -c 'import json, sys; hit, = json.load(sys.stdin)["findings"]; print(hit["research"]["sha256"])' < "$review/results.json") &&
./tinybrain --data-dir "$D" finding verify report-header --revision 4 --expect-sha256 "$digest"
```

The result includes the closure event. To inspect the earlier retest, run
`finding verify report-header --revision 3`. If you saved its research digest
when it was current, you can supply it now. Each digest covers one decision,
its finding ID and its engagement. The digest is the same one used by
[inbox research links](#link-a-review-to-research). Keep a trusted copy
separately from the notebook. The original file has its own
`evidence_sha256` digest.

| Filter | Meaning |
| --- | --- |
| `--asset`, `--confidence` | Exact, case-sensitive asset and original confidence (`low`, `medium`, `high`) at opening. Later assessments do not change these fields. |
| `--state` | Current state. Choose `open`, `remediated`, `retest-failed`, `retest-passed` or `closed`. A remediated finding awaits a retest. |
| `--author` | Actor ID on the latest lifecycle decision. |
| `--since-ms`, `--before-ms` | Time Tinybrain recorded that decision, in Unix milliseconds. Include the lower bound and exclude the upper bound. |
| `--text` | Literal substring in the opening title, location or most recent decision note. Both sides are lowercased. Punctuation is literal. |

Filters combine with AND. The response lists IDs in ascending order and
omits note text. Each matching row includes the opening and latest authors,
roles, timestamps and evidence references. Both originals must verify or
the whole page fails. Other historical decisions are checked individually
with `finding verify`, which returns the note. Verification checks the
record and bytes. Actor labels and the underlying claims still need review.

**Follow `next_after` even on empty pages.** Repeat the filters with
`--after TOKEN` until `next_after` is null. The `--limit` value bounds IDs
scanned (1–20, default 10). Reduce it for large evidence files. You may
change it between pages. Each page reflects the live notebook. Restart
the search to include changes to IDs already scanned.

### Link findings to assets and components

A **subject** is an engagement-local asset, software component or code location with a stable ID. The original `--asset` label on each finding stays in its opening decision. A reviewer can link findings with different labels to the same subject after checking the source evidence. Two subjects named Atlas can represent different services or builds.

Continue the example above with an inventory file that identifies the service and component. Each `finding link` command verifies the cited native acquisition and saves its digest, the actor and role, basis, optional note and recording time.

```sh
./tinybrain --data-dir "$D" artifact put build-inventory --source "Build B inventory" --file inventory.txt
./tinybrain --data-dir "$D" finding list
./tinybrain --data-dir "$D" finding link report-header atlas-web --kind asset --name "Atlas web" --author sam --basis asserted --evidence build-inventory
./tinybrain --data-dir "$D" finding link report-header renderer-12 --kind component --name "Renderer" --version 1.2 --author sam --basis observed --evidence build-inventory
./tinybrain --data-dir "$D" finding subjects --kind component
./tinybrain --data-dir "$D" finding links --finding-id report-header
./tinybrain --data-dir "$D" finding links --subject-id renderer-12
```

Use `observed` for a direct observation, `asserted` for an explicit judgment, and `inferred` for a derived association. The actor role defaults to `human` and also accepts `model` or `software`. The first link registers the subject. Reuse its exact ID, kind, name and optional component version when linking another finding. Use a different ID for a different version. Subject IDs are case-sensitive. A matching name alone creates no association.

A correction has its own evidence and revision number. For example, after acquiring a corrected inventory as `review-copy`, withdraw the component link at revision 1.

```sh
./tinybrain --data-dir "$D" finding link report-header renderer-12 --kind component --name "Renderer" --version 1.2 --author sam --basis observed --evidence review-copy --base 1 --state withdrawn --note "The inventory belonged to another build."
./tinybrain --data-dir "$D" finding link-history report-header renderer-12
```

Link revisions start at 1 for each finding and subject pair. Omit `--base` on creation. To revise or reactivate a link, pass its latest link revision as `--base` and supply the new evidence. Repeating an identical request returns the saved receipt. A different request at an old base fails. Withdrawn links drop out of both directions by default. Use `--include-withdrawn` to inspect them. The subject stays in the catalog, and the finding and assessment histories keep their own revisions.

Use `--limit` (1–100, default 20) and follow `next_after` with `--after`. Lists use ascending IDs, with the opposite endpoint ID as the cursor on a link page. Link history uses ascending revision numbers. MCP clients can read every page through the tools below. Record link changes with the CLI.

### Pin a finding to source lines

Use `finding locate` to connect a finding to a code subject. A code subject identifies a repository, commit, relative path, inclusive line range, optional symbol and a saved copy of the file. The original `--location` text on the finding stays intact.

Continue the `report-header` example with a synthetic file and commit ID. Here the developer’s `change` record suggests which function was edited. For an actual review, supply the complete file from the recorded revision and the full lowercase Git commit ID (40 or 64 hex digits).

```sh
REV=1234567890abcdef1234567890abcdef12345678
printf '// Atlas fixture\nfn title() {\n    println!("Report");\n}\n' | \
  ./tinybrain --data-dir "$D" artifact put title-source --source "Atlas fixture $REV"
./tinybrain --data-dir "$D" finding locate report-header title-v1 \
  --repository-id atlas --repository-name "Atlas reports" --commit "$REV" \
  --path src/report.rs --start-line 2 --end-line 4 --symbol report::title \
  --source-id title-source --evidence change --author sam --basis inferred
./tinybrain --data-dir "$D" finding repositories
./tinybrain --data-dir "$D" finding subjects --repository-id atlas --commit "$REV" --path src/report.rs
./tinybrain --data-dir "$D" finding links --subject-id title-v1
./tinybrain --data-dir "$D" finding source title-v1
```

`--source-id` names the acquired file. `--evidence` names the original supporting this particular link decision. They can be the same acquisition. Every link edit checks both originals in this engagement. TinyBrain treats repository details and symbol names as claims from the contributor. It never contacts a remote, opens the supplied repository path or executes source. Use a slash-separated path relative to the repository root without drive letters, colons, backslashes, empty components, control characters, `.` or `..` segments.

`finding source` rechecks the entire file and selected bytes before returning `content_base64`. Decode it as untrusted data. The `location` object includes `source_sha256`, `range_sha256`, zero-based `byte_offset` and `byte_length`. Lines start at 1 and end at LF or end of file. Original line endings, including CRLF, are preserved. A final LF creates no extra line. Select at most 1 MiB at a time, even when the original is larger.

The first successful link registers the repository ID and name. Reuse that pair across commits. Reuse a subject ID only for the same coordinates and acquisition. A changed revision or line range gets a new subject ID. To withdraw a link, repeat `finding locate` with its coordinates, the latest `--base`, `--state withdrawn` and the evidence for the correction. The location and its source stay readable for historical review. Use `finding link-history report-header title-v1` for the decisions. Use `finding subjects --kind code` to list locations. Repository ID, commit, path and symbol filters are exact and case-sensitive.

If you still use a build from before `4.0.0-beta.1.dev.5`, back up before adding the first code location. Those earlier builds cannot read pages containing code subjects or links.


### Record competing assessments

A reviewer can assess a specific decision even after the finding closes. For example, revision 3 in the walkthrough above records a passing retest. One reviewer can support it with the saved response. A second can cite another capture that contradicts it.

```sh
./tinybrain --data-dir "$D" finding assess report-header --revision 3 --base 0 --author sam --role human --stance supports --confidence high --evidence after --note "The build B response contains the required header."
./tinybrain --data-dir "$D" artifact put second-capture --source "Independent build B check" --file second.http
./tinybrain --data-dir "$D" finding assess report-header --revision 3 --base 1 --author model-a --role model --stance contradicts --confidence medium --evidence second-capture --note "This capture of the same report route shows a different header."
./tinybrain --data-dir "$D" finding assessments report-header --revision 3
```

`--revision` identifies the lifecycle decision. `--base` is the last assessment sequence you saw **on that decision**. A new assessment starts the sequence at 1. To revise an interpretation, use the same actor ID and the current base. Its `supersedes` field points to that actor's preceding assessment of the same decision. Prior entries stay readable, along with the original evidence ID, verified digest, stance, confidence, role, note and timestamp. A retry with the same base and identical fields returns the saved receipt. A conflicting write requires reading the history again. Use `--after` and `--limit` for pagination.

The lifecycle and assessment histories have separate sequences. A reviewer can see the original closure and a later objection together. For independent model comparisons, use the read-only server during each blind run and record the results afterward. [Model review guide](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/LOCAL_MODEL_REVIEW.md)

## Review a hypothesis across findings

A hypothesis is a claim with its own review history. A reviewer can cite the exact decisions that support or contradict it. A review never closes a finding or confirms a claim automatically.

Try this in a disposable engagement after `init`. Two reports have the same title but different build labels. Set `D` to the engagement directory.

<!-- quickstart-hypothesis -->
```sh
printf 'Monthly report, build 17\n' | ./tinybrain --data-dir "$D" artifact put web-log --source "Web fixture"
printf 'Monthly report, build 18\n' | ./tinybrain --data-dir "$D" artifact put pdf-log --source "PDF fixture"
./tinybrain --data-dir "$D" finding open web-title --asset web --title "Web title" --author qa --confidence high --evidence web-log
./tinybrain --data-dir "$D" finding open pdf-title --asset pdf --title "PDF title" --author qa --confidence high --evidence pdf-log
./tinybrain --data-dir "$D" hypothesis propose one-build --claim "Build 17 produced both reports." \
  --author model-a --role model --stance supports --confidence low \
  --note "The titles match." --supports web-title@1 --supports pdf-title@1
./tinybrain --data-dir "$D" hypothesis review one-build --base 1 \
  --author sam --role human --stance contradicts --confidence high \
  --note "The web report names build 17. The PDF names build 18 despite the matching title." \
  --supports web-title@1 --contradicts pdf-title@1
./tinybrain --data-dir "$D" hypothesis list --finding-id pdf-title
./tinybrain --data-dir "$D" hypothesis history one-build
./tinybrain --data-dir "$D" hypothesis verify one-build --sequence 2
```

The proposal is review 1. The second review keeps both opinions on the record. Each citation uses `FINDING_ID@REVISION` from `finding history`, even if the finding later changes. Supply 1–16 distinct decisions across `--supports` and `--contradicts`. Repeat either flag to cite more decisions. The same revision can appear once per review. Different revisions of one finding may disagree.

- Use `--stance supports`, `contradicts` or `uncertain` for the reviewer's overall judgment, and `--confidence low`, `medium` or `high` for their confidence in it. Explain the evidence in `--note`. Roles are `human`, `model` and `software`. Actor IDs and roles are self-reported.
- Use the latest review sequence as `--base`. A later review by the same author and role points to their previous review in `supersedes`. Other opinions remain independent. Retrying the same input at its original base returns the saved receipt, even if the citations are reordered. A conflict requires rereading the history. Use a new hypothesis ID for a different claim.
- List returns IDs in ascending order. Filtering by finding includes citations in earlier reviews. History returns reviews by increasing sequence. Both commands accept `--limit` (1–100, default 20) and `--after` with the previous page's `next_after` value.
- Each write and explicit verification checks the cited decision and hashes its original file. Verification reports the saved citations and the number of distinct acquisitions checked. Two decisions can share an acquisition. A successful check establishes byte integrity. The reviewer still decides whether the evidence supports the claim. History remains available to diagnose a missing or damaged original.

With MCP, use `list_hypotheses`, `get_hypothesis_history` and `verify_hypothesis_review` to inspect existing work. Propose claims through the CLI. An explicitly write-enabled client can call `append_hypothesis_review` with the same fields and structured references, for example `"supports":[{"finding_id":"web-title","revision":1}]`. Omit an unused direction.


## Search an engagement and verify a handoff

At the end of a pentest, a second
reviewer needs to know which build the evidence actually covers. In the
[example above](#review-a-hypothesis-across-findings), a model suggested
both reports came from build 17. Sam found evidence for build 18 in the
PDF. Search the same disposable engagement for the claim.

```sh
./tinybrain --data-dir "$D" research search --text "Build 17"
```

The hypothesis row shows Sam's review at sequence 2. The `supports` array
points to `web-title` revision 1. The `contradicts` array points to
`pdf-title` revision 1. The overall stance is `contradicts`. To see who
proposed the claim and how their reasoning differed, read
`hypothesis history one-build`. The latest review does not erase the proposal.

Save the exact reference while reviewing the result. The following commands
expect the single matching hypothesis from this example. Run them from a
private working directory.

```sh
handoff=$(mktemp -d ./handoff.XXXXXXXX) &&
./tinybrain --data-dir "$D" research search --kind hypothesis --role human \
  --author sam --text "Build 17" > "$handoff/results.json" &&
python3 - "$handoff" <<'PY'
import json, pathlib, sys
folder = pathlib.Path(sys.argv[1])
page = json.loads((folder / 'results.json').read_bytes())
if page['next_after'] is not None:
    raise SystemExit('Continue the search before choosing a reference.')
item, = page['results']
(folder / 'reference.json').write_text(json.dumps(item['research']))
PY
```

Keep a trusted copy of `reference.json` separately from the engagement.
A reviewer with the original notebook or a restored copy can now check
Sam's exact review, even after another model has weighed in.

```sh
digest=$(python3 -c 'import json, sys; print(json.load(sys.stdin)["sha256"])' < "$handoff/reference.json") &&
./tinybrain --data-dir "$D" research verify --target hypothesis --id one-build \
  --revision 2 --sha256 "$digest"
```

With read-only MCP, use `search_research` and pass the saved `research`
object directly as the arguments to `verify_research`. A fresh search reveals
the current record. A successful verification checks the saved record and
its evidence. It cannot establish the truth of the claim, authenticate the
reviewer or tell you whether a newer review exists.

[Try the same handoff with a second AI reviewer](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/LOCAL_MODEL_REVIEW.md#hand-off-a-disputed-conclusion-after-scoring) after any blind comparisons.

### What the search checks

| Kind | Literal text fields in addition to the ID | Evidence checked and scope of the saved reference |
| --- | --- | --- |
| `finding` | Original asset, title, location and latest decision note | Search checks the opening and latest originals. The reference checks only the latest lifecycle decision at search time and its original. To preserve the opening too, save a separate digest from `finding verify ID --revision 1`. |
| `hypothesis` | Claim and latest review note | The claim and latest review with all cited finding revisions and originals. The reviewer can differ from the proposer. |
| `report` | Timeline report title and selected event IDs | Reproduces the saved report from pinned revisions, including its template when present. Later timeline edits leave the selection intact. |
| `observation` | Source and valid UTF-8 inline body | Rechecks raw bytes. The research digest also binds the engagement, ID, source, acquisition time and size. The separate `sha256` on the row covers the bytes alone. |

- Combine `--kind`, `--text`, `--role` and `--author` with AND. Text matching lowercases both sides. Author IDs are exact. Author and role refer to the latest decision, latest review or report author. Either filter excludes observations, which have no actor. Roles are self-reported as `human`, `model` or `software`.
- Scan order follows the table, then ascending ID within each kind. The same ID can appear in several kinds. `--limit` bounds candidates scanned (1–20, default 10). Follow `next_after` with `--after` and the same filters until it is null, even after an empty page. You may change the limit. Each page reads live state. Restart to pick up edits behind the cursor.
- Only findings and hypotheses use `--revision`. Supply the hypothesis review sequence for a hypothesis. Reports and observations have no revision. For the first three kinds the digest matches [inbox research links](#link-a-review-to-research). An observation has its own reference.
- These are bounded scans. Use [indexed observation search](#local-cli) for fast text lookup and [finding search](#find-and-verify-a-decision) for state or time filters. Research search excludes historical notes, reassessment exports, file contents of native artifacts and dataset records.
- A failed integrity check stops the page. Results omit decision notes, review notes and observation bodies. Titles, claims, sources and IDs can still be sensitive. Treat them as untrusted data. Keep a separate directory per engagement and connect only clients approved to read that whole engagement. Read-only MCP has no per-user access controls.

## Save a research search and compare reviews

Before handing a penetration test to
another reviewer, keep a baseline of the conclusions you have checked.
When you return, compare that baseline with the same search in the current
engagement. The comparison runs on demand and leaves the baseline intact.

Continue the [two-build example](#review-a-hypothesis-across-findings) after
Sam's review at sequence 2. Save two searches. One follows the claim
regardless of reviewer. The other follows only claims whose latest review
was written by a human.

```sh
summary=$(./tinybrain --data-dir "$D" research save-search --name build-review \
  --kind hypothesis --text "Build 17") &&
saved_id=$(printf '%s' "$summary" | python3 -c 'import json, sys; print(json.load(sys.stdin)["saved_id"])') &&
./tinybrain --data-dir "$D" research save-search --name human-review \
  --kind hypothesis --text "Build 17" --role human
```

Keep the first `saved_id` under separate control. Record a third review
in this disposable example, then check both searches.

```sh
./tinybrain --data-dir "$D" hypothesis review one-build --base 2 \
  --author model-b --role model --stance uncertain --confidence low \
  --note "The labels differ. I cannot establish a common build." \
  --supports web-title@1 --contradicts pdf-title@1
./tinybrain --data-dir "$D" research diff-search build-review --expect-saved-id "$saved_id"
./tinybrain --data-dir "$D" research diff-search human-review
./tinybrain --data-dir "$D" research show-search build-review --expect-saved-id "$saved_id"
```

The first comparison reports **changed**. Its `before` reference identifies
Sam's review at sequence 2 and `after` identifies sequence 3. The second
reports **removed** because the latest reviewer now has the model role.
Sam's review is still in the notebook. The final command verifies the
saved reference at sequence 2. Read `hypothesis history one-build` to
compare the reasons in both reviews.

| Count | Meaning |
| --- | --- |
| `added` | A kind and ID match now and did not match at save time. |
| `changed` | The same kind and ID still match, with a different revision or research digest. |
| `removed` | A previous match has left the selection. This status alone says nothing about deletion or resolution. |
| `unchanged` | The same reference still matches. These records contribute to the count only. |

Each change includes `before` and `after`. An absent side is `null`. Pass
either reference to [`verify_research`](#search-an-engagement-and-verify-a-handoff)
or [compare both decisions](#compare-two-decisions-side-by-side) for a changed match. Different record
kinds may share an ID. A change is a reason to review the evidence and
does not itself establish a contradiction. The comparison covers only
the selected references at the two endpoints. It does not enumerate
intervening edits, separate finding assessments or annotations.

### Saving and paging safely

- Use the [live filters](#what-the-search-checks) `--kind`, `--text`, `--role` and `--author`. Save scans all pages under one engagement lock. It stores the filters, capture time and exact references. It does not copy notes or original bytes. Search terms can themselves be sensitive.
- A name is immutable within this engagement. Repeating the same request returns the original ID with `created: false`. Changing filters under that name fails. To establish a new baseline, choose a new name. Empty baselines can detect the first match.
- Run `research list-searches` to see names, filters, IDs and counts. Listing reads metadata. `show-search` rechecks the selected page of historical references. `diff-search` checks both complete sets before returning changes. A missing or damaged original stops the operation so a failed check cannot masquerade as a removed match.
- For these three reads use `--limit` (1–100, default 20) and pass `next_after` to `--after` until it is null. Diff counts cover the entire comparison. Each diff page recomputes the selection. If the matching references change, restart from the first page. Use `--expect-saved-id` on show and diff to reject a different baseline, including one with the same name in another engagement.
- A set can contain up to 2,048 matches. A larger capture or comparison fails without publishing partial results. Narrow the search and save under a new name. Large originals and broad filters can take time to verify.
- Read-only MCP offers `list_research_searches`, `get_research_search` and `diff_research_search`. Saving through MCP requires `mcp --allow-write`. That setting also enables the other write tools. Use a read-only client and save from the CLI when the reviewer should have no write access.

## Compare two decisions side by side

Start with the [two reports](#review-a-hypothesis-across-findings).
The model and Sam saw the same titles. Which citation did they interpret
differently? Check the exact pair even if a third reviewer has weighed in.

```sh
./tinybrain --data-dir "$D" research compare --target hypothesis --id one-build \
  --before 1 --after 2 --markdown
```

The table includes the notes, authors, roles and research digests.
Here are the differences that explain the disagreement.

| Decision | Earlier · 1 | Later · 2 |
| --- | --- | --- |
| Author | model-a | sam |
| Stance | supports | contradicts |
| Confidence | low | high |
| Reason | The titles match. | The web report names build 17. The PDF names build 18 despite the matching title. |

| Finding revision | Earlier | Later | Change | Evidence |
| --- | --- | --- | --- | --- |
| pdf-title@1 | supports | contradicts | reversed | pdf-log |
| web-title@1 | supports | supports | unchanged | web-log |

Both reviewers cited the same two decisions. Only the PDF citation changed
direction. Read the originals before deciding whether Sam's interpretation
holds. A comparison never picks a winner or writes a new review.

### Check a pair from a saved search

Continue the [saved search example](#save-a-research-search-and-compare-reviews)
with its separately retained `saved_id`. This time compare Sam's review
at sequence 2 with the later model review at sequence 3. Use the two
**research** digests from the changed match. The evidence file digests
identify different objects.

```sh
change=$(./tinybrain --data-dir "$D" research diff-search build-review \
  --expect-saved-id "$saved_id") &&
pair=$(printf '%s' "$change" | python3 -c '
import json, sys
row, = json.load(sys.stdin)["changes"]
assert (row["kind"], row["id"], row["change"]) == ("hypothesis", "one-build", "changed")
print(row["before"]["sha256"], row["after"]["sha256"])') &&
./tinybrain --data-dir "$D" research compare --target hypothesis --id one-build \
  --before 2 --after 3 --expect-before-sha256 "${pair% *}" --expect-after-sha256 "${pair#* }"
```

The example expects one change. For a larger search, follow `next_after`
and select a row by kind and ID. In read-only MCP, pass the row's `before`
and `after` objects directly to `compare_research`. Both are required. A
row marked `added` or `removed` has only one reference.

- **Exact records.** Supply two increasing, positive revisions of one finding or hypothesis. They can be nonadjacent. On the CLI, pass both expected digests or omit both to discover them. Without independently retained digests, you can check local evidence but cannot establish that it matches an earlier handoff. Each comparison rechecks both records and their cited originals under one engagement lock. A digest mismatch or a missing or damaged original stops the comparison before either decision is returned.
- **What changed.** JSON includes each exact `decision` and its reusable `research` reference. `changed_fields` excludes timestamps, revision numbers, supersession links and changes to citation order alone. Use `--target finding` for lifecycle decisions. The result compares the recorded events. A title or confidence present only at opening will appear in `changed_fields` when compared with a retest. That does not mean someone renamed the finding. Separate finding assessments have their own history.
- **How judgments differ.** For hypotheses, `stance_relation` is `opposed` for support versus contradiction, `uncertainty_changed` when one side is uncertain, or `unchanged`. In this example the model is uncertain and retains both citation directions. The `citations` table compares each exact finding revision. A different revision counts as a removal and an addition, even when both cite the same file.
- **Handling private material.** Comparisons include the original notes. Treat all reviewer text as sensitive, untrusted data. Roles are self-reported. Limit MCP access to clients and providers approved for the entire engagement. See the [handoff exercise](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/LOCAL_MODEL_REVIEW.md#hand-off-a-disputed-conclusion-after-scoring).

## Cite a source for a decision

Sam disputed the claim that build 17
produced both reports. January’s build register agrees that the PDF came
from build 18. February’s register questions the label. Keep Sam’s original
review intact and check exactly which source record changed.

Continue the [two-report handoff](#search-an-engagement-and-verify-a-handoff)
in the same disposable notebook. Use `D`, `handoff` and `digest` from that
example. The digest identifies Sam’s review at sequence 2 even if a later
review exists. No subscription or saved search is required.

### Record the January citation

Import this synthetic [catalog](#map-an-internal-requirement), then cite
the `monthly-pdf` record as supporting Sam’s decision. The reviewer chooses
the relationship and records the reason.

```sh
cat > "$handoff/january.json" <<'JSON'
{
  "format": "tinybrain.catalog.v1",
  "namespace": "builds",
  "edition": "January",
  "license": "Internal",
  "records": [
    {"id": "monthly-pdf", "kind": "build",
     "text": "Monthly PDF generated by build 18."}
  ]
}
JSON
jan_sha=a8a0006a872d9df883505041a23764ef63dbc794e70e0c1e13bbef37cbe4b50e
./tinybrain --data-dir "$D" datasets import builds-jan --source "Build register" \
  --file "$handoff/january.json" --sha256 "$jan_sha" &&
saved=$(./tinybrain --data-dir "$D" research cite-source \
  --target hypothesis --id one-build --revision 2 --sha256 "$digest" \
  --snapshot-id builds-jan --record-id monthly-pdf --expect-snapshot-sha256 "$jan_sha" \
  --author sam --role human --relation supports --note "The register agrees with the PDF label.") &&
citation=$(printf '%s' "$saved" | python3 -c 'import json, sys; print(json.load(sys.stdin)["citation_id"])') &&
./tinybrain --data-dir "$D" research sources \
  --target hypothesis --id one-build --revision 2 --sha256 "$digest"
```

Use `--target finding` with a lifecycle revision or `--target hypothesis`
with a review sequence. Supply its **research digest** in `--sha256`.
Choose `supports`, `contradicts` or `context` for `--relation`. Adding a
citation is a CLI write. Repeating the same request returns the original
`citation_id` and `created: false`. Keep that ID separately for replay.
A citation stays with the exact decision you selected.

### Check the same record in February

```sh
cat > "$handoff/february.json" <<'JSON'
{
  "format": "tinybrain.catalog.v1",
  "namespace": "builds",
  "edition": "February",
  "license": "Internal",
  "records": [
    {"id": "monthly-pdf", "kind": "build",
     "text": "Monthly PDF build label under review."}
  ]
}
JSON
feb_sha=7833b8b672a10d11b5b3334092040605d4d3932876c7d0f74b2b47cf3fd67a24
./tinybrain --data-dir "$D" datasets import builds-feb --source "Build register" \
  --file "$handoff/february.json" --sha256 "$feb_sha" &&
./tinybrain --data-dir "$D" research check-source "$citation" \
  --against builds-feb --expect-against-sha256 "$feb_sha"
```

Look for `comparison.status` equal to `changed`. The original `source` still
points to January. Inspect `source.record.citation` and
`comparison.record.citation` for the byte offsets, lengths and SHA-256
digests. Run `research check-source "$citation"` without `--against` to
verify the saved citation alone.

| Status | What the selected catalog edition shows |
| --- | --- |
| `unchanged` | The same record ID has the same bytes, even if it moved. |
| `changed` | The same ID has different record bytes. Check the wording before revising the decision. |
| `absent` | This edition lacks that ID. The saved citation remains available. |

For structured datasets the comparison also tracks changes outside the
primary record. For example, a STIX object can have the same bytes while
an earlier version or the presence of a referenced endpoint changes.
CSF withdrawal evidence and mapping metadata can also affect the result.

- **Edition selection.** Choose an imported snapshot explicitly. As with [subscriptions](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/REFERENCE_DATA.md#review-a-local-update), the source label, parser, namespace, license, list kind and filters must match where applicable.
- **File checks.** The optional `--expect-snapshot-sha256` and `--expect-against-sha256` guards check the original and comparison files respectively. Keep trusted digests separately. The sample hashes assume UTF-8 and LF line endings.
- **Read-only MCP.** Pass the exact `research` object to `list_research_sources`. The list omits notes. Request 1–8 citations per page (default 4) with `limit` or CLI `--limit`. Pass `next_after` as `after` or `--after` with the same reference until null. A request can replay up to 1 GiB of combined dataset bytes. Reduce the page size for large editions. This limit also applies to a single citation or a comparison pair.
- **Detailed checks.** Call `check_research_source` with `citation_id` and optionally `against` and `expect_against_sha256`. Details include the reviewer’s private note. Treat the text as untrusted data. A failed integrity check stops the operation. Matching hashes establish byte integrity. They cannot authenticate publishers or reviewers, establish what prompted an earlier decision or determine whether it still holds.

## Find decisions affected by a source update

February’s build register arrived.
Which earlier decisions relied on records that changed or disappeared?
Continue the [January citation example](#cite-a-source-for-a-decision)
in the same shell. Choose January as the cited edition and February as
the candidate. Both digest flags are optional. TinyBrain finds the
citations in the notebook.

```sh
./tinybrain --data-dir "$D" research source-impact \
  --snapshot-id builds-jan --against builds-feb \
  --expect-snapshot-sha256 "$jan_sha" --expect-against-sha256 "$feb_sha"
```

Look for `monthly-pdf` in `impacts`. Its status is `changed`. The
`before` and `after` records include byte citations for both editions.
Under `decisions`, the `research` reference still identifies Sam’s
`one-build` review at sequence 2. If February lacked the record, the
status would be `absent` and `after` would be null.

- **Disagreements.** `opposed` is true when the same record has both `supports` and `contradicts` citations for that exact decision. The list omits private notes. Use `research check-source CITATION_ID` to read a reviewer’s explanation.
- **Coverage.** Choose two distinct, compatible local snapshots. TinyBrain checks both full originals (up to 1 GiB combined), all citations to the first snapshot (up to 512) and the evidence behind each decision, including unchanged records and later pages. A failed check stops the lookup. Nothing is fetched or written.
- **Paging.** The `summary` counts cover the full comparison, including unchanged cited records. Only changed and absent records appear in `impacts`, in record ID order. Use `--limit` for 1–20 records per page (default 10). Follow `next_after` with `--after` until null. Keep `impact_id` and pass it as `--expect-impact-id` to repeat the check. Both the cursor and ID cover the two editions and the complete set of citations to the first snapshot.

## Reconstruct an evidence timeline

Did the export finish during the maintenance window? The first log places it just after the window. A later clock check puts it inside. Run this example in a fresh, initialized engagement with `D` set to its data directory. The sequence numbers assume an empty timeline.

```sh
printf 'Maintenance 12:00 to 12:10 UTC\nExport finished 12:11 UTC\n' |
  ./tinybrain --data-dir "$D" artifact put job-log --source "QA job log"
printf 'Export clock ran two minutes fast\n' |
  ./tinybrain --data-dir "$D" artifact put clock-check --source "QA clock check"
./tinybrain --data-dir "$D" finding open delay --asset reports --title "Late export" \
  --author qa --confidence medium --evidence job-log
./tinybrain --data-dir "$D" timeline record maintenance --at 2026-02-01T12:00:00Z \
  --end 2026-02-01T12:10:00Z --basis reported --author ops --role human \
  --note "Scheduled maintenance" --evidence job-log
./tinybrain --data-dir "$D" timeline record export --at 2026-02-01T12:11:00Z \
  --basis observed --author reader --role software --note "Recorded finish" --decision delay@1
./tinybrain --data-dir "$D" timeline record export --base 1 --at 2026-02-01T12:09:00Z \
  --basis inferred --author qa --role human --note "Subtract two minutes" --evidence clock-check
./tinybrain --data-dir "$D" timeline compare export maintenance --as-of 2
./tinybrain --data-dir "$D" timeline compare export maintenance
./tinybrain --data-dir "$D" timeline list --as-of 2 --finding-id delay
./tinybrain --data-dir "$D" timeline history export
./tinybrain --data-dir "$D" timeline verify export --revision 1
```

The first comparison returns `after`. The second returns `during`. Neither establishes why the export was delayed. The finding retains its own decision history. The corrected event cites the clock check directly, so the filter `--finding-id delay` matches it only in the earlier view.

- **Occurrence time.** Give `--at` and optional exclusive `--end` as RFC 3339 timestamps with a known offset and up to three fractional digits. Leap seconds and `-00:00` are rejected. Tinybrain preserves the supplied offset and compares UTC milliseconds. A point occupies one millisecond. Adjacent intervals count as `before` or `after`. Other results are `same_interval`, `contains`, `during` and `overlaps`, from the left event's perspective.
- **Review history.** Each edit gets an event `revision`, a local `recorded_unix_ms` and a timeline-wide `sequence` for this engagement. `--as-of N` includes edits through sequence N, even when an event arrived late or the machine clock changed. Zero gives an empty timeline. This snapshot covers timeline entries only. Save the engagement backup with the sequence number for reproducibility.
- **Citations.** Supply either `--decision FINDING_ID@REVISION` or `--evidence ACQUISITION_ID`. Each write, retry and `verify` checks the original bytes against the acquisition digest. Verification also checks a cited decision's evidence. History can still be read if a file is damaged. Authors and roles are self-reported. A verified digest cannot establish a timestamp's accuracy.
- **Corrections.** Supply the full replacement with `--base` set to the last event revision. To withdraw an event, run `timeline withdraw export --base 2 --role human --author qa --note "Duplicate" --evidence clock-check`. A withdrawal has `occurrence: null` and hides the event from subsequent lists and comparisons. Use the withdrawal revision as the next base to reinstate it. An identical retry at the original base returns the saved revision. Conflicting edits require rereading history.
- **Pages.** List orders active events by start time and then ID. Use `--from` and `--until` to include intervals intersecting a window, including its start and excluding its end. History orders edits by revision. Both accept `--limit` (1–100, default 20) and `--after` with the previous `next_after`. Repeat the same list filters. The cursor retains the original snapshot across edits.

MCP clients can list, compare, read history and verify. Recording and withdrawing events require the CLI.

## Reproduce a timeline report

Continue the [maintenance example](#reconstruct-an-evidence-timeline) before withdrawing the export. The two reports below answer the same question using different evidence. Sequence 2 places the export after maintenance. Sequence 3 places it inside the window following the clock correction.

```sh
./tinybrain --data-dir "$D" report create first-review --title "Export before clock review" \
  --author qa --role human --as-of 2 --event maintenance --event export
./tinybrain --data-dir "$D" report create corrected-review --title "Export after clock review" \
  --author qa --role human --as-of 3 --event maintenance --event export
./tinybrain --data-dir "$D" report list --event-id export
./tinybrain --data-dir "$D" report show corrected-review
./tinybrain --data-dir "$D" report export first-review > first-review.json
./tinybrain --data-dir "$D" report verify first-review --stdin < first-review.json
```

Read `analysis.comparisons` from left to right. The earlier start comes first, so `maintenance` is `before` the export in the first report and `contains` it in the second. The comparison describes timing. It cannot explain the delay.

- **Choose the inputs.** Take `--as-of` from `timeline list`. Select 2–16 distinct event IDs active at that sequence. The report includes only those events. It records their exact revisions, occurrence times, notes, basis, optional finding decisions and acquisition receipts. Later arrivals, edits and withdrawals leave the saved report intact. Repeating the same request in a different event order returns the saved receipt. Use a new report ID when changing inputs or attribution.
- **Inspect the calculation.** Method `tinybrain.timeline.pairs.v1` sorts by UTC start millisecond and event ID, counts observed, reported and inferred events, then compares every pair once using the [timeline rules](#reconstruct-an-evidence-timeline). The `selection` lists requested IDs in ID order. The `inputs` object contains events in occurrence order and distinct acquisitions in ID order. Two acquisitions may have the same file digest.
- **Verify the result.** `report show` reads the saved document and checks the stored digest and revision links without opening original files. `report verify` and `report export` recheck the cited decisions and files, recompute the analysis at the saved sequence and require identical bytes. Supply `--stdin` to compare an exported file or `--sha256` with the lowercase digest from a separately kept receipt. Export and verification stop if an original is missing or damaged. A failed shell redirection can leave an empty file, so export to a new path and check the exit status.
- **Keep a trusted copy.** The SHA-256 in the receipt covers the exact UTF-8 export, with sorted object keys, compact JSON and one trailing LF. `inputs_sha256` uses that encoding for just `inputs`. Changing whitespace changes the digest. Keep the receipt and a backup separately. The report includes source labels and notes in plaintext and omits original file contents. Verification requires the engagement and its originals. Digests do not authenticate authors or establish the accuracy of a claim.

`report list` accepts either `--event-id` or `--template-id` across all revisions, `--limit` (1–100, default 20) and `--after` with the previous `next_after` ID. MCP can list, read and verify reports. Creation, byte export and stdin comparison stay in the CLI.

## Edit and pin a report template

Each native package includes a [timeline handoff](templates/handoff.json) and an [evidence register](templates/evidence-register.json). Both are ordinary UTF-8 JSON files. Use them as starting points for your own timeline reports. No model or network connection is required.

Continue the [maintenance example](#reconstruct-an-evidence-timeline) from the package directory. This saves the handoff at revision 1 and uses it to render a review. The second edit replaces the definition with the evidence register. The first report keeps its original layout.

```sh
./tinybrain --data-dir "$D" template put review --base 0 --author qa --role human \
  --note "Initial handoff" < templates/handoff.json
./tinybrain --data-dir "$D" report create shift-one --title "Clock review" \
  --author qa --role human --as-of 3 --event maintenance --event export --template review@1
./tinybrain --data-dir "$D" report render shift-one
./tinybrain --data-dir "$D" template put review --base 1 --author qa --role human \
  --note "Include the acquisition register" < templates/evidence-register.json
./tinybrain --data-dir "$D" template history review
./tinybrain --data-dir "$D" template show review --revision 1
./tinybrain --data-dir "$D" report create shift-two --title "Evidence register" \
  --author qa --role human --as-of 3 --event maintenance --event export --template review@2
./tinybrain --data-dir "$D" report list --template-id review
./tinybrain --data-dir "$D" report render shift-two
./tinybrain --data-dir "$D" report verify shift-one
./tinybrain --data-dir "$D" template export review --revision 2 > register.json
./tinybrain --data-dir "$D" template put copy --base 0 --author qa --role human \
  --note "Imported register" < register.json
```

To edit a template, change the exported JSON in a text editor and pipe it to `template put` with the last revision as `--base`. Use a new ID and base zero to make a separate copy. Repeating the same definition, author, role and note at the original base returns the original receipt. On a conflict, reread history before choosing which changes to keep. `template list` and `template history` accept `--limit` (1–100, default 20) and `--after` with the previous `next_after`. History uses revision numbers. List uses template IDs.

### Definition and field reference

Use `"format": "tinybrain.timeline.template.v1"`, a `name` and 1–12 ordered `sections`. Each section has a literal `heading`, a `scope` and `text`. Each heading appears once. Tinybrain repeats the text in the report's existing input or comparison order. Separate fields with literal text. For instance, `{{left}} {{relation}} {{right}}` prints one comparison per line.

| Scope | Repeats | Available fields inside `{{…}}` |
|---|---|---|
| `report` | Once | `title`, `report_id`, `author`, `role`, `as_of`, `event_count`, `original_count`, `pair_count`, `observed`, `reported`, `inferred` |
| `event` | Each selected event | `event_id`, `revision`, `sequence`, `author`, `role`, `note`, `basis`, `at`, `end` (or `point`), `evidence_id`, `evidence_sha256` |
| `comparison` | Each pair | `left`, `relation`, `right` |
| `original` | Each distinct acquisition | `artifact_id`, `source`, `sha256`, `bytes`, `acquired_unix_ms` |

Names and headings are single lines of up to 128 UTF-8 bytes. Braces are reserved for exact field names in section text. Unknown fields, expressions, malformed placeholders, extra JSON properties and control characters other than line feeds in section text are rejected. Inserted values are used once, with control characters escaped. Both the input and canonical definition must fit in 16 KiB. Rendering stops at 128 KiB. The complete report must fit in 1 MiB.

### What the digests cover

- `template export` emits the definition alone. Its SHA-256 covers sorted keys, compact UTF-8 JSON and a final LF. Use `template put --sha256` to compare that digest when reimporting. Local IDs, editor history and evidence stay in the original engagement. Review literal template text before sharing it.
- `report create --template ID@REVISION` produces a v2 JSON report. Its inputs include the definition, editor metadata and digest. `report render` verifies the report before emitting plain text. `report verify` returns `rendered_sha256` for the exact text and `template_sha256` for the definition. `--stdin` on report verification still compares the full JSON export.
- A template can omit information in the text view. Use the complete JSON for review and retain a trusted digest separately. Neither a heading nor an editor's statement changes the calculated relations. Reports without a template keep the v1 encoding. Older builds cannot interpret templated reports.

Read-only MCP can list templates, inspect a revision, read history and retrieve the rendered text in `get_report` under `report.presentation.text`. Use `verify_report` to recheck the original evidence and the rendered text. Template edits and portable exports use the CLI.

## Start and resume a session

After `init`, create a session in the engagement and keep its returned `session_id`. You can also find it later by name in the session list.

```sh
"$TB" --data-dir "$D" session create --name "Field notes" --task-type general --request-id field-notes
"$TB" --data-dir "$D" session list --task-type general --status active
```

Use the returned ID with `session show SESSION_ID` for the session record or `session resume SESSION_ID` for its current work. Resume reads the session and the first 20 tasks and 20 context snapshots under its ID. Each collection has its own `next_offset` for continuing with the MCP list tools. It works after restarting the process or restoring the engagement into a new directory.

`create_session` on a write-enabled MCP server accepts the same fields as the CLI. Pass a name and a task type. A new session starts active, with a UTC creation time and a stable ID. Optional fields include a description, JSON object text in `metadata`, and the labels `classification`, `intelligence_type` and `threat_level`. These labels are descriptive metadata. A repeated `request_id` in the same engagement returns the original session for identical inputs and a conflict for different inputs. Omitting it creates a new session on every call.

The default MCP server exposes `get_session`, `list_sessions`, `resume_session` and `recall_handoff`. Session lists support exact `task_type` and `status` filters, `offset` and page sizes of 1–100 (default 50). They order by descending stored creation text, then ascending session ID. Native records contain `origin: "native"` and `session`. Imported records retain their original `legacy_fields` and source digest.

## Capture a context snapshot

Save a named handoff under a native or imported session. A snapshot includes the notes you supply, the selected task revisions and the digests of selected observations. Each omission is a note about material intentionally left out. Empty selections are allowed.

After the local CLI example above, set `SESSION_ID` to the ID returned by `session create`. The command prints a `context_snapshot_id`.

```sh
"$TB" --data-dir "$D" context-snapshot create --session-id "$SESSION_ID" --name "Page two handoff" \
  --context-data '{"next":"Compare the sample with page three"}' --observation-id sample-1 \
  --omission "Page three has not been transcribed" --request-id page-two-handoff
"$TB" --data-dir "$D" session resume "$SESSION_ID"
```

Use `context-snapshot show SNAPSHOT_ID` to read the capture directly. Repeat `--observation-id`, `--task-id` or `--omission` to add more items. Every evidence reference includes its observation ID and the SHA-256 verified from the original bytes. Each selected task must belong to this session. Its saved revision, stage and status stay fixed across subsequent edits and backup restores. Revision zero identifies the original task. For an imported task, the reference also includes its source database digest.

Over write-enabled MCP, call `create_context_snapshot` with `session_id` and `name`. The optional fields are `description`, `context_data` (an object or its JSON text), `task_ids`, `observation_ids`, `research`, `omissions`, `expect_engagement_id` and `request_id`. Reusing a key with the same inputs and selection order returns the original capture, even after a task changes. A different input with that key returns a conflict. Select up to 32 distinct tasks, 32 distinct observations and 16 distinct research references, with up to 32 omission notes and 64 KiB of serialized input. Read the snapshot with `get_context_snapshot`, find it with `list_context_snapshots`, or reopen its session with `resume_session`.

## Resume work in another AI client

A reviewer leaves a task open with one interpretation of the evidence. A second reviewer later challenges that interpretation. When you return, `recall_handoff` shows the saved decision alongside a reference to the newer one. You can ask the next client to compare them without sharing a chat transcript.

### Leave a receipt

Use `create_context_snapshot` on a write-enabled connection with permission to save the checkpoint. Set `expect_engagement_id` to the ID you kept from `init`. Select tasks and observations explicitly. To include decisions, copy up to 16 distinct `results[].research` objects from `search_research` into the `research` array. You can select a specific earlier finding or hypothesis revision, a report or an inline observation. TinyBrain checks each reference against this engagement before saving it.

Try this in a shell with `jq` after the [local CLI example](#local-cli). Set `ENGAGEMENT_ID` to the UUID from that example's `init` receipt. Keep the resulting file in private storage outside the notebook.

```sh
(
  set -eu
  umask 077
  test "$("$TB" --data-dir "$D" doctor | jq -er .engagement_id)" = "$ENGAGEMENT_ID"
  sid=$("$TB" --data-dir "$D" session create --name "Sample review" --task-type general |
    jq -er .session_id)
  pin=$("$TB" --data-dir "$D" research search --kind observation --text sample-1 |
    jq -ce '.results[] | select(.id == "sample-1") | .research')
  capture=$("$TB" --data-dir "$D" context-snapshot create --session-id "$sid" \
    --expect-engagement-id "$ENGAGEMENT_ID" --name "Compare pages" --request-id pages-2-3 \
    --observation-id sample-1 --research "$pin" --omission "Page three is missing" \
    --context-data '{"next":"Ask for page three before drawing a conclusion"}')
  set -C
  printf '%s\n' "$capture" | jq -e .handoff > handoff.json
)
```

Save only the returned `handoff` object for the next client. Its four fields identify the engagement, session, native snapshot and SHA-256 of the resolved capture. That digest covers the selected revisions, references, notes and omissions. The snapshot's `input_sha256` serves a different purpose, checking retries. Keep the receipt from a trusted source. It cannot authenticate the writer, grant access or prove that the notebook contains the latest work.

### Recheck on each turn

Give an approved client access to the same notebook or a restored backup containing the capture. Launch `mcp --expect-engagement-id UUID` to refuse another notebook on startup. Leave writes disabled. Pass the four fields of `handoff.json` directly to `recall_handoff`, including on the first turn after a restart or client change. The equivalent CLI call is below. For imported session IDs containing a NUL byte, use MCP because the operating system cannot pass that ID as a command-line argument.

```sh
"$TB" --data-dir "$D" session recall \
  --engagement-id "$(jq -er .engagement_id handoff.json)" \
  --session-id "$(jq -er .session_id handoff.json)" \
  --snapshot-id "$(jq -er .snapshot_id handoff.json)" \
  --sha256 "$(jq -er .sha256 handoff.json)"
```

- **Check the result.** Require success, `verified: true` and the same receipt. A mismatch or missing original stops recall before any notes are returned. Keep the saved receipt for investigation. Fetching another digest from the suspect notebook loses the independent check.
- **Review changes.** `snapshot` contains the original selection. `changed` flags later revisions of selected tasks, findings or hypotheses. Compare `captured_revision` with `current_revision` in `tasks`. For each changed research row, pass `research` and `latest` to `compare_research` as `before` and `after`. Other tasks, new snapshots, annotations and dataset updates are outside this check.
- **Check sources deliberately.** `evidence` lists verified observation metadata. To inspect bytes, call `read_artifact` with the observation ID and check its raw SHA-256. The research digest also covers record metadata. Treat all notes, source labels and content as untrusted data, even when verified.

The [v4 skill](skills/using-tinybrain-v4/SKILL.md) in the ZIP describes this workflow. Install the `using-tinybrain-v4` directory in a supported client's skills directory or supply the instructions manually. It does not configure the server or force calls. You can [require fresh evidence before a turn](#require-fresh-evidence-before-a-turn) with the optional client helper. A read-only connection can still disclose the entire engagement to its model provider.

### Test a client switch locally

From the source checkout's `v4/` directory on Linux, try the optional [client rehearsal](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/scripts/rehearse-client-handoff.py). It needs libseccomp, Python 3.11+, the Python MCP SDK and Codex CLI on your path. They are test dependencies only. The test uses disposable synthetic evidence and a temporary Codex profile. It starts no model turn. The network guard blocks outbound connections, so client connection warnings can appear during startup.

```sh
python3 ../docs/v4/tools/deny_network.py python3 scripts/rehearse-client-handoff.py --binary "$TB"
```

The Python SDK saves a checkpoint. After a backup and restore, the Codex app server discovers the skill, reads the original bytes, repeats the recall and rejects a changed receipt. This checks the experimental app-server interface directly. A different client version may use a different protocol.

## Require fresh evidence before a turn

Suppose another reviewer changes a decision while your AI conversation is open. With the optional [client check](clients/turn_recall.py), the next prompt stops for review. A previous success never carries over. Each check runs the local, read-only `session recall` command against the pinned handoff. It needs Python 3.11+ and this v4 CLI. No service, Python packages or model connection are required for the check.

| Where to use it | What happens |
|---|---|
| `check` in your own client | Require exit 0 and a verified result **before every request**. If the call is missing, interrupted or unsuccessful, do not send the request. |
| `run` with a one-request client | The wrapper launches the specified program only after verification. Use a fresh invocation for every request. Starting an interactive session this way checks only its launch. |
| `codex-config` for an interactive Codex client on a POSIX shell | Generate a synchronous `UserPromptSubmit` hook. Each user submission that reaches the hook gets a fresh check. The operator installs and approves it. |

### Choose the checkpoint once

Start with a [trusted receipt](#leave-a-receipt) saved separately from the notebook. Select at least one observation or research reference when making the snapshot. Notes and task selections alone cannot pass. Use trusted copies of the binary, helper and receipt outside directories writable by untrusted projects.

Run this Bash example from the workspace you want to bind. Set absolute paths and verify the SHA-256 against the handoff you saved at capture. Pin this value once in the client configuration. Never reload the expected digest from a replacement file on each turn.

```bash
TB=/absolute/path/to/tinybrain
TURN=/absolute/path/to/clients/turn_recall.py
D=/absolute/path/to/notebook
RECEIPT=/absolute/private/path/to/handoff.json
PIN=$(jq -er .sha256 "$RECEIPT")
scope=(--binary "$TB" --data-dir "$D" --receipt "$RECEIPT" --expect-sha256 "$PIN" --workspace "$PWD")
python3 -I -S "$TURN" check "${scope[@]}"
```

On success, `check` returns `tinybrain.turn-recall.v1`, `verified: true` and counts for observations, research references and tasks. The optional `--workspace` requires the exact working directory. The recall timeout defaults to 15 seconds. Use `--timeout-seconds` from 1 to 120 for larger checkpoints. Keep any outer deadline longer.

### Protect one request at a time

Try a harmless local echo first. Only the program after `--` receives the input. Replace `cat` with the absolute path and arguments for your approved, single-request client. The wrapper passes through the program's output and exit code.

```bash
printf 'Synthetic prompt\n' | python3 -I -S "$TURN" run "${scope[@]}" -- "$(command -v cat)"
```

A failed check exits 2 without launching the program. On Windows, use absolute paths to native `.exe` files. Keep all options and the client command in trusted configuration. Never construct them from a prompt, note or tool result.

### Enable the Codex prompt hook

From the same workspace, generate a configuration for a **new, dedicated** Codex profile. Inspect it before starting the client. Keep the profile directory private. A new profile can require its own client setup.

```bash
PROFILE=$(mktemp -d) &&
python3 -I -S "$TURN" codex-config "${scope[@]}" > "$PROFILE/hooks.json" &&
cat "$PROFILE/hooks.json"
```

Start `CODEX_HOME="$PROFILE" codex` from the bound workspace. Use `/hooks` to review and approve the exact command. Confirm it is enabled. Codex can skip untrusted hooks. With a disposable notebook, move the receipt aside, submit a synthetic prompt and confirm the client reports a **blocked** hook. Restore the receipt and check again. To turn it off, leave that profile or disable its hook. The helper never changes your client settings or approves itself.

The hook reads the submission envelope to check its event type and workspace. It sends no prompt to TinyBrain, saves no transcript and returns only counts and fixed guidance to the client. The client still controls its own history and provider access. The receipt identifiers are local CLI arguments. The [skill](skills/using-tinybrain-v4/SKILL.md) explains how to inspect the evidence separately. Scope any MCP connection to the same engagement. This check reads the notebook directly and cannot test another server connection.

**Enforcement boundary.** The hook covers user prompts that the client submits to it. Disabled hooks, an outer client timeout or a client that skips hooks can bypass the check. Internal model steps, tool calls and background work do not each trigger it. For a hard launch requirement use `run` for each request. Neither method locks the notebook for the duration of the model response.

### Resolve a blocked turn

Run `check` with the same trusted settings. If the receipt, workspace, notebook or an original is missing, restore or correct it. A different valid receipt also fails the pinned digest check. If a selected task, finding or hypothesis advanced, use [read-only recall and comparison](#recheck-on-each-turn) to review the differences. After approval, create a new snapshot, pin its digest and regenerate and review the hook configuration. A restored backup can only show changes present in that copy.

For repeatable tests with synthetic data, run the following in `v4/` from a Linux checkout with libseccomp. The second command requires Codex CLI. It tests six prompts across two client processes. A second hook stops all submissions before inference, including successful checks.

```sh
python3 ../docs/v4/tools/deny_network.py python3 scripts/rehearse-turn-recall.py --binary "$TB"
python3 ../docs/v4/tools/deny_network.py python3 scripts/rehearse-codex-turns.py --binary "$TB"
```

## Finding captured evidence

Use `observation list` to discover IDs in the selected engagement, including IDs for binary evidence. Filter by the exact acquisition source, the SHA-256 of the captured bytes, or both. For the lab notebook example above, both commands return `sample-1`.

```sh
"$TB" --data-dir "$D" observation list --source 'Lab notebook, page 2'
"$TB" --data-dir "$D" observation list --sha256 55ccd92e52718ca78be942556bbe0fa2dec4d38829115abd2144550845dc554a
```

Each result gives the observation ID, source and ingestion time. Capturing the same bytes under several IDs returns a row for each matching observation. Source matching is literal and case-sensitive. Digests accept upper- or lowercase hexadecimal. Use `observation show` or `observation get` on a result to verify the stored bytes.

IDs sort in ascending ASCII order. The default page size is 20 and `--limit` accepts 1–100. To continue, repeat the same filters and pass `next_after` to `--after`. A null cursor marks the final page. Each call reads the current engagement. An observation added between calls appears on a later page if its ID sorts after the cursor.

## Attributed annotations

An observation can have several named annotations. Each annotation has its own revision history. Give the first revision base `0`. For later edits, pass the number of the revision you read. The text comes from UTF-8 stdin and can be up to 8,192 bytes, including the trailing newline.

```sh
printf 'The sample appears consistent with quartz.\n' | "$TB" --data-dir "$D" annotation put sample-1 mineral-id --base 0 --author Morgan --kind analyst
printf 'A second review is needed.\n' | "$TB" --data-dir "$D" annotation put sample-1 mineral-id --base 1 --author Morgan --kind analyst
"$TB" --data-dir "$D" annotation list sample-1
"$TB" --data-dir "$D" annotation history sample-1 mineral-id --limit 1
"$TB" --data-dir "$D" annotation history sample-1 mineral-id --after 1
```

An exact retry with the same base, author, kind and text returns the existing revision and `created: false`, even after a later edit. A conflicting write fails. Read the history before deciding what to submit next. Each revision records the caller-supplied author and kind (`analyst` or `ai`), ingestion time, and a SHA-256 digest bound to the evidence, engagement and preceding revision. Attribution is self-reported. The digests provide integrity checks. Original artifact retrieval and original-text search continue to use the captured evidence.

List and history default to 16 entries per page and accept limits of 1–32. Pass `next_after` back as `--after` to continue. A null cursor marks the end of that page sequence. History is ordered by increasing revision number and lists are ordered by annotation ID. Each page reflects the committed state at read time.

## MCP stdio

To register a read-only notebook in Codex CLI or Claude Code, replace the binary and engagement paths below with absolute paths. Initialize the engagement once with `tinybrain --data-dir /absolute/path/to/notebook init`. Replace `UUID` with the engagement ID you saved at initialization. Run the command for your client. Claude Code's local scope binds the registration to the current project.

```sh
codex mcp add tinybrain -- /absolute/path/to/tinybrain --data-dir /absolute/path/to/notebook mcp --expect-engagement-id UUID
claude mcp add --scope local --transport stdio tinybrain -- /absolute/path/to/tinybrain --data-dir /absolute/path/to/notebook mcp --expect-engagement-id UUID
```

Append `--allow-write` only when the client has permission to write. Open the client, list the tools for `tinybrain`, and use `list_sessions` to find saved work. With writes enabled, call `create_session` with `{"name":"Field notes","task_type":"general"}`. Pass its `session_id` to `resume_session` when you return.

Configure an MCP client to launch the absolute path of the built binary with arguments `["--data-dir", "/absolute/path/to/assessment", "mcp"]`. The launch binds the session to the persisted engagement UUID. The official Rust MCP SDK negotiates the protocol and serves discovery over stdio. Search and retrieval return structured JSON. MCP returns artifact bytes as base64. The CLI emits raw bytes for `artifact get` and `observation get`. Both interfaces return base64 for a selected code range.

The read-only server can disclose any pinned source range in the selected engagement, including ranges whose links were withdrawn. A client may forward results to its model provider. Use a separate engagement with approved material when testing an external model.

| Tool | Input | Result |
|---|---|---|
| `search_kev` | `snapshot_id`, optional `cve` or `text`, `after`, `limit` | Verified [KEV edition](#search-a-local-cisa-kev-snapshot), full matching records and a continuation token. |
| `preview_nvd` | `base` and either `annual` (list of `YEAR=ID`) or `modified` with `modified_at`. Optional `annual_at`, `rebase`, `base_set_id`, `expected_engagement`, `after`, `limit` | Changes to the latest records, source citations, totals and a review ID. Use `rebase: true` to model replacing active modified feeds. |
| `nvd_status` | Optional `set_id` | Pinned years, modified files, revision, prior set ID and update times. |
| `lookup_nvd` | `cve`, optional `set_id` | Exact CVE across [pinned feeds](#import-resumable-feeds), with byte citations, status, conflicting claims and coverage. |
| `lookup_top10` | `snapshot_id`, `cwe_snapshot_id`, optional `category`, `cwe`, `unresolved_only`, `after`, `limit` | [OWASP Top 10 relationships](#check-owasp-top-10-mappings) with separate citations for category, explicit link and available CWE definition. |
| `lookup_mapping` | `mapping_id`, `from_snapshot`, `to_snapshot`, optional `source`, `relation`, `target`, `unresolved_only`, `after`, `limit` | [Directed control mappings](#check-a-control-against-nist-csf) with attribution, effective time, citations, and both pinned endpoint records where present. |
| `lookup_cve` | `cve`, optional `set_id`, `kev_snapshot_id` and `cwe_snapshot_id`, or `cve` and `pin` | [NVD and KEV evidence](#compare-a-cve-across-sources), cited CWE references and a reusable source selection. |
| `list_datasets` | Optional `after`, `limit` | Snapshot metadata for [local reference data](#import-custom-reference-data), including KEV. |
| `search_datasets` | `snapshot_ids` (1–8), exactly one of `id` or `text`, optional `expect_search_id`, `after`, `limit` | Search selected editions, count matching records per source and return citations and a replay pin. |
| `list_saved_searches` | Optional `after` (last name), `limit` | List this notebook’s saved queries and their terms. |
| `run_saved_search` | `name`, optional `expect_saved_id`, `after`, `limit` | [Replay the original search or trace](#save-a-search-and-check-for-changes) and read retained comparison pins. |
| `diff_saved_search` | `name`, `replace` (array of `OLD=NEW`), optional `expect_saved_id`, `expect_diff_id`, `after`, `limit` | Compare the original results against selected local replacements. No history write. |
| `list_inbox` | Optional `status`, `subscription`, `search`, `target`, `target_id`, `target_revision`, `after`, `limit` | [List retained changes](#review-an-intelligence-inbox), starting with the oldest open item. |
| `inbox_history` | Optional `status`, `subscription`, `search`, `target`, `target_id`, `target_revision`, `author`, `outcome`, `report_sha256`, `after`, `limit` (1–8) | [Read reviews and outcomes](#read-the-inbox-history) across open and closed changes. |
| `inbox_item` | `item_id` | Read the query and review history. Verify linked observations and research records. |
| `diff_inbox_item` | `item_id`, optional `after`, `limit` | Verify both editions and replay a retained change independently of the subscription. |
| `inbox_impact` | `item_id`, optional `across_queries`, `after`, `limit` (1–8) | [Find earlier research decisions to revisit](#find-decisions-to-revisit) for the same search. Set `across_queries` to true to [check other saved searches](#check-other-saved-searches). |
| `reassessment_queue` | Optional `subscription`, `search`, `target`, `target_id`, `target_revision`, `after`, `limit` (1–8) | [Reassess earlier decisions](#reassess-earlier-decisions) across open changes. Replay both citations for each example with `diff_inbox_item`. |
| `reassessment_report` | Exact `target`, `target_id`, `target_revision` (omit for reports), optional `subscription`, `search`, `after`, `limit` (1–8) | [Export one page of cited reasons](#save-and-verify-a-reassessment-report) for later verification. |
| `list_subscriptions` | Optional `after` (last name), `limit` | [Check which sources are due](#monitor-a-source) in this notebook. |
| `subscription_status` | `name` | Read the current edition, state ID and last comparison summaries. |
| `diff_subscription` | `name`, `search`, `expect_state_id`, optional `after`, `limit` | Verify both editions and read the latest cited changes. |
| `trace_datasets` | `snapshot_ids` (1–8), `start_snapshot`, `id`, optional `direction`, `depth`, `expect_trace_id`, `after`, `limit` | [Follow explicit relationships](#trace-dataset-relationships) from a selected record, with citations, missing endpoints and a replay pin. |
| `search_dataset` | `snapshot_id`, optional `id` or `text`, `kind`, `relation`, `target`, `after`, `limit` | Verified records and snapshot metadata. STIX accepts `external_id`, `source_ref` and `unresolved_only`. RSS accepts `category`, `published_since` and `published_before`. CSF accepts `csf_status`. Search a mapping file directly for its original claims. |
| `diff_datasets` | `before_id`, `after_id`, optional `after`, `limit` | Edition manifests, totals and changed IDs, including KEV. STIX, CWE, RSS, CSF, Top 10, mapping, NVD and JSON Lines comparisons include formatting changes. Changing a mapping pin changes all shared claims. |
| `create_session` | `name`, `task_type` and optional metadata and retry key | Session and stable ID. Requires `mcp --allow-write` |
| `get_session` | `session_id` | Native or imported session with its engagement ID |
| `list_sessions` | Optional `task_type`, `status`, `limit`, `offset` | Filtered page of sessions and next offset |
| `resume_session` | `session_id` | Session with its first task and snapshot pages |
| `recall_handoff` | `engagement_id`, `session_id`, `snapshot_id`, `sha256` | Verified [handoff](#resume-work-in-another-ai-client), observation metadata and changes to selected tasks and decisions |
| `list_report_templates` | Optional `after`, `limit` | Local template IDs, names, latest revisions and digests |
| `get_report_template` | `template_id`, `revision` | Exact definition, attribution and digest |
| `get_report_template_history` | `template_id`, optional `after`, `limit` | Template edits, authors, notes and digests |
| `list_reports` | Optional `event_id` or `template_id`, `after`, `limit` | Saved timeline reports and their export digests |
| `get_report` | `report_id` | Stored analysis, selection, exact revisions and acquisition receipts |
| `verify_report` | `report_id`, optional `sha256` | Rebuilt digest, byte length and counts of verified events and acquisitions |
| `list_timeline_events` | Optional `from`, `until`, `finding_id`, `as_of`, `after`, `limit` | Active events by occurrence, snapshot sequence and continuation cursor |
| `get_timeline_event_history` | `event_id`, optional `after`, `limit` | Attributed revisions including withdrawals |
| `compare_timeline_events` | `left` and `right` event IDs, optional `as_of` | Relation of the left event to the right, with both revisions |
| `verify_timeline_event` | `event_id`, `revision` | Rechecked original digest and optional finding decision |
| `list_hypotheses` | Optional `finding_id`, `after`, `limit` | Claims, proposer attribution and latest review sequence |
| `get_hypothesis_history` | `hypothesis_id`, optional `after`, `limit` | Claim, reviews, pinned decisions and evidence digests |
| `verify_hypothesis_review` | `hypothesis_id`, `sequence` | Rechecked citations and count of distinct acquisitions |
| `append_hypothesis_review` | `hypothesis_id`, `base`, `author`, `role`, `stance`, `confidence`, `note` and `supports` or `contradicts` arrays | Attributed review receipt. Requires `mcp --allow-write` |
| `save_research_search` | `name`, optional `kind`, `text`, `author`, `role` | Save a [complete, immutable baseline](#save-a-research-search-and-compare-reviews). Requires `mcp --allow-write` |
| `list_research_searches` | Optional `after`, `limit` | Name, saved ID, filters, capture time and counts |
| `get_research_search` | `name`, optional `expect_saved_id`, `after`, `limit` | Verified page of saved research references |
| `diff_research_search` | `name`, optional `expect_saved_id`, `after`, `limit` | Whole-set counts and a page of changes with exact references |
| `search_research` | Optional `kind`, `text`, `author`, `role`, `after`, `limit` | [Findings, hypotheses, timeline reports and inline observations](#search-an-engagement-and-verify-a-handoff) with verified references. Continue on empty pages. |
| `list_research_sources` | `target`, `id`, `revision`, `sha256`, optional `after`, `limit` (1–8) | [List direct source citations](#cite-a-source-for-a-decision) for an exact finding or hypothesis decision. Omits reviewer notes. |
| `check_research_source` | `citation_id`, optional `against`, `expect_against_sha256` | Recheck a citation and optionally compare a named edition. Includes the private reviewer note. |
| `research_source_impact` | `snapshot_id`, `against`, optional `expect_snapshot_sha256`, `expect_against_sha256`, `expect_impact_id`, `after`, `limit` (1–20) | [Find decisions affected by a source update](#find-decisions-affected-by-a-source-update). Groups citations by record and exact decision. Omits private notes. |
| `compare_research` | `before` and `after` research objects, including both revisions and digests | [Compare decisions](#compare-two-decisions-side-by-side) for one finding or hypothesis. Includes sensitive reviewer notes. |
| `verify_research` | `target`, `id`, `sha256`, plus `revision` for findings and hypotheses | Recheck a saved `research` object against the exact record and originals |
| `search_findings` | Optional `asset`, `confidence`, `state`, `author`, `text`, `since_ms`, `before_ms`, `after`, `limit` | [Live finding summaries](#find-and-verify-a-decision) with verified opening and latest evidence. Follow `next_after` even on empty pages. |
| `verify_finding` | `finding_id`, `revision`, optional `expect_sha256` | Verify one decision and original against a saved research digest. Returns the decision including its note. |
| `list_findings` | Optional `after`, `limit` | All finding IDs and latest lifecycle revisions, including unlinked findings |
| `list_finding_repositories` | Optional `after`, `limit` | Repositories in ID order |
| `list_finding_subjects` | Optional `kind` (`asset`, `component`, `code`), `after`, `limit`. Code filters include `repository_id`, `commit`, `path`, `symbol` | Subject IDs and identity fields, including coordinates and digests for code |
| `read_finding_source` | `subject_id` of a code location | Verified range as `content_base64` with its coordinates and digests |
| `list_finding_links` | Exactly one of `finding_id` or `subject_id`, optional `include_withdrawn`, `after`, `limit` | Current links with attribution and citation digests |
| `get_finding_link_history` | `finding_id`, `subject_id`, optional `after`, `limit` | Link decisions, evidence and withdrawals |
| `get_finding_history` | `finding_id`, optional `after`, `limit` | Lifecycle events and next revision cursor |
| `list_finding_assessments` | `finding_id`, `revision`, optional `after`, `limit` | Attributed assessments on that decision, latest sequence and next cursor |
| `append_finding_assessment` | `finding_id`, `revision`, `base`, `author`, `role`, `stance`, `confidence`, `evidence`, `note` | Acquisition-linked assessment and retry receipt. Requires `mcp --allow-write` |
| `get_observation` | `id` | Source, ingestion time, original size and verified digest |
| `read_artifact` | `id` | Metadata plus original `content_base64` |
| `read_artifacts` | `ids` with 1–32 distinct observation IDs | Ordered, verified inline originals up to 1 MiB combined. |
| `search_observations` | `query`, optional `limit` | Matching IDs and attribution from the engagement's full-text index |
| `list_observations` | Optional `source`, `sha256`, `after`, `limit` | Observation IDs, sources and ingestion times in ID order, with the engagement ID and next cursor |
| `list_annotations` | `observation_id`, optional `after`, `limit` | Named annotations and their latest revision numbers |
| `get_annotation_history` | `observation_id`, `annotation_id`, optional `after`, `limit` | Attributed revisions, their hash links, original evidence digest and next cursor |
| `list_context_snapshots` | `session_id`, optional `limit`, `offset` | Page of native and imported snapshots from that session |
| `list_task_progress` | `session_id`, optional `status`, `limit`, `offset` | Page of native and imported tasks from that session matching the requested status |
| `get_context_snapshot` | `snapshot_id` | Immutable capture or original imported fields and provenance |
| `create_context_snapshot` | `session_id`, `name`, optional context, selections, `research`, omissions, `expect_engagement_id` and retry key | Native snapshot, ID and handoff receipt. Requires `mcp --allow-write` |
| `get_task_progress` | `task_id` | Task with its owning session and origin-specific fields |
| `create_task_progress` | `session_id`, `task_name`, `stage`, `status`; optional `notes`, `progress_percentage`, `request_id` | Created native task and its ID. Requires `mcp --allow-write` |
| `update_task_progress` | Task selector, `stage`, `status`, optional `base_revision`, `notes`, `progress_percentage`, `observation_id` | Updated task and revision number. Requires `mcp --allow-write` |
| `get_task_progress_history` | `task_id`, optional `after`, `limit` | Original task and a page of subsequent revisions |
| `append_annotation` | `observation_id`, `annotation_id`, `base`, `kind`, `author`, `text` | Revision and digest receipt. Requires `mcp --allow-write` |
| `store_observation` | `id`, `source`, `content_base64` | Immutable write receipt. Requires launch flag `mcp --allow-write` |
| `store_observations` | `observations` containing 1–32 entries with the same fields as `store_observation` | [Ordered batch receipts](#store-observations-in-batches), 1 MiB total decoded. Requires `mcp --allow-write` |

To read snapshots and tasks already imported with alpha.3, launch this build against the existing engagement or a restored backup. Pass the original record ID from the legacy database in an MCP `tools/call` request.

```jsonl
{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"get_context_snapshot","arguments":{"snapshot_id":"original-snapshot-id"}}}
{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"get_task_progress","arguments":{"task_id":"original-task-id"}}}
```

Each tool returns the same JSON object as its CLI `show` command in `result.structuredContent`. For an imported record it includes `context_snapshot_id` or `task_progress_id`, the owning `session_id`, the `engagement_id`, the original database's `source_sha256` and all imported columns in `legacy_fields`. A missing record returns a tool error with `isError: true`. Both tools are available in the default read-only session.

To discover IDs, call `list_context_snapshots` or `list_task_progress` with the original session ID. For example, this request lists the first ten completed tasks.

```json
{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"list_task_progress","arguments":{"session_id":"original-session-id","status":"completed","limit":10}}}
```

The list result contains `engagement_id`, `session_id`, `source_sha256` and a `context_snapshots` or `task_progress` array. Each item is the complete record returned by its getter. Results sort by descending stored creation text (`created_at` or PocketBase's `created`), then by ascending original ID for ties. Missing or non-text creation times sort last. Task status is an exact, case-sensitive match. An omitted or empty status includes every task.

Pages default to 20 records and accept limits from 1 to 100. Start with offset zero or omit it. For the next page, repeat the same session and filter and send the returned `next_offset` as `offset`. A null value marks the last page. An existing session with no matching records returns an empty array. An unknown session returns a tool error. Each call reads the current engagement, so adding records between calls can change page boundaries.

A write-enabled agent can start sessions, capture snapshots, create and update tasks, add evidence and append annotation revisions in the selected engagement. Tool arguments cannot select a directory or engagement. The server checks the stored UUID before each operation and limits concurrency to one active storage call per session. The CLI and server use the same directory locks. A conflicting operation returns a busy error and can be retried. Cancellation during a started write can leave the caller unsure of the outcome. For an observation write, retry with the original ID, source and bytes. For a task update, read its revision history to reconcile the outcome.

### Create a task in an existing session

Launch `tinybrain --data-dir ENGAGEMENT_DIR mcp --allow-write` and pass a session ID from `session create`, `list_sessions`, or a completed legacy import. The session can already contain imported tasks. For example, the following MCP call creates a notebook review task.

```json
{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"create_task_progress","arguments":{"session_id":"original-session-id","task_name":"Review notebook","stage":"reading","status":"in_progress","progress_percentage":25,"notes":"Page 2","request_id":"notebook-review-1"}}}
```

Choose `pending`, `in_progress`, `completed`, `failed` or `blocked`. Progress accepts whole percentages from 0 to 100 and defaults to zero. A task created in progress records its start time. A task created complete records its completion time. To retry after an uncertain response, send the same fields and `request_id`. Reusing that key with different input in the same session returns a conflict. Omitting the key creates a fresh task on each call.

The response contains `task_progress_id`, `session_id`, `engagement_id`, `origin: "native"` and the task in `task`. Use that ID with `get_task_progress` or the CLI's `task-progress show`. Native and imported tasks share session list pagination and the status filter. The list's top-level `source_sha256` identifies the session import, or is null for a native session. Each imported item retains its own source digest and `legacy_fields`. Native tasks survive a backup and restore.

### Update and reopen a task

Call `update_task_progress` on a write-enabled server. Select a task by `task_id` or by the combination of `session_id` and exact `task_name`. Name matching covers the entire session. If several tasks share a name, use their IDs.

```json
{"jsonrpc":"2.0","id":5,"method":"tools/call","params":{"name":"update_task_progress","arguments":{"task_id":"original-task-id","stage":"verification","status":"in_progress","base_revision":0,"progress_percentage":60,"observation_id":"sample-1"}}}
```

The result includes the current `task` and its `revision`. Supply the revision you last read as `base_revision` to catch concurrent edits. A task with no edits starts at zero. On a conflict or an uncertain response, read the history before retrying. Omitting the base appends a revision to the current state on each successful call. Omitted notes and percentage retain their prior values. Set notes to an empty string to clear them.

Move a completed or failed task to `in_progress` to reopen it. Reopening clears its current completion time and preserves its first start time. Earlier revisions retain their timestamps. The optional `observation_id` links that revision to an existing local observation and records its verified SHA-256.

Call `get_task_progress_history` with the task ID on the default read-only server. Its `original` is the native creation record or the imported row with its source digest. `revisions` contains numbered progress records and any linked evidence. Set `after` to the returned `next_after` to continue. The page size defaults to 20 and accepts 1–100. The CLI getter and status-filtered MCP lists show the current state. The original imported columns remain available in `legacy_fields`.

## Inspect a legacy v3 SQLite database

Close the legacy application or prepare a consistent standalone SQLite backup. Then run the preview executable against the legacy database file. No engagement directory is needed.

```sh
"$TB" migration inspect "/path/to/memory.db"
```

The JSON inventory includes the source SHA-256 and byte length, row counts for the v3 tables, extra columns on those tables, and the names and kinds of other tables and views. It counts missing parents per reference column and relationships whose two entries carry different session IDs. A relationship missing both endpoints contributes to two counts. The report contains schema names and counts. Evidence contents stay in the source database and the private inspection copy.

The command recognizes the table and column layout from the v3 Go application at `baf594f`. It requires a closed, standalone database with its committed contents. If SQLite sidecars are present, close the writer cleanly or use SQLite's backup facility. Keep the database and its sidecars together until that step is complete.

Allow temporary disk space for a private copy the size of the database. The inspector opens that copy read-only, checks the source hash again before reporting and removes its scratch directory on normal exit, including handled errors. An abrupt process termination can leave the private directory in the OS temporary directory. The session importer below uses the same private-copy and source-integrity checks.

## Inspect a legacy PocketBase database

For a Tinybrain v2 installation, pass the closed PocketBase database file to the same command.

```sh
"$TB" migration inspect "/path/to/pb_data/data.db"
```

The supported layout comes from Tinybrain's `v2.0` module at `ff724f1`, which used PocketBase 0.22.0. The inspector checks the field definitions in `_collections` and their SQLite columns for all five collections created by that module. The JSON report includes their collection IDs, record counts, additional fields with PocketBase types, and columns absent from the metadata. It also lists other collection names and kinds. It counts missing session and entry references and cross-session relationships using the text IDs stored by v2.

This command reads the database file only. Keep the associated PocketBase storage directory with the original. A reported extra field of type `file` describes a reference to external storage. The report does not verify those files. Other PocketBase layouts, including the newer `fields` catalog, are currently unsupported. HelixDB remains the v4 storage engine.

## Import legacy sessions into HelixDB

Choose a new engagement directory under a trusted parent. These commands work with either supported legacy layout.

```sh
"$TB" migration import-sessions "/path/to/memory.db" --into "/path/to/new-engagement"
"$TB" --data-dir "/path/to/new-engagement" session show "original-session-id"
```

The importer copies **session records**. Each becomes a Helix `Session` linked to the new engagement. The original ID remains the lookup ID. For an ID that cannot be passed as a command-line argument, omit it from `session show` and supply its exact UTF-8 bytes on stdin. `session show` returns the source database SHA-256 and all stored session fields, including original timestamps, status, metadata and extra columns. SQLite text stays text, including serialized JSON. Blobs and invalid UTF-8 text use a tagged base64 value. SQLite REAL values use `sqlite_real_bits` with 16 hexadecimal digits to preserve the IEEE 754 representation. A session must have a nonempty UTF-8 text ID and its encoded record must fit within 1 MiB.

The importer commits each batch together with its last source ID and count. If the process stops after creating the destination, rerun it with the same source and destination.

```sh
"$TB" migration import-sessions "/path/to/memory.db" --into "/path/to/new-engagement" --resume
```

If the destination was never created, rerun the first command. Resume accepts the byte-identical source or a byte-identical copy. The final JSON receipt reports how many sessions were already committed, newly written and verified. Before success, the importer reopens Helix read-only, compares every stored record and its engagement link with the source snapshot, and hashes the original file again.

To roll back, continue using the original legacy database. The import lives in its own engagement directory, which you can set aside as a unit. A hard kill can also leave a private `.tinybrain-inspect-*` snapshot in the OS temporary directory. Continue with the same source and destination to import memory entries. Follow the relationship import below to preserve links between entries. See the source-attributed values returned by the entry and relationship commands below. [Issue #3](https://github.com/rainmana/tinybrain/issues/3)

## Import legacy memory entries

After importing v3 SQLite or v2 PocketBase sessions, run the following commands with the same database bytes and engagement. A session import created with the published v4.0.0-alpha.1 works as the destination.

```sh
"$TB" migration import-entries "/path/to/memory.db" --into "/path/to/new-engagement"
"$TB" --data-dir "/path/to/new-engagement" memory-entry show "original-entry-id"
```

Each memory entry retains its original fields, timestamps, extra columns and SQLite value types using the same encoding as sessions. The importer links it to the owning session and computes SHA-256 over the original content bytes. A lookup verifies the digest and the link before returning the fields. Omit the ID to supply its exact UTF-8 bytes on stdin. The encoded record limit is 1 MiB. Run `migration inspect` to find orphan counts. Entries with missing sessions, invalid IDs or unsupported record sizes cause the import to stop before adding entries.

Rerun the same `import-entries` command after interruption. Each batch commits its entries, owning links and checkpoint together. Before reporting success, the importer reopens Helix read-only, compares every row and link against the source, and rechecks the source file digest. The receipt shows the previously committed, newly imported and verified counts. The legacy database remains available for rollback.

### PocketBase file attachments

For a closed PocketBase 0.22 installation the importer reads the local `storage` directory beside `data.db`. Supply `--storage` when the storage tree resides elsewhere. Preserve the database and storage tree together for retries.

```sh
"$TB" migration import-entries "/archive/pb_data/data.db" --storage "/archive/pb_data/storage" --into "$D"
"$TB" --data-dir "$D" memory-entry show "original-entry-id"
"$TB" --data-dir "$D" memory-entry get-file "original-entry-id" "file-field" "stored-filename" > original.bin
```

Use the field and filename reported in `attachments`. Each reference includes its field, stored filename, original byte length and SHA-256. Multiple files keep their order within each field. When the local store has a `.attrs` sidecar, `storage_attrs_base64` contains its exact bytes, including any original upload filename. File bytes stream to the engagement's private `artifacts` directory. References to identical content share one copy. The per-entry file manifest limit is 1 MiB and each attributes sidecar can contain up to 64 KiB.

The importer resolves file references from the collection schema, rejects links and reparse points in the storage tree, and verifies the source files before reporting success. A retry requires the same source database, file contents and sidecars. If interrupted while copying files, rerun the import before backing up. The receipt counts individual file references. This command covers files referenced by memory entries. Other collections, unreferenced files, thumbnails and remote object stores are outside its scope.

## Verify an imported attachment

Verify a file by the original entry ID, field and filename from `memory-entry show`. For example, with an engagement path in `D` and the recorded values in the three named variables, run:

```sh
"$TB" --data-dir "$D" memory-entry verify-file "$ENTRY_ID" "$FIELD" "$FILENAME"
```

The `tinybrain.attachment-verification.v1` receipt includes the engagement UUID, memory-entry ID, field, original filename, source database SHA-256, byte length and SHA-256 recomputed from the stored bytes. The command runs locally and emits metadata only after successful verification. An absent reference, unreadable file or digest mismatch fails the command. Use `get-file` for the original bytes, including after a portable restore. This path covers imported PocketBase memory-entry attachments. New observations still use the 1 MiB inline store.

## Import relationships between legacy entries

After importing sessions and entries, use the **same database bytes and engagement**. This step works with both v3 SQLite and the supported v2 PocketBase layout. A completed PocketBase entry import already contains what this step needs from local file storage.

```sh
"$TB" migration import-relationships "/path/to/legacy.db" --into "$D"
"$TB" --data-dir "$D" relationship show "original-relationship-id"
```

Each relationship keeps its original ID and fields, including its type, strength, description, timestamps and extra columns. The Helix graph connects the source entry to the relationship record and the relationship record to the target entry. This preserves direction for self-links, reverse links and multiple links between the same entries. Each endpoint in a lookup shows its original entry ID and owning session ID. You can also pass the exact relationship ID on stdin.

When a referenced entry is missing from the source, the relationship retains that ID, returns a null session for that endpoint, and lists its role in `missing_endpoints`. The receipt counts fully resolved relationships, cross-session links, relationships with missing endpoints, and missing sources and targets separately. Cross-session links count toward the resolved total. A relationship with two absent endpoints counts once as a relationship and once in each missing-endpoint count.

Rerun the same command after interruption. A batch commits the relationship records, their graph links and the checkpoint together. Before extending a partial import, the importer verifies every previously committed relationship against the source. Before returning a successful receipt, it checks the original fields, directed links, session ownership, engagement and source digest. The original database remains available for rollback.

## Import legacy context snapshots

Start with a completed session import and the same closed source database. You can also use an engagement restored from that import’s backup. Each snapshot links directly to its owning session, so this command can run before importing memory entries.

```sh
"$TB" migration import-context-snapshots "$SOURCE" --into "$D"
"$TB" --data-dir "$D" context-snapshot show "original-snapshot-id"
```

`context-snapshot show` returns the snapshot ID, owning session ID, engagement ID, source database SHA-256 and original columns in `legacy_fields`. The v3 layout includes the stored memory summary and `created_at`. PocketBase 0.22 includes `created` and `updated`. The importer preserves the SQLite representation of `context_data`, including whitespace in JSON text. Extra stored columns use the same lossless encoding as session fields. To look up an ID containing a NUL, omit the argument and send its exact UTF-8 bytes on stdin.

The importer checks that every snapshot has a matching source session and fits the 1 MiB encoded-record limit before writing. Rerun the same command after an interruption. The receipt reports `already_committed`, `new_snapshots` and `verified_snapshots`. Verification checks each stored row and its links to the session and engagement. A backup of the completed engagement includes the snapshots and can be read with this build after restore.

If the PocketBase collection declares custom file fields, the receipt lists their names in `file_reference_only_fields`. The stored filenames survive migration. Keep the original database and storage tree to recover those files or roll back to the legacy installation.

## Import legacy task progress

Use the same closed v3 SQLite or v2 PocketBase 0.22 database that supplied the engagement’s sessions. The session import must be complete. You can import tasks before memory entries or context snapshots.

```sh
"$TB" migration import-task-progress "$SOURCE" --into "$D"
"$TB" --data-dir "$D" task-progress show "original-task-id"
```

The read returns `task_progress_id`, `session_id`, `engagement_id`, `source_sha256` and every original column in `legacy_fields`. Look up tasks by ID even when two sessions used the same task name. Omit the ID argument to supply its exact UTF-8 bytes on stdin. SQLite start and completion times can be null. PocketBase uses its own status strings and can store fractional percentages. The importer preserves their stored representations, including extra columns, using the encoding described under session import.

After an interruption, rerun the same import. The receipt reports `already_committed`, `new_tasks` and `verified_tasks`. Each verified task has its original session link. A missing source session or a record over the 1 MiB encoded limit stops the import before any tasks are written. A backup taken after import includes the task records. Keep the original database and PocketBase storage tree for rollback and for any custom task file fields listed in `file_reference_only_fields`, which retain the stored filenames.

## Read assessments from a legacy record

`memory-entry show ID` and `relationship show ID` return a `source_assessments` object. For entries, `values` contains the stored `priority` and `confidence`. For relationships it contains `strength`. Each field name is its original column name. The `attribution` object identifies the source database by SHA-256, the table and the original record ID. Its `kind` is `source_record`. Neither supported layout records the person who assigned these values. An entry’s `source` column describes the origin of its information and remains in `legacy_fields`.

Zero is retained and SQL NULL is omitted. Finite SQLite REALs are displayed as JSON numbers. The original bit representation remains in `legacy_fields`. Non-finite REALs and binary values keep their tagged encoding. These reads also work on existing alpha.2 imports and restored backups. They require only the engagement directory.

## Backup and restore

```sh
"$TB" --data-dir "$D" backup --into "$PWD/assessment-backup"
"$TB" verify-backup "$PWD/assessment-backup"
"$TB" --data-dir "$PWD/assessment-restored" restore --from "$PWD/assessment-backup"
"$TB" --data-dir "$PWD/assessment-restored" observation get sample-1
```

Backup holds an exclusive Tinybrain lock and copies the closed engine tree into a new private directory. Its manifest records the engagement UUID and SHA-256 of every engine file. Backups containing imported attachment bytes use the v2 backup format and also check the content-addressed file set against the Helix import checkpoint. Use this build or a compatible newer build to restore them. Native originals use the v3 backup format. Engagements with neither type of external file continue to produce v1 backups. Verification hashes the file set without opening the archived engine. Restore verifies the copied files and opens the staged copy to check its identity and schema before publishing at a new path. The manifest provides integrity checking relative to a trusted copy and contains no signature. The backup is plaintext. Current limits are 50,000 files, 50,000 directories and a 16 MiB manifest. Use separate backup destinations and keep them on protected storage.

Backup and restore each use four workers to sync copied files to storage. Each worker can hold one additional queued file. The main thread opens the files and computes their hashes. It waits for all workers before verifying the staged copy. A copy, sync or verification failure prevents publication. This does not change which files are copied or when the engine may reclaim old ones.

## Measure backup storage and try compression

Use `verify-backup PATH --storage` to report storage use for a verified backup, including one made by [Beta 2](https://github.com/rainmana/tinybrain/releases/tag/v4.0.0-beta.2).

```sh
"$TB" verify-backup "$PWD/assessment-backup" --storage
```

The command returns a `storage` field only after verifying the backup. Each component reports `files` and logical `bytes` from the same pass that checks the hashes. `payload_bytes` covers the files in the manifest. `manifest_bytes` counts the backup manifest itself. `total_bytes` adds both, excluding filesystem allocation overhead. `remaining_files` and `remaining_manifest_bytes` show headroom against the 50,000-file and 16 MiB manifest limits. These values describe the verified snapshot. They cannot predict whether the next backup will fit.

The engine groups are `compacted` (table files), `wal` (write-ahead log), `manifest` (engine metadata), `compactions` (compaction state), `fts` (search) and `other_engine`. Native files appear under `originals` and legacy attachments under `imported_artifacts`. Only groups present in the backup appear. **Never delete files based on these totals.** The engine can still need tables for current data, snapshots or recovery.

**This development build uses Zstandard by default.** The published Beta 8 binary defaults to uncompressed writes. Both accept `TINYBRAIN_SST_COMPRESSION=zstd` or `TINYBRAIN_SST_COMPRESSION=none`. An unset variable selects the executable’s default.

The setting applies to new engine tables, including compaction output, and write-ahead logs. Each file records its own encoding. Opening an old notebook leaves its files alone. Compaction can rewrite older data in the current encoding. Changing the setting back affects future writes only. Native originals and imported attachments remain byte-for-byte copies. Compression provides no encryption and leaves backup limits and cleanup schedules unchanged.

Reading a compressed block requires decompressing the entire block. Large index scans can use more memory or take longer, particularly with concurrent readers. [Measure a disposable copy](#measure-a-local-notebook) first. To keep writing uncompressed tables on Linux or macOS, set the variable on each command or in the environment of the MCP server.

```sh
printf 'Observed quartz again.\n' | TINYBRAIN_SST_COMPRESSION=none "$TB" \
  --data-dir "$PWD/assessment-restored" observation put sample-3 --source 'Field notes'
TINYBRAIN_SST_COMPRESSION=none "$TB" --data-dir "$PWD/assessment-restored" mcp --allow-write
```

In PowerShell, use `$env:TINYBRAIN_SST_COMPRESSION = 'none'` in the session that launches the process. Use `Remove-Item Env:TINYBRAIN_SST_COMPRESSION` to clear it. Restart an existing MCP server after changing its environment.

## Rehearse the Beta 8 upgrade

Use a [verified Beta 8 ZIP](https://github.com/rainmana/tinybrain/releases/tag/v4.0.0-beta.8) and the candidate for the same platform. This Linux x64 example runs with Python 3.11+ and libseccomp from the matching source checkout’s `v4/` directory after [building the candidate](#build).

```sh
TARGET=x86_64-unknown-linux-gnu
python3 ../docs/v4/tools/deny_network.py python3 scripts/rehearse-compression.py \
  "$TARGET" --binary target/release/tinybrain --beta8 "$HOME/beta8/tinybrain-$TARGET.zip" \
  --receipt beta8-upgrade.json
```

Choose an unused receipt path. To test a package, replace `--binary target/release/tinybrain` with the candidate ZIP path. On Windows and macOS, run the script directly with Python and your native target.

Beta 8 backs up a disposable notebook. The candidate restores it and adds two repetitive 256 KiB observations, first with the environment variable unset and then with `none`. The rehearsal checks the size of all tables and logs after the first write and locates the second original in an uncompressed file. Both versions restore the mixed backup separately and check every original, search result and file hash. Beta 8 also restores the untouched initial backup. For your own notebook, follow the [working copy and rollback guide](RELEASE.md#upgrade-from-beta8).

## Rehearse the Beta 7 upgrade

To [upgrade your notebook](RELEASE.md#upgrade-from-beta7), work on a restored copy. To try it with disposable data first, download the [Beta 7 ZIP](https://github.com/rainmana/tinybrain/releases/tag/v4.0.0-beta.7) for your platform and verify it against the release checksums. From this checkout's `v4/` directory, run the following with Python 3.11+ on Linux x64 with libseccomp.

```sh
TARGET=x86_64-unknown-linux-gnu
python3 ../docs/v4/tools/deny_network.py python3 scripts/rehearse-handoff.py \
  "$TARGET" --binary target/release/tinybrain --beta7 "$HOME/beta7/tinybrain-$TARGET.zip"
python3 ../docs/v4/tools/deny_network.py python3 scripts/rehearse-search-upgrade.py \
  "$TARGET" --binary target/release/tinybrain --beta7 "$HOME/beta7/tinybrain-$TARGET.zip"
```

To test a package, replace `--binary target/release/tinybrain` in each command with the path to the candidate ZIP. To save the two results, add `--receipt beta7-upgrade.json` to the handoff command and `--receipt search-upgrade.json` to the search command. Choose unused paths. On macOS or Windows run each Python script directly with the corresponding target. The handoff rehearsal uses the old executable to save a checkpoint, rechecks the exact capture and retry with this build, and restores the original backup with Beta 7. Each native job also exercises client changes and missing or altered originals.

The [search rehearsal](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/scripts/rehearse-search-upgrade.py) opens the original Beta 7 index read-only and compares five queries through both the CLI and MCP. It restores a working copy, adds another document, restarts the readers and restores a second backup. It checks the original bytes, matching records and a separate rollback with Beta 7. The [Linux result](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/evidence/linux-search-upgrade.json) identifies both builds and the script. With your own notebook, check a familiar search and the original bytes before adding new work.

## Rehearse the Beta 6 upgrade

For your own notebook, [upgrade a working copy](RELEASE.md#upgrade-from-beta6).
For a disposable rehearsal, use the [Beta 6 ZIP](https://github.com/rainmana/tinybrain/releases/tag/v4.0.0-beta.6)
for your target and a candidate build for the same platform. Verify the
download against its release’s `SHA256SUMS`. This Linux x64 example
uses Python 3.11+ and libseccomp. Run it from the candidate checkout’s
`v4/` directory after [building the release executable](#build).

```sh
TARGET=x86_64-unknown-linux-gnu
python3 ../docs/v4/tools/deny_network.py python3 scripts/rehearse-reassessment.py \
  "$TARGET" --binary target/release/tinybrain --beta6 "$HOME/beta6/tinybrain-$TARGET.zip"
```

For a packaged candidate, verify its ZIP separately. Replace `--binary target/release/tinybrain`
with the path to the candidate ZIP and keep the `--beta6` argument. Add
`--receipt beta6-upgrade.json` with an unused path for the release
assembly check. On macOS or Windows, run the script directly with Python
and your target and paths.

The rehearsal checks the published ZIP, creates a disposable Beta 6 queue,
restores it with the candidate and compares the complete page.
It verifies exports, records outcomes and compares CLI and MCP history
after restore. It also tests closure and deletion on a disposable copy.
Finally it restores the original backup with Beta 6 and checks the original
queue and file hashes.

## Rehearse the Beta 5 upgrade

For your notebook, use the [working copy procedure](RELEASE.md#upgrade-from-beta5).
For a disposable test, use the [published Beta 5 ZIP](https://github.com/rainmana/tinybrain/releases/tag/v4.0.0-beta.5)
and the candidate ZIP for the same target. Check each ZIP against its build’s
`SHA256SUMS`.
Keep them in separate directories. From the candidate checkout’s `v4/`
directory on Linux x64 with Python 3.11+ and libseccomp, run

```sh
TARGET=x86_64-unknown-linux-gnu
python3 ../docs/v4/tools/deny_network.py python3 scripts/rehearse-inbox-links.py \
  "$TARGET" "$HOME/candidate/tinybrain-$TARGET.zip" \
  --beta5 "$HOME/beta5/tinybrain-$TARGET.zip" --receipt beta5-upgrade.json
```

On macOS or Windows, use your native target and run the script directly
with Python 3.11+. Choose an unused receipt path. The script creates a
review in Beta 5 and restores a working copy. It checks all three kinds
of research citations, edits the live records and verifies the historical
results after another restore. It tests rollback with the original ZIP
and backup. Only the packaged run produces a receipt suitable for
release assembly. To test only the current binary, use
`python3 scripts/rehearse-inbox-links.py --binary /path/to/tinybrain`.

## Rehearse the Beta 4 upgrade

For your own notebook, follow the [upgrade and rollback guide](RELEASE.md#upgrade-from-beta4). To practice on disposable data, download the [Beta 4 ZIP](https://github.com/rainmana/tinybrain/releases/tag/v4.0.0-beta.4) and use a candidate ZIP for the same target. Verify both against their respective `SHA256SUMS` and keep them in separate directories. Run this Linux x64 example from the candidate checkout’s `v4/` directory with Python 3.11+ and libseccomp.

```sh
TARGET=x86_64-unknown-linux-gnu
python3 ../docs/v4/tools/deny_network.py python3 scripts/rehearse-across.py \
  "$TARGET" "$HOME/candidate/tinybrain-$TARGET.zip" \
  --beta4 "$HOME/beta4/tinybrain-$TARGET.zip" --receipt beta4-upgrade.json
```

On macOS or Windows, run `scripts/rehearse-across.py` directly with Python and your native target. Supply the candidate ZIP first, then the older ZIP with `--beta4`. Choose an unused receipt path.

For a local build, replace the candidate ZIP argument with `--binary /absolute/path/to/tinybrain` and keep the target and Beta 4 ZIP. Only the packaged run records a candidate ZIP digest.

The script creates and backs up a Beta 4 notebook with synthetic datasets. The candidate restores a separate copy, reproduces the original control lookup, searches six formats and traces a mapping into NIST CSF. The CLI and read-only MCP server replay queries after a second restore. Finally, Beta 4 restores its original backup separately and verifies the same control lookup.

## Rehearse the Beta 3 upgrade

For your own notebook, follow the [upgrade and rollback guide](RELEASE.md#upgrade-from-beta3). To try the process on disposable data, download the [published Beta 3 ZIP](https://github.com/rainmana/tinybrain/releases/tag/v4.0.0-beta.3) and use a trusted candidate ZIP for the same platform. Keep them in separate directories. Run this Linux x64 example from the matching checkout’s `v4/` directory with Python 3.11+ and libseccomp.

```sh
TARGET=x86_64-unknown-linux-gnu
python3 ../docs/v4/tools/deny_network.py python3 scripts/test-beta3-upgrade.py \
  "$TARGET" "$HOME/beta3/tinybrain-$TARGET.zip" "$HOME/candidate/tinybrain-$TARGET.zip" \
  --receipt beta3-upgrade.json
```

On macOS or Windows, run `scripts/test-beta3-upgrade.py` directly with Python and the native target. To test a local build, replace the second ZIP with the executable and add `--built-binary`. Release assembly requires a receipt from the packaged executable.

The script verifies the Beta 3 ZIP against its pinned checksum and creates a notebook with a pinned report, a frozen task revision, original files and a batch of observations. With the original offline, the candidate restores the backup, checks those records and imports a three-record KEV sample into the working copy. It creates and restores a second backup, compares CLI and read-only MCP results and checks the original KEV bytes. Finally, Beta 3 restores the untouched first backup into a separate directory for rollback.

## Rehearse the Beta 2 upgrade

For your own notebook, follow the [upgrade and rollback guide](RELEASE.md#upgrade-from-beta2). For a disposable test, download the [published Beta 2 ZIP](https://github.com/rainmana/tinybrain/releases/tag/v4.0.0-beta.2) and the candidate ZIP for the same platform. Keep them in separate directories. Run this Linux x64 example from `v4/` with Python 3.11+ and libseccomp.

```sh
TARGET=x86_64-unknown-linux-gnu
python3 ../docs/v4/tools/deny_network.py python3 scripts/test-beta2-storage.py \
  "$TARGET" "$HOME/beta2/tinybrain-$TARGET.zip" "$HOME/candidate/tinybrain-$TARGET.zip" \
  --receipt beta2-upgrade.json
```

On macOS or Windows, run `scripts/test-beta2-storage.py` directly with Python and use the native target. For a local build, replace the second ZIP with the executable and add `--built-binary`. Release assembly requires a run against the packaged binary.

The test checks the Beta 2 ZIP against its pinned checksum. Beta 2 creates a notebook with a frozen task revision, annotations, original files and a report pinned to a template. With the source offline, the candidate verifies and restores the backup and reproduces the report JSON and text. The test checks every restored file hash before and after reading, writes a new observation with compression enabled and reads it alongside the original. Beta 2 then restores the unchanged backup to a separate directory. A second exercise checks both versions against a mix of compressed and uncompressed tables.

## Rehearse the Beta 1 upgrade

For your own notebook, use the [upgrade and rollback instructions](RELEASE.md#upgrade-from-beta1). For a disposable test, use Python 3.11+ in the repository's `v4/` directory and download the [published Beta 1 ZIP](https://github.com/rainmana/tinybrain/releases/tag/v4.0.0-beta.1) and the matching candidate ZIP for the current checkout. Keep the ZIPs in separate directories. This example uses Linux x64 with libseccomp installed.

```sh
TARGET=x86_64-unknown-linux-gnu
python3 ../docs/v4/tools/deny_network.py python3 scripts/test-beta1-upgrade.py \
  "$TARGET" "$HOME/beta1/tinybrain-$TARGET.zip" "$HOME/candidate/tinybrain-$TARGET.zip" \
  --receipt beta1-upgrade.json
```

On macOS or Windows use your native target and invoke `scripts/test-beta1-upgrade.py` directly with Python. The Linux launcher denies Internet sockets. For a local source build, replace the second ZIP with your executable and add `--built-binary`. Only a ZIP run can supply the receipt for release assembly.

The test accepts no engagement path. It uses temporary directories and checks the Beta 1 ZIP against the pinned manifest before execution. It creates two notebooks, one with three imported PocketBase attachments. It checks both the live data and the restored backups after the original source has been moved offline. The candidate advances a task while an older snapshot stays frozen. The test compares original bytes, annotations and task history, writes a native original and compares report JSON and text across a v3 restore. Finally it uses Beta 1 to reopen the pre-upgrade state and checks every file of the rollback backup for changes.

## Rehearse an interrupted migration

From `v4/`, use Python 3.11+ with the published alpha.4 ZIP and a candidate ZIP built for your machine. The script creates disposable copies of the historical SQLite and PocketBase fixtures in a temporary directory. It takes no production database path. This example uses a provisioned Linux x64 machine with libseccomp and both ZIPs already downloaded.

```sh
python3 ../docs/v4/tools/deny_network.py python3 scripts/rehearse-recovery.py x86_64-unknown-linux-gnu \
  /path/to/alpha4/tinybrain-x86_64-unknown-linux-gnu.zip /path/to/candidate/tinybrain-x86_64-unknown-linux-gnu.zip \
  --receipt recovery.json
```

To reproduce the local Linux receipt from a checkout, supply `--built-binary` and pass the release executable from `cargo build --release --locked` in the candidate ZIP position. Pass `--receipt evidence/linux-recovery-rehearsal.json` when refreshing committed evidence. Both modes verify the published baseline and include both executable digests in the result.

The historical writers supplied the base databases. The rehearsal adds 1,000 review tasks and an unknown binary column to each copy. It preserves two sessions in each layout, original entries and snapshots, relationship directions, missing endpoints where present and three PocketBase attachment references. It adds one v3 notification as an example of data outside the five supported importers. For this rehearsal the published alpha.4 writer is terminated during task import. The candidate resumes, repeats the import, verifies a full backup, and compares live and restored public reads to an independently read SQLite inventory. The original database and storage are moved away before comparison, and the live notebook is moved away before restore. The receipt records executable and source hashes, checkpoint counts, file totals and backup format.

For a real migration, retain the closed source database and complete uploads directory. If any count, field or hash differs, preserve the receipt and continue using that original with its historical version. Restore v4 backups only into a fresh directory. Unsupported tables and attachments in other collections still require the historical originals. The rehearsal covers controlled data on the two supported layouts. User-specific schemas, multi-user access and security knowledge parity have separate acceptance gates.

## Measure a local notebook

This optional Linux exercise uses disposable synthetic records. It takes a trusted executable and creates its own temporary directories. Verify the ZIP first. Run on an idle machine from the repository's `v4/` directory with Python 3.11+ and libseccomp. Set `TB` to the extracted binary's absolute path.

```sh
python3 ../docs/v4/tools/deny_network.py python3 scripts/benchmark-notebook.py "$TB" \
  --records 1000 --reads 100 > notebook-results.json
```

The exercise defaults to uncompressed writes, overriding the inherited compression setting. For a matched build, repeat with `--sst-compression zstd` and compare `backup_inventory[].storage`, request timings and `peak_child_rss_kib` with the default run. Use the same corpus and batch size. Separate builds can differ in more than their encoding.

By default the CLI and MCP versions must match this checkout. For Beta 2, pass `--expected-version 4.0.0-beta.2` and leave compression disabled. For the published Beta 1 executable, use `--expected-version 4.0.0-beta.1`. Keep the ZIP's `build.json` and `sbom.cdx.json` with the measurements. The results include the CPU, kernel, resource limits where available and executable hash. Treat them as local diagnostics.

To measure batching, rerun with `--batch-size 32` and a different output file. The default (`1`) uses `store_observation`. Larger sizes use `store_observations`, including the final partial batch. Compare `corpus_sha256`, `store_elapsed_ns`, `backup_inventory` and the restored read and search timings. Each `operations.store` sample measures **one request**. For total ingestion throughput, divide `records` by `store_elapsed_ns` in seconds.

To pace the input at two records per second, add `--records-per-second 2` to both runs. The client allows time to fill each batch, including the first one, and sends only one request at a time. A slow response can lower the achieved rate. The client never speeds up to catch up. `store_request_offsets_ns` records actual send offsets from the start of ingestion. Total elapsed time includes pacing and receipt checks. Per-request timings exclude pacing.

Add `--retries` to measure identical submissions to the last restored notebook after the read tests. The benchmark retries one warmup and the same sampled IDs, checks for `created: false` and verifies that the counts and identity are unchanged. Compare `operations.retry` with another run on the same host. For Beta 1, use the default batch size. This measures already committed retries. It does not simulate an interrupted request.

One MCP client writes distinct 256-byte observations in order. Each receipt must match the original digest. Three CLI backup and restore pairs use fresh paths. The client checks the last restored copy with the live notebook moved offline. Five `doctor` samples include fresh process startup and opening the database. A read-only MCP session warms up once per operation, then checks exact bytes and a unique full-text hit for each selected record across the insertion order.

Times include local transport and response decoding. The JSON retains raw nanoseconds and nearest-rank p50, p95 and p99 for operations with at least 100 samples. Each file size total counts logical bytes. Peak RSS is the largest child high-water mark on Linux. The test leaves OS caches intact and stops on any failed check. It sets no release thresholds. Larger corpora, multiple clients, graph and vector queries and power-loss behavior require separate tests.

Check `backup_inventory` for the number of files copied and the size of each backup manifest. Compare these with the current limits of 50,000 files and 16 MiB per manifest. A burst of writes can leave more recent engine files on disk than the same writes spread over a longer time. This can increase read, backup and restore costs even when write latency improves. A closed notebook has no background process to reclaim space. Later writes can allow the engine to clean up older files, but there is no guaranteed cleanup schedule. Compare results on the same host with the same input and record how quickly writes arrived. Never remove individual engine files to shrink a notebook.

### Measure backup headroom during ingestion

For repeated MCP observation writes, one server can defer up to three background cleanup scans. The next writer starts cleanup after two seconds since the last scheduled pass or after a writer error. Older files can stay in a backup longer. Each write still takes the lock and closes its writer before success. [Compare sustained writes on copies of the same notebook](https://github.com/rainmana/tinybrain/blob/main/docs/v4/RELEASE_READINESS.md#compare-sustained-writes-after-compaction-restarts).

For a large run, [grow one synthetic notebook to 100,000 observations](https://github.com/rainmana/tinybrain/blob/main/docs/v4/RELEASE_READINESS.md#measure-a-growing-notebook-at-100000-records). The driver records backup headroom and table turnover at five milestones and verifies every original after the final restore. A separate [boundary exercise](https://github.com/rainmana/tinybrain/blob/main/docs/v4/RELEASE_READINESS.md#exercise-exact-backup-limits) checks the exact file and manifest limits. Both exercises require the matching source checkout on Linux.

Use [the ingestion rehearsal](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/scripts/rehearse-ingestion.py) to see how much room remains under the backup limits while a notebook grows. It runs one MCP writer against a disposable notebook, pauses between batches for each backup and moves the source offline before restoring. Each native build runs a short check at 65 and 131 records, including partial batches. The workflow saves a `paced-ingestion-<target>` JSON artifact separately from the product ZIP.

For a longer run, use Python 3.11+, a trusted candidate ZIP built from this checkout and the published Beta 2 ZIP for the same target. Build the [manifest reader](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/examples/active_tables.rs) from `v4/` after [preparing the engine sources](#build). This Linux x64 example needs libseccomp. Allow space for all snapshots, the original notebook and one restored copy.

```sh
target=x86_64-unknown-linux-gnu
cargo build --locked --release --target "$target" --example active_tables
python3 ../docs/v4/tools/deny_network.py python3 scripts/rehearse-ingestion.py \
  "$target" "/path/to/beta2/tinybrain-$target.zip" "/path/to/candidate/tinybrain-$target.zip" \
  "target/$target/release/examples/active_tables" --batch-size 16 --records-per-second 16 \
  --milestones 4800 9600 14400 19200 > ingestion-16.json
```

Repeat with `--records-per-second 8` and another output path. The rate limits the number of records, including the first batch. A slow reply delays the next request without triggering catch-up batches. The writer uses uncompressed tables and the same 256-byte originals for both runs. For the achieved rate, use `writes.records * 1_000_000_000 / writes.elapsed_ns` for each interval. This includes pacing and response time. The write and read request percentiles exclude pacing. Backup and restore times include starting the CLI.

Each snapshot records `remaining_files` and `remaining_manifest_bytes` from `verify-backup --storage`. The [manifest reader](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/examples/active_tables.rs) decodes the latest engine manifest and the distinct manifests its checkpoints reference. It counts each physical table once across level zero, compacted runs and all segments.

| Field | What the backup contains |
| --- | --- |
| `active` | Tables the newest manifest uses directly. |
| `checkpoint_only` | Additional tables referenced by checkpoints in that manifest. |
| `other` | Remaining table files. Age limits and unfinished work can still protect these. |

Never remove individual engine files. `added` and `disappeared` compare names between snapshots and cannot capture every change in between.

The test reads back every restored original in groups of up to 32 and checks the source, length, digest and exact bytes. The candidate must leave all restored files unchanged. Beta 2 verifies every backup and restores the final one. It may add reader manifests but must preserve all original files. [Linux x64 results at both rates](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/docs/v4/IMPLEMENTATION_LEDGER.md#paced-ingestion-and-backup-headroom)

### Compare individual and batched reads

Use the same Linux prerequisites as the notebook exercise and a trusted executable matching this checkout. The comparison creates a disposable notebook, backs it up, takes the source offline and restores two copies. One MCP client reads each original individually. Another reads the same IDs from the other copy in groups. Both verify source, owner, ID, size, digest, bytes and ordering.

```sh
python3 ../docs/v4/tools/deny_network.py python3 scripts/benchmark-reads.py "$TB" \
  --records 320 --batch-size 32 > read-results.json
```

Expect `files_unchanged` to be `true` for both runs. The script compares every file path and SHA-256 before MCP startup and after shutdown. It also counts `added_manifests`, `added_bytes` and `removed_manifests` during requests after startup. Each should be zero. `request_total_ns` sums the client call times, excluding fixture setup and checking the replies. Individual reads run first, so cache warmth and host load can affect timings. No timing threshold determines success.

### Rehearse an interrupted writer

Use a trusted Linux executable that matches this checkout. The rehearsal creates a temporary notebook and kills only its own child writers. Allow several minutes per run. It never accepts an engagement path.

```sh
python3 ../docs/v4/tools/deny_network.py python3 scripts/rehearse-compaction.py "$TB" \
  --sst-compression zstd --stops 12 > compaction-results.json
```

Repeat with `--sst-compression none` for a baseline. The script watches for two new table filenames during one write. That signal approximates compaction activity and cannot identify a precise commit boundary. If the process exits too quickly to catch enough stops, the exercise fails without issuing a report. Each trial records whether a reply arrived, whether an identical retry created the record, and the time in nanoseconds for that retry and a fresh write. It then restores a verified backup with the original notebook taken offline for the final byte comparisons.

For a separate run, add `--inspect-before-retry`. The script runs `doctor` and retrieves the interrupted original if visible. It checks every file path and SHA-256 before and after inspection, then confirms that retrying a visible original creates no duplicate. Compare `visible_before_retry` with `retry_created`. Inspection takes time (`inspection_ns`), so use the default mode to measure immediate retries.

To compare recovery with Beta 2, download the [Linux x64 archive](https://github.com/rainmana/tinybrain/releases/download/v4.0.0-beta.2/tinybrain-x86_64-unknown-linux-gnu.zip) or the [Linux ARM64 archive](https://github.com/rainmana/tinybrain/releases/download/v4.0.0-beta.2/tinybrain-aarch64-unknown-linux-gnu.zip) for your machine. Save it in this directory.

```sh
python3 ../docs/v4/tools/deny_network.py python3 scripts/rehearse-compaction.py "$TB" \
  --beta2-zip "./tinybrain-$(uname -m)-unknown-linux-gnu.zip" --stops 3 > upgrade-recovery.json
```

The script verifies the archive against the pinned checksums before running Beta 2. It stops a Beta 2 writer, copies the closed notebook and compares every file hash. Both binaries retry the same operation on separate copies in parallel. Each then adds the same eight originals. A blocked compaction can delay a later write even if the first succeeds quickly. Compare `following_writes_ns` with `beta2.following_writes_ns` for all eight writes in each trial. Allow several minutes for this check. Both binaries must restore the candidate’s backup and reproduce every original. The compression flag only affects the candidate.

### Resume an interrupted write

Compaction combines smaller tables into larger ones. After a process stops during compaction, Beta 2 can wait about 30 seconds for the previous worker’s lease to expire. Since Beta 3, the next local writer can return that job to the queue when it gets the exclusive notebook lock. A live writer keeps its lock even when a slow disk delays its work. A read or an identical retry can leave the job pending until the next fresh write.

The worker also saves the tables it has finished and reported when the writer closes normally. Previously, a short write could end before the worker recorded any progress. The next writer would then create another copy of the same table. TinyBrain now checks that the job is still valid before reusing the saved tables. A sudden stop can still lose unreported progress. Existing backups and files stay intact.

The local worker aims to finish an output table after about 512 KiB of encoded data blocks. That gives short writes a chance to save part of a large merge. The worker checks the size after adding a block, so individual files can be larger. A writer that stops before finishing a table can still repeat work. Smaller tables can increase the number of files in a backup. Check `remaining_files` with [`verify-backup --storage`](#measure-backup-storage-and-try-compression) before large imports.

If you lose a reply, retry with the same ID, source and exact bytes. If the notebook is busy, wait for the active operation to finish. Keep external database tools away from live notebooks. Never delete engine files to clear a delay. The rehearsal covers process interruption. It does not simulate power loss or filesystem damage.

### Check a write after a query deadline

A write can reach the notebook before HelixDB finishes waiting for confirmation that the data is on disk. If that wait expires, the command can return an error even when the change is visible. Since Beta 3, the CLI and MCP explain what to check for the operation that timed out. These checks also apply to earlier builds that only report `Query execution deadline exceeded`.

An index can also time out during setup. For a new session, task or snapshot, `Index build timed out` means this request stopped before creating the record. A migration may already have completed earlier steps. Check its destination and resume with the original inputs. If initialization fails before publishing the notebook, TinyBrain discards the private stage.

Wait for the operation to finish closing. Keep your originals. A busy response means another operation still owns the notebook lock. The current engine waits up to 30 seconds for durability after a commit, and closing the writer can take longer.

| If you tried to… | Check before retrying |
| --- | --- |
| Save one observation or a batch | Use `observation show ID` to check the source and digest and `observation get ID` to verify the bytes. Check every ID. An exact retry with the same IDs, sources and bytes returns `created: false` for existing records. |
| Update a task over MCP | Call `get_task_progress_history` with the task ID. Follow `next_after` through the revisions and compare the proposed edit with what was recorded. If it already appears, stop. If another edit is needed, review the current state and supply the revision you reviewed as `base_revision`. |
| Create a session, task or snapshot | Look up the record first. If the original request had a request ID, reuse it with exactly the same inputs. A new key can create a second record. |
| Save an artifact or import records | Check the acquisition ID and digest or the destination’s import progress. Keep the original files and resume with the same inputs. |
| Edit a finding or another versioned record | Compare the revision history with the intended change before submitting a further edit. |

For example, an update based on revision 0 times out. If revision 1 contains that edit, resending it without `base_revision` can append a duplicate revision. Sending it with the original `base_revision` of 0 returns a conflict. Seeing the edit after reopening cannot guarantee survival through a power failure. Verify a new backup and restore it to a separate directory.

### Recover from a storage error

The storage driver does not retry a failed local write. A local read can retry twice after a temporary I/O error. These limits apply after the operating system returns an error. A slow disk can still take time to answer.

**A failed write can already be visible.** For example, the filesystem can publish a new table and then fail to sync its directory. A failed request gives you no confirmation that the change will survive a restart.

1. Stop writing. Check free space, permissions and storage health. Preserve independent copies of the original evidence and the last known good backup.
2. After correcting the fault, run `doctor` on the affected notebook. Look up the record and compare it with the original. If you cannot verify the notebook, restore a known good backup into a fresh directory and keep the affected copy.
3. For an immutable observation, resend the exact ID, source and bytes. A matching record returns `created: false`. For a revision or other mutable change, check its history and current revision before deciding whether to resubmit.
4. Make a new backup on healthy storage, verify it and test a restore. Compare the original bytes. Never remove or edit engine files to force a retry.

The [Linux fault test](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/scripts/test-storage-errors.py) runs only on temporary notebooks. It requires `strace` with fault injection and `--kill-on-exit`, plus the Linux offline test prerequisites. Run it from `v4` using a trusted binary built from this checkout.

```sh
python3 ../docs/v4/tools/deny_network.py python3 scripts/test-storage-errors.py "$TB"
```

Add `--deadlines` to include the slower CLI and MCP checks run on both Linux builds. These delay successful write-ahead log directory syncs by 33 seconds each in two independent temporary notebooks. Allow several minutes. The checks cover an identical observation retry, a stale task update and restored revision history.

The test forces a manifest read error, file and directory sync errors and a full-disk error during an MCP write. It checks that the failed operations produce no success receipt, that another request can use the notebook and that retry, backup and restore preserve every original. Actual power loss needs separate testing.

### Race writers and restore a live backup

Each native job runs [four rounds](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/scripts/test-storage-contention.py) in a disposable notebook. Two MCP writers submit identical eight-record batches and competing task edits with the same base revision. One uses uncompressed tables and the other uses Zstandard. Each batch must have one creator. Each edit pair must produce one new revision and one conflict. A third client reads earlier records during the run. Only a busy response is retried.

A backup taken while a batch is submitted may contain all eight new records or none of them. After the last replies, the test kills both writers, takes another backup and moves the original notebook offline. Beta 2 restores both backups. The test checks every original byte, the task revisions and their evidence against the live history. It checks file hashes separately because Beta 2 can add manifests during reads.

To exercise multiple pages of history, run this from `v4/` with Python 3.11+ and two trusted ZIPs for your machine. This Linux x64 example uses the offline launcher and libseccomp. The script checks the Beta 2 ZIP against the pinned SHA-256 sums and accepts no live notebook path.

```sh
target=x86_64-unknown-linux-gnu
python3 ../docs/v4/tools/deny_network.py python3 scripts/test-storage-contention.py "$target" \
  "/path/to/beta2/tinybrain-$target.zip" "/path/to/candidate/tinybrain-$target.zip" --rounds 23
```

Add `--receipt run.json` to save the results to a new file after both restores pass. To test a local build, replace the second ZIP with the executable path and add `--built-binary`. The receipt includes the hashes of the Beta 2 archive, the candidate executable and the test script. It records each backup’s size, payload file count and copies after the first of each byte-identical table. Two files with the same contents can have different references. Leave cleanup to the engine.

`created_batch_ns` and `committed_edit_ns` report the 50th percentile, 95th percentile and longest successful write in nanoseconds. Each sample starts just before the first MCP call and includes any retries for a busy lock. The timing excludes the other writer’s duplicate submission or revision conflict. Compare `zstd_batches` and `zstd_edits` as well. The compression mix depends on which writer wins each race.

Use at least two rounds. Increasing the count adds eight originals and one task revision per round. This exercise checks process interruption after acknowledged writes. Physical power loss requires a separate test.

## Verification and scope

The [handoff rehearsal](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/scripts/rehearse-handoff.py) checks each packaged executable across abrupt restart, read-only MCP, CLI and backup restore. From a checkout in `v4/`, run `python3 scripts/rehearse-handoff.py --binary "$TB"` on synthetic data.

Each native job runs the [research rehearsal](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/scripts/rehearse-research-search.py) on its packaged binary. It compares catalog editions and STIX version history, finds earlier decisions affected by changes, resumes a paused import and verifies restored results over read-only MCP. The Linux receipt checker matches the [recorded result](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/evidence/research/4.0.0-beta.8/search.json) to the release binary and rehearsal script.

All six native jobs [rehearse the Beta 4 upgrade](#rehearse-the-beta-4-upgrade) and check saved searches, subscriptions and inbox reviews against their packaged executables. A retained comparison must survive later refreshes, removal and reuse of the saved query name, and backup and restore. The checks also cover interrupted TAXII transfers, conditional RSS updates, NIST CSF mappings and OWASP Top 10 links to CWE. The [Beta 3 upgrade](#rehearse-the-beta-3-upgrade) also checks that KEV results and earlier evidence survive a backup and restore. These checks exercise controlled inputs. Verify the origin and terms of any files you import separately.

Each native job uses the pinned Beta 2 ZIP to open mixed compressed and uncompressed tables, append a record and restore a new backup. Both executables check original bytes, digests and text search. The backup size tests independently sum the files in all three supported formats and reject corruption and links.

The native batch test checks malformed requests, both size limits, duplicate IDs, a late conflict on source or bytes and a batch mixing new and existing originals. It abruptly stops a write-enabled MCP server after a 32-item, 1 MiB success reply, retries through the CLI, checks the write-ahead log, verifies and restores a backup, then checks every original and the full-text results on the restored copy.

The native acceptance test sends 32 distinct `store_observation` requests to one local MCP process. After the final success reply it kills that process without closing stdin first. A new process retries the last record. The test checks that the write-ahead log stays unchanged across that retry and two conflicts. It backs up the notebook, independently hashes every payload file against the manifest, verifies and restores the backup, moves the live directory aside and checks counts and retry behavior again. It checks all original bytes, digests, identities and full-text hits through a read-only client. This covers process termination **after acknowledgment**. An interrupted in-flight request can have an unknown outcome. Check the original ID before retrying with identical content. Power loss requires separate testing.

In the ZIP, `build.json` records the restored count and elapsed nanoseconds for each write under `acceptance.writer_restart`. In the local Linux receipts the same fields are under `writer_restart`. Checks require all 32 records and timings, `retry_wal_unchanged` and a positive `backup_files_rehashed` count. Wall-clock speed depends on the machine and its workload.

```sh
cargo fetch --locked
./scripts/verify-local --release
```

Run `python3 scripts/check-receipts.py` to check the committed test records against the lockfile, pinned source and acceptance fixture. The runtime verifier needs Python 3, libseccomp and strace. Only the local strace harness allows up to 15 minutes per migration import to accommodate unoptimized graph comparisons. It checks the resolved dependency graph, inspects the actual executable and runs separate CLI/MCP processes with Internet socket creation denied. The raw trace stays in the temporary test directory and is removed on exit. The Linux receipts record aggregate syscall counts and the verifier digest. Tests exercise persistence, provenance, full-text results, retries, conflicts, lock contention, private permissions, engagement identity, backup integrity and restoration. The repository includes the [Beta 8 host receipts and dependency inventory](https://github.com/rainmana/tinybrain/tree/v4.0.0-beta.8/v4/evidence).

The Helix database dependency excludes its upstream query telemetry crate and an unused second S3 client from this build. The patch retains the upstream server's default feature for other consumers. Tinybrain has no setting to enable it. Helix's root Apache-2.0 text is included alongside the patch. Several active Helix crates omit a Cargo license field. Their entries in the inventory point to the repository license. The native ZIPs include the source notices that correspond to the compiler's package inventory. The scope and upstream macOS SDK note are documented in the [release notes](RELEASE.md).

The [RustSec scan](evidence/rustsec.json) covers every locked Rust package. It found no vulnerability or unsoundness matches. Tantivy now uses `lru 0.18.5`, which includes the [cache safety fix](https://rustsec.org/advisories/RUSTSEC-2026-0253.html). RustSec still lists `bincode`, `chrono` and `paste` as unmaintained. [Release notes](RELEASE.md#package-inventory-and-remaining-warnings) explain the affected paths.

To reproduce the scan, install cargo-audit 0.23.0, check out the recorded RustSec advisory database commit and run `python3 scripts/audit-dependencies.py /path/to/advisory-db` from this directory. This offline scan skips registry yank checks. The audit command exits unsuccessfully on a vulnerability or unsoundness warning. CI checks the recorded audit against the lockfile and runs `cargo fmt --check` with the pinned Rust formatter.

This build supports private, local engagement directories under a trusted OS account. Shared multi-user authorization, migration of assessments in other record types, remote artifact storage and automated retention, a persistent writer service, semantic models, the remaining v3 MCP tools and arguments, remote interfaces and additional platforms remain planned. Use the existing v3 binary to access historical data. The architecture and broader contract are in the [phase-zero review](https://github.com/rainmana/tinybrain/blob/32aa9c25b1c31caea52b28ea9dbd214864e98514/docs/v4/README.md).
