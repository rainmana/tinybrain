"""Bind the beta.1 upgrade rehearsal to the tested binary and release inputs."""
import hashlib
import json

from upgrade_packages import FIXTURES, ROOT, digest


BASELINE = '4.0.0-beta.1'


def scenario_hashes():
    # Windows can check out the Python sources with CRLF. Hash the same code
    # on the native runner and the Linux collector, normalizing newlines only.
    scripts = ('test-beta1-upgrade.py', 'mcp_test_client.py', 'upgrade_packages.py', 'upgrade_evidence.py')
    hashes = {name: hashlib.sha256((ROOT / 'scripts' / name).read_text(encoding='utf-8').encode()).hexdigest()
              for name in scripts}
    fixture = 'ff724f1-pb022-entry-files.zip'
    hashes[fixture] = digest(FIXTURES / fixture)
    hashes['handoff.json'] = digest(ROOT / 'templates/handoff.json')
    return hashes


def check_upgrade(receipt, target, version, binary_hash, zip_hash):
    report = json.loads(receipt.read_bytes())
    published = (FIXTURES / f'v{BASELINE}-SHA256SUMS').read_text().splitlines()
    pairs = {name: checksum for checksum, name in (line.split() for line in published)}
    expected = dict(format='tinybrain.beta1-upgrade.v1', target=target, baseline=BASELINE, version=version,
                    previous_zip_sha256=pairs[f'tinybrain-{target}.zip'], candidate_binary_sha256=binary_hash,
                    candidate_zip_sha256=zip_hash, scenario_sha256=scenario_hashes())
    if any(k not in report or report[k] != value for k, value in expected.items()):
        raise ValueError('Beta.1 upgrade receipt covers a different build or scenario')
    cases = report['cases']
    if len(cases) != 2:
        raise ValueError('Both beta.1 backup layouts must be exercised')
    for case, (layout, count) in zip(cases, [('v1', 0), ('v2', 3)]):
        if not (case['from_format'] == f'tinybrain.backup.{layout}' and case['attachments'] == count
                and case['to_format'] == 'tinybrain.backup.v3' and case['live_and_restored_match'] is True
                and case['frozen_task_revision'] == 1 and case['latest_task_revision'] == 2
                and case['report_and_text_reproduced'] is True and case['downgrade_rejected'] is True
                and case['rollback_verified'] is True):
            raise ValueError(f'Incomplete beta.1 upgrade checks for {layout}')
