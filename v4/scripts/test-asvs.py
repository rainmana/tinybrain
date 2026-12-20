"""Offline converter tests using only invented CSV records."""
import csv
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('asvs', Path(__file__).with_name('convert-asvs.py'))
asvs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(asvs)

HEADER = b'chapter_id,chapter_name,section_id,section_name,req_id,req_description,L\n'
FIRST = 'V2,Chapter,V2.1,Section,V2.1.1,"One, ""two"" and café",1\n'.encode()
SECOND = b'V2,Chapter,V2.1,Section,V2.1.2,Another sentence.,3\n'
SAMPLE = HEADER + FIRST + SECOND + b'\n'


class ASVSTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.source = Path(directory.name) / 'input.csv'
        self.source.write_bytes(SAMPLE)
        self.output = Path(directory.name) / 'catalog.json'

    def test_pinned_conversion(self):
        digest = hashlib.sha256(SAMPLE).hexdigest()
        with patch.object(asvs, 'SHA256', digest):
            receipt = asvs.convert(self.source, self.output)
            duplicate = self.output.with_name('copy.json')
            self.assertEqual(asvs.convert(self.source, duplicate), receipt)
            with self.assertRaises(FileExistsError):
                asvs.convert(self.source, self.output)
            with self.assertRaises(FileExistsError):
                asvs.convert(self.source, self.source)
        self.assertEqual(self.source.read_bytes(), SAMPLE)
        data = self.output.read_bytes()
        self.assertEqual(duplicate.read_bytes(), data)
        self.assertEqual(receipt, dict(source_sha256=digest, records=4,
                                       catalog_sha256=hashlib.sha256(data).hexdigest()))
        result = json.loads(data)
        self.assertEqual(result['format'], 'tinybrain.catalog.v1')
        self.assertEqual(result['namespace'], 'owasp.asvs.en')
        self.assertEqual(result['edition'], '5.0.0')
        for notice in (digest, 'CC BY-SA 4.0', 'OWASP', 'Adapted', asvs.SOURCE):
            self.assertIn(notice, result['license'])
        self.assertLessEqual(len(result['license'].encode()), 512)
        chapter, section, first, second = result['records']
        self.assertEqual(chapter, dict(id='V2', kind='chapter', text='Chapter', links=[]))
        self.assertEqual(section, dict(id='V2.1', kind='section', text='Section',
                                       links=[dict(relation='in_chapter', target='V2')]))
        self.assertEqual(first, dict(id='V2.1.1', kind='requirement', text='One, "two" and café',
                                     links=[dict(relation='in_section', target='V2.1'),
                                            dict(relation='level', target='1')]))
        self.assertEqual(second['links'][1], dict(relation='level', target='3'))

    def test_other_files_cannot_claim_the_published_edition(self):
        for data in (SAMPLE, b'', b'x' * (asvs.SIZE + 1)):
            self.source.write_bytes(data)
            with self.assertRaisesRegex(ValueError, 'SHA-256 mismatch'):
                asvs.convert(self.source, self.output)
            self.assertFalse(self.output.exists())

    def test_invalid_rows(self):
        for bad in (b'', HEADER, SAMPLE.replace(b'chapter_id', b'wrong'),
                    HEADER + FIRST + FIRST, HEADER + FIRST + b'\n' + SECOND,
                    SAMPLE.replace(b'Chapter', b'Other', 1), SAMPLE.replace(b'Section', b'Other', 1),
                    SAMPLE.replace(b'V2.1.2', b'V2.2.2'), SAMPLE.replace(b'V2.1.2', b'V2.1.0'),
                    SAMPLE.replace(b',3\n', b',4\n'), SAMPLE.replace(b',3\n', b',3,4\n'),
                    SAMPLE.replace(b'Another sentence.', b' '), SAMPLE.replace(b'V2', b'\xff'),
                    HEADER + FIRST + b'"unfinished'):
            with self.subTest(data=bad), self.assertRaises((ValueError, csv.Error)):
                asvs.records(bad)


if __name__ == '__main__':
    unittest.main()
