"""Exercise the complete native ZIP in a disposable profile and roll back to Beta 8."""
import argparse
import base64
from contextlib import chdir
import errno
import hashlib
import json
import os
from pathlib import Path
import platform
import socket
import subprocess
import sys

from installation import beta8_checksum, checksum, extractor, inspect_package, scenario_hashes
from mcp_test_client import VERSION, mcp_client
from upgrade_evidence import BETA8
from upgrade_packages import digest, file_hashes, package_workspace


NOTE = b'Nightly export finished at 12:11 UTC.\n'
ORIGINAL = bytes(range(256)) * 8193


def host_target():
    if os.name == 'nt':
        # Python itself may be an emulated x64 process on an ARM64 runner.
        import ctypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        process, native = ctypes.c_ushort(), ctypes.c_ushort()
        if not kernel.IsWow64Process2(ctypes.c_void_p(-1), ctypes.byref(process), ctypes.byref(native)):
            raise ctypes.WinError(ctypes.get_last_error())
        return {0x8664: 'x86_64', 0xaa64: 'aarch64'}[native.value] + '-pc-windows-msvc'
    machine = {'x86_64': 'x86_64', 'arm64': 'aarch64', 'aarch64': 'aarch64'}[platform.machine()]
    return machine + {'darwin': '-apple-darwin', 'linux': '-unknown-linux-gnu'}[sys.platform]


def check_offline():
    if sys.platform != 'linux':
        return False
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM):
            raise RuntimeError('Run this test under docs/v4/tools/deny_network.py on Linux')
    except OSError as error:
        if error.errno != errno.EPERM:
            raise
    return True


def unpack(archive, folder, target, files):
    method = extractor(target)
    if method == 'Expand-Archive':
        # Use environment values to keep paths out of PowerShell source.
        subprocess.run(['pwsh', '-NoProfile', '-NonInteractive', '-Command',
                        'Expand-Archive -LiteralPath $env:TB_ZIP -DestinationPath $env:TB_DEST -ErrorAction Stop'],
                       env=dict(os.environ, TB_ZIP=str(archive), TB_DEST=str(folder)), timeout=120, check=True)
    elif method == 'ditto':
        subprocess.run(['/usr/bin/ditto', '-x', '-k', archive, folder], timeout=90, check=True)
    else:
        subprocess.run(['unzip', '-q', archive, '-d', folder], timeout=90, check=True)
    # No chmod or missing-file repairs. Exercise the permissions shipped in the ZIP.
    assert file_hashes(folder) == files, 'Extraction changed package contents'


def profile(root):
    home, temp = root / 'User Home', root / 'Temp'
    home.mkdir(parents=True)
    temp.mkdir()
    directories = dict(HOME=home, USERPROFILE=home, TMPDIR=temp, TEMP=temp, TMP=temp,
                       APPDATA=home / 'Roaming', LOCALAPPDATA=home / 'Local',
                       XDG_CONFIG_HOME=home / 'config', XDG_CACHE_HOME=home / 'cache',
                       XDG_DATA_HOME=home / 'data')
    for path in directories.values():
        path.mkdir(exist_ok=True)
    env = {key: str(path) for key, path in directories.items()}
    # No inherited Tinybrain settings, dynamic library overrides or build paths.
    if os.name == 'nt':
        system = os.environ['SystemRoot']
        env.update(SystemRoot=system, WINDIR=system, PATH=str(Path(system) / 'System32'))
    else:
        env.update(PATH='/usr/bin:/bin', LANG='C')
    return home, env


def run(env, binary, *args, body=b''):
    return subprocess.check_output([binary, *args], env=env, input=body, timeout=60)


def read(env, binary, *args, body=b''):
    return json.loads(run(env, binary, *args, body=body))


def put_note(env, binary, notebook, owner):
    receipt = read(env, binary, '--data-dir', notebook, 'observation', 'put', 'export-1',
                   '--source', 'Job log', body=NOTE)
    assert receipt['engagement_id'] == owner and receipt['created'] is True
    assert receipt['sha256'] == hashlib.sha256(NOTE).hexdigest()


def check_note(env, binary, notebook, owner):
    before = file_hashes(notebook)
    assert run(env, binary, '--data-dir', notebook, 'observation', 'get', 'export-1') == NOTE
    hits = read(env, binary, '--data-dir', notebook, 'search', 'nightly')['hits']
    assert [hit['key'] for hit in hits] == ['export-1']
    with mcp_client(binary, notebook, env) as request:
        names = {tool['name'] for tool in request('tools/list')['result']['tools']}
        assert 'read_artifact' in names and 'store_observation' not in names
        reply = request('tools/call', dict(name='read_artifact', arguments=dict(id='export-1')))
        record = reply['result']['structuredContent']
        assert record['engagement_id'] == owner and base64.b64decode(record['content_base64']) == NOTE
        denied = request('tools/call', dict(name='store_observation', arguments=dict(
            id='blocked', source='Job log', content_base64='eA==')))
        assert 'error' in denied or denied['result']['isError']
    assert file_hashes(notebook) == before


def backup(env, binary, notebook, destination, owner):
    saved = read(env, binary, '--data-dir', notebook, 'backup', '--into', destination)
    assert saved['engagement_id'] == owner and read(env, binary, 'verify-backup', destination) == saved
    assert file_hashes(destination / 'payload') == file_hashes(notebook)
    return saved


