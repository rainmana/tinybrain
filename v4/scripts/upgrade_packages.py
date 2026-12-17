"""Validate the downloaded package and extract native binaries for the upgrade tests."""
import hashlib
import json
import queue
from pathlib import Path
import subprocess
import threading
import tomllib
import zipfile

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / 'tests' / 'fixtures'


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def file_hashes(root):
    return {p.relative_to(root): digest(p) for p in root.rglob('*') if p.is_file()}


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


def published_binary(target, previous, work, baseline):
    sums = (FIXTURES / f'v{baseline}-SHA256SUMS').read_text().splitlines()
    published = {name: checksum for checksum, name in (line.split() for line in sums)}
    assert digest(previous) == published[f'tinybrain-{target}.zip'], f'Published {baseline} ZIP digest mismatch'
    return extract_binary(previous, work / 'previous', target, baseline)


def unpack(target, previous, candidate, work, baseline):
    old = published_binary(target, previous, work, baseline)
    version = tomllib.loads((ROOT / 'Cargo.toml').read_text())['package']['version']
    new = extract_binary(candidate, work / 'candidate', target, version)
    return old, new


def kill_after_batch(binary, args, env, crash_tmp):
    # Kill a real writer after Helix acknowledges the first committed batch.
    started = queue.Queue()
    crash_env = dict(env, TMPDIR=str(crash_tmp), TEMP=str(crash_tmp), TMP=str(crash_tmp))
    with subprocess.Popen([binary, *args], env=crash_env, stderr=subprocess.PIPE, stdout=subprocess.PIPE) as child:
        threading.Thread(target=lambda: started.put(child.stderr.readline()), daemon=True).start()
        try:
            progress = started.get(timeout=60)
            assert progress.startswith(b'Committed '), progress
        finally:
            child.kill()
            child.communicate(timeout=20)
