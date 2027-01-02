"""Run the marked README and upgrade examples in disposable homes using both native ZIPs."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

from mcp_test_client import VERSION
from upgrade_packages import ROOT, package_workspace, run, unpack

BASELINE = '4.0.0-beta.3'
README = (ROOT.parent / 'README.md').read_text(encoding='utf-8')


def example(name, language='sh', document=README):
    marker = f'<!-- quickstart-{name} -->\n```{language}\n'
    assert document.count(marker) == 1, f'Expected one {name} example'
    code, fence, _ = document.split(marker)[1].partition('\n```')
    assert fence, f'Unterminated {name} example'
    return code + '\n'


def run_example(binary, home, code):
    env = dict(os.environ, HOME=str(home), USERPROFILE=str(home))
    if os.name == 'nt':
        script = home / 'demo.ps1'
        script.write_text("$ErrorActionPreference = 'Stop'\n$PSNativeCommandUseErrorActionPreference = $true\n"
                          + code, encoding='utf-8')
        command = ['pwsh', '-NoProfile', '-NonInteractive', '-File', script]
    else:
        command = ['bash', '-euo', 'pipefail', '-c', code]
    output = subprocess.check_output(command, env=env, cwd=binary.parent, timeout=120)
    return output.decode('utf-8').splitlines()


def check(binary, version):
    windows = os.name == 'nt'
    home = binary.parent / 'demo home'
    home.mkdir()
    code = example('windows', 'powershell') if windows else example('unix') + example('handoff')
    lines = run_example(binary, home, code)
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
    return path, init['engagement_id'], original


def check_local_cli(binary, home):
    home.mkdir()
    guide = (ROOT / 'README.md').read_text(encoding='utf-8')
    windows = os.name == 'nt'
    code = example('local-windows', 'powershell', guide) if windows else example('local-unix', document=guide)
    lines = run_example(binary, home, code)
    init, put, show = map(json.loads, lines[:3])
    search, doctor = map(json.loads, lines[4:])
    assert init['engagement_id'] == put['engagement_id'] == doctor['engagement_id']
    assert show['observation_id'] == 'sample-1' and lines[3] == 'Observed quartz in the sample.'
    assert [hit['key'] for hit in search['hits']] == ['sample-1']
    folder, = home.glob('tinybrain-demo-*' if windows else 'tinybrain-demo.*')
    notebook = folder if windows else folder / 'assessment'
    assert json.loads(run(binary, '--data-dir', notebook, 'doctor'))['engagement_id'] == init['engagement_id']


def check_decision_comparison(binary, home):
    home.mkdir()
    guide = (ROOT / 'README.md').read_text(encoding='utf-8')
    code = example('unix') + example('hypothesis', document=guide) + example('compare')
    lines = run_example(binary, home, code)
    assert lines[0] == f'tinybrain {VERSION}'
    assert '| **Author** | model-a | sam |' in lines
    assert '| **Stance** | supports | contradicts |' in lines
    assert '| pdf-title@1 | supports | contradicts | reversed | pdf-log |' in lines
    assert '| web-title@1 | supports | supports | unchanged | web-log |' in lines


def check_catalogs(binary, home):
    home.mkdir()
    guide = (ROOT / 'README.md').read_text(encoding='utf-8')
    code = ('TB="$PWD/tinybrain"\ncd "$HOME"\nD="$HOME/notebook"\n'
            '"$TB" --data-dir "$D" init > /dev/null\n'
            + example('catalog-list', document=guide) + example('catalog-json', document=guide)
            + example('across', document=guide) + example('saved', document=guide)
            + example('subscriptions', document=guide) + example('inbox', document=guide)
            + example('research', document=guide) + example('impact', document=guide)
            + example('cross-query', document=guide) + example('reassess', document=guide)
            + example('reassess-resolve', document=guide)
            + example('reassessment-report', document=guide) + example('verify-reassessment-report', document=guide)
            + example('reassessment-outcome', document=guide)
            + example('inbox-history', document=guide)
            + example('inbox-history-totals', document=guide))
    lines = run_example(binary, home, code)
    history, by_finding, by_report, totals = map(json.loads, lines[-4:])
    lines = lines[:-4]
    reviewed, checked = map(json.loads, lines[-2:])
    lines = lines[:-2]
    export, proof = map(json.loads, lines[-2:])
    lines = lines[:-2]
    assert proof['verified'] and proof['sha256'] == export['sha256']
    reason, = export['report']['reasons']
    pair, = reason['examples']
    earlier, = pair['earlier']['citations']
    current, = pair['current']['citations']
    assert earlier['side'] == 'after' and current['side'] == 'before'
    assert {**earlier, 'side':'before'} == current
    queue, resolved, remaining = map(json.loads, lines[-3:])
    lines = lines[:-3]
    signoff, refreshed_signoff, cross = map(json.loads, lines[-3:])
    lines = lines[:-3]
    mar, third, updated, impact = map(json.loads, lines[-4:])
    assert mar['dry_run'] and third['created'] and mar['sha256'] == third['snapshot']['sha256']
    assert updated['applied'] and updated['current']['snapshot_id'] == 'mar'
    assert impact['scanned'] == impact['compared'] == 1 and impact['next_after'] is None
    prior, = impact['matches']
    overlap, = prior['examples']
    assert prior['overlap_count'] == 1 and overlap['kind'] == 'record'
    assert overlap['earlier']['change'] == 'added' and overlap['current']['change'] == 'removed'
    assert overlap['current']['pin']['item_id'] == impact['item_id'] != prior['item_id']
    lines = lines[:-4]
    acquisition, _, linked, reverse = map(json.loads, lines[-4:])
    assert acquisition['sha256'] == hashlib.sha256(b'Restore completed at noon. Result OK.\n').hexdigest()
    assert linked['applied'] and linked['review_count'] == 2
    citation = linked['reviews'][-1]['research']
    assert citation['target'] == 'finding' and citation['id'] == 'reviewer-field' and citation['revision'] == 1
    assert prior['research'] == [dict(citation, review_numbers=[2])]
    assert overlap['earlier']['pin']['item_id'] == prior['item_id'] == linked['item_id']
    assert prior['revision_id'] == linked['revision_id']
    cited, = reverse['items']
    assert cited['item_id'] == linked['item_id'] and cited['revision_id'] == linked['revision_id']
    lines = lines[:-4]
    inbox, replay, memo, decision, detail = map(json.loads, lines[-5:])
    assert linked['reviews'][0] == detail['reviews'][0] and linked['item_id'] == detail['item_id']
    item, = inbox['items']
    assert item['status'] == 'new' and item['item_id'] == replay['pin']['item_id'] == detail['item_id']
    assert decision.pop('applied') and decision == detail and detail['status'] == 'investigating'
    note, = detail['reviews']
    assert note['observation'] == dict(observation_id='log-check', sha256=memo['sha256'])
    lines = lines[:-5]
    subscribed, refreshed, comparison, status = map(json.loads, lines[-4:])
    assert subscribed['inbox'] and item['state_id'] == refreshed['state_id']
    assert replay['changes'] == comparison['changes']
    assert subscribed['created'] and subscribed['due'] and subscribed['current']['snapshot_id'] == 'jan'
    assert refreshed['applied'] and refreshed['previous_state_id'] == subscribed['state_id']
    assert refreshed['changed_searches'] == ['reviews'] and refreshed['current']['snapshot_id'] == 'feb'
    assert status['subscriptions'][0]['state_id'] == comparison['pin']['expect_state_id'] == refreshed['state_id']
    lines = lines[:-4]
    jan, first, feb, second, inventory, verified, diff, hits, policy, saved, exact, by_link, across, endpoint = map(json.loads, lines[:-3])
    definition, changes, original = map(json.loads, lines[-3:])
    for preview, receipt in [(jan, first), (feb, second), (policy, saved)]:
        assert preview['dry_run'] and receipt['created']
        assert preview['sha256'] == receipt['snapshot']['sha256']
    assert [row['snapshot_id'] for row in inventory['snapshots']] == ['feb', 'jan']
    assert verified['snapshot'] == second['snapshot']
    assert diff['counts'] == dict(added=1, changed=0, removed=0, unchanged=2)
    record, = hits['records']
    assert record['text'] == 'Record the reviewer' and overlap['id'] == record['id']
    assert diff['changes'] == [dict(id=record['id'], change='added')]
    assert across['total_matches'] == 3
    assert [r['snapshot_id'] for r in across['records']] == ['jan', 'feb', 'policy-jan']
    assert definition['created'] and definition['pin'] == original['pin'] == changes['before']['pin']
    assert changes['counts'] == dict(added=1, changed=0, removed=0, unchanged=1)
    assert comparison['counts'] == changes['counts'] and comparison['changes'] == changes['changes']
    assert changes['changes'][0]['after']['preview'] == 'Record the reviewer'
    assert original['total_matches'] == 1 and original['records'][0]['preview'] == 'Review backups'
    assert original['saved']['history'] == [dict(pin=changes['pin'], counts=changes['counts'])]
    match, = endpoint['records']
    assert match['snapshot_id'] == 'policy-jan' and match['id'] == 'B.1' and match['matched_by'] == 'target'
    assert exact['records'] == by_link['records'] and [r['id'] for r in by_link['records']] == ['B.1']

    other = json.loads(run(binary, '--data-dir', home / 'notebook', 'datasets', 'inbox-impact',
                           impact['item_id'], '--across-queries'))
    assert other['scanned'] == 0 and not other['matches']
    assert signoff['created'] and refreshed_signoff['changed_searches'] == ['signoff']
    assert cross['across_queries'] and cross['state_id'] == refreshed_signoff['state_id']
    assert cross['search'] == 'signoff' and cross['item_id'] != impact['item_id']
    earlier, = cross['matches']
    assert earlier['search'] == 'reviews' and earlier['item_id'] == linked['item_id']
    assert earlier['research'] == prior['research'] and earlier['overlap_count'] == 1
    shared, = earlier['examples']
    assert shared['kind'] == 'shared_record' and shared['snapshot_id'] == 'feb' and shared['id'] == record['id']
    for link, side, change, item_id in [('earlier', 'after', 'added', linked['item_id']),
                                        ('current', 'before', 'removed', cross['item_id'])]:
        witness = shared[link]
        assert witness['role'] == 'record' and witness['side'] == side and witness['direct']
        pin = witness['pin']
        assert pin == dict(item_id=item_id, limit=1)
        result = json.loads(run(binary, '--data-dir', home / 'notebook', 'datasets', 'diff-inbox-item',
                                pin['item_id'], '--limit', str(pin['limit'])))
        row, = result['changes']
        assert row['change'] == witness['change'] == change
        assert row[side]['snapshot_id'] == 'feb' and row[side]['id'] == record['id']
        assert row[side]['citation'] == replay['changes'][0]['after']['citation']

    assert queue['next_after'] is None and queue['compared'] == 2
    queued, = queue['items']
    assert queued['research'] == citation and len(queued['reasons']) == 2
    reasons = {reason['basis']: reason for reason in queued['reasons']}
    for basis, current, example_row in [('same_query', impact, overlap), ('shared_record', cross, shared)]:
        reason = reasons[basis]
        assert reason['review_numbers'] == [2] and reason['overlap_count'] == 1
        assert reason['examples'] == [example_row]
        for side, expected in [('earlier', linked), ('current', current)]:
            for key in ('item_id', 'revision_id', 'subscription', 'search', 'status'):
                assert reason[side][key] == expected[key]
    assert resolved['applied'] and resolved['status'] == 'resolved' and resolved['item_id'] == cross['item_id']
    assert resolved['revision_id'] != cross['revision_id']
    assert remaining['next_after'] is None
    assert remaining['items'] == [dict(research=citation, reasons=[reasons['same_query']])]
    assert reviewed['applied'] and reviewed['status'] == 'resolved' and reviewed['item_id'] == impact['item_id']
    assert reviewed['revision_id'] != impact['revision_id']
    review, = reviewed['reviews']
    assert review['research'] == export['report']['research'] == citation
    assert review['reassessment'] == dict(report_sha256=export['sha256'], outcome='unchanged')
    assert checked['verified'] and checked['sha256'] == export['sha256']
    outcome, = checked['outcomes']
    assert outcome == dict(item_id=reviewed['item_id'], revision_id=reviewed['revision_id'], status='resolved',
                           state='recorded', review_number=1, author='sam', role='human', outcome='unchanged')

    assert history['next_after'] is None and history['scanned'] == 3
    assert history['summary'] == dict(items=3, open=1, unreviewed=0, reviews=4,
                                      outcomes=dict(unchanged=1, revise=0, inconclusive=0))
    assert totals == history['summary']
    february, march, approvals = history['items']
    for change, source in [(february, linked), (march, reviewed), (approvals, resolved)]:
        assert change['item_id'] == source['item_id'] and change['status'] == source['status']
        assert 'query_pin' not in change
        expected = []
        for number, decision in enumerate(source['reviews'], 1):
            projected = dict(decision, review_number=number)
            del projected['note']
            expected.append(projected)
        assert change['reviews'] == expected
    assert february['status'] == 'investigating'
    assert by_finding['items'] == [dict(february, reviews=february['reviews'][1:]), march]
    assert by_finding['summary']['reviews'] == 2 and by_finding['next_after'] is None
    assert by_report['items'] == [march] and by_report['next_after'] is None


def check_upgrade(old, new, home, notebook):
    path, owner, original = notebook
    (home / 'beta3').mkdir(parents=True)
    shutil.copy2(old, home / 'beta3' / old.name)
    path.rename(home / 'field-notes')
    guide = (ROOT / 'RELEASE.md').read_text(encoding='utf-8')
    code = (example('upgrade-windows', 'powershell', guide) if os.name == 'nt'
            else example('upgrade-unix', 'sh', guide))
    saved, verified, inspected, restored, health, sessions = map(json.loads, run_example(new, home, code))
    assert inspected.pop('storage')['total_bytes'] > 0
    assert saved == verified == inspected == restored
    assert health['engagement_id'] == saved['engagement_id'] == owner
    assert len(sessions['sessions']) == (0 if os.name == 'nt' else 1)
    assert run(new, '--data-dir', home / 'field-notes-dev', 'observation', 'get', 'export-1') == original


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable Python assertions for the documentation checks')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target')
    parser.add_argument('previous', type=Path)
    parser.add_argument('candidate', type=Path)
    args = parser.parse_args()
    with package_workspace('tinybrain-readme-') as work:
        old, new = unpack(args.target, args.previous, args.candidate, work, BASELINE)
        notebook = check(old, BASELINE)
        check(new, VERSION)
        check_local_cli(new, work / 'private home')
        if os.name != 'nt':
            check_decision_comparison(new, work / 'comparison home')
            check_catalogs(new, work / 'catalog home')
        check_upgrade(old, new, work / 'upgrade home', notebook)
    print(f'{args.target} verified upgrade and README examples on {BASELINE} and {VERSION}.')
