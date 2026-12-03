"""Check a native release ZIP against session imports and backups made by the published alpha.1."""
import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import tomllib
import zipfile

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / 'tests' / 'fixtures'
BASELINE = '4.0.0-alpha.1'


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def run(binary, *args):
    return subprocess.check_output([binary, *args], timeout=60)


def read(binary, *args):
    return json.loads(run(binary, *args))


def extract_binary(archive, directory, target, version):
    name = 'tinybrain.exe' if 'windows' in target else 'tinybrain'
    with zipfile.ZipFile(archive) as package:
        build = json.loads(package.read('build.json'))
        assert build['target'] == target and build['version'] == version, 'Unexpected package identity'
        binary = Path(package.extract(name, directory))
    assert digest(binary) == build['binary_sha256'], 'Executable digest mismatch'
    binary.chmod(0o700)
    assert run(binary, '--version').decode().strip() == f'tinybrain {version}'
    return binary


def upgrade(binary, source, engagement, identity):
    entries = read(binary, 'migration', 'import-entries', source, '--into', engagement)
    links = read(binary, 'migration', 'import-relationships', source, '--into', engagement)
    for receipt in (entries, links):
        assert receipt['engagement_id'] == identity and receipt['source_sha256'] == digest(source)
    assert entries['new_entries'] == entries['verified_entries'] == 2 and entries['verified_attachments'] == 3
    assert links['new_relationships'] == links['verified_relationships'] == 2
    assert links['cross_session_relationships'] == links['missing_target_endpoints'] == 1

    with closing(sqlite3.connect(source.as_uri() + '?mode=ro&immutable=1', uri=True)) as db:
        collection = db.execute("SELECT id FROM _collections WHERE name='memory_entries'").fetchone()[0]
        owners = dict(db.execute('SELECT id,session_id FROM memory_entries'))
        for entry, cover, pages in db.execute('SELECT id,cover,pages FROM memory_entries'):
            fields = ([('cover', cover)] if cover else []) + [('pages', name) for name in json.loads(pages)]
            shown = read(binary, '--data-dir', engagement, 'memory-entry', 'show', entry)
            assert shown['engagement_id'] == identity and shown['session_id'] == owners[entry]
            assert [(a['field'], a['name']) for a in shown.get('attachments', [])] == fields
            for field, name in fields:
                original = source.parent / 'storage' / collection / entry / name
                assert run(binary, '--data-dir', engagement, 'memory-entry', 'get-file', entry, field, name) == original.read_bytes()
        for link, left, right in db.execute('SELECT id,source_id,target_id FROM relationships'):
            shown = read(binary, '--data-dir', engagement, 'relationship', 'show', link)
            assert shown['engagement_id'] == identity and shown['relationship_id'] == link
            assert shown['source'] == {'entry_id': left, 'session_id': owners.get(left)}
            assert shown['target'] == {'entry_id': right, 'session_id': owners.get(right)}
            assert shown['missing_endpoints'] == [role for role, entry in [('source', left), ('target', right)] if entry not in owners]


def check(target, previous, candidate, work):
    sums = (FIXTURES / f'v{BASELINE}-SHA256SUMS').read_text().splitlines()
    published = {name: checksum for checksum, name in (line.split() for line in sums)}
    assert digest(previous) == published[f'tinybrain-{target}.zip'], 'Published alpha.1 ZIP digest mismatch'
    version = tomllib.loads((ROOT / 'Cargo.toml').read_text())['package']['version']
    old = extract_binary(previous, work / 'previous', target, BASELINE)
    new = extract_binary(candidate, work / 'candidate', target, version)
    source_dir = work / 'pb_data'
    with zipfile.ZipFile(FIXTURES / 'ff724f1-pb022-entry-files.zip') as fixture:
        fixture.extractall(source_dir)
    source = source_dir / 'data.db'
    originals = {p.relative_to(source_dir): digest(p) for p in source_dir.rglob('*') if p.is_file()}
    engagement, backup, restored = work / 'engagement', work / 'backup', work / 'restored'
    identity = read(old, 'migration', 'import-sessions', source, '--into', engagement)['engagement_id']
    assert read(old, '--data-dir', engagement, 'backup', '--into', backup)['format'] == 'tinybrain.backup.v1'
    assert read(new, '--data-dir', restored, 'restore', '--from', backup)['engagement_id'] == identity
    for destination in (engagement, restored):
        upgrade(new, source, destination, identity)
    assert originals == {p.relative_to(source_dir): digest(p) for p in source_dir.rglob('*') if p.is_file()}
    print(f'{target} upgraded an alpha.1 engagement and its v1 backup to {version}. '
          'Entries, original attachment bytes, directed relationships and source preservation verified.')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Compatibility checks require Python assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target')
    parser.add_argument('previous', type=Path)
    parser.add_argument('candidate', type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='tinybrain-alpha-upgrade-') as tmp:
        check(args.target, args.previous, args.candidate, Path(tmp).resolve())
