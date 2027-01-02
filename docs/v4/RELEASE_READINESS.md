# TinyBrain v4 local release candidate

This checklist covers a private notebook used through the CLI and stdio MCP under one trusted OS account. Use encrypted local storage for the notebook, backups and exports. A client can share retrieved material with its provider. Shared authorization and the dashboard remain [open work](PARITY_STATUS.md).

## Evidence to review before an RC

For each supported target, record the commit, package and executable hashes, OS, hardware, commands, results and failures in the [release tracker](https://github.com/rainmana/tinybrain/issues/15). Mark unavailable tests as blocked.

- [ ] **Scope.** Map each shipped claim to a passing test or an approved scope change under [S13](IMPLEMENTATION_PLAN.md). Run `python3 docs/v4/tools/validate_audit.py --product-status` from the repository root. It checks links, so review the actual results and any gaps separately.
- [ ] **Recovery.** Repeat [interrupted writes](../../v4/README.md#rehearse-an-interrupted-writer), [storage errors](../../v4/README.md#recover-from-a-storage-error), upgrades and rollback on the candidate. Test slow media, [interrupted original file publication](../../v4/README.md#recover-an-interrupted-file-save) and physical power loss separately. The [Linux results](../../v4/evidence/linux-release.json) cover process stops and restored bytes. Physical durability remains unverified.
- [ ] **Capacity.** Repeat the [notebook benchmark](../../v4/README.md#measure-a-local-notebook) on idle hosts. Scale from 1,000 to 100,000 records and, where practical, one million. Keep raw samples, failures and backup headroom. Distinguish a fresh process from a cold disk cache. Set support limits from [reproducible measurements](IMPLEMENTATION_PLAN.md#performance-protocol).
- [ ] **Clients.** Repeat the [client checks](PARITY_STATUS.md#agent-skills-and-the-docs-site) with clean profiles and named versions. Verify offline CLI and MCP use, cross-notebook rejection and restored evidence after a restart. Record when a client bypasses an optional hook.
- [ ] **Distribution.** Review [all six installation results](#check-the-downloaded-zip). Verify the [six native ZIPs](../../v4/README.md#github-actions-builds), notices, SBOM, telemetry exclusion and current [RustSec findings](../../v4/evidence/rustsec.json). Document remaining risks. Sign macOS binaries with Developer ID, notarize the packages and test Gatekeeper on clean Macs before offering an [optional installer](SECURITY_ROADMAP.md#maintenance-backlog). Retain direct downloads.

## Check the downloaded ZIP

The [build workflow](../../.github/workflows/v4.yml) starts six new hosted runners after the native jobs finish. Each downloads its own package. It checks out the test scripts, version manifest and pinned Beta 8 checksums, with no Rust build step or restored build cache. Linux uses `unzip`, macOS uses `ditto` and Windows uses PowerShell `Expand-Archive`. The [rehearsal](../../v4/scripts/rehearse-install.py) compares the extracted tree with the archive, including the contents of every file. It runs the extracted executable without changing its permissions.

- **First use.** Start the CLI from a separate directory with just system paths, an empty profile and spaces in the paths. Write, search and read a note. Verify that read-only MCP returns the same bytes, refuses a write and rejects the wrong engagement ID at startup.
- **Existing user.** In another profile, preserve a Beta 8 notebook, a verified backup and a sample client settings file. Restore the backup into a new directory. Verify the original, retry its acquisition, add a note and restore a second backup. Read the new note over MCP.
- **Removal and rollback.** Remove only the disposable candidate install. Compare file paths and digests in both profiles. Restore the old backup with the old executable and recheck the untouched notebook. [Manual instructions](../../v4/RELEASE.md#install-and-remove-a-zip-build) cover earlier demos that wrote data inside the app folder.

Review the `install-<target>` artifacts for the candidate run. [Release assembly](../../v4/scripts/assemble-release.py) checks every receipt against the target, commit, version, ZIP, executable, member count, Beta 8 checksum and test source. The public download set remains six ZIPs and `SHA256SUMS`.

To repeat on Linux, use the source for the candidate commit. From `v4/`, set `CANDIDATE` to the directory containing the ZIP and its `SHA256SUMS`, `COMMIT` to the expected build SHA from the trusted workflow and `BETA8` to the matching Beta 8 ZIP path. The driver requires Python 3.11+, libseccomp and `unzip`. Use a trusted package and a private temporary directory.

```sh
TARGET="$(uname -m)-unknown-linux-gnu"
python3 ../docs/v4/tools/deny_network.py python3 scripts/rehearse-install.py \
  "$TARGET" "${CANDIDATE:?}" --beta8 "${BETA8:?}" --commit "${COMMIT:?}" \
  --receipt "install-$TARGET.json"
```

The Linux driver checks that Internet sockets are denied. The other systems run without that control. Hosted images can already contain shared libraries, SDKs and runtimes. Test actual minimum OS versions, missing runtimes, browser quarantine and signed package launch on clean systems separately. The sample settings file exercises preservation only. Real client integration still requires the [client checks](PARITY_STATUS.md#agent-skills-and-the-docs-site).

## Reproduce the Linux recovery and search checks

Use the [source checkout for your build](../../v4/README.md#build). All three drivers check the executable version against `Cargo.toml`. To reproduce the published [Beta 8 results](IMPLEMENTATION_LEDGER.md#delayed-sync-and-paired-search-on-beta-8), use the [drivers and instructions from #101](https://github.com/rainmana/tinybrain/blob/fe7ec5277676862a8b6d142393f3ca1c287d8516/docs/v4/RELEASE_READINESS.md#reproduce-the-linux-recovery-and-search-checks) with the verified Beta 8 ZIP.

Run the commands from `v4/` on native Linux with Bash, Python 3.11+, libseccomp and a version of strace that supports `--kill-on-exit` and fault injection. Set `TMPDIR` to a private directory on the filesystem to measure. For a candidate package, verify the ZIP first and set `ZIP` to its absolute path.

```sh
set -euo pipefail
umask 077
TARGET="$(uname -m)-unknown-linux-gnu"
OUT=$(mktemp -d)
run_offline=(python3 ../docs/v4/tools/deny_network.py python3)
"${run_offline[@]}" scripts/test-original-publication.py "${ZIP:?}" --target "$TARGET" \
  --sst-compression zstd --receipt "$OUT/original-publication.json"
"${run_offline[@]}" scripts/test-slow-storage.py "$ZIP" --target "$TARGET" \
  --sst-compression zstd --receipt "$OUT/slow-storage.json"
"${run_offline[@]}" scripts/benchmark-search.py "$ZIP" --target "$TARGET" \
  --sst-compression zstd --records 1000 --batch-size 32 --queries 100 > "$OUT/search-benchmark.json"
printf 'Results in %s\n' "$OUT"
```

All three drivers default to `none` for historical comparisons. CI selects `zstd` explicitly. The [Beta 8 upgrade test](../../v4/README.md#rehearse-the-beta-8-upgrade) separately checks the unset application default and an explicit opt-out.

- **Original files.** The [publication test](../../v4/scripts/test-original-publication.py) streams a 128 MiB file, replays it through stdin and verifies retrieval. The largest child RSS through that check must be smaller than the input. It then injects disk-full errors at eight points from the first directory sync to receipt output, and kills the process at four points. It inspects the notebook before retry, refuses backup with incomplete files, blocks temporary file creation during verified reuse and restores two acquisitions sharing one blob. The OS and page cache survive these tests. Repeat the [physical power-loss trial](#disposable-power-loss-trial) separately.
- **Delayed writes.** The [interruption test](../../v4/scripts/test-slow-storage.py) delays write-ahead log directory syncs by 100 ms. It records acknowledgments for a single observation and a batch of three. In two copies it kills a later writer during a directory sync, first in the log and then in the compacted tables. All four acknowledged originals must survive. The four pending records can be entirely present or entirely absent. The test checks this before retry, adds another record and verifies all nine by contents, digest and search after restore. It also compares file hashes around reads and retries. The kernel and filesystem cache stay live.
- **Paired searches.** The [benchmark](../../v4/scripts/benchmark-search.py) writes deterministic 256-byte originals through MCP, checks the backup, moves the live directory aside and reads back every restored original. It alternates which reader searches first for each term. One reader starts a new MCP process for each request. The other uses one process after a warmup query. Only one request runs at a time. Timings include transport and JSON decoding. The launch measurement also includes MCP initialization. The OS cache stays intact and the originals were read before searching.
- **Reading the report.** Raw samples are in nanoseconds. The script reports nearest-rank percentiles for at least 100 samples. Peak child RSS in KiB is the largest child process peak for the run. It does not measure total concurrent memory. Backup bytes include the manifest. Check remaining file and manifest capacity before larger runs. Record hardware, load and storage details separately. Measure again on an idle host before setting budgets.

The [build workflow](../../.github/workflows/v4.yml) runs all three checks on the two Linux packages. [Release assembly](../../v4/scripts/storage_evidence.py) checks the target, executable, ZIP, test sources, recovery outcomes, inventory totals and paired timings. It enforces correctness without a latency cutoff. The JSON files travel with the native CI artifacts. The public downloads contain the six ZIPs and `SHA256SUMS`. For the separate measurements on the released Linux x64 ZIP, see the [Beta 8 results](IMPLEMENTATION_LEDGER.md#delayed-sync-and-paired-search-on-beta-8).

## Compare compression and table retention

Start with a [prepared source tree](../../v4/README.md#build). This exercise builds the executable and the read-only manifest decoder from the same checkout. Keep other workloads off the host. Run from `v4/` in the same shell as above, with `OUT` set to a new private directory.

```sh
cargo build --locked --release --bin tinybrain --example active_tables
BIN="${CARGO_TARGET_DIR:-target}/release"
for corpus in padded identifiers; do
  for codec in none zstd; do
    "${run_offline[@]}" scripts/benchmark-search.py "$BIN/tinybrain" \
      --records 10000 --batch-size 32 --queries 100 --corpus "$corpus" \
      --sst-compression "$codec" --table-probe "$BIN/examples/active_tables" \
      > "$OUT/$corpus-$codec.json"
  done
done
```

Both corpora keep the same searchable term and record length. The second replaces most padding with twelve synthetic hexadecimal identifiers per record. Check the executable and corpus hashes within each pair. Compare backup size, file headroom, write time, search percentiles and peak memory. These are separate notebooks. Differences in write speed can affect compaction and the files still present when the backup starts.

The optional decoder receives only manifest bytes from the restored copy, after timing and memory measurements. The `tables` totals partition the `compacted` component. `active` covers the latest manifest. `checkpoint_only` covers additional tables referenced by checkpoints in that manifest. `other` covers the remaining table files. They can include work in progress. **No group identifies files safe to delete.** The script checks all file hashes again after inspection.

## Measure a growing notebook at 100,000 records

See the [measured results](IMPLEMENTATION_LEDGER.md#backup-capacity-and-compaction-at-100000-notes). Use a native Linux machine, Python 3.11+, libseccomp and a [prepared checkout](../../v4/README.md#build). Run from `v4/` in Bash. Choose a private scratch filesystem with room for the live notebook, a full backup and a restored copy at the largest milestone. Allow for many small files and directories. Set `TMPDIR` before starting if needed. This extended run can take hours.

```sh
set -euo pipefail
umask 077
cargo build --locked --release --bin tinybrain --example active_tables --example compaction_jobs
BIN="${CARGO_TARGET_DIR:-target}/release"
OUT=$(mktemp -d)
run_offline=(python3 ../docs/v4/tools/deny_network.py python3)
"${run_offline[@]}" scripts/benchmark-capacity.py "$BIN/tinybrain" \
  --table-probe "$BIN/examples/active_tables" --output "$OUT/growth" \
  --after-idle-seconds 960
python3 scripts/check-capacity.py "$OUT/growth/results.jsonl" \
  --binary "$BIN/tinybrain" --table-probe "$BIN/examples/active_tables"
printf 'Results and final synthetic notebook in %s\n' "$OUT/growth"
```

The [driver](../../v4/scripts/benchmark-capacity.py) creates a new output directory and refuses to reuse one. It sends batches of up to 32 synthetic 256-byte observations through one writable MCP process per interval. It checks each receipt. The default run selects Zstandard explicitly and uses the padded corpus. For a comparison, use a fresh directory and change only `--sst-compression none` or `--corpus identifiers`. For a quick smoke test, add `--milestones 2 35 --samples 3` and omit the idle option.

- At 10,000, 25,000, 50,000, 75,000 and 100,000 records the writer stops. TinyBrain takes a backup and the test moves the live directory offline. The driver checks both limits, restores a separate copy and compares every restored file hash against the backup manifest and the source. It checks original bytes, metadata and digests for 100 evenly spaced records and compares 100 paired fresh and reused searches. The last requested milestone checks **every original**. Each temporary backup and restore is removed before the next interval.
- The optional idle check waits until at least the selected number of seconds have elapsed since the final writer closed. The backup and verification time counts toward that interval. Eight more batches then add 256 observations and the driver repeats the sampled checks. This measures normal cleanup as writing resumes. No file is marked for removal by the benchmark.
- `results.jsonl` contains the build, probe and script hashes, then a write result and a snapshot result per step, followed by a completion record. Times ending in `_ns` are nanoseconds. `store_elapsed_ns` excludes pauses for backup and verification. `start_ns` and `closed_ns` are offsets from the same clock. Use the gap between intervals to see how long the notebook had no writer. Peak child RSS includes the manifest decoder. A partial log can help diagnose a failure. The [checker](../../v4/scripts/check-capacity.py) rejects incomplete runs. Without both executable arguments it checks internal consistency only.
- Review the smallest `remaining_files` and `remaining_manifest_bytes` across **all** snapshots. Either can recover after a later write. Neither predicts a maximum number of records. Directory and pending-entry limits also apply. The `added` and `disappeared` counts compare physical table names between two snapshots. Files created and removed between samples are invisible. Duplicate bytes count extra byte-identical tables confirmed by direct comparison. Each table may have its own references.

### Inspect compaction progress

Run the [diagnostic](../../v4/examples/compaction_jobs.rs) on a closed, trusted synthetic copy. This command reads the compaction metadata of the final notebook after the exercise finishes.

```sh
python3 ../docs/v4/tools/deny_network.py "$BIN/examples/compaction_jobs" \
  "$OUT/growth/live/engagement/compactions" > "$OUT/jobs.json"
```

For a verified backup, use its `payload/engagement/compactions` directory. Compare the record and byte counts against `verify-backup --storage` under `components.compactions`. The decoder reads each record in memory using the pinned SlateDB library. It reports the distinct worker IDs seen in the running state for each job. A change of worker can follow a clean shutdown. For the five jobs with the most workers, `longest_same_start` counts the longest sequence of distinct workers whose first observed running records showed exactly the same set of subcompaction output table IDs. This can highlight repeated work even when a merge eventually finishes. It does not measure progress within a table.

The `outputs_reused` count requires the same job and table ID in saved scheduled progress, a subsequent running claim and finished worker output. The engine can discard older records and omit terminal transitions. These counts describe visible history. They cannot establish a failure rate, total device writes or which files can be deleted.

To follow a job across cleanup cycles, use the [optional observer](../../v4/scripts/trace-compactions.py) for a **separate** run. Pass the diagnostic and a new private directory, followed by the usual driver arguments without `--output`.

```sh
"${run_offline[@]}" scripts/trace-compactions.py "$BIN/examples/compaction_jobs" "$OUT/trace" \
  "$BIN/tinybrain" --table-probe "$BIN/examples/active_tables" \
  --after-idle-seconds 960 > "$OUT/history.json"
python3 scripts/check-capacity.py "$OUT/trace/growth/results.jsonl"
```

The observer copies new compaction records into temporary storage about every four seconds. It needs extra space for those records and adds I/O. It decodes the archived copies after the driver finishes. Each sampled milestone must match its verified backup's compaction record count and byte total. Short restores can finish between samples. Check `missed_milestones` and `contiguous_from_start` before drawing conclusions. The `observed_history` section counts each job once across the available versions. Summing the milestones would count some jobs multiple times.

### Exercise exact backup limits

The [boundary test](../../v4/scripts/test-backup-limits.py) creates a separate disposable notebook with one searchable original. It adds empty files with synthetic path lengths solely to reach both format limits. Run independently of timed workloads. Allow space for about 150,000 temporary files at once and several rounds of directory and file syncs. Never add filler files to a real notebook.

```sh
"${run_offline[@]}" scripts/test-backup-limits.py "$BIN/tinybrain" > "$OUT/limits.json"
```

The test requires backup, verification, restore, original retrieval and search to succeed with exactly 50,000 payload files and a 16 MiB manifest. It separately exceeds each limit by one while holding the other within bounds. It checks rejection and verifies that failed operations publish no destination.

## Compare sustained writes after compaction restarts

Use the [growth exercise](#measure-a-growing-notebook-at-100000-records) to prepare a disposable seed. Keep its `live` directory and `results.jsonl` together. Use a closed synthetic notebook only. Keep the temporary directory outside the seed. Allow space for one trial copy, a backup and a restore alongside the seed.

For the reference, build [the merge of #103](https://github.com/rainmana/tinybrain/commit/a3adb1b186a3b8f6bd6c2f4883fda0c9895ec748) in a separate checkout. Follow the [build instructions](../../v4/README.md#build) in each checkout. Separate checkouts keep each patched engine with its own source tree. Set `REFERENCE` to the absolute path of the reference release binary. Set `SEED` to the directory with the completed growth log. Run from the candidate’s `v4/` directory on Linux.

```sh
set -euo pipefail
umask 077
cargo build --locked --release --bin tinybrain --example active_tables --example compaction_jobs
BIN="${CARGO_TARGET_DIR:-target}/release"
REPORT=$(mktemp)
python3 ../docs/v4/tools/deny_network.py python3 scripts/benchmark-sustained.py \
  "${REFERENCE:?}" "$BIN/tinybrain" --seed "${SEED:?}" \
  --table-probe "$BIN/examples/active_tables" --jobs-probe "$BIN/examples/compaction_jobs" \
  > "$REPORT"
printf 'Comparison in %s\n' "$REPORT"
```

The [driver](../../v4/scripts/benchmark-sustained.py) copies the same files and modification times before each trial. It checks every copy against the seed. Each writer appends the same 8,192 notes through 256 serial MCP requests. The reference goes first in round one and last in round two. For a short rehearsal, add `--batches 1 --rounds 1 --samples 1`.

- The store timer covers the request loop. CPU seconds include writer startup and shutdown. The candidate performs all backup, restore and read checks for both writers. The timer excludes those checks.
- Each restore must match every payload hash. With the trial source offline, the driver checks every appended original, samples the whole notebook and compares fresh and reused searches. The driver compares the seed hashes again at the end.
- Review individual trials, including slow requests and changes in backup size. The driver preserves file timestamps. Use an aged seed so the first and last trials encounter similar cleanup conditions. Time still advances between trials, and the OS cache stays live.

## Measure repeated work inside a compaction

A worker can close partway through a table. The next worker can reuse the tables that finished. To measure how much data the next worker must encode again, run the [restart experiment](../../v4/examples/compaction_replay.rs). Use the [build instructions](../../v4/README.md#build) first. Run these commands from `v4/` on Linux.

```sh
set -euo pipefail
umask 077
OUT=$(mktemp -d)
cargo build --locked --release --bin tinybrain --example compaction_replay \
  --example active_tables --example compaction_jobs
BIN="${CARGO_TARGET_DIR:-target}/release"
python3 ../docs/v4/tools/deny_network.py "$BIN/examples/compaction_replay" > "$OUT/replay.json"
```

For each table target the experiment finishes one merge without stopping. Then it repeats that merge with three short sessions followed by one unrestricted session. Each short session gets the same budget of uncompressed data blocks. Closing the database stops the worker. Each trial uses a fresh copy of the four input tables in memory.

- `returned_bytes` counts data blocks that passed through the encoder. A block counts toward `repeated_bytes` each time its exact bytes recur after the first return. Each row has a unique value. The test compares the set of blocks with the uninterrupted result and checks the final table contents.
- `blocked_bytes` counts the block that would have exceeded the budget. The encoder pauses before it returns that block, so the experiment excludes it from both counts above. Metadata, checksums and disk writes also fall outside those counts.
- `tables_after_close` counts the outputs available after each session. The test checks that later sessions keep the same saved tables. The target controls when the engine starts closing a table. A finished block can take a table over the target.

### Compare table sizes during ingestion

Use a clean checkout with the pinned engines prepared and the normal release binary built. The [build script](../../v4/scripts/build-table-writers) copies the application source from the current Git commit to a private directory and builds three experimental writers. Each uses the same engine and binary name. The only difference between them is the 512, 256 or 128 KiB compaction target. Keep these test binaries separate from any real notebook.

Use a closed synthetic `SEED` from the [growth exercise](#measure-a-growing-notebook-at-100000-records). Keep the temporary directory outside the seed. For a small second workload, the command below creates 32 notes with extra identifiers. Let both seeds age past the engine's cleanup interval before collecting timings. Leave space for the three executables and one trial copy, backup and restore.

```sh
./scripts/build-table-writers "$OUT/writers"
offline=(python3 ../docs/v4/tools/deny_network.py python3)
"${offline[@]}" scripts/benchmark-capacity.py "$BIN/tinybrain" \
  --table-probe "$BIN/examples/active_tables" --output "$OUT/identifiers" \
  --corpus identifiers --milestones 32 --samples 3

compare_tables() {
  "${offline[@]}" scripts/benchmark-table-sizes.py run --binary "$BIN/tinybrain" \
    --writers "$OUT/writers" --table-probe "$BIN/examples/active_tables" \
    --jobs-probe "$BIN/examples/compaction_jobs" --seed "$1" > "$2"
  python3 scripts/benchmark-table-sizes.py check "$2"
}
compare_tables "${SEED:?}" "$OUT/large.json"
compare_tables "$OUT/identifiers" "$OUT/identifiers.json"
```

The [driver](../../v4/scripts/benchmark-table-sizes.py) makes nine independent copies of each seed, one at a time. Each target runs once per round and once in each position. Every writer appends 256 batches of 32 notes over MCP. For a quick check, add `--batches 1 --samples 1` to the `run` command. The normal binary performs every backup, restore, read and search. Every appended original must match. Check the inputs and hashes before comparing runs. The `check` command tests internal consistency and summarizes the saved trials.

Compare times within a workload. Consider the number of active tables, engine manifest bytes, total backup size, both backup limits and pending work together. Only the compaction history retained at each snapshot is visible. The large seed still contains tables written with the original setting. These trials measure the transition and leave the OS cache in place.

### Grow a notebook at each target

To measure a notebook built at one target from the start, run the [observer](#inspect-compaction-progress) separately for each writer. Keep other heavy work off the host. These runs take longer than the append trials. Each one checks every original at 100,000 notes. The selected writer also performs the backups and reads in this exercise.

```sh
for size in 128 512; do
  writer="$OUT/writers/writer-$size"
  "${offline[@]}" scripts/trace-compactions.py "$BIN/examples/compaction_jobs" \
    "$OUT/growth-$size" "$writer" --table-probe "$BIN/examples/active_tables" \
    --after-idle-seconds 960 > "$OUT/jobs-$size.json"
  python3 scripts/check-capacity.py "$OUT/growth-$size/growth/results.jsonl" \
    --binary "$writer" --table-probe "$BIN/examples/active_tables"
done
```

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
