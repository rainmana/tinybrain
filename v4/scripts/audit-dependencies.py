"""Run cargo-audit against a local RustSec Git checkout and retain a compact report."""
import argparse
from collections import defaultdict, deque
import hashlib
import json
from pathlib import Path
import re
import subprocess


def output(*command):
    return subprocess.check_output(command, text=True).strip()


def host_paths():
    tree = output('cargo', 'tree', '--offline', '--locked', '--edges', 'normal,build',
                  '--prefix', 'depth', '--charset', 'ascii', '--format', '{p}')
    children = defaultdict(set)
    stack = []
    for line in tree.splitlines():
        match = re.match(r'^(\d+)([\w.-]+) v(\S+)', line)
        if not match:
            raise ValueError(f'Unexpected dependency tree line: {line}')
        depth, name, version = match.groups()
        node = f'{name}@{version}'
        del stack[int(depth):]
        if stack:
            children[stack[-1]].add(node)
        stack.append(node)
    root = stack[0]
    paths = {root: [root]}
    queue = deque([root])
    while queue:
        parent = queue.popleft()
        for child in sorted(children[parent]):
            if child not in paths:
                paths[child] = [*paths[parent], child]
                queue.append(child)
    return paths


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('database', type=Path, help='clean local checkout of RustSec/advisory-db')
    parser.add_argument('--cargo-audit', default='cargo-audit')
    args = parser.parse_args()
    db = args.database.resolve(strict=True)
    if output('git', '-C', db, 'status', '--porcelain', '--untracked-files=normal'):
        raise SystemExit('A clean advisory database checkout is required for a pinned receipt')
    run = subprocess.run([args.cargo_audit, 'audit', '--db', db, '--no-fetch', '--no-yanked', '--deny', 'unsound',
                          '--json', '--file', 'Cargo.lock'], stdout=subprocess.PIPE, text=True)
    if run.returncode not in (0, 1):
        run.check_returncode()
    report = json.loads(run.stdout)
    paths = host_paths()

    def finding(entry):
        package = entry['package']
        key = f"{package['name']}@{package['version']}"
        return {'advisory': entry['advisory']['id'], 'package': key,
                'title': entry['advisory']['title'], 'patched': entry['versions']['patched'],
                'host_dependency_path': paths.get(key)}

    receipt = {
        'tool': output(args.cargo_audit, '--version'),
        'rustsec_database_commit': output('git', '-C', db, 'rev-parse', 'HEAD'),
        'cargo_lock_sha256': hashlib.sha256(Path('Cargo.lock').read_bytes()).hexdigest(),
        'scope': 'All locked crates against the local database. Paths describe normal and build dependencies for this host. Yank status was not queried.',
        'vulnerabilities': [finding(entry) for entry in report['vulnerabilities']['list']],
        'warnings': {kind: [finding(entry) for entry in entries]
                     for kind, entries in report['warnings'].items()},
    }
    Path('evidence/rustsec.json').write_text(json.dumps(receipt, indent=2) + '\n')
    return run.returncode


if __name__ == '__main__':
    raise SystemExit(main())
