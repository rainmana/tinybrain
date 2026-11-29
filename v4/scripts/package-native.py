"""Run the product checks before packing a native development build for Actions."""
import hashlib
import json
import os
import mmap
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

def check_machine(image, target):
    """Check the machine field in the executable that will enter the archive."""
    arch, family = target.split('-', 1)
    if family == 'unknown-linux-gnu':
        signature = bytes.fromhex('7f454c460201')
        offset, width = 18, 2
        machines = {'x86_64': 62, 'aarch64': 183}
        fmt = 'ELF64'
    elif family == 'apple-darwin':
        signature = bytes.fromhex('cffaedfe')
        offset, width = 4, 4
        machines = {'x86_64': 0x01000007, 'aarch64': 0x0100000c}
        fmt = 'Mach-O 64'
    elif family == 'pc-windows-msvc':
        signature = b'MZ'
        pe = int.from_bytes(image[0x3c:0x40], 'little')
        if image[pe:pe+4] != b'PE\0\0':
            raise SystemExit('Missing PE header')
        offset, width = pe + 4, 2
        machines = {'x86_64': 0x8664, 'aarch64': 0xaa64}
        fmt = 'PE'
    else:
        raise SystemExit(f'Unknown target {target}')
    machine = int.from_bytes(image[offset:offset+width], 'little')
    if image[:len(signature)] != signature or machines[arch] != machine:
        raise SystemExit(f'Executable header does not match {target}')
    return fmt


target = sys.argv[1]
binary = Path('target') / target / 'release' / ('tinybrain.exe' if os.name == 'nt' else 'tinybrain')
command = [sys.executable, 'scripts/test-local.py', str(binary)]
network = None
if sys.platform.startswith('linux'):
    launcher = [sys.executable, '../docs/v4/tools/deny_network.py']
    control = """import errno, socket
try:
    socket.socket(socket.AF_INET, socket.SOCK_STREAM)
except OSError as error:
    assert error.errno == errno.EPERM
else:
    raise RuntimeError('Internet socket denial failed')
"""
    subprocess.run([*launcher, sys.executable, '-c', control], check=True)
    with tempfile.TemporaryDirectory() as tmp:
        trace = Path(tmp) / 'network.trace'
        result = subprocess.check_output(['strace', '-f', '-qq', '-e', 'trace=network',
                                          '-o', trace, *launcher, *command], text=True)
        lines = trace.read_text()
        if any(marker in lines for marker in ('AF_INET', 'AF_PACKET', 'connect(')):
            raise SystemExit('Unexpected network attempt during acceptance tests')
        network = {'socket_denial_control': 'EPERM', 'internet_socket_or_connect_attempts': 0}
else:
    result = subprocess.check_output(command, text=True)
deps = subprocess.check_output(['cargo', 'tree', '--target', target, '--locked', '--offline',
                                '-e', 'normal,build', '--prefix', 'none'], text=True)
if any(line.startswith('helix-metrics v') for line in deps.splitlines()):
    raise SystemExit('Unexpected Helix metrics dependency')
dist = Path('dist')
dist.mkdir(exist_ok=True)
with binary.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as image:
    fmt = check_machine(image, target)
    for marker in (b'telemetry.helix-db.com', b'HELIX_TELEMETRY_LEVEL', b'start_oss_from_env'):
        if image.find(marker) >= 0:
            raise SystemExit(f'Unexpected Helix telemetry marker {marker!r}')
    binary_hash = hashlib.sha256(image).hexdigest()
report = {'target': target, 'binary_format': fmt, 'commit': os.environ['GITHUB_SHA'], 'binary_sha256': binary_hash,
          'acceptance': json.loads(result), 'helix_metrics_in_build_graph': False,
          'linux_network_check': network}
archive = dist / f'tinybrain-{target}.zip'
with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as bundle:
    for path, name in [(binary, binary.name), (Path('README.md'), 'README.md'),
                       (Path('../LICENSE'), 'LICENSE'), (Path('patches/HELIX-LICENSE'), 'HELIX-LICENSE')]:
        bundle.write(path, name)
    bundle.writestr('build.json', json.dumps(report, indent=2) + '\n')
with archive.open('rb') as stream:
    checksum = hashlib.file_digest(stream, 'sha256').hexdigest()
(dist / 'SHA256SUMS').write_text(f'{checksum}  {archive.name}\n')
print(json.dumps(report, indent=2))