def restore(env, binary, saved, archive, notebook, original):
    assert read(env, binary, 'verify-backup', archive) == saved
    cli = (binary, '--data-dir', notebook)
    assert read(env, *cli, 'restore', '--from', archive) == saved
    assert read(env, *cli, 'doctor')['engagement_id'] == saved['engagement_id']
    assert read(env, *cli, 'artifact', 'verify', 'capture') == original
    assert run(env, *cli, 'artifact', 'get', 'capture') == ORIGINAL
    assert file_hashes(notebook) == file_hashes(archive / 'payload')


def exercise(root, old, candidate, exe, files, target):
    home, env = profile(root / 'Existing')
    fresh_home, fresh_env = profile(root / 'Fresh')
    live, saved = home / 'Original case', home / 'Old backup'
    assert run(env, old, '--version').decode().strip() == f'tinybrain {BETA8}'
    owner = read(env, old, '--data-dir', live, 'init')['engagement_id']
    put = ('artifact', 'put', 'capture', '--source', 'Export')
    original = read(env, old, '--data-dir', live, *put, body=ORIGINAL)
    assert original.pop('created') is True and original['sha256'] == hashlib.sha256(ORIGINAL).hexdigest()
    receipt = backup(env, old, live, saved, owner)
    settings = home / 'config' / 'client.json'
    settings.write_text(json.dumps(dict(command=str(old), notebook=str(live))), encoding='utf-8')
    protected = (file_hashes(live), file_hashes(saved), digest(settings))

    with package_workspace('tb new ') as install:
        new = install / exe
        unpack(candidate, install, target, files)
        assert run(fresh_env, new, '--version').decode().strip() == f'tinybrain {VERSION}'
        fresh = fresh_home / 'New case'
        fresh_id = read(fresh_env, new, '--data-dir', fresh, 'init')['engagement_id']
        assert fresh_id != owner
        put_note(fresh_env, new, fresh, fresh_id)
        check_note(fresh_env, new, fresh, fresh_id)
        wrong = subprocess.run([new, '--data-dir', fresh, 'mcp', '--expect-engagement-id', owner],
                               env=fresh_env, input=b'', capture_output=True, timeout=30)
        assert wrong.returncode == 1 and not wrong.stdout and b'engagement identity changed' in wrong.stderr

        working, upgraded, restored = home / 'Work copy', home / 'New backup', home / 'Recovered'
        restore(env, new, receipt, saved, working, original)
        assert read(env, new, '--data-dir', working, *put, body=ORIGINAL) == dict(original, created=False)
        put_note(env, new, working, owner)
        written = backup(env, new, working, upgraded, owner)
        working.rename(home / 'Offline')
        restore(env, new, written, upgraded, restored, original)
        check_note(env, new, restored, owner)
        assert file_hashes(install) == files, 'Application modified the installation'
        before_removal = file_hashes(home), file_hashes(fresh_home)

    assert not install.exists() and (file_hashes(home), file_hashes(fresh_home)) == before_removal
    assert (file_hashes(live), file_hashes(saved), digest(settings)) == protected
    rollback = home / 'Rollback'
    restore(env, old, receipt, saved, rollback, original)
    assert read(env, old, '--data-dir', live, 'artifact', 'verify', 'capture') == original
    assert (file_hashes(live), file_hashes(saved), digest(settings)) == protected
    return dict(fresh_cli=True, readonly_mcp=True, wrong_engagement_rejected=True,
                restored_beta8_original=True, upgraded_backup_restored=True,
                removal_preserved_data=True, beta8_rollback=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target')
    parser.add_argument('directory', type=Path, help='directory with the candidate ZIP and SHA256SUMS')
    parser.add_argument('--beta8', type=Path, required=True)
    parser.add_argument('--commit', required=True, help='expected candidate build commit')
    parser.add_argument('--receipt', type=Path, required=True)
    args = parser.parse_args()
    if not __debug__ or host_target() != args.target:
        parser.error('requires Python assertions and a matching native runner')
    offline = check_offline()
    folder = args.directory.resolve(strict=True)
    candidate = folder / f'tinybrain-{args.target}.zip'
    previous = args.beta8.resolve(strict=True)
    sha = checksum(folder / 'SHA256SUMS', args.target)
    old_sha = beta8_checksum(args.target)
    exe, files = inspect_package(candidate, sha, args.target, VERSION, args.commit)
    _, old_files = inspect_package(previous, old_sha, args.target, BETA8, None)

    with package_workspace('tb-old-') as root:
        old_folder, work = root / 'Beta 8', root / 'Outside'
        old_folder.mkdir()
        work.mkdir()
        unpack(previous, old_folder, args.target, old_files)
        with chdir(work):
            results = exercise(root, old_folder / exe, candidate, exe, files, args.target)
        assert not list(work.iterdir()) and file_hashes(old_folder) == old_files
    assert digest(candidate) == sha and digest(previous) == old_sha
    report = dict(format='tinybrain.clean-install.v1', commit=args.commit, target=args.target,
                  version=VERSION, host_release=platform.release(), extractor=extractor(args.target),
                  zip_sha256=sha, binary_sha256=files[Path(exe)], beta8_zip_sha256=old_sha,
                  scripts_sha256=scenario_hashes(), members_rehashed=len(files),
                  linux_socket_denial=offline, **results)
    with args.receipt.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2, sort_keys=True)
        stream.write('\n')
    print(f'{args.target} passed full extraction, fresh CLI and read-only MCP, upgrade, removal and rollback.')


if __name__ == '__main__':
    main()
