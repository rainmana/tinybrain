"""Convert the pinned OWASP ASVS 5.0.0 English CSV to a local TinyBrain catalog."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import re

SOURCE = ('https://github.com/OWASP/ASVS/blob/c0930bfdda1bfca01b3a4b248667e6a95a8a25ae/'
          '5.0/docs_en/OWASP_Application_Security_Verification_Standard_5.0.0_en.csv')
SHA256 = '98c8fe911b9edb403af8ee05d3ce8201ecac2659e313b053890a62847cdcf680'
SIZE = 105100
HEADER = ['chapter_id', 'chapter_name', 'section_id', 'section_name',
          'req_id', 'req_description', 'L']


def records(data):
    reader = csv.reader(io.StringIO(data.decode('utf-8'), newline=''), strict=True)
    if next(reader, None) != HEADER:
        raise ValueError('unexpected ASVS CSV header')
    rows = list(reader)
    if rows and rows[-1] == []:  # The pinned file ends with a blank line.
        rows.pop()
    by_id = {}
    for index, row in enumerate(rows, 2):
        if len(row) != len(HEADER) or not all(field.strip() for field in row):
            raise ValueError(f'invalid fields at CSV row {index}')
        chapter, chapter_name, section, section_name, req, text, level = row
        if (not re.fullmatch(r'V[1-9][0-9]*\.[1-9][0-9]*\.[1-9][0-9]*', req)
                or req.rpartition('.')[0] != section or section.partition('.')[0] != chapter
                or level not in ('1', '2', '3')):
            raise ValueError(f'invalid hierarchy or level at CSV row {index}')

        for record in (
            dict(id=chapter, kind='chapter', text=chapter_name, links=[]),
            dict(id=section, kind='section', text=section_name,
                 links=[dict(relation='in_chapter', target=chapter)]),
            dict(id=req, kind='requirement', text=text,
                 links=[dict(relation='in_section', target=section),
                        dict(relation='level', target=level)]),
        ):
            key = record['id']
            if key in by_id and (key == req or by_id[key] != record):
                raise ValueError(f'duplicate requirement or inconsistent title at CSV row {index}')
            by_id[key] = record
    if not by_id:
        raise ValueError('empty ASVS CSV')
    return list(by_id.values())


def convert(source, destination):
    if source.is_symlink() or not source.is_file():
        raise ValueError('expected a local regular CSV file')
    with source.open('rb') as stream:
        data = stream.read(SIZE + 1)
    # Only these exact bytes qualify for the edition, language and attribution below.
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise ValueError('expected the original ASVS 5.0.0 English CSV (SHA-256 mismatch)')
    catalog = {
        'format': 'tinybrain.catalog.v1',
        'namespace': 'owasp.asvs.en',
        'edition': '5.0.0',
        'license': ('OWASP Application Security Verification Standard 5.0.0 (English), '
                    'OWASP ASVS contributors. Adapted from CSV to JSON by TinyBrain. '
                    f'{SOURCE} (SHA-256 {SHA256}). '
                    'CC BY-SA 4.0 https://creativecommons.org/licenses/by-sa/4.0/'),
        'records': records(data),
    }
    output = (json.dumps(catalog, ensure_ascii=False, separators=(',', ':')) + '\n').encode('utf-8')
    with destination.open('xb') as stream:
        stream.write(output)
    return dict(source_sha256=SHA256, catalog_sha256=hashlib.sha256(output).hexdigest(),
                records=len(catalog['records']))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='original CSV file, with unchanged line endings')
    parser.add_argument('destination', type=Path, help='new JSON file to create')
    args = parser.parse_args()
    try:
        print(json.dumps(convert(args.source, args.destination)))
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))
