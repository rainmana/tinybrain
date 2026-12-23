"""Convert explicit CSV claims to an offline mapping pinned to two verified snapshots."""
import argparse
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


HEADER = ['id', 'source', 'relation', 'target', 'attribution', 'basis', 'effective_from', 'text']
LIMIT = 4 * 1024**2
FORMAT = 'tinybrain.mapping.v1'


class MappingError(ValueError):
    """Only fixed diagnostics and record numbers may reach stderr."""


def check(condition, message):
    if not condition:
        raise MappingError(message)


def claims(data):
    reader = csv.reader(io.StringIO(data.decode('utf-8'), newline=''), strict=True)
    check(next(reader, None) == HEADER, 'expected CSV header ' + ','.join(HEADER))
    records = []
    for index, row in enumerate(reader, 1):
        check(index <= 10_000, 'more than 10000 mapping claims')
        check(len(row) == len(HEADER), f'expected eight fields at mapping record {index}')
        records.append(dict(zip(HEADER, row)))
    return records


def native(args, directory, *command):
    env = {k: v for k, v in os.environ.items()
           if k.upper() in ('SYSTEMROOT', 'WINDIR', 'TEMP', 'TMP', 'HOME', 'USERPROFILE', 'PATH')}
    result = subprocess.run([args.binary.absolute(), '--data-dir', directory.absolute(), 'datasets', *command],
                            env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=180)
    check(result.returncode == 0, 'native verification failed, check the snapshots and mapping fields')
    return json.loads(result.stdout)


def pin(args, snapshot_id):
    snapshot = native(args, args.data_dir, 'verify', '--', snapshot_id)['snapshot']
    check(snapshot['snapshot_id'] == snapshot_id and snapshot['parser'] in
          ('tinybrain.catalog.v1', 'tinybrain.csf.v1', 'tinybrain.owasp-top10.v1'),
          'expected a verified JSON catalog, CSF or Top 10 snapshot')
    return snapshot['engagement_id'], {key: snapshot[key] for key in ('namespace', 'edition', 'sha256')}


def prepare(args):
    parent = args.output.parent.resolve(strict=True)
    check(not any(path.samefile(args.data_dir) for path in (parent, *parent.parents)),
          'choose an output directory outside the notebook')
    check(not args.input.is_symlink() and args.input.is_file(), 'expected a local regular CSV file')
    with args.input.open('rb') as stream:
        data = stream.read(LIMIT + 1)
    check(len(data) <= LIMIT, 'CSV exceeds 4 MiB')
    records = claims(data)
    owner, source = pin(args, args.from_snapshot)
    other, target = pin(args, args.to_snapshot)
    check(owner and owner == other, 'snapshots belong to different notebooks')
    pins = {'from': source, 'to': target}
    labels = dict(namespace=args.namespace, edition=args.edition, license=args.license)
    mapping = dict(format=FORMAT, **labels, **pins, records=records)
    encoded = (json.dumps(mapping, ensure_ascii=False, separators=(',', ':')) + '\n').encode()
    check(len(encoded) <= LIMIT, 'mapping JSON exceeds 4 MiB')
    digest = hashlib.sha256(encoded).hexdigest()

    # Validate and publish the same file. An exclusive link never replaces a prior output.
    with tempfile.TemporaryDirectory(dir=parent) as temp:
        stage = Path(temp) / 'mapping.json'
        with stage.open('xb') as stream:
            if os.name != 'nt':
                os.fchmod(stream.fileno(), 0o600)
            stream.write(encoded)
        dry = native(args, stage.parent / 'unused', 'import-mapping', 'draft', '--dry-run',
                     '--file', stage, '--sha256', digest, '--source', 'Local mapping CSV')
        meta = dry['metadata']
        check(dry['dry_run'] is True and dry['parser'] == FORMAT and dry['sha256'] == digest
              and dry['bytes'] == len(encoded) and meta['mapping'] == pins and meta['count'] == len(records)
              and all(meta[key] == value for key, value in labels.items()), 'mapping dry run disagrees with CSV')
        os.link(stage, parent / args.output.name)
    return dict(format='tinybrain.prepare-mapping.v1', csv_sha256=hashlib.sha256(data).hexdigest(),
                sha256=digest, count=len(records), engagement_id=owner,
                from_snapshot=args.from_snapshot, to_snapshot=args.to_snapshot, **pins)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        super().error('invalid mapping arguments, see --help')


def main():
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument('input', type=Path, help='UTF-8 CSV with header ' + ','.join(HEADER))
    parser.add_argument('output', type=Path, help='new mapping JSON file outside the notebook')
    parser.add_argument('--binary', required=True, type=Path)
    parser.add_argument('--data-dir', required=True, type=Path)
    parser.add_argument('--from-snapshot', required=True)
    parser.add_argument('--to-snapshot', required=True)
    parser.add_argument('--namespace', required=True)
    parser.add_argument('--edition', required=True)
    parser.add_argument('--license', required=True)
    try:
        receipt = prepare(parser.parse_args())
    except MappingError as exc:
        parser.exit(1, f'prepare-mapping: {exc}\n')
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, csv.Error, subprocess.SubprocessError):
        parser.exit(1, 'prepare-mapping: check the CSV, notebook, binary and output path\n')
    print(json.dumps(receipt, indent=2))


if __name__ == '__main__':
    sys.exit(main())
