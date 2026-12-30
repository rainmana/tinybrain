"""Verify preserved and current Helix probe receipts on both engine variants."""
import hashlib
import json
from pathlib import Path
import re


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def check_probe(directory, source):
    """Return build metadata and the observable outcomes shared by the two runs."""
    if not __debug__:
        raise SystemExit('Engine assertions require Python assertions to be enabled')
    receipt = read(directory / 'helix-probe-runs.json')
    release = read(Path(__file__).resolve().parents[1] / 'evidence/helix-release.json')
    assert receipt['engine_commit'] == release['commit'] and receipt['engine_tag'] == release['tag']
    assert re.fullmatch('[a-f0-9]{64}', receipt['binary_sha256'])
    assert receipt['probe_sha256'] == hashlib.sha256(source.read_bytes()).hexdigest()
    assert receipt['environment'] == {'HELIX_TELEMETRY_LEVEL': 'off', 'DO_NOT_TRACK': '1'}
    assert 'Operation not permitted' in (directory / 'helix-network-denial-check.log').read_text()
    assert [r['run'] for r in receipt['runs']] == ['create', 'restart', 'crash', 'recovery', 'restore']
    outcomes = {}
    for run in receipt['runs']:
        label = run['run']
        mode = label if label in ('create', 'crash') else 'verify'
        assert run['mode'] == mode and run['exit_code'] == run['expected_exit'] == (17 if label == 'crash' else 0)
        assert run['internet_socket_or_connect_attempts'] == []
        trace = (directory / f'helix-network-{label}.trace').read_text()
        assert f"+++ exited with {run['exit_code']} +++" in trace, label
        assert not re.search(r'AF_INET|AF_INET6|AF_PACKET|connect\(', trace), label
        log = (directory / f'helix-{label}.log').read_text()
        if label == 'crash':
            assert 'exiting 17' in log
            outcomes[label] = log
        else:
            data = json.loads(log)
            assert data['mode'] == mode
            assert all(data[k] is True for k in ('disk_graph', 'filter', 'text', 'vector', 'rollback', 'read_only'))
            outcomes[label] = data
    hashes = read(directory / 'helix-copy-hashes.json')
    assert hashes and all(re.fullmatch('[a-f0-9]{64}', digest) for digest in hashes.values())
    return receipt, outcomes
