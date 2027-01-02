"""Check the committed Linux evidence against the current lockfile, patch and acceptance fixture."""
import hashlib
import json
import sys
import tomllib
from pathlib import Path

from engine_sources import HELIX, SLATEDB
from upgrade_evidence import (check_beta1_upgrade, check_beta2_upgrade, check_beta3_upgrade,
                              check_beta4_upgrade, check_beta5_upgrade, check_beta6_upgrade, check_beta7_upgrade,
                              check_beta8_upgrade, check_search_upgrade, check_turn_recall)
from storage_evidence import check_publication
from writer_evidence import check_writer

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / 'evidence'
AUDIT = ROOT.parent / 'docs/v4'
sys.path.insert(0, str(AUDIT / 'tools'))
from probe_evidence import check_probe


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def read(name):
    return json.loads((EVIDENCE / name).read_text())


version = tomllib.loads((ROOT / 'Cargo.toml').read_text())['package']['version']
lock = digest(ROOT / 'Cargo.lock')
probe = AUDIT / 'probes/helix_phase_zero.rs'
security = read('rustsec.json')
require(security['cargo_lock_sha256'] == lock, 'RustSec receipt covers a different lockfile')
require(security['vulnerabilities'] == [], 'Unresolved RustSec vulnerabilities')
require(security['warnings'].get('unsound', []) == [], 'Unresolved RustSec unsoundness')
deps = (EVIDENCE / 'dependencies.tsv').read_text().splitlines()[1:]
require(all(line.split('\t')[0] != 'helix-metrics' for line in deps), 'metrics in package inventory')

for profile in ('debug', 'release'):
    report = read(f'linux-{profile}.json')
    check_writer(report)
    checks = {
        'cli_version': version, 'mcp_version': version,
        'build_profile': profile, 'cargo_lock_sha256': lock, 'helix_base': HELIX.commit,
        'helix_patched_tree': HELIX.tree, 'slatedb_base': SLATEDB.commit,
        'slatedb_patched_tree': SLATEDB.tree, 'network_verifier_sha256': digest(ROOT / 'scripts/network_evidence.py'),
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
        'live_and_restored_attachment_receipts': True,
        'local_dataset_editions': True,
        'feed_checks_sha256': hashlib.sha256((ROOT / 'scripts/feed_checks.py').read_text(encoding='utf-8').encode()).hexdigest(),
        'nvd_helper_sha256': hashlib.sha256((ROOT / 'scripts/nvd-feed.py').read_text(encoding='utf-8').encode()).hexdigest(),
        'kev_snapshot_sha256': digest(ROOT / 'tests/kev/sample.json'),
        'native_artifact_stream_recovery_and_backup': True, 'evidence_linked_finding_lifecycle': True,
        'attributed_finding_assessments_and_mcp': True,
        'finding_subject_links_and_history': True,
        'verified_source_locations_and_history': True,
        'hypothesis_reviews_and_citation_verification': True,
        'evidence_timeline_and_temporal_relations': True,
        'reproducible_timeline_reports_and_export': True,
        'versioned_report_templates_and_rendering': True,
        'report_template_sha256': {str(p.relative_to(ROOT)): digest(p) for p in
                                   sorted((ROOT/'templates').glob('*.json'))},
        'both_legacy_relationship_layouts_verified': True, 'relationship_crash_resume_verified': 1002,
        'legacy_entry_and_relationship_source_assessments': True,
        'context_snapshot_crash_resume_verified': 1002, 'both_context_snapshot_layouts_verified': True,
        'task_progress_crash_resume_verified': 1002, 'both_task_progress_layouts_verified': True,
        'mcp_imported_snapshots_and_tasks': True, 'mcp_session_record_lists': True, 'native_task_creation_and_restore': True, 'task_updates_and_history': True, 'native_session_create_and_resume': True,
        'native_snapshot_capture_and_restore': True,
        'legacy_schema_sha256': digest(ROOT.parent / 'internal/database/schema.sql'),
        'app_source_sha256': {str(p.relative_to(ROOT)): digest(p) for p in
                              [ROOT / 'Cargo.toml', ROOT / 'src/datasets/csf-2.0-ids.txt',
                               *sorted((ROOT / 'src').rglob('*.rs'))]},
        'acceptance_fixture_sha256': digest(ROOT / 'scripts/test-local.py'),
        'mcp_test_client_sha256': digest(ROOT / 'scripts/mcp_test_client.py'),
        'upgrade_packages_sha256': digest(ROOT / 'scripts/upgrade_packages.py'),
    }
    for key, value in checks.items():
        require(report.get(key) == value, f'{profile} receipt mismatch at {key}')
    calls, pairs = report.get('traced_network_calls'), report.get('local_socket_pairs')
    require(type(calls) is int and type(pairs) is int and calls > 0 and 0 <= pairs <= calls,
            f'invalid network totals in {profile} receipt')

