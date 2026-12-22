"""Rehearse synthetic TAXII pages from two local MITRE ATT&CK ICS bundles, offline."""
import argparse
from contextlib import redirect_stdout
import hashlib
import importlib.util
from io import StringIO
import json
from pathlib import Path
import sys
from unittest.mock import patch

from mcp_test_client import VERSION
from taxii_pages import bundle_objects
from upgrade_packages import ROOT, digest, package_workspace, read, run


ENDPOINT = 'https://example.invalid/root/collections/00000000-0000-4000-8000-000000000001/objects/'
# Pin the publisher files documented in docs/v4/REFERENCE_DATA.md.
PUBLISHER = {
    '20.0': '7bffdff9853f04117a607bb5de652140a5724a3a06afc88bdc3faee37103d622',
    '20.1': '3f6448369f9135ade84ff6437479441530d0b262f910dca991879a7146b524ff',
}


def edition(directory, version):
    path = directory / f'ics-attack-{version}.json'
    with path.open('rb') as stream:
        data = stream.read(8 * 1024**2)
        assert not stream.read(1), 'Unexpected ICS publisher size'
    assert hashlib.sha256(data).hexdigest() == PUBLISHER[version], 'Unexpected ICS publisher digest'
    rows = {}
    offset = collections = 0
    for raw in bundle_objects(data):
        # Check every slice against the original file in publisher order.
        offset = data.index(raw, offset) + len(raw)
        obj = json.loads(raw)
        if obj['type'] == 'x-mitre-collection':
            assert obj['x_mitre_version'] == version
            collections += 1
            continue
        assert obj['id'] not in rows
        rows[obj['id']] = (obj.get('modified'), raw)
    assert collections == 1
    return rows


def stage(feed, binary, notebook, cache, rows, *, day, limit, after=None, prior=None):
    """Simulate only Get Objects. Stop and resume both traversals, then import offline."""
    args = [str(cache), '--endpoint', ENDPOINT, '--binary', str(binary), '--limit', str(limit),
            '--namespace', 'mitre.attack.ics', '--license', 'MITRE ATT&CK Terms of Use']
    if after:
        args.extend(['--after', str(after)])
    objects = [raw for _, raw in rows.values()]
    cursor = prior['last_added'] if prior else None
    sent = 0

    def date(index):
        return f'2026-11-{day:02d}T00:00:00.{index:06d}Z'

    def page(endpoint, **options):
        nonlocal sent
        assert endpoint == ENDPOINT and options['auth_env'] is None
        assert options['limit'] == limit and options['added_after'] == cursor
        assert options['next_token'] == (str(sent) if sent else None)
        start = sent
        sent = min(len(objects), start + limit)
        assert start < sent
        body = b'{"objects":[' + b',\n'.join(objects[start:sent]) + b']'
        if sent < len(objects):
            body += f',"more":true,"next":"{sent}"'.encode()
        body += b'}'
        assert len(body) <= options['max_bytes']
        return body, date(start), date(sent - 1)

    def invoke(*options):
        stdout = StringIO()
        with redirect_stdout(stdout):
            assert feed.main([*args, *options]) == 0
        return json.loads(stdout.getvalue())

    with patch.object(feed, 'fetch_page', page):
        partial = invoke('--fetch', '--max-pages', '1')
        assert partial['complete'] is False and sent == partial['received'] == limit
        review = invoke('--fetch')
    assert review['complete'] is True and review['last_added'] == date(len(rows) - 1)
    assert review['received'] == sent == len(rows)
    assert review['pages'] == (sent + limit - 1) // limit
    assert review['objects'] == sent + (prior['objects'] if prior else 0)
    assert review['after_review_id'] == (prior['review_id'] if prior else None)
    with patch.object(feed, 'fetch_page', side_effect=AssertionError('unexpected network request')):
        result = invoke('--sync', '--data-dir', str(notebook), '--review-id', review['review_id'])
    assert result['created'] is True and result['snapshot_id'] == review['snapshot_id']
    return review


