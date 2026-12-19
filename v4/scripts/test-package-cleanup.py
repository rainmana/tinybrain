"""Keep Windows package cleanup retries separate from the tests they protect."""
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from upgrade_packages import package_workspace


def denied(filename='tinybrain.exe', code=32):
    error = PermissionError(13, 'file in use', str(Path('candidate') / filename))
    error.winerror = code
    return error


class PackageCleanup(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(patch('upgrade_packages.tempfile.TemporaryDirectory')).return_value
        directory.name = 'fixture'
        self.cleanup = directory.cleanup
        self.sleep = self.enterContext(patch('upgrade_packages.sleep'))
        self.enterContext(patch('upgrade_packages.print'))

    def test_transient_lock_preserves_test_failure(self):
        self.cleanup.side_effect = [denied(), denied(), None]
        with self.assertRaisesRegex(AssertionError, 'import failed'):
            with package_workspace('fixture-'):
                raise AssertionError('import failed')
        self.assertEqual(self.cleanup.call_count, 3)
        self.assertEqual(self.sleep.call_count, 2)

    def test_persistent_lock_fails_after_bounded_wait(self):
        self.cleanup.side_effect = denied()
        with self.assertRaises(PermissionError):
            with package_workspace('fixture-'):
                pass
        self.assertEqual(self.cleanup.call_count, 6)
        self.assertLess(sum(call.args[0] for call in self.sleep.call_args_list), 2)

    def test_unrelated_errors_are_immediate(self):
        for error in (denied('data.db'), denied(code=5), PermissionError('access denied')):
            with self.subTest(error=error):
                self.cleanup.reset_mock()
                self.cleanup.side_effect = error
                with self.assertRaises(PermissionError) as raised:
                    with package_workspace('fixture-'):
                        pass
                self.assertIs(raised.exception, error)
                self.cleanup.assert_called_once()
        self.sleep.assert_not_called()

    def test_sharing_violation_inside_test_is_never_retried(self):
        error = denied()
        with self.assertRaises(PermissionError) as raised:
            with package_workspace('fixture-'):
                raise error
        self.assertIs(raised.exception, error)
        self.cleanup.assert_called_once()
        self.sleep.assert_not_called()


class WindowsCleanup(unittest.TestCase):
    @unittest.skipUnless(os.name == 'nt', 'requires Windows file sharing')
    def test_real_windows_sharing_violation(self):
        # A normal Windows file handle denies deletion until the handle closes.
        with patch('upgrade_packages.sleep', side_effect=lambda _: handle.close()) as sleep:
            with package_workspace('tinybrain-locked-') as root:
                binary = root / 'candidate' / 'tinybrain.exe'
                binary.parent.mkdir()
                binary.write_bytes(b'fixture')
                handle = binary.open('rb')
                self.addCleanup(handle.close)
            sleep.assert_called()
            self.assertFalse(root.exists())


if __name__ == '__main__':
    unittest.main()
