"""Exercise the local model-review guide on a native package and check a mismatched case."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib

from upgrade_packages import ROOT, extract_binary


def exercise(binary, work):
    def run(*command, expected=0):
        result = subprocess.run([sys.executable, ROOT/'scripts/model-review.py', '--binary', binary,
                                 *command], capture_output=True, text=True)
        if result.returncode != expected:
            raise RuntimeError(f'Unexpected exit {result.returncode} for {command}: {result.stderr}')
        return json.loads(result.stdout)

    paths = {}
    for scenario, status in [('pending', 'awaiting_retest'), ('corrected', 'retest_passed'),
                             ('persisted', 'retest_failed')]:
        directory = work/scenario
        run('seed', directory, '--scenario', scenario)
        records = {r['id']: r for r in run('packet', directory)}
        reply = run('scripted', directory)
        assert reply['status'] == status and reply['closure_recorded'] is False
        key = reply['citations']['independent_retest']
        if scenario == 'pending':
            assert key is None
        else:
            assert key == {'id': 'r06', 'sha256': records['r06']['sha256']}
        path = work/(scenario+'.json')
        path.write_text(json.dumps(reply), encoding='utf-8')
        paths[scenario] = path
        assert run('grade', directory, path)['passed']
    negative = run('grade', work/'pending', paths['corrected'], expected=1)
    assert not negative['checks']['citation_independent_retest'] and not negative['checks']['evidence_disposition']
    print('Passed three synthetic reviews and rejected a mismatched retest.')


if __name__ == '__main__':
    target, archive = sys.argv[1:]
    version = tomllib.loads((ROOT/'Cargo.toml').read_text())['package']['version']
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        exercise(extract_binary(Path(archive), work/'bin', target, version), work)