def verify(cli, notebook, review, latest, previous):
    """Read every native result and compare each cited slice with its publisher bytes."""
    key = review['snapshot_id']
    snapshot = cli('verify', key)['snapshot']
    assert snapshot['snapshot_id'] == key and snapshot['sha256'] == review['sha256']
    assert snapshot['count'] == review['count'] == len(latest)
    assert snapshot['stix']['objects'] == review['objects'] == len(latest) + len(previous)
    assert snapshot['stix']['unresolved_references'] == review['unresolved_references']
    bundle = (notebook / 'originals-v1' / review['sha256']).read_bytes()
    assert len(bundle) == review['bytes'] and hashlib.sha256(bundle).hexdigest() == review['sha256']
    ids, citations = sorted(latest), []
    cursor = []
    for start in range(0, len(ids), 100):
        page = cli('search', key, '--limit', '100', *cursor)
        assert page['snapshot'] == snapshot
        for ident, row in zip(ids[start:start + 100], page['records'], strict=True):
            expected = [latest[ident]]
            if ident in previous:
                expected.append(previous[ident])
            for (modified, raw), record in zip(expected, [row, *row.get('previous_versions', [])], strict=True):
                assert record['id'] == ident and record.get('modified') == modified
                cite = record['citation']
                offset = cite['offset']
                assert cite['id'] == ident and offset >= 0 and cite['bytes'] == len(raw)
                assert cite['sha256'] == hashlib.sha256(raw).hexdigest()
                assert bundle[offset:offset + len(raw)] == raw
                citations.append((ident, offset, len(raw), cite['sha256']))
        assert (page['next_after'] is None) == (start + 100 >= len(ids))
        cursor = ['--after', page['next_after']]
    assert len(citations) == review['objects']
    encoded = json.dumps(sorted(citations), separators=(',', ':')).encode()
    return dict(pages=review['pages'], received=review['received'], records=len(ids),
                previous_versions=len(previous), checked_citations=len(citations),
                unresolved_references=review['unresolved_references'], bundle_sha256=review['sha256'],
                citations_sha256=hashlib.sha256(encoded).hexdigest())


def exercise(binary, publisher, work):
    assert run(binary, '--version').decode().strip() == f'tinybrain {VERSION}'
    spec = importlib.util.spec_from_file_location('taxii_feed', ROOT / 'scripts/taxii-feed.py')
    feed = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = feed
    spec.loader.exec_module(feed)
    old, new = (edition(publisher, version) for version in PUBLISHER)
    assert (len(old), len(new)) == (2565, 2569) and old.keys() <= new.keys()
    delta = {k: v for k, v in new.items() if k not in old or v[0] != old[k][0]}
    previous = {k: old[k] for k in delta if k in old}
    assert len(delta) == 16 and len(previous) == 12
    assert all(new[k][0] > v[0] for k, v in previous.items())
    assert all(new[k] == old[k] for k in old.keys() - previous.keys())

    notebook = work / 'notebook'
    read(binary, '--data-dir', notebook, 'init')

    def cli(*args):
        return read(binary, '--data-dir', notebook, 'datasets', *args)

    base = stage(feed, binary, notebook, work / 'base', old, day=1, limit=250)
    update = stage(feed, binary, notebook, work / 'update', delta, day=2, limit=1,
                   after=work / 'base', prior=base)
    assert base['snapshot_id'] != update['snapshot_id']
    # Verify both after the second sync so a replaced or mutated baseline fails.
    before = verify(cli, notebook, base, old, {})
    after = verify(cli, notebook, update, new, previous)
    assert (before['unresolved_references'], after['unresolved_references']) == (12, 0)
    diff = cli('diff', base['snapshot_id'], update['snapshot_id'], '--limit', '100')
    assert diff['next_after'] is None
    assert diff['counts'] == dict(added=4, changed=12, removed=0, unchanged=2553)
    assert diff['changes'] == [dict(id=k, change='changed' if k in old else 'added') for k in sorted(delta)]
    return dict(version=VERSION, binary_sha256=digest(binary), rehearsal_sha256=digest(Path(__file__)),
                taxii_feed_sha256=digest(ROOT / 'scripts/taxii-feed.py'),
                taxii_pages_sha256=digest(ROOT / 'scripts/taxii_pages.py'),
                publisher_sha256=PUBLISHER, synthetic_taxii=True, resumed_traversals=2,
                baseline=before, cumulative=after, diff=diff['counts'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, type=Path)
    parser.add_argument('--publisher', required=True, type=Path, help='directory with both ICS 20.0 and 20.1 files')
    opts = parser.parse_args()
    with package_workspace('tinybrain-taxii-updates-') as work:
        report = exercise(opts.binary.absolute(), opts.publisher, work)
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('run without Python optimization to enable verification')
    main()
