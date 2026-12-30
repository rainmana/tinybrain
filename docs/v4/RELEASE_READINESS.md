# TinyBrain v4 local release candidate

This checklist covers a private notebook used through the CLI and stdio MCP under one trusted OS account. Use encrypted local storage for the notebook, backups and exports. A client can share retrieved material with its provider. Shared authorization and the dashboard remain [open work](PARITY_STATUS.md).

## Evidence to review before an RC

For each supported target, record the commit, package and executable hashes, OS, hardware, commands, results and failures in the [release tracker](https://github.com/rainmana/tinybrain/issues/15). Mark unavailable tests as blocked.

- [ ] **Scope.** Map each shipped claim to a passing test or an approved scope change under [S13](IMPLEMENTATION_PLAN.md). Run `python3 docs/v4/tools/validate_audit.py --product-status` from the repository root. It checks links, so review the actual results and any gaps separately.
- [ ] **Recovery.** Repeat [interrupted writes](../../v4/README.md#rehearse-an-interrupted-writer), [storage errors](../../v4/README.md#recover-from-a-storage-error), upgrades and rollback on the candidate. Test slow media, interrupted original file publication and physical power loss separately. The [Linux results](../../v4/evidence/linux-release.json) cover process stops and restored bytes. Physical durability remains unverified.
- [ ] **Capacity.** Repeat the [notebook benchmark](../../v4/README.md#measure-a-local-notebook) on idle hosts. Scale from 1,000 to 100,000 records and, where practical, one million. Keep raw samples, failures and backup headroom. Distinguish a fresh process from a cold disk cache. Set support limits from [reproducible measurements](IMPLEMENTATION_PLAN.md#performance-protocol).
- [ ] **Clients.** Repeat the [client checks](PARITY_STATUS.md#agent-skills-and-the-docs-site) with clean profiles and named versions. Verify offline CLI and MCP use, cross-notebook rejection and restored evidence after a restart. Record when a client bypasses an optional hook.
- [ ] **Distribution.** Verify the [six native ZIPs](../../v4/README.md#github-actions-builds), notices, SBOM, telemetry exclusion and current [RustSec findings](../../v4/evidence/rustsec.json). Document remaining risks. Sign macOS binaries with Developer ID, notarize the packages and test Gatekeeper on clean Macs before offering an [optional installer](SECURITY_ROADMAP.md#maintenance-backlog). Retain direct downloads.

## Reproduce the Linux recovery and search checks

Use a [published Beta 8 ZIP](https://github.com/rainmana/tinybrain/releases/tag/v4.0.0-beta.8) for x64 or ARM64. Verify the ZIP against its release checksum before executing it. Set `ZIP` to its absolute path. The commands below also check the [recorded Beta 8 checksum](../../v4/tests/fixtures/v4.0.0-beta.8-SHA256SUMS). These two test drivers live in the source checkout after Beta 8. Run the commands from `v4/` on native Linux with Bash, Python 3.11+, libseccomp and a version of strace that supports `--kill-on-exit` and fault injection. Keep the scratch directory on the filesystem you intend to measure.

```sh
set -euo pipefail
umask 077
TARGET="$(uname -m)-unknown-linux-gnu"
expected=$(awk -v file="tinybrain-$TARGET.zip" '$2 == file {print $1}' tests/fixtures/v4.0.0-beta.8-SHA256SUMS)
test "$(sha256sum < "${ZIP:?}" | cut -d ' ' -f1)" = "$expected"
OUT=$(mktemp -d)
run_offline=(python3 ../docs/v4/tools/deny_network.py python3)
"${run_offline[@]}" scripts/test-slow-storage.py "$ZIP" --target "$TARGET" \
  --receipt "$OUT/slow-storage.json"
"${run_offline[@]}" scripts/benchmark-search.py "$ZIP" --target "$TARGET" \
  --records 1000 --batch-size 32 --queries 100 > "$OUT/search-benchmark.json"
printf 'Results in %s\n' "$OUT"
```

- **Delayed writes.** The [interruption test](../../v4/scripts/test-slow-storage.py) delays write-ahead log directory syncs by 100 ms. It records acknowledgments for a single observation and a batch of three. In two copies it kills a later writer during a directory sync, first in the log and then in the compacted tables. All four acknowledged originals must survive. The four pending records can be entirely present or entirely absent. The test checks this before retry, adds another record and verifies all nine by contents, digest and search after restore. It also compares file hashes around reads and retries. The kernel and filesystem cache stay live.
- **Paired searches.** The [benchmark](../../v4/scripts/benchmark-search.py) writes deterministic 256-byte originals through MCP, checks the backup, moves the live directory aside and reads back every restored original. It alternates which reader searches first for each term. One reader starts a new MCP process for each request. The other uses one process after a warmup query. Only one request runs at a time. Timings include transport and JSON decoding. The launch measurement also includes MCP initialization. The OS cache stays intact and the originals were read before searching.
- **Reading the report.** Raw samples are in nanoseconds. The script reports nearest-rank percentiles for at least 100 samples. Peak child RSS in KiB is the largest child process peak for the run. It does not measure total concurrent memory. Backup bytes include the manifest. Check remaining file and manifest capacity before larger runs. Record hardware, load and storage details separately. Measure again on an idle host before setting budgets.

The [build workflow](../../.github/workflows/v4.yml) runs both checks on the two Linux packages. [Release assembly](../../v4/scripts/storage_evidence.py) checks the target, executable, ZIP, test sources, recovery outcomes, inventory totals and paired timings. It enforces correctness without a latency cutoff. The JSON files travel with the native CI artifacts. The public downloads contain the six ZIPs and `SHA256SUMS`. For the separate measurements on the released Linux x64 ZIP, see the [Beta 8 results](IMPLEMENTATION_LEDGER.md#delayed-sync-and-paired-search-on-beta-8).

## Disposable power-loss trial

Use only a dedicated, expendable lab machine and drive with synthetic data. Sudden power loss can destroy the filesystem. Disconnect unrelated drives. Keep the controller, logs and expected bytes on independent power. Without a suitable rig, run a normal restart as a control and leave physical testing blocked.

1. Record the drive, firmware, cache settings, filesystem, mount options and compression mode. Choose a fresh private directory on the test drive as `LAB`. Set `TB` to the absolute executable path. Run in Bash with `jq` and GNU coreutils.

```sh
set -euo pipefail
umask 077
test ! -e "${LAB:?}/live"
"${TB:?}" --data-dir "${LAB:?}/live" init
printf 'Quartz trial 001\n' | "$TB" --data-dir "$LAB/live" observation put trial-001 --source lab
```

2. The independent controller must capture the successful exit and receipt, including the engagement UUID, ID, source, length and SHA-256. Check the hash against the controller's input. Only then trigger the lab rig's approved power cycle. Record the interval from acknowledgment to interruption.
3. Preserve the stopped drive image. Use a fresh clone of the drive image for recovery. Reset `TB` and `LAB` to the executable and cloned directory. Set `UUID` and `SHA` from the independent record. Check the acknowledged write **before retrying**.

```sh
set -euo pipefail
umask 077
check_trial() {
  "${TB:?}" --data-dir "$1" doctor | jq -e --arg u "${UUID:?}" \
    '.engagement_id == $u and .counts.observations == 1 and .counts.artifacts == 1'
  "$TB" --data-dir "$1" observation show trial-001 | jq -e --arg u "$UUID" --arg h "${SHA:?}" \
    '.engagement_id == $u and .observation_id == "trial-001" and
     .sha256 == $h and .source == "lab" and .bytes == 17'
  "$TB" --data-dir "$1" observation get trial-001 | cmp - <(printf 'Quartz trial 001\n')
  "$TB" --data-dir "$1" search quartz | jq -e '[.hits[].key] == ["trial-001"]'
}
check_trial "${LAB:?}/live"
"$TB" --data-dir "$LAB/live" backup --into "$LAB/backup"
"$TB" verify-backup "$LAB/backup" --storage
"$TB" --data-dir "$LAB/restored" restore --from "$LAB/backup"
check_trial "$LAB/restored"
```

Stop on any mismatch, preserve all failures and block the affected configuration. Repeat with fresh paths. A missing reply leaves the write outcome unknown. Track that separately and [inspect before retry](../../v4/README.md#local-cli). This trial covers one acknowledged inline observation on the recorded setup. Batches, native files and interruptions during compaction require separate evidence.
