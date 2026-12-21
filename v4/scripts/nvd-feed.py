"""Verify NVD CVE JSON 2.0 annual files locally. Only --fetch contacts NIST."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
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
import zlib

BASE = 'https://nvd.nist.gov/feeds/json/cve/2.0/'
MAX_META = 8192
MAX_JSON = 4 * 1024 ** 3
MAX_GZIP = 1024 ** 3
CHUNK = 1024 ** 2


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError('NVD download redirected, refusing to follow')


def download(name):
    response = build_opener(NoRedirect()).open(BASE + name, timeout=60)
    if response.status != 200:
        response.close()
        raise ValueError(f'expected HTTP 200 for {name}')
    return response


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
    stamp = fields['lastModifiedDate']
    if not re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:[0-5]\d)', stamp):
        raise ValueError('invalid META timestamp')
    datetime.fromisoformat(stamp.replace('Z', '+00:00'))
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


def verify(directory, year, fetch):
    stem = f'nvdcve-2.0-{year}'
    meta = directory / (stem + '.meta')
    feed = directory / (stem + '.json')
    archive = directory / (stem + '.json.gz')
    local = exists(meta)
    if local:
        with meta.open('rb') as stream:
            raw = stream.read(MAX_META + 1)
        fields = parse_meta(raw)
    elif not fetch:
        raise ValueError(f'missing {meta.name} (offline)')
    if fetch:
        with download(meta.name) as response:
            remote = response.read(MAX_META + 1)
        checked = parse_meta(remote)
        if local and fields != checked:
            raise ValueError('NVD META changed, use a fresh directory')
        if not local:
            raw, fields = remote, checked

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
    return dict(year=year, file=str(feed), source=BASE + archive.name,
                meta_sha256=hashlib.sha256(raw).hexdigest(), last_modified=fields['lastModifiedDate'],
                sha256=fields['sha256'], bytes=fields['size'], downloaded=downloaded)


def import_year(binary, data_dir, receipt):
    snapshot_id = f"nvd-{receipt['year']}-{receipt['sha256']}"
    result = subprocess.run([binary, '--data-dir', data_dir, 'datasets', 'import-nvd', snapshot_id,
                             '--file', receipt['file'], '--source', receipt['source'],
                             '--sha256', receipt['sha256']], stdout=subprocess.PIPE, check=True)
    report = json.loads(result.stdout)
    snapshot = report.get('snapshot') if isinstance(report, dict) else None
    if (not isinstance(snapshot, dict) or report.get('complete') is not True
            or type(report.get('created')) is not bool or snapshot.get('snapshot_id') != snapshot_id
            or snapshot.get('sha256') != receipt['sha256']
            or type(snapshot.get('count')) is not int or snapshot['count'] < 0):
        raise ValueError('unexpected or incomplete TinyBrain import receipt')
    receipt.update(snapshot_id=snapshot_id, records=snapshot['count'], created=report['created'],
                   edition=snapshot.get('edition'))


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('directory', type=Path, help='folder of nvdcve-2.0-YEAR.meta and .json or .json.gz files')
    years = parser.add_mutually_exclusive_group(required=True)
    years.add_argument('--year', type=int, action='append', help='select a year (repeatable)')
    years.add_argument('--all', action='store_true', help='select every year since 2002')
    parser.add_argument('--fetch', action='store_true', help='check NIST META and download missing annual files')
    parser.add_argument('--binary', type=Path, help='also import each verified file using this TinyBrain executable')
    parser.add_argument('--data-dir', type=Path, help='initialized notebook for --binary')
    args = parser.parse_args()
    if bool(args.binary) != bool(args.data_dir):
        parser.error('--binary and --data-dir must be supplied together')
    if args.data_dir and args.directory.resolve().is_relative_to(args.data_dir.resolve()):
        parser.error('store feed files outside the TinyBrain notebook')
    current = datetime.now(timezone.utc).year
    selected = list(range(2002, current + 1)) if args.all else sorted(set(args.year))
    if selected[0] < 2002 or selected[-1] > current:
        parser.error(f'years must be between 2002 and {current}')

    feeds = []
    summary = dict(complete=False, requested=len(selected), fetch=args.fetch, verified=0, downloaded=0,
                   imported=0, records=0 if args.binary else None, feeds=feeds)
    interactive = sys.stderr.isatty()
    for position, year in enumerate(selected, 1):
        try:
            if interactive:
                print(f'[{position}/{len(selected)}] Verifying NVD {year}', file=sys.stderr)
            if args.fetch:
                args.directory.mkdir(parents=True, exist_ok=True)
            if not exists(args.directory, directory=True):
                raise ValueError('expected an existing feed directory')
            receipt = verify(args.directory, year, args.fetch)
            feeds.append(receipt)
            summary['verified'] += 1
            summary['downloaded'] += int(receipt['downloaded'])
            if args.binary:
                import_year(args.binary.absolute(), args.data_dir, receipt)
                summary['imported'] += 1
                summary['records'] += receipt['records']
                if interactive:
                    action = 'Imported' if receipt['created'] else 'Reused'
                    print(f"  {action} {receipt['records']:,} records ({summary['records']:,} total)",
                          file=sys.stderr)
        except (OSError, EOFError, ValueError, HTTPException, zlib.error,
                subprocess.CalledProcessError, KeyboardInterrupt) as error:
            summary.update(failed_year=year, error=str(error) or 'interrupted')
            print(json.dumps(summary))
            return 1
    summary['complete'] = True
    print(json.dumps(summary))
    return 0


if __name__ == '__main__':
    sys.exit(main())
