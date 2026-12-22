"""Offline tests for the bounded TAXII and STIX readers."""
import json
import unittest
from unittest.mock import patch

import taxii_pages as pages


UID = '56fb814b-73ca-4094-a342-496aee7d6584'
BUNDLE = b'{"type":"bundle","id":"bundle--' + UID.encode() + b'","objects":['
ITEM = dict(type='x-example', id='x-example--' + UID, spec_version='2.1')
RAW = json.dumps(ITEM, separators=(',', ':')).encode()


def page(**fields):
    return json.dumps(dict(objects=[ITEM], **fields)).encode()


class PageTests(unittest.TestCase):
    def test_exact_object_bytes_and_opaque_token(self):
        # Account for multibyte text before and within the array, JSON
        # punctuation inside strings, escapes, whitespace and numeric forms.
        token = 'á +&?=🗂'
        raw = RAW[:-1] + r', "n" : 1.20e-02, "x_note":"Δ \u0394 ] , } \" 💡" }'.encode()
        content = (b'{"next":' + json.dumps(token, ensure_ascii=False).encode()
                   + b', "obje\\u0063ts": [ \r\n' + raw + b',\t' + RAW + b' ],"more":true}')
        result = pages.parse_page(content)
        self.assertTrue(result.more)
        self.assertEqual(result.next_token, token)
        self.assertEqual(result.objects, [raw, RAW])
        self.assertNotIn(token, repr(result))
        self.assertNotIn(UID, repr(result))
        self.assertEqual(pages.bundle_objects(BUNDLE + b'\n' + raw + b', ' + RAW + b'\n]}'), [raw, RAW])

    def test_final_pages(self):
        for data in (b'{}', b'\n { "more" : false } \t'):
            self.assertEqual(pages.parse_page(data), pages.Page([], False, None, []))
        self.assertEqual(pages.parse_page(page()), pages.Page([json.dumps(ITEM).encode()], False, None, [ITEM['id']]))
        # Native STIX validation decides which objects may omit spec_version.
        data = b'{"objects":[{"type":"file","id":"file--' + UID.encode() + b'"}]}'
        self.assertEqual(len(pages.parse_page(data).objects), 1)

    def test_continuations(self):
        for data in (page(more=True), page(next='sensitive'), page(more=False, next='sensitive'),
                     page(more=1, next='sensitive'), page(more='true'), b'{"more":true,"next":"sensitive"}'):
            with self.assertRaises(ValueError) as caught:
                pages.parse_page(data)
            self.assertNotIn('sensitive', str(caught.exception))
        for token in ('', ' ', None, True, 7, [], 'x\n', 'x\x7f', 'x\x80', '\ud800', 'é'*2049):
            self.assertFalse(pages.valid_token(token))
            with self.assertRaises(ValueError):
                pages.parse_page(page(more=True, next=token))
        self.assertEqual(pages.parse_page(page(more=True, next='é'*2048)).next_token, 'é'*2048)

    def test_strict_envelope_and_delimiters(self):
        for data in (b'', b'[]', b'null', b'{}{}', b'{', b'{"more":false,}', b'{"unknown":1}',
                     b'{"objects":[]}', b'{"objects":null}', b'{"objects":[null]}', b'{"objects":{}}',
                     b'{"objects":[' + RAW + b',]}', b'{"objects":[' + RAW + RAW + b']}',
                     b'{"more":false,"m\\u006fre":false}', b'{"objects":[' + RAW + b'],"objects":[]}',
                     b'{"next":"\\u0000","more":true}', b'\xef\xbb\xbf{}', b'{"more":false}\xff',
                     b'{"objects":[' + RAW + b']\v}', b'{"objects":[' + RAW + b']} false'):
            with self.subTest(data=data[:32]), self.assertRaises(ValueError):
                pages.parse_page(data)

    def test_reject_ambiguous_objects_in_both_formats(self):
        for bad in (b'NaN', b'Infinity', b'-Infinity', b'5e900', b'{"hidden":0,"h\\u0069dden":1}',
                    b'"\\ud800"', b'{"\\udfff":2}', b'[{"name":1,"name":2}]', b'[' * 2000 + b']' * 2000):
            item = RAW[:-1] + b',"x_private":' + bad + b'}'
            for reader, prefix in [(pages.parse_page, b'{"objects":['), (pages.bundle_objects, BUNDLE)]:
                with self.assertRaises(ValueError) as caught:
                    reader(prefix + item + b']}')
                self.assertNotIn('x_private', str(caught.exception))

    def test_identity_and_version(self):
        for update in (dict(spec_version='2.0'), dict(spec_version=None), dict(type='x-other'),
                       dict(type='bundle', id='bundle--' + UID), dict(type=[]), dict(id=None),
                       dict(id='x-example--' + UID.upper()), dict(id='x-example--' + '0'*36)):
            with self.subTest(update=update), self.assertRaises(ValueError):
                pages.parse_page(json.dumps(dict(objects=[dict(ITEM, **update)])).encode())

    def test_bundle_envelope(self):
        valid = BUNDLE + RAW + b']}'
        for bad in (page(), BUNDLE + b']}', valid.replace(b'bundle--', b'x-note--'),
                    valid.replace(b'"type":"bundle"', b'"type":"grouping"'), valid + b'x',
                    valid[:-1] + b',"next":"private"}', valid[:-1] + b',"id":"private"}'):
            with self.assertRaises(ValueError):
                pages.bundle_objects(bad)

    def test_size_and_count_boundaries(self):
        for reader, prefix, byte_limit, count_limit in (
                (pages.parse_page, b'{"objects":[', 'MAX_PAGE_BYTES', 'MAX_OBJECTS'),
                (pages.bundle_objects, BUNDLE, 'MAX_BUNDLE_BYTES', 'MAX_BUNDLE_OBJECTS')):
            data = prefix + RAW + b']}'
            with patch.object(pages, byte_limit, len(data)), patch.object(pages, 'MAX_OBJECT_BYTES', len(RAW)):
                reader(data)
                with self.assertRaises(ValueError):
                    reader(data + b' ')
            with patch.object(pages, 'MAX_OBJECT_BYTES', len(RAW) - 1), self.assertRaises(ValueError):
                reader(data)
            with patch.object(pages, count_limit, 1), self.assertRaises(ValueError):
                reader(prefix + RAW + b',' + RAW + b']}')

    def test_timestamp_precision_and_calendar(self):
        self.assertEqual(pages.timestamp('1969-12-31T23:59:59.999999Z'), -1000)
        self.assertEqual(pages.timestamp('1970-01-01T00:00:00.000001Z'), 1000)
        self.assertEqual(pages.timestamp('2024-03-01T00:00:00.000000Z')
                         - pages.timestamp('2024-02-29T23:59:59.999999Z'), 1000)
        for bad in (None, '', '2024-01-01T00:00:00Z', '2024-01-01T00:00:00.123Z',
                    '2024-01-01T00:00:00.1234567Z', '2024-01-01T00:00:00.123456+00:00',
                    '2023-02-29T00:00:00.000000Z', '2024-01-01t00:00:00.000000z',
                    '2024-01-01T24:00:00.000000Z', '2024-01-01T00:00:00.000000Z\n'):
            with self.assertRaises(ValueError):
                pages.timestamp(bad)


if __name__ == '__main__':
    unittest.main()
