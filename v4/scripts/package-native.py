"""Run the product checks before packing a native development build for Actions."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile

target = sys.argv[1]
binary = Path('target') / target / 'release' / ('tinybrain.exe' if os.name == 'nt' else 'tinybrain')
result = subprocess.check_output([sys.executable, 'scripts/test-local.py', str(binary)], text=True)
deps = subprocess.check_output(['cargo', 'tree', '--target', target, '--locked', '--offline',
                                '-e', 'normal,build', '--prefix', 'none'], text=True)
if any(line.startswith('helix-metrics v') for line in deps.splitlines()):
    raise SystemExit('Unexpected Helix metrics dependency')
dist = Path('dist')
dist.mkdir(exist_ok=True)
with binary.open('rb') as stream:
    binary_hash = hashlib.file_digest(stream, 'sha256').hexdigest()
report = {'target': target, 'commit': os.environ['GITHUB_SHA'], 'binary_sha256': binary_hash,
          'acceptance': json.loads(result), 'helix_metrics_in_build_graph': False}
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
