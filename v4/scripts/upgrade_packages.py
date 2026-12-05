"""Validate the downloaded package and extract native binaries for the upgrade tests."""
import hashlib
import json
from pathlib import Path
import subprocess
import tomllib
import zipfile

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / 'tests' / 'fixtures'


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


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


def unpack(target, previous, candidate, work, baseline):
    sums = (FIXTURES / f'v{baseline}-SHA256SUMS').read_text().splitlines()
    published = {name: checksum for checksum, name in (line.split() for line in sums)}
    assert digest(previous) == published[f'tinybrain-{target}.zip'], f'Published {baseline} ZIP digest mismatch'
    version = tomllib.loads((ROOT / 'Cargo.toml').read_text())['package']['version']
    old = extract_binary(previous, work / 'previous', target, baseline)
    new = extract_binary(candidate, work / 'candidate', target, version)
    return old, new
