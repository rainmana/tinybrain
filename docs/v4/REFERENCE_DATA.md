# Offline reference data

Keep the exact edition you consulted. A report written in March should still
resolve its references after an April update. The [dataset catalog](DATASET_CATALOG.md)
tracks publisher formats, rights and test coverage.

## Choose an import path

| Build | What you can do locally |
| --- | --- |
| [Beta 3](https://github.com/rainmana/tinybrain/releases/tag/v4.0.0-beta.3) | Store a file as an original, verify its digest and recover its bytes. Dataset queries came later. |
| [CISA KEV in #62](https://github.com/rainmana/tinybrain/pull/62) | [Import a KEV JSON snapshot](../../v4/README.md#search-a-local-cisa-kev-snapshot), verify it and search by CVE ID or literal text with the CLI or read-only MCP. |
| [Development source](../../v4/README.md#import-custom-reference-data) | Use `datasets import` for a local `tinybrain.catalog.v1` JSON file or `datasets import-lines` for literal UTF-8 lines. List, verify and compare snapshots, including KEV, with `datasets`. Search KEV with `kev search` and other catalogs with `datasets search`. |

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
| [NVD CVE JSON 2.0](https://nvd.nist.gov/vuln/data-feeds) | Stream yearly feeds with their META files, then apply modified records by CVE ID and `lastModified`. Refresh affected years after a gap. Preserve rejected status, attributed CVSS vectors and explicit CWE references. Check [NVD notices](https://nvd.nist.gov/developers) and third-party terms. |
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

## Before adding network updates

Require an explicit request naming the source and destination. Bound downloads
and decompression, validate redirects and save a receipt without credentials.
Stage each edition separately. Advance the update cursor only after validating
all pages, counts, record identities and hashes. Test a retry, a failed update
and a restart with the prior edition still readable. Keep import and search
usable with networking disabled. [Track adapter tests in #9](https://github.com/rainmana/tinybrain/issues/9).