check_publication(EVIDENCE / 'storage' / version / 'original-publication.json',
                  version, read('linux-release.json')['binary_sha256'])
check_beta1_upgrade(EVIDENCE / 'linux-beta1-upgrade.json', 'x86_64-unknown-linux-gnu', version,
                    read('linux-release.json')['binary_sha256'], None)
check_beta2_upgrade(EVIDENCE / 'linux-beta2-upgrade.json', 'x86_64-unknown-linux-gnu', version,
                    read('linux-release.json')['binary_sha256'], None)
check_beta3_upgrade(EVIDENCE / 'linux-beta3-upgrade.json', 'x86_64-unknown-linux-gnu', version,
                    read('linux-release.json')['binary_sha256'], None)
check_beta4_upgrade(EVIDENCE / 'linux-beta4-upgrade.json', 'x86_64-unknown-linux-gnu', version,
                    read('linux-release.json')['binary_sha256'], None)
check_beta5_upgrade(EVIDENCE / 'linux-beta5-upgrade.json', 'x86_64-unknown-linux-gnu', version,
                    read('linux-release.json')['binary_sha256'], None)
check_beta6_upgrade(EVIDENCE / 'linux-beta6-upgrade.json', 'x86_64-unknown-linux-gnu', version,
                    read('linux-release.json')['binary_sha256'], None)
check_beta7_upgrade(EVIDENCE / 'linux-beta7-upgrade.json', 'x86_64-unknown-linux-gnu', version,
                    read('linux-release.json')['binary_sha256'], None)
check_beta8_upgrade(EVIDENCE / 'linux-beta8-upgrade.json', 'x86_64-unknown-linux-gnu', version,
                    read('linux-release.json')['binary_sha256'], None)

check_search_upgrade(EVIDENCE / 'linux-search-upgrade.json', 'x86_64-unknown-linux-gnu', version,
                     read('linux-release.json')['binary_sha256'], None)

clients = read(f'research/{version}/clients.json')
require(clients['version'] == version and clients['synthetic'] is True
        and clients['binary_sha256'] == read('linux-release.json')['binary_sha256']
        and clients['rehearsal_sha256'] == digest(ROOT / 'scripts/rehearse-client-handoff.py')
        and clients['skill_sha256'] == digest(ROOT / 'skills/using-tinybrain-v4/SKILL.md')
        and clients['python_mcp'] and clients['codex'] and clients['restored_cross_client_recall'] is True
        and clients['skill_discovered'] is True and clients['invalid_receipt_rejected'] is True,
        'client handoff rehearsal missing or covers another executable, skill or scenario')

helper_hash = digest(ROOT / 'clients/turn_recall.py')
check_turn_recall(EVIDENCE / 'research' / version / 'turn-recall.json', version,
                  read('linux-release.json')['binary_sha256'], helper_hash)
