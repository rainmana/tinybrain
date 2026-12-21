# Offline reference data

Keep the exact edition you consulted. A report written in March should still
resolve its references after an April update. The [dataset catalog](DATASET_CATALOG.md)
tracks publisher formats, rights and test coverage.

## Choose an import path

| Build | What you can do locally |
| --- | --- |
| [Beta 3](https://github.com/rainmana/tinybrain/releases/tag/v4.0.0-beta.3) | Store a file as an original, verify its digest and recover its bytes. Dataset queries came later. |
| [CISA KEV in #62](https://github.com/rainmana/tinybrain/pull/62) | [Import a KEV JSON snapshot](../../v4/README.md#search-a-local-cisa-kev-snapshot), verify it and search by CVE ID or literal text with the CLI or read-only MCP. |
| [Development source](../../v4/README.md#import-custom-reference-data) | Import [annual NVD files](#import-annual-nvd-feeds), [custom JSON or JSON Lines catalogs](#define-a-local-catalog) and [literal UTF-8 lists](#import-a-literal-text-collection). List, verify and compare snapshots, including KEV, with `datasets`. Search KEV with `kev search` and other catalogs with `datasets search`. |

## Import annual NVD feeds

A new notebook contains no CVE records. Each [NVD CVE JSON 2.0 annual file](https://nvd.nist.gov/vuln/data-feeds)
becomes a separate snapshot. The CLI and MCP work offline. Only the separate
[Python helper](../../v4/scripts/nvd-feed.py) with `--fetch` contacts NIST.
Run these examples from `v4/` with a current source build, Python 3.11 or
later and an initialized notebook. Set `TB` and `D` as in
[Local CLI](../../v4/README.md#local-cli).

### Start with one local year

Put `nvdcve-2.0-2002.meta` and either `nvdcve-2.0-2002.json.gz` or
`nvdcve-2.0-2002.json` in a private directory outside the notebook.
The helper checks the uncompressed size and SHA-256 against META. It
expands gzip if needed and leaves the JSON in that directory. Supplying
both `--binary` and `--data-dir` also imports the verified file.

```sh
FEEDS="$HOME/Downloads/nvd-first"
RECEIPT=$(mktemp "$FEEDS/receipt-2002.XXXXXX")
python3 scripts/nvd-feed.py "$FEEDS" --year 2002 \
  --binary "$TB" --data-dir "$D" > "$RECEIPT"
cat "$RECEIPT"
```

Check for `"complete": true` and keep the receipt. It includes the record
count, the META and JSON digests and the snapshot ID `nvd-YEAR-SHA256`.
The edition is the JSON envelope's timestamp. List the first three
records in ID order, then use `--id` with an ID from the results for
an exact lookup.

```sh
ID=$(python3 -c 'import json, sys; print(json.load(sys.stdin)["feeds"][0]["snapshot_id"])' < "$RECEIPT")
"$TB" --data-dir "$D" datasets verify "$ID"
"$TB" --data-dir "$D" datasets search "$ID" --limit 3
"$TB" --data-dir "$D" datasets list --limit 100
```

The derived view includes the first English description when present,
publication and modification times, status including rejections, attributed
CVSS vectors and scores, and explicit numeric CWE references. Use
`--relation references_cwe --target CWE-20` to filter those links.
Configurations, translations and reference URLs remain in the original
JSON, available through `artifact get "$ID"`. A match alone cannot establish
whether a particular installation is affected.

### Opt in to downloads

Use a fresh destination. This first command checks NIST's META and fetches
one missing year without opening a notebook. The second requests every
annual file from 2002 through the current UTC year and imports each in turn.
Budget disk space for the expanded JSON files, notebook originals and indexes.

```sh
NEXT="$HOME/Downloads/nvd-next"
python3 scripts/nvd-feed.py "$NEXT" --year 2002 --fetch
RECEIPT=$(mktemp "$NEXT/receipt-all.XXXXXX")
python3 scripts/nvd-feed.py "$NEXT" --all --fetch --binary "$TB" --data-dir "$D" > "$RECEIPT"
```

The import receipt totals the records across the requested snapshots,
including any reused editions. Each entry in `feeds` gives the byte size,
record count and snapshot ID for one year. Repeat `--year` to select several
years. Omit `--fetch` to work entirely from local files, including with
`--all`. Downloads use a fixed NIST HTTPS
endpoint and reject redirects. A digest from the same endpoint checks
consistency without independently authenticating the publisher.

The helper stops at the first error and reports `failed_year`. Earlier
completed years stay available. Retry with the same files to reuse completed
imports. If META has changed, fetch into another directory. Changed JSON
gets a new snapshot ID. Compare two editions of the **same year** with
`datasets diff OLD_ID NEW_ID`. There is no automatic polling, TAXII or RSS
client, or incremental merge of NVD recent or modified feeds.

### Resume and verify a feed

For direct CLI imports, use `datasets import-nvd ID --file FILE --source LABEL --sha256 DIGEST`
with the uncompressed JSON and its lowercase SHA-256. Use `--dry-run` to
validate the file before writing. NVD and JSON Lines imports accept up to
4 GiB and 200,000 records per file. Each NVD object can occupy up to 16 MiB
with a derived view up to 64 KiB.

Add `--max-batches 1` to the direct import to pause after one block of up
to 512 records. Check `datasets status ID` for `processed` and `complete`.
After a pause or interruption, `datasets resume ID` continues from the
notebook's verified original once that original is stored. Pending imports
stay out of dataset listings and search until complete. A backup includes
the original and the last committed block. If ingestion stopped before
the original was stored, rerun the import with the same input. If a row
fails validation after acquisition, keep the original as evidence and use
a new ID for the corrected file. Choose `--dry-run` first to catch bad rows
without reserving the ID.

Feed searches check the index against its checkpoint, the file size and
the digest and ID of each record read. An exact ID lookup can skip unrelated
bytes. The CLI and MCP return a `citations` entry per record. Use its
zero-based `offset` and `bytes` length to read the exact range from the
uncompressed original, then compare its SHA-256 to `sha256`. For NVD
the range includes the enclosing `{"cve": ...}` object. For JSON Lines
it includes the line ending if present.

Use `datasets verify ID` to recheck the entire original's SHA-256.
`datasets diff` verifies both originals and compares raw record hashes by ID,
so even a formatting change inside a record can appear as a change.

**Attribution.** TinyBrain derives these views from the National Institute
of Standards and Technology's [National Vulnerability Database](https://doi.org/10.18434/M3436).
NIST does not endorse or certify TinyBrain. Retain the [NVD notices](https://nvd.nist.gov/developers)
and check third-party terms before redistributing content.

### Check a complete import

With the files and receipt from [the download example](#opt-in-to-downloads),
run the [offline rehearsal](../../v4/scripts/rehearse-nvd.py) from `v4/`.

```sh
python3 scripts/rehearse-nvd.py "$NEXT" --binary "$TB" --data-dir "$D" < "$RECEIPT"
```

The [Linux x64 rehearsal](../../v4/evidence/nvd/4.0.0-beta.4.dev.3-release.json)
covered 25 files for 2002–2026, including older CVEs in the 2002 file.
They contained 450,194 records in 3,080,099,054 uncompressed bytes. The
notebook occupied about 3.1 GiB on disk. The check hashes every original
and compares the first ten records per year across the CLI, MCP and
staged JSON, including byte citations, status, CVSS scores and CWE links.
Counts depend on the editions. These files have separate publication times
and do not represent a single point-in-time snapshot of every NVD service.

## Convert OWASP ASVS 5.0.0

Obtain the [English CSV](https://asvs.owasp.org/downloads/) for ASVS 5.0.0.
The offline [Python converter](../../v4/scripts/convert-asvs.py) accepts only
the [pinned release bytes](https://github.com/OWASP/ASVS/blob/c0930bfdda1bfca01b3a4b248667e6a95a8a25ae/5.0/docs_en/OWASP_Application_Security_Verification_Standard_5.0.0_en.csv).
Even a line-ending change fails the digest check. The converter uses the
Python standard library, prints both hashes and refuses to overwrite files.

From `v4/`, set `TB` and `D` as in [Local CLI](../../v4/README.md#local-cli).
Adjust the paths for your download and a new output file outside the repository.
Store the original and derived catalog under separate IDs.

```sh
CSV="$HOME/Downloads/OWASP_Application_Security_Verification_Standard_5.0.0_en.csv"
OUT="$HOME/Downloads/asvs-5-en.json"
python3 scripts/convert-asvs.py "$CSV" "$OUT"
"$TB" --data-dir "$D" artifact put asvs-5-en-csv --file "$CSV" \
  --source 'OWASP ASVS v5.0.0 English CSV' \
  --sha256 98c8fe911b9edb403af8ee05d3ce8201ecac2659e313b053890a62847cdcf680
"$TB" --data-dir "$D" datasets import asvs-5-en --file "$OUT" \
  --source 'Converted from asvs-5-en-csv' \
  --sha256 adf215fcd83afa8de3d08f54d8e12b589a78d54c400d004cf1a338c237b18772
"$TB" --data-dir "$D" datasets verify asvs-5-en
"$TB" --data-dir "$D" datasets search asvs-5-en --kind requirement --relation level --target 1 --limit 100
"$TB" --data-dir "$D" datasets search asvs-5-en --kind requirement --relation in_section --target V1.1
```

Expect 442 records in `owasp.asvs.en` edition `5.0.0`. The 17 chapters, 80
sections and 345 requirements keep their original IDs and wording. The
`in_chapter` and `in_section` links preserve the hierarchy. The `level`
target is the exact CSV `L` value. Level 1 returns 70 requirements, level 2
returns 183 and level 3 returns 92. These are separate groups. The last
query returns the two requirements in section `V1.1`.

OWASP ASVS contributors publish the standard under
[CC BY-SA 4.0](https://github.com/OWASP/ASVS/tree/c0930bfdda1bfca01b3a4b248667e6a95a8a25ae#license).
The JSON adaptation retains attribution, the pinned source, its digest and
a change notice. Keep those notices and the [same license](https://creativecommons.org/licenses/by-sa/4.0/)
when sharing the adaptation. Lookup alone gives no assurance that a requirement is met.

## Define a local catalog

**Custom vocabulary.** Give your catalog a namespace, edition and license.
Each record carries a stable `id`, a `kind` and `text`. Optional `links`
name a `relation` and `target`. For example, a local `requirement` can
link to a `policy` through `references`. Keep the same IDs when the wording changes.
Document what each relation means and which kinds it connects. These labels
express the catalog author's claims. A future [ontology](SPECIFICATION.md#9-security-specialized-graph-ontology)
could validate those rules and distinguish publisher links from analyst mappings.

For a larger catalog, use `datasets import-jsonl` with one UTF-8 JSON record
per line. Supply the edition metadata as flags. Each line holds a record
such as `{"id":"A.1","kind":"control","text":"Review access quarterly"}`.
Keep each line within 64 KiB including its line ending and each serialized
record within 8 KiB. Blank lines and duplicate IDs fail validation.

```sh
"$TB" --data-dir "$D" datasets import-jsonl controls-jan --file controls.jsonl \
  --namespace internal.controls --edition jan --license Internal \
  --source 'January control register' --dry-run
```

Check the reported count and digest. Replace `--dry-run` with
`--sha256 DIGEST` to commit. Use the same [resume and verification commands](#resume-and-verify-a-feed)
as for NVD.

### Import a literal text collection

[Try the two-edition checklist](../../v4/README.md#compare-two-editions-of-a-list)
first. Each literal gets a stable ID across reordering. For a larger example,
obtain the [pinned BLNS text](https://github.com/minimaxir/big-list-of-naughty-strings/blob/db33ec7b1d5d9616a88c76394b7d0897bd0b97eb/blns.txt)
and retain Max Woolf’s [MIT notice](https://github.com/minimaxir/big-list-of-naughty-strings/blob/db33ec7b1d5d9616a88c76394b7d0897bd0b97eb/LICENSE).
With both files in a separate directory and `D` set to a disposable notebook, run

```sh
"$TB" --data-dir "$D" artifact put blns-license --file LICENSE \
  --source 'Big List of Naughty Strings, Max Woolf' \
  --sha256 5ea677fecc9e664ea10b7e327a94b43dbb939d24ab78282a9038e9ac30c05508
"$TB" --data-dir "$D" datasets import-lines blns-db33ec7 --file blns.txt \
  --namespace blns --edition db33ec7b1d5d9616a88c76394b7d0897bd0b97eb \
  --source 'Max Woolf, github.com/minimaxir/big-list-of-naughty-strings' \
  --kind entry --license 'MIT, see blns-license' \
  --sha256 e87d3889599277616e183d4cf806bdf5b8cc408636c9bbba2b0701a211d98f7e
"$TB" --data-dir "$D" datasets verify blns-db33ec7
```

This file has 742 lines including duplicates, comments and blanks. The
line reader treats every entry as data. Keep the strings inert in downstream
clients too. For a later revision, keep the namespace and kind, supply a new
snapshot ID, commit and trusted file digest, then compare the two editions.

## Update a notebook offline

1. Obtain the file separately. Record its origin, edition and terms. Check
   the SHA-256 against a trusted source when available. A matching digest
   verifies the bytes. Confirm the publisher separately.
2. Import the next edition under a new snapshot ID. Keep earlier snapshots
   for citations. For a converted file, also retain the original and record
   the conversion version and both hashes.
3. Verify the new snapshot. Use `datasets diff BEFORE_ID AFTER_ID` on
   compatible editions, including two KEV snapshots. Review changed IDs
   in both editions. Absence alone does not establish withdrawal.
4. Record the snapshot ID, digest and source record ID with your conclusion.
   Recheck the lookup after restoring a backup.

## Proposed publisher adapters

These formats need dedicated parsers. The generic catalog accepts data
prepared in TinyBrain's format. It does not interpret a publisher's native
schema or download updates.

| Source | Import and update plan |
| --- | --- |
| [OWASP Top 10](https://top10.owasp.org/2025/) | Pin the edition, language and Markdown revision. Keep risk categories distinct from ASVS requirements. Check the specific artifact before sharing. The 2025 site lists CC BY 3.0 and the [repository](https://github.com/OWASP/Top10/blob/master/LICENSE) lists CC BY-SA 4.0. |
| [MITRE ATT&CK](https://attack.mitre.org/resources/attack-data-and-tools/) | Import a versioned STIX 2.1 bundle per domain. Keep STIX IDs, modifications, external IDs, relationships, revoked and deprecated states. Include [MITRE's notice and license](https://github.com/mitre-attack/attack-stix-data/blob/master/LICENSE.txt) with copies. |
| [Custom STIX 2.1](https://docs.oasis-open.org/cti/stix/v2.1/os/stix-v2.1-os.html) | Pin extension definitions and versions with the bundle. Preserve unknown properties, custom objects, unresolved references and markings. Keep schema URLs inert. Sharing depends on the producer's terms and markings. |
| [NIST CSF 2.0](https://csrc.nist.gov/Projects/cybersecurity-framework/Filters) | Import the Core JSON export by function, category and subcategory. Record export filters. Version informative references separately and check each source's terms. |
| [SOC 2](https://www.aicpa-cima.com/resources/download/2017-trust-services-criteria-with-revised-points-of-focus-2022) | Start with local references to AICPA's 2017 Trust Services Criteria and 2022 revised points of focus. Include copyrighted text only with permission. |
| [HIPAA Security Rule](https://www.hhs.gov/hipaa/for-professionals/security/index.html) | Pin the applicable [regulatory text](https://www.ecfr.gov/current/title-45/subtitle-A/subchapter-C/part-164/subpart-C) by date, section and paragraph. Track effective dates separately from proposed changes. |

**Organization-specific requirements** can use a local catalog now. Keep
internal policy revisions and external references distinct. A reviewer should
record applicability, scope, evidence, exceptions and the assessment date.
A mapping by itself establishes neither compliance nor an audit opinion.

<a id="before-adding-network-updates"></a>

## Future feed updates

For incremental NVD updates, track each change by CVE ID and `lastModified`
and refresh affected annual files after a gap. For enterprise feeds, keep
each organization's mappings and access rules separate from publisher data.
Plan STIX bundle import separately from TAXII delivery and RSS notifications.

Require an explicit request naming the source and destination. Bound downloads
and decompression, validate redirects and save a receipt without credentials.
Stage each edition separately. Advance the update cursor only after validating
all pages, counts, record identities and hashes. Test a retry, a failed update
and a restart with the prior edition still readable. Keep import and search
usable with networking disabled. [Track adapter tests in #9](https://github.com/rainmana/tinybrain/issues/9).
