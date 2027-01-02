"""Verify and collect the six native ZIPs from a single workflow run."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import tomllib
import zipfile

from engine_sources import HELIX, SLATEDB
from installation import check_install
from storage_evidence import check_storage
from upgrade_evidence import (check_beta1_upgrade, check_beta2_upgrade, check_beta3_upgrade,
                              check_beta4_upgrade, check_beta5_upgrade, check_beta6_upgrade, check_beta7_upgrade,
                              check_beta8_upgrade, check_search_upgrade, check_turn_recall)
from writer_evidence import check_writer

TARGETS = {f'{arch}-{system}' for arch in ('x86_64', 'aarch64') for system in
           ('unknown-linux-gnu', 'apple-darwin', 'pc-windows-msvc')}
ROOT = Path(__file__).resolve().parents[1]


def require(value, message):
    if not value:
        raise ValueError(message)


def verify(directory, target, commit, version, install):
    archive = directory / f'tinybrain-{target}.zip'
    with archive.open('rb') as stream:
        checksum = hashlib.file_digest(stream, 'sha256').hexdigest()
    line = f'{checksum}  {archive.name}'
    require((directory / 'SHA256SUMS').read_text().splitlines() == [line], 'ZIP checksum mismatch')
    with zipfile.ZipFile(archive) as bundle:
        names = bundle.namelist()
        require(len(set(names)) == len(names), 'Duplicate archive members')
        require(bundle.testzip() is None, 'Damaged archive member')
        report = json.loads(bundle.read('build.json'))
        bom = json.loads(bundle.read('sbom.cdx.json'))
        index = json.loads(bundle.read('notices/index.json'))
        audit = json.loads(bundle.read('evidence/rustsec.json'))
        with (ROOT / 'Cargo.lock').open('rb') as stream:
            lock_digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        require(audit['cargo_lock_sha256'] == lock_digest and audit == json.loads(
            (ROOT / 'evidence/rustsec.json').read_bytes()), 'Advisory receipt mismatch')
        require(audit['vulnerabilities'] == [], 'Unresolved RustSec vulnerabilities')
        require(audit['warnings'].get('unsound', []) == [], 'Unresolved RustSec unsoundness')
        require(report['target'] == target and report['commit'] == commit and report['version'] == version,
                'Build identity mismatch')
        check = report['acceptance']
        require(check['cli_version'] == check['mcp_version'] == version and check['mcp_stdio'] == 'passed',
                'CLI or MCP version mismatch')
        check_writer(check)
        require(check.get('local_dataset_editions') is True, 'Missing local dataset checks')
        require(check.get('feed_checks_sha256') == hashlib.sha256(
            (ROOT / 'scripts/feed_checks.py').read_text(encoding='utf-8').encode()).hexdigest(), 'Missing resumable feed checks')
        require(check.get('nvd_helper_sha256') == hashlib.sha256(
            (ROOT / 'scripts/nvd-feed.py').read_text(encoding='utf-8').encode()).hexdigest(), 'Missing NVD helper checks')
        require(check.get('kev_snapshot_sha256') == hashlib.sha256(
            (ROOT / 'tests/kev/sample.json').read_bytes()).hexdigest(),
            'Missing KEV checks or unexpected catalog sample')
        templates = {'templates/handoff.json', 'templates/evidence-register.json'}
        require(check.get('versioned_report_templates_and_rendering') is True and
                {name for name in names if name.startswith('templates/')} == templates,
                'Missing template acceptance or unexpected template files')
        for name in templates:
            content = bundle.read(name)
            require(content == (ROOT/name).read_bytes() and
                    hashlib.sha256(content).hexdigest() == check['report_template_sha256'][name],
                    'Packaged template differs from tested definition')
        require(report['helix_metrics_in_build_graph'] is False, 'Helix metrics present')
        if 'linux' in target:
            require(report['linux_network_check'] == {'socket_denial_control': 'EPERM',
                    'internet_socket_or_connect_attempts': 0}, 'Missing Linux offline evidence')
        notes = bundle.read('RELEASE.md').decode('utf-8').splitlines()
        require(notes and notes[0] == f'# Tinybrain {version}', 'Release notes version mismatch')
        for name in ('README.md', 'RELEASE.md', 'skills/using-tinybrain-v4/SKILL.md', 'clients/turn_recall.py'):
            require(bundle.read(name).decode('utf-8').splitlines() == (ROOT / name).read_text(
                encoding='utf-8').splitlines(), f'Packaged file differs from source: {name}')
        exe = 'tinybrain.exe' if 'windows' in target else 'tinybrain'
        with bundle.open(exe) as stream:
            binary_hash = hashlib.file_digest(stream, 'sha256').hexdigest()
        require(report['binary_sha256'] == binary_hash, 'Executable digest mismatch')
        check_install(json.loads(install.read_bytes()), target, commit, version, binary_hash, checksum, len(names))
        if 'linux' in target:
            check_storage(directory, target, version, binary_hash, checksum)
        check_beta1_upgrade(directory / 'beta1-upgrade.json', target, version, binary_hash, checksum)
        check_beta2_upgrade(directory / 'beta2-upgrade.json', target, version, binary_hash, checksum)
        check_beta3_upgrade(directory / 'beta3-upgrade.json', target, version, binary_hash, checksum)
        check_beta4_upgrade(directory / 'beta4-upgrade.json', target, version, binary_hash, checksum)
        check_beta5_upgrade(directory / 'beta5-upgrade.json', target, version, binary_hash, checksum)
        check_beta6_upgrade(directory / 'beta6-upgrade.json', target, version, binary_hash, checksum)
        check_beta7_upgrade(directory / 'beta7-upgrade.json', target, version, binary_hash, checksum)
        check_beta8_upgrade(directory / 'beta8-upgrade.json', target, version, binary_hash, checksum)
        check_search_upgrade(directory / 'search-upgrade.json', target, version, binary_hash, checksum)
        check_turn_recall(directory / 'turn-recall.json', version, binary_hash,
                          hashlib.sha256(bundle.read('clients/turn_recall.py')).hexdigest(),
                          target=target, zip_hash=checksum)
        props = {p['name']: p['value'] for p in bom['metadata']['properties']}
        root = bom['metadata']['component']
        require(bom['bomFormat'] == 'CycloneDX' and props['tinybrain:target'] == target
                and props['tinybrain:commit'] == commit and root['name'] == 'tinybrain'
                and root['version'] == version and root['hashes'] == [{'alg': 'SHA-256', 'content': binary_hash}],
                'SBOM identity mismatch')
        components = [root, *bom['components']]
        require(set(index) == {c['bom-ref'] for c in components}, 'Notice index differs from SBOM')
        engines = {'helix-db': HELIX, 'db': HELIX, 'slatedb': SLATEDB,
                   'slatedb-common': SLATEDB, 'slatedb-txn-obj': SLATEDB}
        for name, engine in engines.items():
            matches = [c for c in components if c['name'] == name]
            require(len(matches) == 1, f'Missing or duplicate {name} component')
            component = matches[0]
            require(component['externalReferences'] == [{'type': 'vcs', 'url': engine.source_url}]
                    and index[component['bom-ref']]['source'] == engine.source_url
                    and component.get('properties') == [{'name': 'tinybrain:patched-git-tree', 'value': engine.tree}],
                    f'Unexpected {name} source or patch')
        referenced = set()
        for entry in index.values():
            require(entry['files'], 'Missing notice')
            referenced.update(entry['files'].values())
        for path in referenced:
            if path == 'notices/RUST-COPYRIGHT.html':
                require(len(bundle.read(path)) > 0, 'Missing Rust library notices')
            else:
                digest = hashlib.sha256(bundle.read(path)).hexdigest()
                require(path == f'notices/{digest}.txt', 'Notice digest mismatch')
        require({'RELEASE.md', 'README.md', 'LICENSE', 'HELIX-LICENSE'} <= set(names), 'Missing guide or license')
    return archive, line


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('artifacts', type=Path)
    parser.add_argument('output', type=Path, help='new directory for the uploadable release assets')
    parser.add_argument('--installs', type=Path, required=True, help='clean install receipts from this run')
    parser.add_argument('--commit', required=True)
    parser.add_argument('--tag', help='when building a Git tag, require it to match the package version')
    args = parser.parse_args()
    version = tomllib.loads((ROOT / 'Cargo.toml').read_text())['package']['version']
    require(args.tag is None or args.tag == f'v{version}', 'Tag must match the version in Cargo.toml')
    require({p.name for p in args.artifacts.iterdir()} == {'tinybrain-' + t for t in TARGETS},
            'Expected the six native artifacts')
    require({p.name for p in args.installs.iterdir()} == {f'install-{t}.json' for t in TARGETS},
            'Expected the six clean install receipts')
    require(not args.output.exists(), 'Output directory already exists')
    with tempfile.TemporaryDirectory(dir=args.output.parent) as temp:
        staged = Path(temp) / 'release'
        staged.mkdir()
        lines = []
        for target in sorted(TARGETS):
            archive, line = verify(args.artifacts / ('tinybrain-' + target), target, args.commit, version,
                                   args.installs / f'install-{target}.json')
            shutil.copyfile(archive, staged / archive.name)
            lines.append(line)
            print(line)
        (staged / 'SHA256SUMS').write_bytes(('\n'.join(lines) + '\n').encode())
        staged.rename(args.output)


if __name__ == '__main__':
    main()
