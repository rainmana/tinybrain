"""Run the marked README examples in disposable homes using both native ZIPs."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

from mcp_test_client import VERSION
from upgrade_packages import ROOT, run, unpack

BASELINE = '4.0.0-beta.2'
README = (ROOT.parent / 'README.md').read_text(encoding='utf-8')


def example(name, language='sh'):
    marker = f'<!-- quickstart-{name} -->\n```{language}\n'
    assert README.count(marker) == 1, f'Expected one {name} example'
    code, fence, _ = README.split(marker)[1].partition('\n```')
    assert fence, f'Unterminated {name} example'
    return code + '\n'


def check(binary, version):
    windows = os.name == 'nt'
    home = binary.parent / 'demo home'
    home.mkdir()
    env = dict(os.environ, HOME=str(home), USERPROFILE=str(home))
    if windows:
        script = home / 'demo.ps1'
        script.write_text("$ErrorActionPreference = 'Stop'\n$PSNativeCommandUseErrorActionPreference = $true\n"
                          + example('windows', 'powershell'), encoding='utf-8')
        command = ['pwsh', '-NoProfile', '-NonInteractive', '-File', script]
    else:
        command = ['bash', '-euo', 'pipefail', '-c', example('unix') + example('handoff')]
    output = subprocess.check_output(command, env=env, cwd=binary.parent, timeout=120)
    lines = output.decode('utf-8').splitlines()
    assert lines[0] == f'tinybrain {version}'
    init, put, search = map(json.loads, lines[1:4])
    assert init['engagement_id'] == put['engagement_id'] and put['created']
    assert put['observation_id'] == 'export-1' and put['source'] == 'Job log'
    assert [hit['key'] for hit in search['hits']] == ['export-1']
    assert lines[4] == 'Nightly export finished at 12:11 UTC.'
    directory, = home.glob('tinybrain-demo-*' if windows else 'tinybrain-demo.*')
    path = directory if windows else directory / 'notebook-restored'
    original = run(binary, '--data-dir', path, 'observation', 'get', 'export-1')
    assert original.decode().splitlines() == [lines[4]]
    assert hashlib.sha256(original).hexdigest() == put['sha256']
    if not windows:
        captured, saved, verified, restored, resumed = map(json.loads, lines[5:])
        assert saved == verified == restored and saved['engagement_id'] == init['engagement_id']
        assert resumed['session']['session']['id'] == captured['session_id']
        snapshot, = resumed['snapshots']['context_snapshots']
        assert snapshot['context_snapshot_id'] == captured['context_snapshot_id']
        assert snapshot['snapshot']['name'] == 'Shift change'
        assert snapshot['snapshot']['evidence'] == [dict(observation_id='export-1', sha256=put['sha256'])]
        assert snapshot['snapshot']['omissions'] == ['Clock offset still unknown']


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target')
    parser.add_argument('previous', type=Path)
    parser.add_argument('candidate', type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='tinybrain-readme-') as work:
        old, new = unpack(args.target, args.previous, args.candidate, Path(work), BASELINE)
        check(old, BASELINE)
        check(new, VERSION)
    print(f'{args.target} verified README examples on {BASELINE} and {VERSION}.')