turn = read(f'research/{version}/codex-turns.json')
require(turn['version'] == version and turn['synthetic'] is True
        and turn['binary_sha256'] == read('linux-release.json')['binary_sha256']
        and turn['helper_sha256'] == helper_hash
        and turn['rehearsal_sha256'] == digest(ROOT / 'scripts/rehearse-codex-turns.py') and turn['codex'],
        'Codex receipt covers a different client check or executable')
for check in ('fresh_recall_verified', 'missing_receipt_blocked', 'wrong_notebook_blocked',
              'missing_hook_blocked', 'restored_receipt_verified', 'client_restart_verified'):
    require(turn.get(check) is True, f'Codex receipt missing {check}')

research = read(f'research/{version}/search.json')
require(research['version'] == version and research['synthetic'] is True
        and research['binary_sha256'] == read('linux-release.json')['binary_sha256']
        and research['rehearsal_sha256'] == digest(ROOT / 'scripts/rehearse-research-search.py'),
        'research rehearsal covers a different executable or scenario')
for check in ('decision_sources_verified', 'source_editions_replayed', 'source_damage_rejected',
              'source_paging_matches_restored_mcp', 'resumed_source_verified', 'stix_source_history_verified',
              'source_impact_verified', 'impact_cursor_rejected', 'impact_restored_mcp_verified'):
    require(research.get(check) is True, f'missing decision source evidence at {check}')

recovery = read('linux-recovery-rehearsal.json')
require(recovery['format'] == 'tinybrain.recovery-rehearsal.v1'
        and recovery['target'] == 'x86_64-unknown-linux-gnu'
        and recovery['candidate_binary_sha256'] == read('linux-release.json')['binary_sha256']
        and recovery['rehearsal_sha256'] == digest(ROOT / 'scripts/rehearse-recovery.py'),
        'recovery rehearsal covers a different executable or scenario')
cases = recovery['cases']
expected_fixtures = {'sqlite': ('baf594f-v3-task-progress.sqlite.gz', 'tinybrain.backup.v1', 0),
                     'pocketbase': ('ff724f1-pb022-entry-files.zip', 'tinybrain.backup.v2', 3)}
require(sorted(case['layout'] for case in cases) == sorted(expected_fixtures), 'missing recovery layout')
for case in cases:
    fixture, backup_format, files = expected_fixtures[case['layout']]
    counts = case['compared_rows']
    require(case['fixture'] == fixture and case['fixture_sha256'] == digest(ROOT / 'tests/fixtures' / fixture)
            and case['backup_format'] == backup_format and case['compared_attachments'] == files
            and set(counts) == {'sessions', 'memory_entries', 'relationships', 'context_snapshots', 'task_progress'}
            and min(counts.values()) > 0 and counts['task_progress'] > 1000
            and case['live_and_restored_match'] and case['new_on_retry'] == 0
            and 0 < case['committed_before_resume'] < counts['task_progress'],
            'invalid recovery rehearsal evidence')

# Validate the historical run against its original source. Only the new replay
# uses the current search dependencies and the formatted example.
archive, original = check_probe(EVIDENCE / 'engine', AUDIT / 'evidence/original/helix_phase_zero.rs')
require(archive['variant'] == 'patched-e77028d8db33de2bb97f4ed3204f2f1ae11d40d7-b2225393d01aad9ddd6eb515f2d4c609fb128acb',
        'archived engine receipt uses a different source tree')
engine, replay = check_probe(EVIDENCE / 'engine/formatted', probe)
require(engine['variant'] == f'patched-{HELIX.tree}-{SLATEDB.tree}' and engine['cargo_lock_sha256'] == lock,
        'current engine receipt uses a different source tree or lockfile')
require(original == replay, 'Helix diagnostic outcomes changed after the dependency and formatting update')
print('Linux debug, optimized, original recovery, Beta 1 through 8 upgrades, agent handoffs, per-turn recall, decision sources, search upgrade, engine replay and RustSec receipts match their recorded inputs.')
