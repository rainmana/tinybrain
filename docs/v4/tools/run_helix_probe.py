#!/usr/bin/env python3
"""Run the real source-built Helix diagnostic; requires Linux strace/libseccomp.

Build probes/helix_phase_zero.rs as a Helix SDK example first. The fixture
uses the original diagnostic environment for both upstream and patched builds.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

if not __debug__:
    raise SystemExit('Engine assertions require Python assertions to be enabled')

ROOT = Path(__file__).resolve().parents[1]
ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument('--binary', type=Path, required=True)
ap.add_argument('--lockfile', type=Path, required=True, help='Cargo.lock used for this build')
ap.add_argument('--evidence', type=Path, default=ROOT/'evidence/formatted')
ap.add_argument('--variant', default='upstream')
args = ap.parse_args()
binary = args.binary.resolve()
evidence = args.evidence.resolve()
if evidence in (ROOT/'evidence', ROOT.parents[1]/'v4/evidence/engine'):
    ap.error('Choose a separate directory to preserve the original diagnostic receipts')
lock_digest = hashlib.sha256(args.lockfile.read_bytes()).hexdigest()
evidence.mkdir(parents=True, exist_ok=True)
with binary.open('rb') as stream:
    binary_digest = hashlib.file_digest(stream,'sha256').hexdigest()
env = dict(os.environ, HELIX_TELEMETRY_LEVEL='off', DO_NOT_TRACK='1')
workspace = Path(tempfile.mkdtemp(prefix='tinybrain-helix-validation-'))
for name in ('normal', 'crash'):
    (workspace / name).mkdir(mode=0o700)
results = []

def hashes(directory):
    return {str(p.relative_to(directory)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in directory.rglob('*') if p.is_file()}

def run(label, mode, directory, expected=0):
    trace = evidence / f'helix-network-{label}.trace'
    command = ['strace', '-f', '-e', 'trace=network', '-o', str(trace),
               'python3', str(ROOT / 'tools/deny_network.py'), str(binary), mode, str(directory)]
    with (evidence / f'helix-{label}.log').open('w') as log:
        result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT,
                                env=env, timeout=60)
    network_attempts = re.findall(r'^.*(?:AF_INET|AF_INET6|AF_PACKET|connect\().*$',
                                  trace.read_text(), re.M)
    row = dict(run=label, mode=mode, directory=str(directory), command=command,
               exit_code=result.returncode, expected_exit=expected,
               internet_socket_or_connect_attempts=network_attempts)
    results.append(row)
    (evidence / 'helix-probe-runs.json').write_text(json.dumps(dict(
        engine_tag='v3.7.0', engine_commit='5be60bdaa13ea8890ae35b65a0780ec8cce80dc8',
        binary_sha256=binary_digest, variant=args.variant, cargo_lock_sha256=lock_digest,
        probe_sha256=hashlib.sha256((ROOT/'probes/helix_phase_zero.rs').read_bytes()).hexdigest(),
        environment={'HELIX_TELEMETRY_LEVEL': 'off', 'DO_NOT_TRACK': '1'},
        runs=results), indent=2) + '\n')
    assert result.returncode == expected, (row, (evidence/f'helix-{label}.log').read_text())
    assert not network_attempts, row
    print(f'{label}: exit {result.returncode}; no Internet socket/connect attempts', flush=True)
    return row

# Validate the launcher by attempting a real IPv4 socket in the denied child.
denied = subprocess.run(['python3', str(ROOT/'tools/deny_network.py'), 'python3', '-c',
    'import socket; socket.socket(socket.AF_INET, socket.SOCK_STREAM)'],
    capture_output=True, text=True)
assert denied.returncode != 0 and 'Operation not permitted' in denied.stderr
(evidence/'helix-network-denial-check.log').write_text(denied.stderr)
run('create', 'create', workspace/'normal')
run('restart', 'verify', workspace/'normal')
run('crash', 'crash', workspace/'crash', expected=17)
run('recovery', 'verify', workspace/'crash')
shutil.copytree(workspace/'normal', workspace/'restored')
source_hashes = hashes(workspace/'normal')
assert source_hashes == hashes(workspace/'restored')
(evidence/'helix-copy-hashes.json').write_text(json.dumps(source_hashes, indent=2)+'\n')
run('restore', 'verify', workspace/'restored')
print(f'Disposable databases retained at {workspace}')
