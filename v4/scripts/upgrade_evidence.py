"""Bind the upgrade and client rehearsals to the tested binary and release inputs."""
import hashlib
import json

from upgrade_packages import FIXTURES, ROOT, digest


BETA1 = '4.0.0-beta.1'
BETA2 = '4.0.0-beta.2'
BETA3 = '4.0.0-beta.3'
BETA4 = '4.0.0-beta.4'
BETA5 = '4.0.0-beta.5'
BETA6 = '4.0.0-beta.6'
BETA7 = '4.0.0-beta.7'
BETA8 = '4.0.0-beta.8'


def script_hashes(scripts):
    # Windows can check out the Python sources with CRLF. Hash the same code
    # on the native runner and the Linux collector, normalizing newlines only.
    return {name: hashlib.sha256((ROOT / 'scripts' / name).read_text(encoding='utf-8').encode()).hexdigest()
            for name in scripts}


def turn_scenario_hashes():
    return script_hashes(('rehearse-turn-recall.py', 'mcp_test_client.py', 'upgrade_packages.py',
                          'upgrade_evidence.py'))


def check_turn_recall(receipt, version, binary_hash, helper_hash, *, target=None, zip_hash=None):
    """A local executable result cannot stand in for the packaged client check."""
    if (target is None) != (zip_hash is None):
        raise ValueError('A native target and ZIP hash must be provided together')
    report = json.loads(receipt.read_bytes())
    hashes = turn_scenario_hashes()
    expected = dict(format='tinybrain.turn-rehearsal.v1', version=version, target=target,
                    binary_sha256=binary_hash, helper_sha256=helper_hash, candidate_zip_sha256=zip_hash,
                    scenario_sha256=hashes, rehearsal_sha256=hashes['rehearse-turn-recall.py'])
    if any(k not in report or report[k] != value for k, value in expected.items()):
        raise ValueError('Turn receipt covers a different build, helper or scenario')
    checks = ('synthetic', 'repeated_turns_verified', 'scope_mismatch_rejected', 'empty_selection_rejected',
              'receipt_substitution_rejected', 'unavailable_binary_rejected', 'drift_rejected',
              'research_drift_rejected', 'corrupted_evidence_rejected', 'blocked_command_not_started',
              'prompt_private', 'restored_recall_verified', 'reads_preserved_files')
    if any(report.get(key) is not True for key in checks):
        raise ValueError('Incomplete per-turn recall checks')


def search_scenario_hashes():
    return script_hashes(('rehearse-search-upgrade.py', 'mcp_test_client.py', 'upgrade_packages.py',
                          'upgrade_evidence.py'))


def scenario_hashes(baseline):
    driver = {BETA1: 'test-beta1-upgrade.py', BETA2: 'test-beta2-storage.py',
              BETA3: 'test-beta3-upgrade.py', BETA4: 'rehearse-across.py',
              BETA5: 'rehearse-inbox-links.py', BETA6: 'rehearse-reassessment.py',
              BETA7: 'rehearse-handoff.py', BETA8: 'rehearse-compression.py'}[baseline]
    scripts = (driver, 'mcp_test_client.py', 'upgrade_packages.py', 'upgrade_evidence.py')
    if baseline in (BETA1, BETA2, BETA3):
        scripts += ('upgrade_notebook.py',)
    hashes = script_hashes(scripts)
    if baseline == BETA1:
        fixture = 'ff724f1-pb022-entry-files.zip'
        hashes[fixture] = digest(FIXTURES / fixture)
    if baseline == BETA3:
        hashes['tests/kev/sample.json'] = digest(ROOT / 'tests/kev/sample.json')
    if baseline == BETA4:
        for fixture in ('stix/review.json', 'csf/controls.json', 'csf/mapping.json',
                        'csf/core-1.json', 'csf/core-2.json'):
            hashes[f'tests/{fixture}'] = digest(ROOT / 'tests' / fixture)
    elif baseline not in (BETA6, BETA7, BETA8):
        hashes['handoff.json'] = digest(ROOT / 'templates/handoff.json')
    return hashes


