"""Verify, preview or synchronize local NVD CVE JSON 2.0 feeds. Only --fetch contacts NIST."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import gzip
import hashlib
from http.client import HTTPException
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
from urllib.request import build_opener, HTTPRedirectHandler
from uuid import UUID
import zlib

BASE = 'https://nvd.nist.gov/feeds/json/cve/2.0/'
MAX_META = 8192
MAX_JSON = 4 * 1024 ** 3
MAX_GZIP = 1024 ** 3
MAX_PREVIEW_CURSOR = 96
CHUNK = 1024 ** 2
WINDOW = timedelta(days=8)
ERRORS = (OSError, EOFError, ValueError, HTTPException, zlib.error,
          subprocess.CalledProcessError, KeyboardInterrupt)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError('NVD download redirected, refusing to follow')


def download(name):
    response = build_opener(NoRedirect()).open(BASE + name, timeout=60)
    if response.status != 200:
        response.close()
        raise ValueError(f'expected HTTP 200 for {name}')
    return response


def timestamp(stamp):
    if (not isinstance(stamp, str) or len(stamp) > 64
            or not re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:[0-5]\d)', stamp)):
        raise ValueError('invalid META timestamp')
    return datetime.fromisoformat(stamp.replace('Z', '+00:00'))


def parse_meta(data):
    if len(data) > MAX_META:
        raise ValueError('oversized META')
    fields = {}
    for line in data.decode('ascii').splitlines():
        key, sep, value = line.partition(':')
        if not sep or key in fields:
            raise ValueError('malformed or duplicate META field')
        fields[key] = value
    if fields.keys() != {'lastModifiedDate', 'size', 'zipSize', 'gzSize', 'sha256'}:
        raise ValueError('unexpected META fields')
    timestamp(fields['lastModifiedDate'])
    if not re.fullmatch('[a-fA-F0-9]{64}', fields['sha256']):
        raise ValueError('invalid META SHA-256')
    fields['sha256'] = fields['sha256'].lower()
    for key, limit in [('size', MAX_JSON), ('gzSize', MAX_GZIP), ('zipSize', MAX_GZIP)]:
        if not re.fullmatch('[1-9][0-9]{0,9}', fields[key]) or int(fields[key]) > limit:
            raise ValueError(f'invalid META {key}')
        fields[key] = int(fields[key])
    return fields


def exists(path, directory=False):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    expected = stat.S_ISDIR if directory else stat.S_ISREG
    if not expected(info.st_mode) or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError(f'unsafe file type at {path}')
    return True


@contextmanager
def publish(path):
    # Link only after verification. A concurrent writer cannot be overwritten.
    temporary = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    try:
        with temporary:
            yield temporary
            temporary.flush()
            os.fsync(temporary.fileno())
        os.link(temporary.name, path)
    finally:
        os.unlink(temporary.name)


def transfer(stream, expected, output=None, sha256=None):
    digest = hashlib.sha256()
    remaining = expected
    while chunk := stream.read(min(CHUNK, remaining + 1)):
        remaining -= len(chunk)
        if remaining < 0:
            raise ValueError('file larger than META size')
        if sha256:
            digest.update(chunk)
        if output:
            output.write(chunk)
    if remaining:
        raise ValueError('file shorter than META size')
    if sha256 and digest.hexdigest() != sha256:
        raise ValueError('uncompressed SHA-256 differs from META')


def read_meta(path, fetch):
    if not fetch and not exists(path):
        raise ValueError(f'missing {path.name} (offline)')
    with (download(path.name) if fetch else path.open('rb')) as stream:
        return stream.read(MAX_META + 1)


def describe(year, raw):
    fields = parse_meta(raw)
    return dict(year=year, source=f'{BASE}nvdcve-2.0-{year}.json.gz',
                meta_sha256=hashlib.sha256(raw).hexdigest(), last_modified=fields['lastModifiedDate'],
                sha256=fields['sha256'], bytes=fields['size'], downloaded=False)


def verify(directory, year, fetch, raw=None):
    stem = f'nvdcve-2.0-{year}'
    meta = directory / (stem + '.meta')
    feed = directory / (stem + '.json')
    archive = directory / (stem + '.json.gz')
    if raw is None:
        raw = read_meta(meta, fetch)
    fields = parse_meta(raw)
    local = exists(meta)
    if local:
        saved = read_meta(meta, False)
        if parse_meta(saved) != fields:
            raise ValueError('NVD META changed, use a fresh directory')
        raw = saved
    elif not fetch:
        raise ValueError(f'missing {meta.name} (offline)')

    downloaded = False
    if exists(feed):
        with feed.open('rb') as stream:
            transfer(stream, fields['size'], sha256=fields['sha256'])
    else:
        compressed = exists(archive)
        if not compressed and not fetch:
            raise ValueError(f'missing {feed.name} or {archive.name} (offline)')
        with (archive.open('rb') if compressed else tempfile.TemporaryFile(dir=directory)) as stream:
            if compressed:
                if os.fstat(stream.fileno()).st_size != fields['gzSize']:
                    raise ValueError('gzip size differs from META')
            else:
                with download(archive.name) as response:
                    transfer(response, fields['gzSize'], output=stream)
                stream.seek(0)
                downloaded = True
            with publish(feed) as output, gzip.GzipFile(fileobj=stream, mode='rb') as decoded:
                transfer(decoded, fields['size'], output, fields['sha256'])
    if not local:
        with publish(meta) as output:
            output.write(raw)
    return {**describe(year, raw), 'file': str(feed), 'downloaded': downloaded}


def datasets(args, *command):
    result = subprocess.run([args.binary.absolute(), '--data-dir', args.data_dir, 'datasets', *command],
                            stdout=subprocess.PIPE, check=True)
    report = json.loads(result.stdout)
    if not isinstance(report, dict):
        raise ValueError('unexpected TinyBrain response')
    return report


def canonical_id(receipt):
    return f"nvd-{receipt['year']}-{receipt['sha256']}"


def match_snapshot(receipt, snapshot, created):
    if (not isinstance(snapshot, dict) or type(created) is not bool
            or snapshot.get('snapshot_id') != canonical_id(receipt)
            or snapshot.get('parser') != 'tinybrain.nvd-cve.v1'
            or type(snapshot.get('bytes')) is not int
            or any(snapshot.get(k) != receipt[k] for k in ('source', 'sha256', 'bytes'))
            or type(snapshot.get('count')) is not int or snapshot['count'] < 0):
        raise ValueError('TinyBrain snapshot does not match the NVD source and META')
    receipt.update(snapshot_id=snapshot['snapshot_id'], records=snapshot['count'], created=created,
                   edition=snapshot.get('edition'))


def check_owner(record, owner):
    if not isinstance(record, dict) or record.get('engagement_id') != owner:
        raise ValueError('TinyBrain engagement changed during NVD synchronization')


def import_year(args, receipt, owner=None):
    report = datasets(args, 'import-nvd', canonical_id(receipt), '--file', receipt['file'],
                      '--source', receipt['source'], '--sha256', receipt['sha256'],
                      *(['--expected-engagement', owner] if owner else []))
    if report.get('complete') is not True:
        raise ValueError('incomplete TinyBrain import receipt')
    if owner:
        check_owner(report.get('snapshot'), owner)
    match_snapshot(receipt, report.get('snapshot'), report.get('created'))


def find_completed(args, feeds, owner):
    # Only completed datasets appear in the list. Interrupted imports will be
    # retried under the same ID, source and digest.
    missing = {canonical_id(f): f for f in feeds}
    after = ''
    while missing:
        page = datasets(args, 'list', '--limit', '100', *(['--after', after] if after else []))
        check_owner(page, owner)
        if not isinstance(page.get('snapshots'), list):
            raise ValueError('invalid dataset list')
        for snapshot in page['snapshots']:
            check_owner(snapshot, owner)
            if not isinstance(snapshot.get('snapshot_id'), str):
                raise ValueError('invalid dataset receipt')
            receipt = missing.pop(snapshot['snapshot_id'], None)
            if receipt is not None:
                match_snapshot(receipt, snapshot, False)
        cursor = page.get('next_after')
        if cursor is None:
            break
        if not isinstance(cursor, str) or cursor <= after:
            raise ValueError('invalid dataset continuation')
        after = cursor


def validate_status(state):
    owner = state.get('engagement_id')
    if not isinstance(owner, str) or str(UUID(owner)) != owner:
        raise ValueError('invalid NVD engagement UUID')
    if type(state.get('revision')) is not int or state['revision'] < 0 or 'set_id' not in state:
        raise ValueError('invalid NVD status')
    validate_members(state)
    set_id = state['set_id']
    if state['revision'] == 0:
        if set_id is not None or state['annual'] or state['modified']:
            raise ValueError('invalid empty NVD status')
    elif not isinstance(set_id, str) or not re.fullmatch('[0-9a-f]{64}', set_id) or not state['annual']:
        raise ValueError('invalid NVD set identity')
    return state


def validate_members(state):
    years = set()
    for kind in ('annual', 'modified'):
        if not isinstance(state.get(kind), list):
            raise ValueError('invalid NVD selection')
        for entry in state[kind]:
            if (not isinstance(entry, dict) or not isinstance(entry.get('snapshot_id'), str)
                    or not isinstance(entry.get('sha256'), str)
                    or not re.fullmatch('[0-9a-f]{64}', entry['sha256'])):
                raise ValueError('invalid NVD set member')
            if kind == 'annual':
                if type(entry.get('year')) is not int or entry['year'] in years:
                    raise ValueError('invalid NVD set year')
                years.add(entry['year'])
            if kind == 'modified' or entry.get('last_modified') is not None:
                timestamp(entry.get('last_modified'))


def compare_meta(summary, receipt, previous):
    before = summary['before']
    old_hash, old_stamp = previous.get('sha256'), previous.get('last_modified')
    incoming = timestamp(receipt['last_modified'])
    elapsed = incoming - timestamp(old_stamp) if old_stamp else None
    same = old_hash == receipt['sha256']
    change = 'new' if not previous else 'changed'
    if same:
        # Annual sync selects the canonical acquisition and exact META string.
        # Count a change of attribution even when the underlying bytes match.
        new_selection = receipt['year'] != 'modified' and (
            previous['snapshot_id'] != canonical_id(receipt) or old_stamp != receipt['last_modified'])
        change = 'metadata' if elapsed != timedelta(0) or new_selection else 'unchanged'
    receipt.update(previous_sha256=old_hash, previous_last_modified=old_stamp, change=change)
    summary['changed'] += int(change != 'unchanged')
    if receipt['year'] != 'modified':
        if elapsed is not None and (elapsed < timedelta(0) or (not elapsed and not same)):
            return 'Annual META rollback or conflict. Check the selected edition.'
        return

    # Only successive modified feeds have an eight-day continuity requirement.
    # An old annual file may simply have received no recent changes.
    summary['stale_window'] = (datetime.now(timezone.utc) - incoming >= WINDOW
                               or (elapsed is not None and elapsed < timedelta(0)))
    summary['window_gap'] = elapsed is not None and elapsed >= WINDOW
    if same and elapsed:
        return 'Modified META timestamp differs for the same SHA-256. Check the source.'
    if not same and elapsed is not None and elapsed <= timedelta(0):
        return 'Modified META did not advance. Check the source for a newer window.'
    if summary['window_gap'] or (not same and len(before['modified']) >= 32):
        summary['rebase_required'] = True
        reason = ('Modified window gap of at least 8 days.' if summary['window_gap']
                  else 'The active set already has 32 modified feeds.')
        return reason + ' Refresh every pinned annual file with --sync --rebase.'
    if not before['annual']:
        return 'Sync an annual baseline before adding a modified feed.'
    if not previous and any(row.get('last_modified') and timestamp(row['last_modified']) > incoming
                            for row in before['annual']):
        return 'Modified META predates the annual baseline. Check the source for a newer window.'


def plan(args, selected, summary):
    before = validate_status(datasets(args, 'nvd-status'))
    summary.update(before=before, after=before, changed=0, reused=0, created=False,
                   mode='check' if args.check else 'preview' if args.preview else 'sync')
    previous = {entry['year']: entry for entry in before['annual']}
    if args.modified:
        if not args.check and not previous:
            raise ValueError('sync an annual baseline before adding a modified feed')
        if before['modified']:
            previous['modified'] = before['modified'][-1]
    else:
        if previous.keys() - set(selected):
            raise ValueError('include every pinned year in the annual selection')
        summary['rebase_required'] = bool(before['modified'])
        if args.sync and before['modified'] and not args.rebase:
            raise ValueError('annual refresh drops modified history from the active set, use --rebase')

    # Fix the exact META bytes for the whole request before importing anything.
    metadata = {}
    if not args.fetch and not exists(args.directory, directory=True):
        raise ValueError('expected an existing feed directory')
    for year in selected:
        summary['failed_year'] = year
        raw = read_meta(args.directory / f'nvdcve-2.0-{year}.meta', args.fetch)
        receipt = describe(year, raw)
        receipt['snapshot_id'] = canonical_id(receipt)
        problem = compare_meta(summary, receipt, previous.get(year, {}))
        summary['feeds'].append(receipt)
        if problem:
            receipt['sync_blocked'] = problem
            if not args.check:
                raise ValueError(problem)
        metadata[year] = raw
    summary.pop('failed_year')
    return metadata


def selection_flags(args, summary):
    before = summary['before']
    flags = ['--base', str(before['revision']), '--expected-engagement', before['engagement_id']]
    if before['revision']:
        flags.extend(['--base-set-id', before['set_id']])
    if args.modified:
        feed = summary['feeds'][0]
        # Equal rolling bytes at the same instant cannot be appended again.
        # Review the active acquisition, including any manually chosen ID.
        if feed['change'] == 'unchanged':
            feed = before['modified'][-1]
        flags.extend(['--modified', feed['snapshot_id'], '--modified-at', feed['last_modified']])
    else:
        if before['modified'] and (args.rebase or args.preview):
            flags.append('--rebase')
        for feed in summary['feeds']:
            year = feed['year']
            flags.extend(['--annual', f"{year}={feed['snapshot_id']}",
                          '--annual-at', f"{year}={feed['last_modified']}"])
    return flags


def match_selection(args, summary, result):
    before = summary['before']
    changed = any(result[k] != before[k] for k in ('annual', 'modified'))
    if args.modified:
        windows = result['modified']
        if (result['annual'] != before['annual'] or not windows
                or (changed and windows[:-1] != before['modified'])):
            raise ValueError('unexpected NVD baseline or modified history')
        if summary['feeds'][0]['change'] == 'unchanged':
            if changed:
                raise ValueError('unexpected change to an unchanged modified feed')
            return False
        members = windows[-1:]
    else:
        members = result['annual']
        if result['modified'] or [m['year'] for m in members] != [f['year'] for f in summary['feeds']]:
            raise ValueError('unexpected NVD annual selection')
    for member, receipt in zip(members, summary['feeds'], strict=True):
        if any(member.get(k) != receipt[k] for k in ('snapshot_id', 'sha256', 'last_modified')):
            raise ValueError('NVD selection does not match the requested snapshots')
    return changed


def preview(args, summary):
    before = summary['before']
    flags = selection_flags(args, summary)
    if args.limit is not None:
        flags.extend(['--limit', str(args.limit)])
    if args.after is not None:
        flags.extend(['--after', args.after])
    result = datasets(args, 'preview-nvd', *flags)
    check_owner(result, before['engagement_id'])
    validate_members(result)
    changed = match_selection(args, summary, result)
    if (result.get('format') != 'tinybrain.nvd-preview.v1'
            or type(result.get('base')) is not int or result['base'] != before['revision']
            or 'base_set_id' not in result or result['base_set_id'] != before['set_id']
            or result.get('would_publish') is not changed
            or not isinstance(result.get('review_id'), str) or not re.fullmatch('[0-9a-f]{64}', result['review_id'])):
        raise ValueError('unexpected NVD preview receipt')

    def valid_counts(counts, keys):
        return isinstance(counts, dict) and all(type(counts.get(k)) is int and counts[k] >= 0 for k in keys)

    kinds = ('added', 'removed', 'newer', 'older', 'conflicting', 'resolved')
    if (not valid_counts(result.get('totals'), (*kinds, 'unchanged')) or 'unreconciled' not in result
            or (result['unreconciled'] is not None) != summary.get('rebase_required', False)
            or (result['unreconciled'] is not None
                and not valid_counts(result['unreconciled'], ('missing', 'older', 'conflicting')))):
        raise ValueError('invalid NVD preview counts')
    changes = result.get('changes')
    cursor = result.get('next_after')
    total_changes = sum(result['totals'][kind] for kind in kinds)
    if (not isinstance(changes, list) or len(changes) > min(args.limit or 100, total_changes)
            or (not changed and total_changes) or 'next_after' not in result
            or (cursor is not None and (not isinstance(cursor, str) or not cursor.strip()
                                        or len(cursor) > MAX_PREVIEW_CURSOR or not changes or cursor == args.after))):
        raise ValueError('invalid NVD preview page')
    last = ''
    for change in changes:
        if (not isinstance(change, dict) or change.get('change') not in kinds
                or not isinstance(change.get('cve'), str) or not re.fullmatch('CVE-[0-9]{4}-[0-9]{4,19}', change['cve'])
                or change['cve'] <= last
                or not all(isinstance(change.get(k), list) for k in ('before', 'after'))):
            raise ValueError('invalid NVD preview change')
        last = change['cve']
    summary['preview'] = result


def pin(args, summary):
    before = summary['before']
    flags = selection_flags(args, summary)
    if args.review_id:
        flags.extend(['--review-id', args.review_id])
    result = validate_status(datasets(args, 'pin-nvd', *flags))
    check_owner(result, before['engagement_id'])
    created = result.pop('created', None)
    if args.review_id and result.pop('review_id', None) != args.review_id:
        raise ValueError('NVD publication does not match the reviewed selection')
    changed = match_selection(args, summary, result)
    # An unchanged reviewed selection still needs a native check of the review ID.
    if not changed:
        if not args.review_id or created is not False or result != before:
            raise ValueError('unexpected unchanged NVD publication receipt')
    # A concurrent identical publication can return created=false at base+1.
    elif (type(created) is not bool or result['revision'] != before['revision'] + 1
          or 'previous_set_id' not in result or result['previous_set_id'] != before['set_id']):
        raise ValueError('unexpected NVD publication receipt')
    if args.review_id:
        summary['review_id'] = args.review_id
    if not changed:
        return
    summary.update(after=result, created=created)
    counts = result.get('unreconciled')
    if args.rebase and isinstance(counts, dict):
        summary['unreconciled'] = counts
        if any(counts.get(k, 0) for k in ('missing', 'older', 'conflicting')):
            warning = (f"Annual rebase left unreconciled records {json.dumps(counts)}. "
                       f"Reproduce previous answers with --set-id {before['set_id']}.")
            summary['warning'] = warning
            print(f'Warning: {warning}', file=sys.stderr)


def process(args, selected, summary):
    metadata = {}
    owner = None
    stage = args.sync or args.preview
    if stage or args.check:
        metadata = plan(args, selected, summary)
        if args.check:
            return
        owner = summary['before']['engagement_id']
        find_completed(args, summary['feeds'], owner)
    for position, year in enumerate(selected, 1):
        summary['failed_year'] = year
        if sys.stderr.isatty():
            print(f'[{position}/{len(selected)}] Verifying NVD {year}', file=sys.stderr)
        receipt = summary['feeds'][position - 1] if stage else {}
        if 'records' in receipt:
            summary['reused'] += 1
        else:
            directory = args.directory
            if args.fetch:
                directory.mkdir(parents=True, exist_ok=True)
                exists(directory, directory=True)
                if stage:
                    directory /= receipt['sha256']
                    if directory.resolve().is_relative_to(args.data_dir.resolve()):
                        raise ValueError('store feed files outside the TinyBrain notebook')
                    directory.mkdir(exist_ok=True)
            if not exists(directory, directory=True):
                raise ValueError('expected an existing feed directory')
            receipt.update(verify(directory, year, args.fetch, metadata.get(year)))
            if not stage:
                summary['feeds'].append(receipt)
            summary['verified'] += 1
            summary['downloaded'] += int(receipt['downloaded'])
            if args.binary:
                import_year(args, receipt, owner)
                summary['imported'] += 1
        if args.binary:
            summary['records'] += receipt['records']
            if sys.stderr.isatty():
                action = 'Imported' if receipt['created'] else 'Reused'
                print(f"  {action} {receipt['records']:,} records ({summary['records']:,} total)",
                      file=sys.stderr)
    summary.pop('failed_year')
    if args.preview:
        preview(args, summary)
    elif args.sync:
        if args.review_id or summary['changed'] or summary.get('rebase_required'):
            pin(args, summary)
        elif validate_status(datasets(args, 'nvd-status')) != summary['before']:
            raise ValueError('NVD set changed during sync, retry against the current revision')


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('directory', type=Path, help='folder of nvdcve-2.0-YEAR.meta and .json or .json.gz files')
    years = parser.add_mutually_exclusive_group(required=True)
    years.add_argument('--year', type=int, action='append', help='select a year (repeatable)')
    years.add_argument('--all', action='store_true', help='select every year since 2002')
    years.add_argument('--modified', action='store_true', help='select the rolling modified feed')
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--sync', action='store_true', help='import and pin the complete selection')
    modes.add_argument('--check', action='store_true', help='compare META with the current set without writing')
    modes.add_argument('--preview', action='store_true',
                       help='import missing snapshots and compare records without changing the active selection')
    parser.add_argument('--limit', type=int, help='maximum preview changes per page (1 to 100)')
    parser.add_argument('--after', help='continue the same preview with its next_after cursor')
    parser.add_argument('--review-id', help='require --sync to match the review_id from --preview')
    parser.add_argument('--rebase', action='store_true', help='allow annual sync to replace modified overlays')
    parser.add_argument('--fetch', action='store_true', help='read NIST META and, except in --check, missing feeds')
    parser.add_argument('--binary', type=Path, help='also import each verified file using this TinyBrain executable')
    parser.add_argument('--data-dir', type=Path, help='initialized notebook for --binary')
    args = parser.parse_args()
    if bool(args.binary) != bool(args.data_dir):
        parser.error('--binary and --data-dir must be supplied together')
    if (args.sync or args.preview or args.check) and not args.binary:
        parser.error('--sync, --preview and --check require --binary and --data-dir')
    if args.modified and not (args.sync or args.preview or args.check):
        parser.error('--modified requires --sync, --preview or --check')
    if args.rebase and (not (args.sync or args.preview) or args.modified):
        parser.error('--rebase requires an annual --sync or --preview')
    if not args.preview and (args.limit is not None or args.after is not None):
        parser.error('--limit and --after require --preview')
    if args.limit is not None and not 1 <= args.limit <= 100:
        parser.error('--limit must be between 1 and 100')
    if args.after is not None and (not args.after.strip() or len(args.after) > MAX_PREVIEW_CURSOR):
        parser.error('--after requires a valid preview cursor')
    if args.review_id is not None and (not args.sync or not re.fullmatch('[0-9a-f]{64}', args.review_id)):
        parser.error('--review-id requires --sync and a lowercase SHA-256')
    if args.data_dir and args.directory.resolve().is_relative_to(args.data_dir.resolve()):
        parser.error('store feed files outside the TinyBrain notebook')
    current = datetime.now(timezone.utc).year
    selected = list(range(2002, current + 1)) if args.all else sorted(set(args.year or []))
    if args.modified:
        selected = ['modified']
    elif selected[0] < 2002 or selected[-1] > current:
        parser.error(f'years must be between 2002 and {current}')

    feeds = []
    summary = dict(complete=False, requested=len(selected), fetch=args.fetch, verified=0, downloaded=0,
                   imported=0, records=0 if args.binary else None, feeds=feeds)
    try:
        process(args, selected, summary)
    except ERRORS as error:
        summary.update(error=str(error) or 'interrupted')
        if (args.sync or args.preview) and 'before' in summary:
            try:
                current = validate_status(datasets(args, 'nvd-status'))
                check_owner(current, summary['before']['engagement_id'])
                summary['after'] = current
            except ERRORS:
                summary['after'] = None
        print(json.dumps(summary))
        return 1
    summary['complete'] = True
    print(json.dumps(summary))
    return 0


if __name__ == '__main__':
    sys.exit(main())
