"""Exercise release evidence rejection against copies of the real Linux receipts."""
import json
from pathlib import Path
import tempfile
import unittest

from upgrade_evidence import check_beta1_upgrade, check_beta2_upgrade, check_beta3_upgrade
from upgrade_packages import ROOT

TARGET = 'x86_64-unknown-linux-gnu'
RELEASE = json.loads((ROOT / 'evidence/linux-release.json').read_bytes())
BUILD = (TARGET, RELEASE['cli_version'], RELEASE['binary_sha256'])


class UpgradeEvidenceTests(unittest.TestCase):
    def test_release_requires_matching_zip_and_scenario(self):
        for number, check in enumerate((check_beta1_upgrade, check_beta2_upgrade, check_beta3_upgrade), 1):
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