def checked_report(receipt, baseline, target, version, binary_hash, zip_hash, *, search=False):
    report = json.loads(receipt.read_bytes())
    published = (FIXTURES / f'v{baseline}-SHA256SUMS').read_text().splitlines()
    pairs = {name: checksum for checksum, name in (line.split() for line in published)}
    formats = {BETA1: 'tinybrain.beta1-upgrade.v1', BETA2: 'tinybrain.beta2-upgrade.v1',
               BETA3: 'tinybrain.beta3-upgrade.v1', BETA4: 'tinybrain.beta4-upgrade.v1',
               BETA5: 'tinybrain.beta5-upgrade.v1', BETA6: 'tinybrain.beta6-upgrade.v1',
               BETA7: 'tinybrain.beta7-upgrade.v1', BETA8: 'tinybrain.beta8-upgrade.v1'}
    expected = dict(format='tinybrain.search-upgrade.v1' if search else formats[baseline], target=target, baseline=baseline, version=version,
                    previous_zip_sha256=pairs[f'tinybrain-{target}.zip'], candidate_binary_sha256=binary_hash,
                    candidate_zip_sha256=zip_hash,
                    scenario_sha256=search_scenario_hashes() if search else scenario_hashes(baseline))
    if any(k not in report or report[k] != value for k, value in expected.items()):
        raise ValueError(f'{baseline} upgrade receipt covers a different build or scenario')
    return report


def check_beta1_upgrade(receipt, target, version, binary_hash, zip_hash):
    report = checked_report(receipt, BETA1, target, version, binary_hash, zip_hash)
    cases = report['cases']
    if len(cases) != 2:
        raise ValueError('Both beta.1 backup layouts must be exercised')
    for case, (layout, count) in zip(cases, [('v1', 0), ('v2', 3)]):
        if not (case['from_format'] == f'tinybrain.backup.{layout}' and case['attachments'] == count
                and case['to_format'] == 'tinybrain.backup.v3' and case['live_and_restored_match'] is True
                and case['frozen_task_revision'] == 1 and case['latest_task_revision'] == 2
                and case['report_and_text_reproduced'] is True and case['downgrade_rejected'] is True
                and case['rollback_verified'] is True):
            raise ValueError(f'Incomplete beta.1 upgrade checks for {layout}')


def check_beta2_upgrade(receipt, target, version, binary_hash, zip_hash):
    report = checked_report(receipt, BETA2, target, version, binary_hash, zip_hash)
    if (report.get('backup_format') != 'tinybrain.backup.v3' or report.get('mixed_originals') != 17
            or report.get('report_and_text_reproduced') is not True
            or report.get('backup_unchanged') is not True or report.get('read_files_unchanged') is not True
            or report.get('rollback_verified') is not True):
        raise ValueError('Incomplete Beta 2 upgrade checks')


def check_beta3_upgrade(receipt, target, version, binary_hash, zip_hash):
    report = checked_report(receipt, BETA3, target, version, binary_hash, zip_hash)
    checks = ('report_and_text_reproduced', 'read_files_unchanged', 'backup_unchanged',
              'restored_mcp_matches_cli', 'rollback_verified')
    if (report.get('backup_format') != 'tinybrain.backup.v3' or report.get('batch_originals') != 2
            or report.get('dataset_sha256') != digest(ROOT / 'tests/kev/sample.json')
            or not all(report.get(key) is True for key in checks)):
        raise ValueError('Incomplete Beta 3 upgrade checks')


def check_beta4_upgrade(receipt, target, version, binary_hash, zip_hash):
    report = checked_report(receipt, BETA4, target, version, binary_hash, zip_hash)
    checks = ('beta4_upgrade_and_rollback', 'reads_preserved_files', 'restored_mcp_matches_cli',
              'restored_pin_replayed', 'trace_cursor_replayed', 'changed_query_rejected',
              'cross_engagement_cursor_rejected', 'damaged_feed_rejected')
    counts = dict(citations_checked=9, id_hits=5, text_hits=7, trace_depth=3, trace_edges=5)
    if (not all(report.get(key) is True for key in checks)
            or any(report.get(key) != value for key, value in counts.items())):
        raise ValueError('Incomplete Beta 4 upgrade checks')


