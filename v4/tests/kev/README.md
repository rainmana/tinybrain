# CISA KEV test sample

[sample.json](sample.json) contains the first three records from CISA’s
[Known Exploited Vulnerabilities catalog](https://github.com/cisagov/kev-data/blob/b1ef00331a9d0310564b42d15796615e02b73a28/known_exploited_vulnerabilities.json)
at commit `b1ef00331a9d0310564b42d15796615e02b73a28`. The publisher’s edition
is `2026.12.18`, released at `2026-12-18T19:46:51.5617Z`. A missing ID in
this sample says nothing about its status in the full catalog.

To reproduce the sample, keep the first three elements of `vulnerabilities`
in publisher order, set `count` to 3 and preserve every other field and key
order. Serialize with Python’s `json.dumps(data, ensure_ascii=False, indent=4)`
as UTF-8 with one final LF. The original and the subset both passed the
[publisher’s JSON schema](https://github.com/cisagov/kev-data/blob/b1ef00331a9d0310564b42d15796615e02b73a28/known_exploited_vulnerabilities_schema.json)
with date and date-time checks enabled.

| File | Records | SHA-256 |
| --- | ---: | --- |
| Publisher JSON | 1,861 | `995789d1d2691cf7b98643f2a1bf927ad3aeb4bc507d8ffbdd6b7907c1268bd1` |
| `sample.json` | 3 | `1f498becbab4b429715b60eaa9e5ef5b2ed17f6fe474c35932956e23e463dd25` |

CISA distributes the data under [CC0 1.0](https://github.com/cisagov/kev-data/blob/b1ef00331a9d0310564b42d15796615e02b73a28/LICENSE).
Third-party links remain subject to their own terms. Reuse grants no rights
to the CISA logo or DHS seal and implies no endorsement. The links are inert
text in the offline tests.

## Rehearse the full edition

The optional [rehearsal](../../scripts/rehearse-kev.py) reads an existing local copy of the complete pinned publisher JSON from the link above. It makes no downloads and verifies the expected SHA-256 before importing the copy into a disposable notebook. The smaller sample will fail this check by design.

From the `v4` source directory, set `TB` to the executable built from this checkout and `KEV` to the path of the full catalog. Run with Python 3.11 or newer.

```sh
python3 scripts/rehearse-kev.py "$TB" "$KEV"
```

On Linux, exercise interruption under the repository’s network denial launcher.

```sh
python3 ../docs/v4/tools/deny_network.py python3 scripts/rehearse-kev.py "$TB" "$KEV" --interrupt
```

The interruption check stops the child process just after the original file appears. It requires an orphan with no queryable snapshot before the retry. A machine that commits before the stop will report that it missed this interval. The check uses a temporary copy and never stops a running user notebook.

The rehearsal compares every returned field against an independent parse of the supplied file. It varies page size across restarts, compares CLI pages with MCP pages from a restored backup, verifies the exported bytes, and checks the file hashes of both notebooks after reading.
