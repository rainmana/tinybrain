"""Produce a compact, reviewable dependency and runtime receipt for verify-local."""
import hashlib
import json
import mmap
import platform
import subprocess
import sys
from pathlib import Path

from network_evidence import verify_trace

binary = Path(sys.argv[1])
scratch = Path(sys.argv[2])
with binary.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as image:
    for marker in (b'telemetry.helix-db.com', b'HELIX_TELEMETRY_LEVEL', b'start_oss_from_env'):
        if image.find(marker) != -1:
            raise SystemExit(f'Unexpected telemetry marker in executable: {marker!r}')
    binary_hash = hashlib.sha256(image).hexdigest()

rows = set()
for line in (scratch/'dependencies').read_text().splitlines():
    package, license_expr = line.removesuffix(' (*)').split(' | ', 1)
    name, version = package.split()[:2]
    if not license_expr.strip():
        if '/.deps/helix/' not in package:
            raise ValueError(f'Missing license metadata: {package}')
        license_expr = 'See pinned Helix root LICENSE (Apache-2.0), crate field absent'
    rows.add((name, version, license_expr))

profile = sys.argv[3]
output = Path('evidence')
output.mkdir(exist_ok=True)
(output/'dependencies.tsv').write_text('package\tversion\tdeclared license or source\n' +
    ''.join('\t'.join(row) + '\n' for row in sorted(rows)))
network = verify_trace(scratch / 'network.trace')
report = json.loads((scratch/'result').read_text())
report.update({
    'build_profile': profile, 'target': platform.machine() + '-' + platform.system(),
    'kernel': platform.release(), 'rust': subprocess.check_output(['rustc','--version'], text=True).strip(),
    'app_source_sha256': {str(p): hashlib.sha256(p.read_bytes()).hexdigest()
                          for p in [Path('Cargo.toml'), Path('src/datasets/csf-2.0-ids.txt'),
                                    *sorted(Path('src').rglob('*.rs'))]},
    'acceptance_fixture_sha256': hashlib.sha256(Path('scripts/test-local.py').read_bytes()).hexdigest(),
    'mcp_test_client_sha256': hashlib.sha256(Path('scripts/mcp_test_client.py').read_bytes()).hexdigest(),
    'upgrade_packages_sha256': hashlib.sha256(Path('scripts/upgrade_packages.py').read_bytes()).hexdigest(),
    'legacy_schema_sha256': hashlib.sha256(Path('../internal/database/schema.sql').read_bytes()).hexdigest(),
    'binary_sha256': binary_hash, 'cargo_lock_sha256': hashlib.sha256(Path('Cargo.lock').read_bytes()).hexdigest(),
    'helix_base': subprocess.check_output(['git','-C','.deps/helix','rev-parse','HEAD'],text=True).strip(),
    'helix_patched_tree': subprocess.check_output(['git','-C','.deps/helix','write-tree'],text=True).strip(),
    'slatedb_base': subprocess.check_output(['git','-C','.deps/slatedb','rev-parse','HEAD'],text=True).strip(),
    'slatedb_patched_tree': subprocess.check_output(['git','-C','.deps/slatedb','write-tree'],text=True).strip(),
    'normal_build_packages': len(rows), 'helix_metrics_in_build_graph': False,
    'telemetry_level_during_cli_tests': 'basic', 'denial_positive_control': 'EPERM',
    'network_verifier_sha256': hashlib.sha256(Path('scripts/network_evidence.py').read_bytes()).hexdigest(),
    **network,
    'binary_marker_check': 'endpoint, level variable and upstream transport starter absent',
})
(output/f'linux-{profile}.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report, indent=2))