def check_beta5_upgrade(receipt, target, version, binary_hash, zip_hash):
    report = checked_report(receipt, BETA5, target, version, binary_hash, zip_hash)
    checks = ('beta5_upgrade_and_rollback', 'stale_link_rejected', 'exact_retry_verified',
              'historical_pins_preserved', 'filtered_pagination_verified', 'reads_preserved_files',
              'restored_mcp_matches_cli', 'deletion_preserved_report')
    if (not all(report.get(key) is True for key in checks)
            or report.get('target_types') != ['finding', 'hypothesis', 'report']
            or report.get('independently_checked_digests') != 3 or report.get('damaged_originals_rejected') != 3):
        raise ValueError('Incomplete Beta 5 upgrade checks')


def check_beta6_upgrade(receipt, target, version, binary_hash, zip_hash):
    report = checked_report(receipt, BETA6, target, version, binary_hash, zip_hash)
    checks = ('beta6_upgrade_and_rollback', 'repeated_citation_grouped', 'guarded_triage_verified',
              'cursor_isolation_verified', 'closed_during_pagination', 'empty_page_continued',
              'restored_mcp_matches_cli', 'reads_preserved_files', 'report_bytes_verified',
              'report_replay_after_closure', 'rehashed_tampering_rejected', 'deleted_history_rejected',
              'report_matches_restored_mcp', 'guarded_outcome_retry_verified',
              'outcomes_per_current_item_verified', 'historical_outcomes_preserved',
              'outcome_links_match_restored_mcp', 'inbox_history_verified',
              'history_filters_and_paging_verified', 'history_matches_restored_mcp',
              'history_rejects_damaged_evidence')
    counts = dict(grouped_decisions=2, reasons_per_decision=2, replayed_example_pairs=2,
                  damaged_originals_rejected=3)
    if (report.get('rehearsal_sha256') != report['scenario_sha256']['rehearse-reassessment.py']
            or not all(report.get(key) is True for key in checks)
            or any(type(report.get(key)) is not int or report[key] != value for key, value in counts.items())):
        raise ValueError('Incomplete Beta 6 upgrade checks')


def check_beta7_upgrade(receipt, target, version, binary_hash, zip_hash):
    report = checked_report(receipt, BETA7, target, version, binary_hash, zip_hash)
    checks = ('synthetic', 'beta7_upgrade_and_rollback', 'legacy_retry_verified', 'upgraded_recall_verified',
              'restart_verified', 'restored_mcp_verified', 'scope_mismatch_rejected', 'drift_detected',
              'later_turn_verified', 'opposing_reviews_compared', 'damaged_evidence_rejected',
              'reads_preserved_files', 'untrusted_content_inert')
    if (any(report.get(key) is not True for key in checks)
            or report.get('rehearsal_sha256') != report['scenario_sha256']['rehearse-handoff.py']):
        raise ValueError('Incomplete Beta 7 handoff checks')


def check_search_upgrade(receipt, target, version, binary_hash, zip_hash):
    report = checked_report(receipt, BETA7, target, version, binary_hash, zip_hash, search=True)
    checks = ('synthetic', 'beta7_index_verified', 'append_verified', 'restart_verified',
              'restored_mcp_verified', 'rollback_verified', 'reads_preserved_files')
    if (any(report.get(key) is not True for key in checks)
            or report.get('queries') != 5
            or report.get('rehearsal_sha256') != report['scenario_sha256']['rehearse-search-upgrade.py']):
        raise ValueError('Incomplete search upgrade checks')


def check_beta8_upgrade(receipt, target, version, binary_hash, zip_hash):
    report = checked_report(receipt, BETA8, target, version, binary_hash, zip_hash)
    checks = ('synthetic', 'plain_bytes_verified', 'mixed_restore_verified', 'rollback_verified')
    size = report.get('sst_bytes_after_default')
    originals = {'old': b'quartzprevious', 'default': b'quartzdefault'.ljust(256 * 1024),
                 'plain': b'quartzplain'.ljust(256 * 1024)}
    if (not all(report.get(key) is True for key in checks)
            or report.get('original_bytes_per_append') != len(originals['default'])
            or type(size) is not int or not 0 < size < len(originals['default'])
            or report.get('originals_sha256') != {k: hashlib.sha256(v).hexdigest() for k, v in originals.items()}):
        raise ValueError('Incomplete Beta 8 compression checks')
