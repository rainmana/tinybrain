"""Observe compactions across cleanup cycles during a synthetic capacity run."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from storage_evidence import require
from upgrade_packages import digest

DRIVER = Path(__file__).with_name('benchmark-capacity.py')
SOURCE = DRIVER.parents[1] / 'examples/compaction_jobs.rs'


def closed_milestone(root):
    # A write result is flushed before renaming the source. Reject a partial
    # line if verification finished and the driver is appending the snapshot.
    data = (root / 'results.jsonl').read_bytes()
    if data.endswith(b'\n'):
        row = json.loads(data.splitlines()[-1])
        if row['event'] == 'written':
            return row['records']


def collect(root, archive, checkpoints):
    # Only observe the disposable notebook created by our child. A writer can
    # retire a record between list and read. Never link to a live engine file.
    closed = (root / 'offline').is_dir()
    directory = root / ('offline' if closed else 'live') / 'engagement/compactions'
    milestone = closed_milestone(root) if closed else None
    if milestone in checkpoints:
        return
    names = []
    for path in directory.glob('*.compactions'):
        target = archive / path.name
        if not target.exists():
            try:
                data = path.read_bytes()
            except FileNotFoundError:
                milestone = None
                continue
            target.write_bytes(data)
        names.append(path.name)
    # The driver can rename the source back and reach another snapshot
    # during a scan. Do not attribute that mixed listing to either milestone.
    if milestone and names and directory.is_dir() and closed_milestone(root) == milestone:
        checkpoints[milestone] = sorted(names)


def measure(probe, archive, names):
    with tempfile.TemporaryDirectory(dir=archive.parent) as work:
        h = hashlib.sha256()
        for name in names:
            path = archive / name
            h.update(int(path.stem).to_bytes(8, 'big'))
            h.update(bytes.fromhex(digest(path)))
            os.link(path, Path(work) / name)
        report = json.loads(subprocess.check_output([probe, work], timeout=900))
    require(report['records'] == len(names) and report['records_sha256'] == h.hexdigest(),
            'Compaction metadata mismatch')
    return report


def summarize(probe, results, archive, checkpoints, interval):
    rows = [json.loads(line) for line in results.read_bytes().splitlines()]
    require(rows[-1]['event'] == 'complete', 'Incomplete capacity run')
    milestones, missed = [], []
    for row in rows:
        if row['event'] != 'snapshot':
            continue
        count = row['records']
        if count not in checkpoints:
            missed.append(count)
            continue
        report = measure(probe, archive, checkpoints[count])
        expected = row['backup_storage']['components']['compactions']
        require(all(report[k] == expected[v] for k, v in [('records', 'files'), ('bytes', 'bytes')]),
                'Retained compaction inventory differs from verified backup')
        milestones.append(dict(observations=count, **report))
    history = measure(probe, archive, sorted(p.name for p in archive.glob('*.compactions')))
    return dict(format='tinybrain.compaction-jobs.v1', capacity_sha256=digest(results),
                probe_sha256=digest(probe), source_sha256=digest(SOURCE), sample_interval_seconds=interval,
                missed_milestones=missed, milestones=milestones, observed_history=history,
                contiguous_from_start=history['records'] == history['last_version'] and history['first_version'] == 1)


def trace(probe, root, arguments, interval=4):
    root.mkdir(mode=0o700)
    growth = root / 'growth'
    with tempfile.TemporaryDirectory(dir=root) as staging:
        archive, checkpoints = Path(staging), {}
        command = [sys.executable, DRIVER, *arguments, '--output', growth]
        with subprocess.Popen(command) as child:
            try:
                while child.poll() is None:
                    collect(growth, archive, checkpoints)
                    try:
                        child.wait(timeout=interval)
                    except subprocess.TimeoutExpired:
                        pass
            except BaseException:
                child.terminate()
                raise
            if child.returncode:
                raise subprocess.CalledProcessError(child.returncode, command)
        collect(growth, archive, checkpoints)
        return summarize(probe, growth / 'results.jsonl', archive, checkpoints, interval)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('probe', type=Path, help='matching compaction_jobs executable')
    parser.add_argument('output', type=Path, help='new private directory for the growth run')
    parser.add_argument('arguments', nargs=argparse.REMAINDER, help='benchmark-capacity.py arguments except --output')
    args = parser.parse_args()
    report = trace(args.probe.resolve(strict=True), args.output, args.arguments)
    print(json.dumps(report, indent=2))
