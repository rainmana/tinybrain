"""Reject damaged downloads, unsafe archives and stale clean-install evidence."""
import hashlib
import json
from pathlib import Path
import stat
import tempfile
import unittest
import zipfile

from installation import beta8_checksum, check_install, checksum, inspect_package, scenario_hashes
from upgrade_packages import digest


TARGET = 'x86_64-unknown-linux-gnu'
SHA = hashlib.sha256(b'fixture').hexdigest()
COMMIT = '1' * 40
VERSION = '4.0.0-test'


class PackageTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.zip = self.folder / f'tinybrain-{TARGET}.zip'

    def package(self, *extra, mode=0o755, **changes):
        with zipfile.ZipFile(self.zip, 'w') as archive:
            info = zipfile.ZipInfo('tinybrain')
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | mode) << 16
            archive.writestr(info, b'fixture')
            build = dict(commit=COMMIT, version=VERSION, target=TARGET, binary_sha256=SHA)
            archive.writestr('build.json', json.dumps(build | changes))
            for entry in extra:
                archive.writestr(entry, b'other')
        return digest(self.zip)

    def inspect(self, sha):
        return inspect_package(self.zip, sha, TARGET, VERSION, COMMIT)

    def test_release_and_individual_checksums(self):
        sha = self.package()
        line = f'{sha}  {self.zip.name}'
        manifest = self.folder / 'SHA256SUMS'
        other = f'{SHA}  other.zip'
        for content in (line, f'{other}\n{line}'):
            manifest.write_text(content + '\n')
            self.assertEqual(checksum(manifest, TARGET), sha)
        for content in (other, line + '\n' + line, f'{sha} bad {self.zip.name}', f'bad {self.zip.name}'):
            manifest.write_text(content)
            with self.subTest(content=content), self.assertRaises(ValueError):
                checksum(manifest, TARGET)
        exe, files = self.inspect(sha)
        self.assertEqual(files[Path(exe)], SHA)
        with self.zip.open('ab') as stream:
            stream.write(b'changed')
        with self.assertRaisesRegex(ValueError, 'checksum'):
            self.inspect(sha)

    def test_archive_checks_precede_launch(self):
        for changes in (dict(target='wrong'), dict(version='wrong'), dict(commit='wrong'),
                        dict(binary_sha256='0' * 64), dict(mode=0o644)):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.inspect(self.package(**changes))

    def test_only_distinct_portable_files(self):
        link = zipfile.ZipInfo('alias')
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        for extra in [(link,), ('../outside',), ('a\\b',), ('/absolute',), ('CON.txt',), ('TINYBRAIN',),
                      ('data', 'Data/report'), ('templates/item', 'Templates')]:
            with self.subTest(names=extra), self.assertRaises(ValueError):
                self.inspect(self.package(*extra))


class ReceiptTests(unittest.TestCase):
    def test_install_receipt_is_bound_to_package_and_scenario(self):
        report = dict(format='tinybrain.clean-install.v1', target=TARGET, commit=COMMIT,
                      version=VERSION, binary_sha256=SHA, zip_sha256='2' * 64,
                      beta8_zip_sha256=beta8_checksum(TARGET), scripts_sha256=scenario_hashes(),
                      extractor='unzip', members_rehashed=284, linux_socket_denial=True, host_release='6',
                      fresh_cli=True, readonly_mcp=True, wrong_engagement_rejected=True,
                      restored_beta8_original=True, upgraded_backup_restored=True,
                      removal_preserved_data=True, beta8_rollback=True)
        inputs = (TARGET, COMMIT, VERSION, SHA, '2' * 64, 284)
        check_install(report, *inputs)
        for key in report:
            with self.subTest(key=key), self.assertRaises(ValueError):
                check_install(report | {key: False}, *inputs)


if __name__ == '__main__':
    unittest.main()
