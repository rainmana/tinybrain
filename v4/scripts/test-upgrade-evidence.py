"""Exercise release evidence rejection against copies of the real Linux receipts."""
import json
from pathlib import Path
import tempfile
import unittest

from upgrade_evidence import (check_beta1_upgrade, check_beta2_upgrade, check_beta3_upgrade,
                              check_beta4_upgrade, check_beta5_upgrade, check_beta6_upgrade, check_beta7_upgrade,
                              check_beta8_upgrade, check_search_upgrade, check_turn_recall)
from upgrade_packages import ROOT, digest

TARGET = 'x86_64-unknown-linux-gnu'
RELEASE = json.loads((ROOT / 'evidence/linux-release.json').read_bytes())
BUILD = (TARGET, RELEASE['cli_version'], RELEASE['binary_sha256'])


class UpgradeEvidenceTests(unittest.TestCase):
    def test_release_requires_matching_zip_and_scenario(self):
        checks = (check_beta1_upgrade, check_beta2_upgrade, check_beta3_upgrade,
                  check_beta4_upgrade, check_beta5_upgrade, check_beta6_upgrade, check_beta7_upgrade,
                  check_beta8_upgrade)
        for number, check in enumerate(checks, 1):
            source = ROOT / f'evidence/linux-beta{number}-upgrade.json'
            check(source, *BUILD, None)
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / 'receipt.json'
                with self.assertRaises(FileNotFoundError):
                    check(path, *BUILD, None)
                # Local binary receipts must never satisfy a ZIP check.
                archive = 'a' * 64
                with self.assertRaises(ValueError):
                    check(source, *BUILD, archive)
                data = json.loads(source.read_bytes())
                data['candidate_zip_sha256'] = archive
                path.write_text(json.dumps(data))
                check(path, *BUILD, archive)
                for field in ('format', 'baseline', 'target', 'version', 'previous_zip_sha256',
                              'candidate_zip_sha256', 'candidate_binary_sha256', 'scenario_sha256'):
                    with self.subTest(beta=number, field=field):
                        path.write_text(json.dumps({**data, field: None}))
                        with self.assertRaises(ValueError):
                            check(path, *BUILD, archive)

    def test_native_turn_check_binds_the_zip_and_exact_packaged_helper(self):
        target, version, binary = BUILD
        source = ROOT / 'evidence/research' / version / 'turn-recall.json'
        helper = digest(ROOT / 'clients/turn_recall.py')
        archive = 'a' * 64
        check_turn_recall(source, version, binary, helper)
        with self.assertRaises(ValueError):
            check_turn_recall(source, version, binary, helper, target=target, zip_hash=archive)
        data = dict(json.loads(source.read_bytes()), target=target, candidate_zip_sha256=archive)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'receipt.json'
            path.write_text(json.dumps(data))
            check_turn_recall(path, version, binary, helper, target=target, zip_hash=archive)
            for field in ('format', 'target', 'candidate_zip_sha256', 'helper_sha256', 'binary_sha256',
                          'scenario_sha256', 'rehearsal_sha256', 'blocked_command_not_started', 'prompt_private',
                          'research_drift_rejected', 'reads_preserved_files'):
                with self.subTest(field=field):
                    path.write_text(json.dumps({**data, field: None}))
                    with self.assertRaises(ValueError):
                        check_turn_recall(path, version, binary, helper, target=target, zip_hash=archive)

    def test_beta8_requires_compressed_and_plain_writes_and_both_restores(self):
        data = json.loads((ROOT / 'evidence/linux-beta8-upgrade.json').read_bytes())
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'receipt.json'
            for field, value in [('sst_bytes_after_default', 0), ('sst_bytes_after_default', True),
                                 ('sst_bytes_after_default', data['original_bytes_per_append']),
                                 ('original_bytes_per_append', 0), ('plain_bytes_verified', False),
                                 ('mixed_restore_verified', False), ('rollback_verified', False),
                                 ('originals_sha256', {})]:
                with self.subTest(field=field, value=value):
                    path.write_text(json.dumps({**data, field: value}))
                    with self.assertRaises(ValueError):
                        check_beta8_upgrade(path, *BUILD, None)

    def test_search_upgrade_requires_old_index_new_writes_and_restore(self):
        source = ROOT / 'evidence/linux-search-upgrade.json'
        check_search_upgrade(source, *BUILD, None)
        data = json.loads(source.read_bytes())
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'receipt.json'
            for field in ('synthetic', 'beta7_index_verified', 'queries', 'append_verified', 'restart_verified',
                          'restored_mcp_verified', 'rollback_verified', 'reads_preserved_files',
                          'rehearsal_sha256', 'scenario_sha256', 'previous_zip_sha256', 'candidate_binary_sha256'):
                with self.subTest(field=field):
                    path.write_text(json.dumps({**data, field: False}))
                    with self.assertRaises(ValueError):
                        check_search_upgrade(path, *BUILD, None)
            with self.assertRaises(ValueError):
                check_search_upgrade(source, *BUILD, 'a' * 64)

    def test_beta7_requires_complete_handoff(self):
        data = json.loads((ROOT / 'evidence/linux-beta7-upgrade.json').read_bytes())
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'receipt.json'
            for field in ('synthetic', 'beta7_upgrade_and_rollback', 'legacy_retry_verified',
                          'upgraded_recall_verified', 'restart_verified', 'restored_mcp_verified',
                          'scope_mismatch_rejected', 'drift_detected', 'later_turn_verified',
                          'opposing_reviews_compared', 'damaged_evidence_rejected', 'reads_preserved_files',
                          'untrusted_content_inert', 'rehearsal_sha256'):
                with self.subTest(field=field):
                    path.write_text(json.dumps({**data, field: False}))
                    with self.assertRaisesRegex(ValueError, 'Incomplete Beta 7'):
                        check_beta7_upgrade(path, *BUILD, None)

    def test_beta6_requires_complete_rehearsal(self):
        data = json.loads((ROOT / 'evidence/linux-beta6-upgrade.json').read_bytes())
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'receipt.json'
            for field in ('beta6_upgrade_and_rollback', 'reads_preserved_files', 'restored_mcp_matches_cli',
                          'rehearsal_sha256', 'repeated_citation_grouped', 'guarded_triage_verified',
                          'cursor_isolation_verified', 'closed_during_pagination', 'empty_page_continued',
                          'report_bytes_verified', 'report_replay_after_closure', 'rehashed_tampering_rejected',
                          'deleted_history_rejected', 'report_matches_restored_mcp', 'guarded_outcome_retry_verified',
                          'outcomes_per_current_item_verified', 'historical_outcomes_preserved',
                          'outcome_links_match_restored_mcp', 'inbox_history_verified',
                          'history_filters_and_paging_verified', 'history_matches_restored_mcp',
                          'history_rejects_damaged_evidence', 'grouped_decisions', 'reasons_per_decision',
                          'replayed_example_pairs', 'damaged_originals_rejected'):
                with self.subTest(field=field):
                    path.write_text(json.dumps({**data, field: False}))
                    with self.assertRaisesRegex(ValueError, 'Incomplete Beta 6'):
                        check_beta6_upgrade(path, *BUILD, None)

    def test_beta5_requires_complete_rehearsal(self):
        data = json.loads((ROOT / 'evidence/linux-beta5-upgrade.json').read_bytes())
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'receipt.json'
            for field in ('beta5_upgrade_and_rollback', 'stale_link_rejected', 'exact_retry_verified',
                          'historical_pins_preserved', 'filtered_pagination_verified', 'reads_preserved_files',
                          'restored_mcp_matches_cli', 'deletion_preserved_report', 'target_types',
                          'independently_checked_digests', 'damaged_originals_rejected'):
                with self.subTest(field=field):
                    path.write_text(json.dumps({**data, field: False}))
                    with self.assertRaisesRegex(ValueError, 'Incomplete Beta 5'):
                        check_beta5_upgrade(path, *BUILD, None)

    def test_beta4_requires_complete_rehearsal(self):
        data = json.loads((ROOT / 'evidence/linux-beta4-upgrade.json').read_bytes())
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'receipt.json'
            for field in ('beta4_upgrade_and_rollback', 'reads_preserved_files', 'restored_mcp_matches_cli',
                          'restored_pin_replayed', 'trace_cursor_replayed', 'changed_query_rejected',
                          'cross_engagement_cursor_rejected', 'damaged_feed_rejected',
                          'citations_checked', 'id_hits', 'text_hits', 'trace_depth', 'trace_edges'):
                with self.subTest(field=field):
                    path.write_text(json.dumps({**data, field: False}))
                    with self.assertRaisesRegex(ValueError, 'Incomplete Beta 4'):
                        check_beta4_upgrade(path, *BUILD, None)

    def test_beta3_requires_complete_rehearsal(self):
        data = json.loads((ROOT / 'evidence/linux-beta3-upgrade.json').read_bytes())
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'receipt.json'
            for field in ('batch_originals', 'dataset_sha256', 'backup_format', 'report_and_text_reproduced',
                          'read_files_unchanged', 'backup_unchanged', 'restored_mcp_matches_cli', 'rollback_verified'):
                with self.subTest(field=field):
                    path.write_text(json.dumps({**data, field: False}))
                    with self.assertRaisesRegex(ValueError, 'Incomplete Beta 3'):
                        check_beta3_upgrade(path, *BUILD, None)

    def test_beta2_requires_complete_rehearsal(self):
        data = json.loads((ROOT / 'evidence/linux-beta2-upgrade.json').read_bytes())
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'receipt.json'
            for field in ('mixed_originals', 'backup_format', 'report_and_text_reproduced',
                          'read_files_unchanged', 'backup_unchanged', 'rollback_verified'):
                with self.subTest(field=field):
                    path.write_text(json.dumps({**data, field: False}))
                    with self.assertRaisesRegex(ValueError, 'Incomplete Beta 2'):
                        check_beta2_upgrade(path, *BUILD, None)


if __name__ == '__main__':
    unittest.main()
