"""Reopen a published Beta 7 full-text index, append a record and test both recovery paths."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path

from mcp_test_client import VERSION, mcp_client
from upgrade_evidence import BETA7, search_scenario_hashes
from upgrade_packages import digest, extract_binary, file_hashes, package_workspace, published_binary, read


ORIGINALS = {'page-a': b'quartz mineral', 'page-b': b'graphite mineral'}
APPEND = {'page-c': b'feldspar mineral'}
QUERIES = ('quartz', 'graphite', 'feldspar', 'mineral', 'absentterm')


def call(request, tool, **args):
    result = request('tools/call', dict(name=tool, arguments=args))['result']
    assert not result.get('isError'), result
    return result['structuredContent']


def store(binary, version, notebook, pages):
    with mcp_client(binary, notebook, os.environ.copy(), allow_write=True, expected_version=version) as writer:
        for key, content in pages.items():
            receipt = call(writer, 'store_observation', id=key, source=f'Notebook {key}',
                           content_base64=base64.b64encode(content).decode())
            assert receipt['created'] and receipt['sha256'] == hashlib.sha256(content).hexdigest()


def search(binary, version, notebook, owner, pages):
    # Both readers start after the writer closes. A read must not rebuild the index on disk.
    before = file_hashes(notebook)
    results = {}
    with mcp_client(binary, notebook, os.environ.copy(), expected_version=version) as reader:
        for key, content in pages.items():
            item = call(reader, 'read_artifact', id=key)
            assert item['engagement_id'] == owner and item['observation_id'] == key
            assert item['source'] == f'Notebook {key}' and item['sha256'] == hashlib.sha256(content).hexdigest()
            assert base64.b64decode(item['content_base64'], validate=True) == content
        for term in QUERIES:
            # The shared term can produce tied scores. Compare every hit without assuming a tie order.
            expected = sorted(key for key, content in pages.items() if term.encode() in content.split())
            cli = read(binary, '--data-dir', notebook, 'search', term)['hits']
            mcp = call(reader, 'search_observations', query=term)['hits']
            rows = sorted(cli, key=lambda hit: hit['key'])
            assert [hit['key'] for hit in rows] == expected, (version, term, rows)
            assert all(hit['source'] == f'Notebook {hit["key"]}' for hit in rows)
            assert sorted(mcp, key=lambda hit: hit['key']) == rows
            results[term] = rows
    assert file_hashes(notebook) == before
    return results


def exercise(previous, candidate, work):
    live, backup, upgraded, current, restored, rollback = (
        work / name for name in ('original', 'backup', 'upgraded', 'current', 'restored', 'rollback'))
    owner = read(previous, '--data-dir', live, 'init')['engagement_id']
    store(previous, BETA7, live, ORIGINALS)
    reference = search(previous, BETA7, live, owner, ORIGINALS)
    saved = read(previous, '--data-dir', live, 'backup', '--into', backup)
    preserved = file_hashes(live), file_hashes(backup)

    # Keep the original read-only. Only append to a separately restored working copy.
    assert search(candidate, VERSION, live, owner, ORIGINALS) == reference
    assert read(candidate, '--data-dir', upgraded, 'restore', '--from', backup) == saved
    assert search(candidate, VERSION, upgraded, owner, ORIGINALS) == reference
    store(candidate, VERSION, upgraded, APPEND)
    combined = ORIGINALS | APPEND
    updated = search(candidate, VERSION, upgraded, owner, combined)
    for term in QUERIES:
        assert [hit for hit in updated[term] if hit['key'] in ORIGINALS] == reference[term]
    snapshot = read(candidate, '--data-dir', upgraded, 'backup', '--into', current)
    assert read(candidate, '--data-dir', restored, 'restore', '--from', current) == snapshot
    assert search(candidate, VERSION, restored, owner, combined) == updated

    # The old executable must never open a notebook written by the candidate.
    assert (file_hashes(live), file_hashes(backup)) == preserved
    assert read(previous, '--data-dir', rollback, 'restore', '--from', backup) == saved
    assert search(previous, BETA7, rollback, owner, ORIGINALS) == reference
    assert (file_hashes(live), file_hashes(backup)) == preserved


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target')
    parser.add_argument('archive', nargs='?', type=Path)
    parser.add_argument('--binary', type=Path)
    parser.add_argument('--beta7', required=True, type=Path)
    parser.add_argument('--receipt', type=Path)
    args = parser.parse_args()
    if bool(args.archive) == bool(args.binary):
        parser.error('provide TARGET ARCHIVE or TARGET --binary PATH')
    with package_workspace('tinybrain-search-') as work:
        previous = published_binary(args.target, args.beta7, work, BETA7)
        candidate = (args.binary.absolute() if args.binary else
                     extract_binary(args.archive, work / 'bin', args.target, VERSION))
        exercise(previous, candidate, work)
        if args.receipt:
            hashes = search_scenario_hashes()
            report = dict(format='tinybrain.search-upgrade.v1', target=args.target, baseline=BETA7,
                          version=VERSION, synthetic=True, queries=len(QUERIES),
                          previous_zip_sha256=digest(args.beta7), candidate_binary_sha256=digest(candidate),
                          candidate_zip_sha256=digest(args.archive) if args.archive else None,
                          scenario_sha256=hashes, rehearsal_sha256=hashes['rehearse-search-upgrade.py'],
                          beta7_index_verified=True,
                          append_verified=True, restart_verified=True, restored_mcp_verified=True,
                          rollback_verified=True, reads_preserved_files=True)
            with args.receipt.open('x', encoding='utf-8') as stream:
                json.dump(report, stream, indent=2, sort_keys=True)
                stream.write('\n')
    print('Passed Beta 7 full-text index upgrade, append, restart, CLI and MCP search, restore and rollback.')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run without Python optimization to enable verification')
    main()
