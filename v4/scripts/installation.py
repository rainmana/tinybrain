"""Package identity checks shared by the clean install rehearsal and release assembly."""
import hashlib
import json
from pathlib import Path
import re
import stat
import zipfile

from upgrade_evidence import BETA8, script_hashes
from upgrade_packages import FIXTURES, digest


def require(condition, message):
    if not condition:
        raise ValueError(message)


def extractor(target):
    return {'unknown-linux-gnu': 'unzip', 'apple-darwin': 'ditto',
            'pc-windows-msvc': 'Expand-Archive'}[target.split('-', 1)[1]]


def checksum(manifest, target):
    name = f'tinybrain-{target}.zip'
    rows = [line.split() for line in manifest.read_text(encoding='utf-8').splitlines() if line.strip()]
    require(all(len(row) == 2 and re.fullmatch('[0-9a-f]{64}', row[0]) for row in rows),
            'Invalid checksum manifest')
    matches = [sha for sha, filename in rows if filename == name]
    require(len(matches) == 1, f'Expected one checksum for {name}')
    return matches[0]


def beta8_checksum(target):
    return checksum(FIXTURES / f'v{BETA8}-SHA256SUMS', target)


def inspect_package(archive, expected, target, version, commit):
    """Check identity and portable member names before invoking any OS extractor."""
    require(digest(archive) == expected, 'ZIP checksum mismatch')
    exe = 'tinybrain.exe' if 'windows' in target else 'tinybrain'
    files = {}
    seen, parents = set(), set()
    with zipfile.ZipFile(archive) as bundle:
        for entry in bundle.infolist():
            name = entry.orig_filename
            mode = entry.external_attr >> 16
            # ZIP members are plain files. Python's writestr can omit the type bits.
            parts = name.lower().split('/')
            require(stat.S_IFMT(mode) in (0, stat.S_IFREG)
                    and all(re.fullmatch(r'[a-z0-9_-][a-z0-9_.-]*', part) and not part.endswith('.')
                            and not re.fullmatch(r'con|nul|prn|aux|com[1-9]|lpt[1-9]', part.split('.')[0])
                            for part in parts), f'Unexpected ZIP member {name!r}')
            prefixes = {'/'.join(parts[:n]) for n in range(1, len(parts))}
            require(name.lower() not in seen and name.lower() not in parents and not prefixes & seen,
                    f'Conflicting ZIP member {name!r}')
            seen.add(name.lower())
            parents.update(prefixes)
            with bundle.open(entry) as stream:
                files[Path(name)] = hashlib.file_digest(stream, 'sha256').hexdigest()
        require(exe in bundle.namelist(), f'Missing {exe}')
        if 'windows' not in target:
            info = bundle.getinfo(exe)
            require(info.create_system == 3 and info.external_attr >> 16 & stat.S_IXUSR,
                    'ZIP lacks owner execute permission')
        build = json.loads(bundle.read('build.json'))
        require(build['version'] == version and build['target'] == target
                and (commit is None or build['commit'] == commit)
                and build['binary_sha256'] == files[Path(exe)], 'Unexpected build identity')
    return exe, files


def scenario_hashes():
    return script_hashes(('installation.py', 'rehearse-install.py', 'mcp_test_client.py',
                          'upgrade_packages.py', 'upgrade_evidence.py'))


def check_install(report, target, commit, version, binary_hash, zip_hash, member_count):
    require(report['format'] == 'tinybrain.clean-install.v1' and report['target'] == target
            and report['commit'] == commit and report['version'] == version
            and report['binary_sha256'] == binary_hash and report['zip_sha256'] == zip_hash
            and report['beta8_zip_sha256'] == beta8_checksum(target)
            and report['scripts_sha256'] == scenario_hashes(), 'Wrong install rehearsal inputs')
    require(report['extractor'] == extractor(target) and report['members_rehashed'] == member_count
            and report['linux_socket_denial'] is ('linux' in target)
            and report['host_release'], 'Missing platform or extraction checks')
    for key in ('fresh_cli', 'readonly_mcp', 'wrong_engagement_rejected', 'restored_beta8_original',
                'upgraded_backup_restored', 'removal_preserved_data', 'beta8_rollback'):
        require(report.get(key) is True, f'Missing install check: {key}')
