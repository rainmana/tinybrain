"""Check the committed Linux evidence against the current lockfile, patch and acceptance fixture."""
import hashlib
import json
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / 'evidence'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def read(name):
    return json.loads((EVIDENCE / name).read_text())


version = tomllib.loads((ROOT / 'Cargo.toml').read_text())['package']['version']
lock = digest(ROOT / 'Cargo.lock')
probe = ROOT.parent / 'docs/v4/probes/helix_phase_zero.rs'
prepare = (ROOT / 'scripts/prepare-helix.py').read_text()
expected = {key.lower(): value for key, value in re.findall(
    r"^(COMMIT|TREE) = '([a-f0-9]{40})'$", prepare, re.M)}
require(set(expected) == {'commit', 'tree'}, 'missing Helix source pin')
security = read('rustsec.json')
require(security['cargo_lock_sha256'] == lock, 'RustSec receipt covers a different lockfile')
deps = (EVIDENCE / 'dependencies.tsv').read_text().splitlines()[1:]
require(all(line.split('\t')[0] != 'helix-metrics' for line in deps), 'metrics in package inventory')

for profile in ('debug', 'release'):
    report = read(f'linux-{profile}.json')
    trace = EVIDENCE / f'{profile}-network.trace'
    checks = {
        'cli_version': version, 'mcp_version': version,
        'build_profile': profile, 'cargo_lock_sha256': lock, 'helix_base': expected['commit'],
        'helix_patched_tree': expected['tree'], 'network_trace_sha256': digest(trace),
        'normal_build_packages': len(deps), 'target': 'x86_64-Linux',
        'linux_cli': 'passed', 'mcp_stdio': 'passed', 'denial_positive_control': 'EPERM',
        'internet_socket_or_connect_attempts': 0, 'helix_metrics_in_build_graph': False,
        'competing_processes_preserved_single_original': True, 'mcp_identity_rebinding_rejected': True,
        'backup_restored_bytes_graph_and_fts': True, 'corrupt_restore_rejected': True,
        'annotation_hash_chain_and_pagination': True, 'annotation_retry_and_conflict': True,
        'annotation_isolation_and_restoration': True, 'annotation_competing_writers': True,
        'observation_exact_source_and_digest': True, 'observation_keyset_pagination': True,
        'observation_list_mcp_isolation_and_restore': True,
        'v3_sqlite_inventory_and_orphans': True, 'v3_sqlite_source_preserved': True,
        'v2_pocketbase_inventory_and_orphans': True, 'v2_pocketbase_metadata_and_source_verified': True,
        'legacy_session_import': True, 'session_crash_resume_verified': 1002,
        'v3_memory_entry_content_and_owner_verified': True, 'entry_crash_resume_verified': 1002,
        'pocketbase_entry_files_and_restore': True, 'pocketbase_file_import_resume_verified': 1002,
        'both_legacy_relationship_layouts_verified': True, 'relationship_crash_resume_verified': 1002,
        'legacy_entry_and_relationship_source_assessments': True,
        'context_snapshot_crash_resume_verified': 1002, 'both_context_snapshot_layouts_verified': True,
        'task_progress_crash_resume_verified': 1002, 'both_task_progress_layouts_verified': True,
        'mcp_imported_snapshots_and_tasks': True, 'mcp_session_record_lists': True, 'native_task_creation_and_restore': True, 'task_updates_and_history': True, 'native_session_create_and_resume': True,
        'native_snapshot_capture_and_restore': True,
        'legacy_schema_sha256': digest(ROOT.parent / 'internal/database/schema.sql'),
        'app_source_sha256': {str(p.relative_to(ROOT)): digest(p) for p in
                              [ROOT / 'Cargo.toml', *sorted((ROOT / 'src').rglob('*.rs'))]},
        'acceptance_fixture_sha256': digest(ROOT / 'scripts/test-local.py'),
        'mcp_test_client_sha256': digest(ROOT / 'scripts/mcp_test_client.py'),
    }
    for key, value in checks.items():
        require(report.get(key) == value, f'{profile} receipt mismatch at {key}')
    require(re.search(rb'AF_INET|AF_PACKET|connect\(', trace.read_bytes()) is None,
            f'unexpected network activity in {profile} trace')

engine = read('engine/helix-probe-runs.json')
require(engine['variant'] == 'patched-' + expected['tree'] and engine['probe_sha256'] == digest(probe),
        'engine receipt uses a different source tree or probe')
require([r['run'] for r in engine['runs']] == ['create', 'restart', 'crash', 'recovery', 'restore'],
        'engine receipt missing runs')
for run in engine['runs']:
    label = run['run']
    require(run['exit_code'] == (17 if label == 'crash' else 0), f'failed engine run {label}')
    require(not run['internet_socket_or_connect_attempts'], f'unexpected engine network activity in {label}')
    if label != 'crash':
        results = read(f'engine/helix-{label}.log')
        require(all(results.get(key) is True for key in ('disk_graph', 'filter', 'text', 'vector',
                                                         'rollback', 'read_only')), f'failed engine assertions in {label}')
print('Linux debug, optimized, engine replay and RustSec receipts match their recorded inputs.')
