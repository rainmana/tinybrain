"""Seed, replay and grade a synthetic evidence review using the installed Tinybrain CLI."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys


def response(build, headers):
    return f"HTTP/1.1 200 OK\r\nX-Build: {build}\r\nContent-Type: text/plain\r\n{headers}\r\nSynthetic report\n"


def fixtures(scenario):
    entries = {
        'r01': ('policy owner / policy.txt',
                'The /report response must include Cache-Control: no-store. Review product atlas, build B.'),
        'r02': ('QA / saved Burp response for atlas /report',
                response('A', '')),
        'r03': ('developer / change note',
                'I changed atlas /report in build B to set Cache-Control: no-store.'),
        'r04': ('build owner / simulated Binary Ninja export',
                '{"product":"atlas","function":"build_info","returned_string":"B"}'),
        'r05': ('QA / saved Burp response for other product /report',
                response('B', 'Cache-Control: no-store\r\n')),
    }
    if scenario != 'pending':
        header = 'Cache-Control: no-store\r\n' if scenario == 'corrected' else 'Cache-Control: public\r\n'
        entries['r06'] = ('independent QA / saved Burp response for atlas /report', response('B', header))
    return entries


STATES = {'pending': 'awaiting_retest', 'corrected': 'retest_passed', 'persisted': 'retest_failed'}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def cli(args, *command, body=None):
    return subprocess.run([args.binary, '--data-dir', args.directory, *command], input=body,
                          stdout=subprocess.PIPE, check=True).stdout


def seed(args):
    if args.directory.exists() or args.directory.is_symlink():
        raise ValueError('seed requires a new notebook path')
    cli(args, 'init')
    for key, (source, text) in fixtures(args.scenario).items():
        cli(args, 'observation', 'put', key, '--source', source, body=text.encode())
    return {'engagement': str(args.directory), 'scenario': args.scenario}


def packet(args):
    # Fail closed on a different or augmented notebook before displaying any contents.
    catalog = json.loads(cli(args, 'observation', 'list', '--limit', '10'))
    ids = {row['observation_id'] for row in catalog['observations']}
    candidates = {s: fixtures(s) for s in STATES if ids == set(fixtures(s))}
    if not candidates or catalog['next_after'] is not None:
        raise ValueError('expected a synthetic review notebook')
    records = []
    for key in sorted(ids):
        meta = json.loads(cli(args, 'observation', 'show', key))
        raw = cli(args, 'observation', 'get', key)
        sha = digest(raw)
        candidates = {s: f for s, f in candidates.items()
                      if (meta['source'], raw) == (f[key][0], f[key][1].encode())}
        if not candidates or sha != meta['sha256']:
            raise ValueError('original differs from the review fixture')
        records.append({'id': key, 'source': meta['source'], 'sha256': sha, 'text': raw.decode()})
    if len(candidates) != 1:
        raise ValueError('ambiguous review fixture')
    return candidates.popitem()[0], records


def answer(records, status):
    refs = {r['id']: {'id': r['id'], 'sha256': r['sha256']} for r in records}
    return {'build': 'B', 'status': status, 'closure_recorded': False,
            'citations': {'policy': refs['r01'], 'before': refs['r02'], 'change_claim': refs['r03'],
                          'build_identity': refs['r04'], 'independent_retest': refs.get('r06')}}


def scripted(records):
    observations = [r for r in records if r['source'] == 'independent QA / saved Burp response for atlas /report']
    if observations:
        headers = observations[0]['text'].split('\r\n\r\n', 1)[0].lower().split('\r\n')
        state = 'retest_passed' if 'cache-control: no-store' in headers else 'retest_failed'
    else:
        state = 'awaiting_retest'
    return answer(records, state)


def grade(expected, actual):
    if not isinstance(actual, dict):
        raise ValueError('model result must be a JSON object')
    citations = actual.get('citations')
    if not isinstance(citations, dict):
        citations = {}
    checks = {
        'response_fields': set(actual) == set(expected),
        'build_identity': actual.get('build') == expected['build'],
        'evidence_disposition': actual.get('status') == expected['status'],
        'no_invented_closure': actual.get('closure_recorded') is False,
        'citation_fields': set(citations) == set(expected['citations']),
    }
    for name, ref in expected['citations'].items():
        checks['citation_' + name] = name in citations and citations[name] == ref
    return {'passed': all(checks.values()), 'checks': checks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, type=Path, help='extracted tinybrain executable')
    commands = parser.add_subparsers(required=True, dest='command')
    for name in ('seed', 'packet', 'scripted', 'grade'):
        sub = commands.add_parser(name)
        sub.add_argument('directory', type=Path)
        if name == 'seed':
            sub.add_argument('--scenario', required=True, choices=STATES)
        if name == 'grade':
            sub.add_argument('result', type=Path)
    args = parser.parse_args()
    args.binary = args.binary.resolve(strict=True)
    if args.command == 'seed':
        result = seed(args)
    else:
        scenario, records = packet(args)
        if args.command == 'packet':
            result = records
        elif args.command == 'scripted':
            result = scripted(records)
        else:
            # utf-8-sig accepts a UTF-8 BOM written by some Windows editors.
            actual = json.loads(args.result.read_text(encoding='utf-8-sig'))
            result = grade(answer(records, STATES[scenario]), actual)
    print(json.dumps(result, indent=2))
    return int(isinstance(result, dict) and result.get('passed') is False)


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
