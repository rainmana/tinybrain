"""Compare two Linux writers on independent copies of a completed capacity fixture."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import sys
import tempfile
from types import SimpleNamespace

from mcp_test_client import VERSION, mcp_client
from upgrade_packages import digest, file_hashes, read, run

HERE = Path(__file__).resolve().parent
checker = runpy.run_path(str(HERE / 'check-capacity.py'))
capacity = checker['capacity']
search = capacity['search']
BATCH = capacity['BATCH']


def measure(args, root, files, first, label, writer, version):
    import resource

    # Only open fresh, byte-identical copies. The seed never becomes a writer.
    live = shutil.copytree(args.seed / 'live', root / 'live')
    assert file_hashes(live) == files
    state = read(args.binary, '--data-dir', live, 'doctor')
    assert state['counts'] == dict(observations=first, artifacts=first)
    owner = state['engagement_id']
    stop = first + BATCH * args.batches
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    with mcp_client(writer, live, os.environ.copy(), allow_write=True, expected_version=version) as client:
        writes = search['populate'](client, owner, stop, BATCH, args.corpus, first=first)
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    # Hold the backup and read implementation constant across both writers.
    fixture = SimpleNamespace(binary=args.binary, output=root, table_probe=args.table_probe,
                              corpus=args.corpus, samples=args.samples)
    snapshot, _ = capacity['snapshot'](fixture, root, owner, stop, writes['corpus_sha256'], None, full=False)
    # The capacity driver returns its source to service for later writes.
    # Keep our disposable source offline for the additional read as well.
    offline = live.rename(root / 'offline')
    restored = root / 'restored'
    with mcp_client(args.binary, restored, os.environ.copy()) as reader:
        added = search['verify_originals'](reader, owner, stop, args.corpus, indices=range(first, stop))
    assert added == writes.pop('corpus_sha256')
    jobs = read(args.jobs_probe, restored / 'engagement/compactions')
    saved = snapshot['backup_storage']['components']['compactions']
    assert (jobs['records'], jobs['bytes']) == (saved['files'], saved['bytes'])
    assert file_hashes(restored) == file_hashes(offline)
    return dict(writer=label, added_sha256=added, writer_user_seconds=after.ru_utime - before.ru_utime,
                writer_system_seconds=after.ru_stime - before.ru_stime, **writes, snapshot=snapshot, jobs=jobs)


def inputs(args):
    return dict(**capacity['inputs'](args), reference_sha256=digest(args.reference),
                jobs_probe_sha256=digest(args.jobs_probe),
                jobs_source_sha256=digest(HERE.parent / 'examples/compaction_jobs.rs'),
                benchmark_sha256=digest(Path(__file__)), checker_sha256=digest(HERE / 'check-capacity.py'),
                seed_log_sha256=digest(args.seed / 'results.jsonl'))


def prepare_seed(args):
    rows = [json.loads(line) for line in (args.seed / 'results.jsonl').read_bytes().splitlines()]
    checker['validate'](rows)
    args.corpus = rows[0]['corpus']
    codec = rows[0]['sst_compression']
    first = rows[-1]['records']
    assert run(args.binary, '--version').decode().strip() == f'tinybrain {VERSION}'
    os.environ['TINYBRAIN_SST_COMPRESSION'] = codec
    source = args.seed / 'live'
    assert source.is_dir() and not source.is_symlink() and not any(p.is_symlink() for p in source.rglob('*'))
    if Path(tempfile.gettempdir()).resolve().is_relative_to(source.resolve()):
        raise ValueError('Choose temporary storage outside the seed notebook')
    files = file_hashes(source)
    assert len(files) == rows[-2]['payload_files']
    assert search['tree_bytes'](source) == rows[-2]['backup_storage']['payload_bytes']
    tree = hashlib.sha256(json.dumps({p.as_posix(): h for p, h in files.items()}, sort_keys=True).encode())
    return first, codec, files, tree.hexdigest()


def exercise(args):
    sources = inputs(args)
    first, codec, files, tree = prepare_seed(args)
    reference = run(args.reference, '--version').decode().strip()
    assert reference.startswith('tinybrain 4.')
    old = reference.split()[1]
    order = [('reference', args.reference, old), ('candidate', args.binary, VERSION)]
    trials = []
    for number in range(args.rounds):
        for label, binary, version in order:
            print(f'Round {number + 1}, {label}', file=sys.stderr, flush=True)
            with tempfile.TemporaryDirectory() as work:
                trials.append(measure(args, Path(work), files, first, label, binary, version))
        order.reverse()
    assert len({t['added_sha256'] for t in trials}) == 1
    assert file_hashes(args.seed / 'live') == files and inputs(args) == sources
    return dict(format='tinybrain.sustained.v1', version=VERSION, reference_version=old, host=search['host_info'](),
                seed_records=first, seed_files_sha256=tree, corpus=args.corpus, sst_compression=codec,
                batch_size=BATCH, batches=args.batches, os_cache_flushed=False, trials=trials, **sources)


if __name__ == '__main__':
    if sys.platform != 'linux' or not __debug__:
        raise SystemExit('Run on Linux with Python assertions enabled')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reference', type=Path, help='trusted reference binary with the same storage and MCP formats')
    parser.add_argument('binary', type=Path, help='trusted candidate executable from this checkout')
    parser.add_argument('--seed', type=Path, required=True, help='completed synthetic benchmark-capacity.py directory')
    parser.add_argument('--table-probe', type=Path, required=True)
    parser.add_argument('--jobs-probe', type=Path, required=True)
    parser.add_argument('--batches', type=int, default=256, help='32 observations per request')
    parser.add_argument('--samples', type=int, default=100)
    parser.add_argument('--rounds', type=int, default=2, help='one trial per binary, alternating order')
    args = parser.parse_args()
    if not (1 <= args.batches <= 31250 and 1 <= args.samples <= 1000 and 1 <= args.rounds <= 10):
        parser.error('use 1..31250 batches, 1..1000 samples and 1..10 rounds')
    args.reference = args.reference.resolve(strict=True)
    args.binary = args.binary.resolve(strict=True)
    args.jobs_probe = args.jobs_probe.resolve(strict=True)
    args.table_probe = args.table_probe.resolve(strict=True)
    print(json.dumps(exercise(args)))
