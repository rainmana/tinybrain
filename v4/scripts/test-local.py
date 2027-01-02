#!/usr/bin/env python3
"""Exercise the built v4 CLI in separate native processes, using temporary engagements."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
import argparse
import base64
import gzip
import hashlib
import json
import os
from pathlib import Path
import platform
import sqlite3
import stat
import struct
import subprocess
import tempfile
import threading
import time
import zipfile

from feed_checks import verify_feeds
from mcp_test_client import VERSION, mcp_client
from upgrade_packages import file_hashes, kill_after_batch
from writer_evidence import WRITES


def verify_mcp(binary, a, b, root, env, evidence):
    def call(request, tool, **arguments):
        return request('tools/call', {'name':tool, 'arguments':arguments})

    with mcp_client(binary, a, env) as request:
        tools = {t['name']:t for t in request('tools/list')['result']['tools']}
        assert set(tools) == {'get_observation','read_artifact','read_artifacts','search_observations','list_observations',
                              'list_inbox','inbox_history','inbox_item','diff_inbox_item','inbox_impact','reassessment_queue','reassessment_report',
                              'list_subscriptions','subscription_status','diff_subscription',
                              'list_saved_searches','run_saved_search','diff_saved_search',
                              'search_kev','list_datasets','search_dataset','search_datasets','trace_datasets','diff_datasets',
                              'lookup_top10','lookup_mapping','lookup_cve','lookup_nvd','nvd_status','preview_nvd',
                              'list_annotations','get_annotation_history','get_context_snapshot','get_task_progress',
                              'list_context_snapshots','list_task_progress','get_task_progress_history',
                              'get_session','list_sessions','resume_session','recall_handoff','get_finding_history','list_finding_assessments',
                              'list_finding_repositories','read_finding_source',
                              'list_report_templates','get_report_template','get_report_template_history',
                              'list_reports','get_report','verify_report',
                              'list_timeline_events','get_timeline_event_history','compare_timeline_events','verify_timeline_event',
                              'list_hypotheses','get_hypothesis_history','verify_hypothesis_review',
                              'search_research','verify_research','compare_research',
                              'list_research_sources','check_research_source','research_source_impact',
                              'list_research_searches','get_research_search','diff_research_search',
                              'list_findings','search_findings','verify_finding','list_finding_subjects',
                              'list_finding_links','get_finding_link_history'}
        assert all(t['annotations']['readOnlyHint'] for t in tools.values())
        assert 'text' not in tools['inbox_history']['inputSchema']['properties']
        assert call(request, 'inbox_history')['result']['structuredContent']['items'] == []
        denied = call(request, 'inbox_history', text=True)
        assert 'error' in denied or denied['result']['isError']
        assert 'id' in tools['get_observation']['inputSchema']['required']
        for name, field in [('get_context_snapshot', 'snapshot_id'), ('get_task_progress', 'task_id')]:
            schema = tools[name]['inputSchema']
            assert schema['required'] == [field] and set(schema['properties']) == {field}
            assert schema['additionalProperties'] is False
            for args in ({}, {'id': 'other'}, {field: 'other', 'data_dir': str(b)}):
                reply = call(request, name, **args)
                assert 'error' in reply or reply['result']['isError']
            assert call(request, name, **{field: 'missing'})['result']['isError']
        for name in ('list_context_snapshots', 'list_task_progress'):
            schema = tools[name]['inputSchema']
            fields = {'session_id', 'limit', 'offset'}
            if name == 'list_task_progress':
                fields.add('status')
            assert schema['required'] == ['session_id'] and set(schema['properties']) == fields, schema
            assert schema['additionalProperties'] is False
            for args in ({}, {'session_id': 's', 'data_dir': str(b)}, {'session_id': 's', 'offset': -1}):
                assert call(request, name, **args)['result']['isError']
            for limit in (0, 101):
                assert 'limit' in call(request, name, session_id='s', limit=limit)['result']['structuredContent']['error']
            assert 'session not found' in call(request, name, session_id='missing')['result']['structuredContent']['error']
        assert call(request, 'list_context_snapshots', session_id='s', status='active')['result']['isError']
        artifact = call(request, 'read_artifact', id='obs.1')['result']['structuredContent']
        assert base64.b64decode(artifact['content_base64']) == evidence
        assert hashlib.sha256(evidence).hexdigest() == artifact['sha256']
        def list_observations(**filters):
            return call(request, 'list_observations', **filters)['result']['structuredContent']

        match = list_observations(source=artifact['source'], sha256=artifact['sha256'].upper())
        assert match == {'engagement_id': artifact['engagement_id'], 'next_after': None,
                         'observations': [{k: artifact[k] for k in ('observation_id', 'source', 'ingested_unix_ms')}]}
        page = list_observations(source='report', limit=1)
        assert page['next_after'] == 'report-a' and page['observations'][0]['observation_id'] == 'report-a'
        last = list_observations(source='report', after=page['next_after'], limit=1)
        assert last['next_after'] is None and last['observations'][0]['observation_id'] == 'report-b'
        assert not list_observations(source='MCP fixture')['observations']
        invalid_page = call(request, 'list_observations', limit=0)
        assert 'error' in invalid_page or invalid_page['result']['isError']
        foreign = call(request, 'list_observations', data_dir=str(b))
        assert 'error' in foreign or foreign['result']['isError']
        rejected = call(request, 'store_observation', id='mcp-write', source='test',content_base64='eA==')
        assert 'error' in rejected or rejected['result']['isError']
        rejected = call(request, 'store_observations', observations=[dict(id='read-only', source='test', content_base64='')])
        assert 'error' in rejected or rejected['result']['isError']
        history = call(request, 'get_annotation_history', observation_id='obs.1', annotation_id='analysis',
                       limit=1)['result']['structuredContent']
        assert history['latest_revision'] == 2 and history['revisions'][0]['author'] == 'Morgan'
        assert history['revisions'][0]['text'] == 'Attribution “unconfirmed”.\n'
        listed = call(request, 'list_annotations', observation_id='obs.1')['result']['structuredContent']
        assert [entry['key'] for entry in listed['annotations']] == ['analysis', 'review']
        denied = call(request, 'append_annotation', observation_id='obs.1', annotation_id='analysis',
                      base=2, author='read-only client', kind='ai', text='uncommitted')
        assert 'error' in denied or denied['result']['isError']
        invalid = call(request, 'get_observation', id='obs.1', data_dir=str(b))
        assert 'error' in invalid or invalid['result']['isError']
        assert call(request, 'get_observation', id='missing')['result']['isError'] is True
        # Replacing the launch path with a second valid private engagement
        # cannot redirect an already-authorized client.
        old = root/'mcp-original'
        a.rename(old)
        b.rename(a)
        try:
            switched = call(request,'get_observation', id='obs.1')['result']
            assert switched['isError'] and 'identity changed' in switched['structuredContent']['error']
            for tool, args in [('read_artifacts', {'ids':['obs.1']}), ('list_findings', {}), ('list_finding_subjects', {}),
                               ('search_kev', {'snapshot_id':'sample'}),
                               ('lookup_top10', {'snapshot_id':'top','cwe_snapshot_id':'cwe'}),
                               ('lookup_mapping', {'mapping_id':'map','from_snapshot':'source','to_snapshot':'target'}),
                               ('lookup_cve', {'cve':'CVE-2025-1000'}),
                               ('preview_nvd', {'base':0, 'annual':['2025=sample']}),
                               ('nvd_status', {}), ('lookup_nvd', {'cve':'CVE-2025-1000'}),
                               ('list_datasets', {}), ('search_dataset', {'snapshot_id':'sample'}),
                               ('search_datasets', {'snapshot_ids':['sample'], 'text':'review'}),
                               ('trace_datasets', {'snapshot_ids':['sample'], 'start_snapshot':'sample', 'id':'AC.1'}),
                               ('list_inbox', {}), ('inbox_history', {}), ('reassessment_queue', {}), ('inbox_item', {'item_id':'a'*64}),
                               ('reassessment_report', {'target':'report','target_id':'review'}),
                               ('diff_inbox_item', {'item_id':'a'*64}), ('inbox_impact', {'item_id':'a'*64}),
                               ('list_subscriptions', {}), ('subscription_status', {'name':'updates'}),
                               ('diff_subscription', {'name':'updates','search':'saved','expect_state_id':'a'*64}),
                               ('list_saved_searches', {}), ('run_saved_search', {'name':'saved'}),
                               ('diff_saved_search', {'name':'saved','replace':['sample=updated']}),
                               ('diff_datasets', {'before_id':'sample','after_id':'updated'}),
                               ('list_finding_repositories', {}), ('read_finding_source', {'subject_id':'app'}),
                               ('list_report_templates', {}), ('get_report_template', {'template_id':'brief','revision':1}),
                               ('get_report_template_history', {'template_id':'brief'}),
                               ('list_reports', {}), ('get_report', {'report_id':'review'}),
                               ('verify_report', {'report_id':'review'}),
                               ('list_timeline_events', {}), ('get_timeline_event_history', {'event_id':'shared'}),
                               ('compare_timeline_events', {'left':'a','right':'b'}),
                               ('verify_timeline_event', {'event_id':'shared','revision':1}),
                               ('list_hypotheses', {}), ('get_hypothesis_history', {'hypothesis_id':'shared'}),
                               ('verify_hypothesis_review', {'hypothesis_id':'shared','sequence':1}),
                               ('list_finding_links', {'finding_id':'header'}),
                               ('get_finding_link_history', {'finding_id':'header','subject_id':'app'}),
                               ('get_finding_history', {'finding_id': 'header'}),
                               ('list_finding_assessments', {'finding_id': 'header', 'revision': 1})]:
                reply = call(request, tool, **args)['result']
                assert reply['isError'] and 'identity changed' in reply['structuredContent']['error']
            switched_page = call(request,'list_observations')['result']
            assert switched_page['isError'] and 'identity changed' in switched_page['structuredContent']['error']
            for name, field in [('get_context_snapshot', 'snapshot_id'), ('get_task_progress', 'task_id')]:
                reply = call(request, name, **{field: 'missing'})['result']
                assert reply['isError'] and 'identity changed' in reply['structuredContent']['error']
            for name in ('list_context_snapshots', 'list_task_progress'):
                reply = call(request, name, session_id='s')['result']
                assert reply['isError'] and 'identity changed' in reply['structuredContent']['error']
        finally:
            a.rename(b)
            old.rename(a)

    with mcp_client(binary,b,env,allow_write=True) as request:
        data = {'id':'mcp-write','source':'MCP fixture','content_base64':base64.b64encode(b'feldspar').decode()}
        # Neither a new write nor the retry path may follow a replaced launch directory.
        b.rename(old)
        a.rename(b)
        try:
            switched = call(request, 'store_observations', observations=[data])['result']
            assert switched['isError'] and 'identity changed' in switched['structuredContent']['error']
        finally:
            b.rename(a)
            old.rename(b)
        write = call(request,'store_observation',**data)['result']['structuredContent']
        assert write['created'] is True
        assert call(request,'store_observation',**data)['result']['structuredContent']['created'] is False
        note = dict(observation_id='mcp-write', annotation_id='check', base=0,
                    author='MCP test model', kind='ai', text='A caller-supplied interpretation.')
        receipt = call(request,'append_annotation',**note)['result']['structuredContent']
        assert receipt['created'] and receipt['number'] == 1
        assert call(request,'append_annotation', **note)['result']['structuredContent']['created'] is False
        assert call(request,'get_annotation_history',observation_id='mcp-write',annotation_id='check',
                    limit=33)['result']['isError']
        actual = call(request,'get_annotation_history',observation_id='mcp-write',
                      annotation_id='check')['result']['structuredContent']
        assert actual['revisions'][0]['sha256'] == receipt['sha256']
        hits = call(request,'search_observations',query='feldspar')['result']['structuredContent']['hits']
        assert [hit['key'] for hit in hits] == ['mcp-write']
        foreign = call(request, 'list_observations', sha256=hashlib.sha256(evidence).hexdigest())
        assert not foreign['result']['structuredContent']['observations']


def verify_migration_inventory(root, call, parsed):
    folder = root / 'legacy'
    folder.mkdir()
    fixture = Path(__file__).resolve().parents[1] / 'tests/fixtures/baf594f-v3.sqlite.gz'
    golden = folder/'from-v3.db'
    golden.write_bytes(gzip.decompress(fixture.read_bytes()))
    golden_hash = 'e95793354b6708e4d0de2131263c7ae6567df2fd5ec7f50e0a707fc0e56b3b32'
    legacy = parsed(None, 'migration', 'inspect', golden)
    assert legacy['source_sha256'] == hashlib.sha256(golden.read_bytes()).hexdigest() == golden_hash
    assert [legacy['tables'][t]['rows'] for t in ('sessions', 'memory_entries', 'relationships')] == [2, 2, 1]
    assert legacy['cross_session_relationships'] == 1 and not legacy['missing_parents']
    assert legacy['other_objects']['memory_entries_fts'] == 'virtual'
    source = folder / 'v3 #100%.db'
    schema = (Path(__file__).resolve().parents[2] / 'internal/database/schema.sql').read_text(encoding='utf-8')
    with closing(sqlite3.connect(source)) as db:
        db.executescript(schema)
        db.execute('PRAGMA foreign_keys=OFF')
        db.execute("ALTER TABLE sessions ADD COLUMN legacy_extra TEXT")
        db.execute('CREATE TABLE "extra table"(id TEXT)')
        db.executemany("INSERT INTO sessions(id,name,task_type) VALUES (?,?,'general')",
                       [('a', 'Sample A'), ('b', 'Sample B')])
        db.executemany("INSERT INTO memory_entries(id,session_id,title,content,category) VALUES (?,?,?,?,'note')",
                       [(str(i), 'a' if i < 1000 else 'b', 'private title', 'private content') for i in range(1001)]
                       + [('orphan', 'missing', 'example', 'example')])
        db.executemany("INSERT INTO relationships(id,source_entry_id,target_entry_id,relationship_type) VALUES (?,?,?,'references')",
                       [('cross', '0', '1000'), ('dangling', '0', 'absent')])
        db.commit()

    def inspect():
        return parsed(None, 'migration', 'inspect', source)

    original = source.read_bytes()
    before = sorted(folder.iterdir())
    report = inspect()
    assert report['report_format'] == 'tinybrain.v3-sqlite-inventory.v1'
    assert report['source_sha256'] == hashlib.sha256(original).hexdigest() and report['source_bytes'] == len(original)
    assert report['tables']['sessions'] == {'rows': 2, 'extra_columns': ['legacy_extra']}
    assert report['tables']['memory_entries']['rows'] == 1002 and report['tables']['relationships']['rows'] == 2
    assert report['other_objects']['extra table'] == 'table'
    assert report['other_objects']['relationship_network'] == 'view'
    assert {(m['table'], m['column'], m['parent_table'], m['parent_column'], m['rows']) for m in report['missing_parents']} == {
        ('relationships', 'target_entry_id', 'memory_entries', 'id', 1), ('memory_entries', 'session_id', 'sessions', 'id', 1)}
    assert report['cross_session_relationships'] == 1
    assert 'private content' not in json.dumps(report) and inspect() == report
    assert source.read_bytes() == original and sorted(folder.iterdir()) == before
    call(root/'unused', 'migration', 'inspect', source, failure='source path only')
    assert not (root/'unused').exists()
    missing = folder/'missing.db'
    call(None, 'migration', 'inspect', missing, failure='opening legacy database')
    assert not missing.exists()
    with closing(sqlite3.connect(source)) as db:
        assert db.execute('PRAGMA journal_mode=WAL').fetchone()[0] == 'wal'
        db.execute("INSERT INTO sessions(id,name,task_type) VALUES ('c','Later','general')")
        db.commit()
        wal = Path(str(source)+'-wal')
        before_wal = wal.read_bytes()
        call(None, 'migration', 'inspect', source, failure='sidecar present')
        assert wal.read_bytes() == before_wal
    assert inspect()['tables']['sessions']['rows'] == 3
    unknown = folder/'unknown.db'
    with closing(sqlite3.connect(unknown)) as db:
        db.execute('CREATE TABLE example(id TEXT)')
    call(None, 'migration', 'inspect', unknown, failure='unrecognized v3 schema')
    with closing(sqlite3.connect(unknown)) as db:
        db.execute('CREATE TABLE _collections(id TEXT)')
    call(None, 'migration', 'inspect', unknown, failure='PocketBase')
    with closing(sqlite3.connect(source)) as db:
        db.execute('ALTER TABLE sessions RENAME COLUMN name TO old_name')
    call(None, 'migration', 'inspect', source, failure='unrecognized v3 column')


def verify_pocketbase_inventory(root, call, parsed):
    folder = root / 'pb_data'
    folder.mkdir()
    source = folder / 'data.db'
    fixture = Path(__file__).resolve().parents[1] / 'tests/fixtures/ff724f1-pb022.sqlite.gz'
    original = gzip.decompress(fixture.read_bytes())
    source.write_bytes(original)
    report = parsed(None, 'migration', 'inspect', source)
    assert report == parsed(None, 'migration', 'inspect', source)
    assert report['source_sha256'] == hashlib.sha256(original).hexdigest() == '047c662635dfa719e609c9a438953168317199b8fffdfd6e718d614fb8544467'
    assert report['source_bytes'] == len(original) and source.read_bytes() == original
    assert list(folder.iterdir()) == [source]
    assert report['report_format'] == 'tinybrain.v2-pocketbase-inventory.v1'
    expected = {'sessions': ('f71sqb46zaec7iq', 2), 'memory_entries': ('zax22jw1k3yc6uq', 3),
                'relationships': ('3igho1jletwtwzo', 2), 'context_snapshots': ('737tptrabao5nu8', 1),
                'task_progress': ('ftio3w9hbo7pufo', 1)}
    assert report['collections'] == {
        name: dict(id=id_, rows=rows, extra_fields={}, unregistered_columns=[])
        for name, (id_, rows) in expected.items()}
    assert report['other_collections'] == {'users': 'auth'} and report['cross_session_relationships'] == 1
    assert {(m['table'], m['column'], m['parent_table'], m['rows']) for m in report['missing_parents']} == {
        ('memory_entries', 'session_id', 'sessions', 1), ('relationships', 'target_id', 'memory_entries', 1)}
    assert 'Local notebook fixture' not in json.dumps(report)

    with closing(sqlite3.connect(source)) as db:
        fields = json.loads(db.execute("SELECT schema FROM _collections WHERE name='sessions'").fetchone()[0])
        fields.append({'name': 'attachment', 'type': 'file', 'id': 'attachment', 'options': {'maxSelect': 1}})
        db.execute("UPDATE _collections SET schema=? WHERE name='sessions'", (json.dumps(fields),))
        db.execute("ALTER TABLE sessions ADD COLUMN attachment TEXT DEFAULT '' NOT NULL")
        db.execute("ALTER TABLE sessions ADD COLUMN local_code TEXT")
        db.execute("UPDATE context_snapshots SET session_id='missing'")
        db.execute("UPDATE task_progress SET session_id='missing'")
        db.execute("UPDATE relationships SET source_id='missing'")
        db.commit()
    changed = source.read_bytes()
    extra = parsed(None, 'migration', 'inspect', source)
    assert extra['collections']['sessions']['extra_fields'] == {'attachment': 'file'}
    assert extra['collections']['sessions']['unregistered_columns'] == ['local_code']
    assert extra['cross_session_relationships'] == 0
    assert {(m['table'], m['column'], m['rows']) for m in extra['missing_parents']} == {
        ('memory_entries', 'session_id', 1), ('relationships', 'target_id', 1), ('relationships', 'source_id', 2),
        ('context_snapshots', 'session_id', 1), ('task_progress', 'session_id', 1)}
    assert source.read_bytes() == changed and list(folder.iterdir()) == [source]

    # Each case keeps the other half of the catalog/table pair intact.
    for statement, error in [
        ("UPDATE _collections SET type='view' WHERE name='sessions'", 'base collection sessions'),
        ("UPDATE _collections SET schema='[]' WHERE name='sessions'", 'PocketBase field sessions.'),
        ("ALTER TABLE sessions RENAME COLUMN name TO former_name", 'PocketBase column sessions.name'),
        ("ALTER TABLE _collections RENAME COLUMN schema TO fields", 'PocketBase column _collections.schema'),
        ("DELETE FROM _collections WHERE name='context_snapshots'", 'missing collection context_snapshots'),
    ]:
        source.write_bytes(original)
        with closing(sqlite3.connect(source)) as db:
            db.execute(statement)
            db.commit()
        before = source.read_bytes()
        call(None, 'migration', 'inspect', source, failure=error)
        assert source.read_bytes() == before and list(folder.iterdir()) == [source]


def source_assessments(digest, table, record_id, **values):
    return {'attribution': {'kind': 'source_record', 'source_sha256': digest,
                            'table': table, 'record_id': record_id},
            'values': {name: value for name, value in values.items() if value is not None}}


def verify_entry_import(binary, root, env, parsed, call):
    # Exercise the migration contract on the database produced by the actual v3 CLI.
    source = root/'legacy/from-v3.db'
    dest = root/'v3-entry-engagement'
    original = source.read_bytes()
    sessions = parsed(None, 'migration', 'import-sessions', source, '--into', dest)
    args = ('migration', 'import-entries', source, '--into', dest)
    assert parsed(None, *args)['new_entries'] == 2
    assert parsed(None, *args)['already_committed'] == 2
    with closing(sqlite3.connect(source)) as db:
        db.row_factory = sqlite3.Row
        for row in db.execute('SELECT * FROM memory_entries'):
            fields = dict(row)
            for field, value in fields.items():
                if isinstance(value, float):
                    fields[field] = {'sqlite_real_bits': struct.pack('>d', value).hex()}
            show = parsed(dest, 'memory-entry', 'show', row['id'])
            assessments = source_assessments(hashlib.sha256(original).hexdigest(), 'memory_entries', row['id'],
                                             priority=row['priority'], confidence=row['confidence'])
            assert show == dict(legacy_fields=fields, source_assessments=assessments,
                                memory_entry_id=row['id'], session_id=row['session_id'],
                                content_sha256=hashlib.sha256(row['content'].encode()).hexdigest(),
                                source_sha256=sessions['source_sha256'], engagement_id=sessions['engagement_id'])
    assert source.read_bytes() == original

    source = root/'batch-entries.db'
    dest = root/'batch-entries'
    schema = (Path(__file__).resolve().parents[2] / 'internal/database/schema.sql').read_text(encoding='utf-8')
    with closing(sqlite3.connect(source)) as db:
        db.executescript(schema)
        db.execute("INSERT INTO sessions(id,name,task_type) VALUES ('one','Field notes','general')")
        db.execute("ALTER TABLE memory_entries ADD COLUMN extra BLOB")
        db.executemany("INSERT INTO memory_entries(id,session_id,title,content,category,extra) VALUES (?,'one','Sample',?,'note',?)",
                       [(f'e{i:04}', f'Notebook {i}', bytes([i%256])) for i in range(1001)])
        db.execute("INSERT INTO memory_entries(id,session_id,title,content,category) VALUES (?,'one','Binary',?,'note')",
                   ('e\0key', b'\x00\xff'))
        db.execute("UPDATE memory_entries SET content=CAST(X'80FF00' AS TEXT) WHERE id='e0000'")
        db.execute("UPDATE memory_entries SET priority=0, confidence=NULL, source='Notebook A' WHERE id='e0000'")
        db.execute("UPDATE memory_entries SET priority=NULL, confidence=NULL WHERE id='e0001'")
        db.commit()
    raw = source.read_bytes()
    parsed(None, 'migration', 'import-sessions', source, '--into', dest)
    args = ('migration','import-entries',source,'--into',dest)
    scratch = root/'entry-import-scratch'
    scratch.mkdir()
    kill_after_batch(binary, args, env, scratch)
    resumed = parsed(None, *args)
    assert 0 < resumed['already_committed'] < 1002
    assert resumed['new_entries'] + resumed['already_committed'] == resumed['verified_entries'] == 1002
    assert parsed(None, *args)['new_entries'] == 0
    invalid = parsed(dest, 'memory-entry', 'show', 'e0000')
    assert invalid['legacy_fields']['content'] == {'sqlite_text_base64': 'gP8A'}
    assert invalid['content_sha256'] == hashlib.sha256(bytes.fromhex('80ff00')).hexdigest()
    assert invalid['source_assessments'] == source_assessments(hashlib.sha256(raw).hexdigest(),
                                                              'memory_entries', 'e0000', priority=0)
    assert parsed(dest, 'memory-entry', 'show', 'e0001')['source_assessments']['values'] == {}
    binary_entry = parsed(dest, 'memory-entry', 'show', body=b'e\0key')
    assert binary_entry['legacy_fields']['content'] == {'sqlite_blob_base64': 'AP8='}
    assert binary_entry['content_sha256'] == hashlib.sha256(b'\0\xff').hexdigest()
    assert source.read_bytes() == raw
    backup, restored = root/'entry-backup', root/'entry-restore'
    parsed(dest,'backup','--into',backup)
    parsed(restored,'restore','--from',backup)
    assert parsed(restored,'memory-entry','show',body=b'e\0key') == binary_entry
    assert parsed(None,'migration','import-entries',source,'--into',restored)['already_committed'] == 1002

    orphan = root/'entry-orphan.db'
    orphan.write_bytes(raw)
    with closing(sqlite3.connect(orphan)) as db:
        db.execute("UPDATE memory_entries SET session_id='absent' WHERE id='e0999'")
        db.commit()
    orphan_dest = root/'entry-orphans'
    parsed(None, 'migration', 'import-sessions', orphan, '--into', orphan_dest)
    call(None, 'migration','import-entries',orphan,'--into',orphan_dest,failure='no matching source session')
    call(orphan_dest,'memory-entry','show','e0001',failure='not found')
    call(None, 'migration','import-entries',source,'--into',orphan_dest,failure='digest differs')



def verify_entry_files(binary, root, env, parsed, call):
    archive = Path(__file__).resolve().parents[1] / 'tests/fixtures/ff724f1-pb022-entry-files.zip'
    folder = root / 'pb-uploads'
    with zipfile.ZipFile(archive) as z:
        z.extractall(folder)
    source, storage = folder/'data.db', folder/'storage'
    original = source.read_bytes()
    with closing(sqlite3.connect(source)) as db:
        db.row_factory = sqlite3.Row
        collection = db.execute("SELECT id FROM _collections WHERE name='memory_entries'").fetchone()[0]
        row = db.execute("SELECT * FROM memory_entries WHERE cover != ''").fetchone()
        plain = db.execute("SELECT id FROM memory_entries WHERE cover = ''").fetchone()[0]
    entry = row['id']
    folder = storage/collection/entry
    paths = [('cover', folder/row['cover']), *(('pages', folder/n) for n in json.loads(row['pages']))]
    assert [p.stat().st_size for _,p in paths] == [3, 1200000, 3]
    expected = [dict(field=f, name=p.name, bytes=p.stat().st_size, sha256=hashlib.sha256(p.read_bytes()).hexdigest(),
                     storage_attrs_base64=base64.b64encode(p.with_suffix('.bin.attrs').read_bytes()).decode())
                for f,p in paths]
    dest = root/'pb-with-files'
    args = ('migration','import-entries',source,'--into',dest)
    session = parsed(None,'migration','import-sessions',source,'--into',dest)
    # A partly missing storage tree never publishes a row or a blob.
    last = paths[-1][1]
    saved = last.read_bytes()
    last.unlink()
    call(None,*args,failure='opening PocketBase attachment')
    assert not (dest/'artifacts').exists()
    call(dest,'memory-entry','show',entry,failure='not found')
    last.write_bytes(saved)
    outside = root/'original-pb-uploads'
    folder.rename(outside)
    directory_link(folder, outside)
    call(None,*args,failure='opening PocketBase attachment')
    folder.rmdir() if os.name == 'nt' else folder.unlink()
    outside.rename(folder)
    private = dest/'artifacts'
    private.mkdir()
    reserved = private/'.import-part'
    reserved.write_bytes(b'existing user file')
    call(None,*args,failure='artifact directory exists before file import')
    assert reserved.read_bytes() == b'existing user file'
    reserved.unlink()
    private.rmdir()
    receipt = parsed(None,*args)
    assert receipt['verified_entries'] == receipt['new_entries'] == 2 and receipt['verified_attachments'] == 3
    assert receipt['source_sha256'] == hashlib.sha256(original).hexdigest()
    show = parsed(dest,'memory-entry','show',entry)
    assert show['engagement_id'] == session['engagement_id'] and show['session_id'] == row['session_id']
    assert show['legacy_fields']['pages'] == row['pages'] and show['attachments'] == expected
    assert show['source_assessments'] == source_assessments(receipt['source_sha256'], 'memory_entries',
            entry, priority=row['priority'], confidence=row['confidence'])
    assert 'attachments' not in parsed(dest,'memory-entry','show',plain)
    assert sorted(p.name for p in (dest/'artifacts').iterdir()) == sorted({f['sha256'] for f in expected})
    for field,path in paths:
        assert call(dest,'memory-entry','get-file',entry,field,path.name) == path.read_bytes()
    call(dest,'memory-entry','get-file',entry,'pages',paths[0][1].name,failure='attachment not found')
    assert parsed(None,*args,'--storage',storage)['new_entries'] == 0
    last.write_bytes(b'different')
    call(None,*args,failure='attachment source differs')
    last.write_bytes(saved)
    attrs = last.with_suffix('.bin.attrs')
    attributes = attrs.read_bytes()
    attrs.unlink()
    call(None,*args,failure='attachment source differs')
    attrs.write_bytes(attributes)
    assert source.read_bytes() == original

    backup, restored = root/'pb-file-backup',root/'pb-file-restored'
    assert parsed(dest,'backup','--into',backup)['format'] == 'tinybrain.backup.v2'
    assert verify_storage(parsed, backup)['components']['imported_artifacts']['files'] > 0
    parsed(restored,'restore','--from',backup)
    assert parsed(restored,'memory-entry','show',entry) == show
    for field, path in paths:
        content = path.read_bytes()
        receipt = dict(format='tinybrain.attachment-verification.v1', engagement_id=session['engagement_id'],
                       memory_entry_id=entry, source_sha256=hashlib.sha256(original).hexdigest(),
                       field=field, name=path.name, bytes=len(content), sha256=hashlib.sha256(content).hexdigest())
        for selected in (dest, restored):
            assert parsed(selected, 'memory-entry', 'verify-file', entry, field, path.name) == receipt
        assert call(restored, 'memory-entry', 'get-file', entry, field, path.name) == content
    mixed = root / 'mixed-artifacts'
    mixed_backup = root / 'mixed-backup'
    mixed_restore = root / 'mixed-restore'
    parsed(mixed, 'restore', '--from', backup)
    parsed(mixed, 'artifact', 'put', 'review', '--source', 'reviewer', body=b'review notes')
    assert parsed(mixed, 'backup', '--into', mixed_backup)['format'] == 'tinybrain.backup.v3'
    parsed(mixed_restore, 'restore', '--from', mixed_backup)
    assert call(mixed_restore, 'artifact', 'get', 'review') == b'review notes'
    for field, path in paths:
        assert call(mixed_restore, 'memory-entry', 'get-file', entry, field, path.name) == path.read_bytes()
    blob = restored/'artifacts'/expected[0]['sha256']
    blob.write_bytes(b'corrupt')
    call(restored,'memory-entry','get-file',entry,paths[0][0],paths[0][1].name,failure='digest mismatch')
    call(restored,'backup','--into',root/'corrupt-file-backup',failure='artifact SHA-256 mismatch')
    call(restored,'memory-entry','verify-file',entry,paths[0][0],paths[0][1].name,failure='digest mismatch')
    blob.unlink()
    assert subprocess.run([binary,'--data-dir',restored,'memory-entry','verify-file',entry,paths[0][0],paths[0][1].name],
                          capture_output=True, env=env, timeout=30).returncode != 0
    call(restored,'backup','--into',root/'missing-file-backup',failure='differs from import checkpoint')

    (restored/'artifacts'/'.import-part').write_bytes(b'incomplete')
    assert parsed(None,'migration','import-entries',source,'--into',restored)['new_entries'] == 0
    assert blob.read_bytes() == saved and not (restored/'artifacts'/'.import-part').exists()

    # The historical standard schema has no file fields. Empty configured fields also work offline.
    fileless = root/'no-pb-files.db'
    fileless.write_bytes(original)
    with closing(sqlite3.connect(fileless)) as db:
        db.execute("UPDATE memory_entries SET cover='',pages='[]'")
        db.commit()
    plain_dest = root/'no-pb-files'
    parsed(None,'migration','import-sessions',fileless,'--into',plain_dest)
    no_files = parsed(None,'migration','import-entries',fileless,'--into',plain_dest)
    assert no_files['verified_entries'] == 2 and no_files['verified_attachments'] == 0
    assert not (plain_dest/'artifacts').exists()

    # Grow a copy of the actual PB database and interrupt its writer, after publishing the files.
    source = root/'pb-resume.db'
    source.write_bytes(original)
    with closing(sqlite3.connect(source)) as db:
        db.executemany('INSERT INTO memory_entries (id,session_id,title,content) VALUES (?,?,?,?)',
                       [(f'n{i:014}', row['session_id'], 'Notebook', str(i)) for i in range(1000)])
        db.commit()
    dest = root/'pb-file-resume'
    parsed(None,'migration','import-sessions',source,'--into',dest)
    args = ('migration','import-entries',source,'--storage',storage,'--into',dest)
    scratch = root/'pb-file-crash'
    scratch.mkdir()
    kill_after_batch(binary,args,env,scratch)
    last.write_bytes(b'changed since checkpoint')
    call(None,*args,failure='attachment source differs')
    last.write_bytes(saved)
    resumed = parsed(None,*args)
    assert 0 < resumed['already_committed'] < resumed['verified_entries'] == 1002
    assert resumed['verified_attachments'] == 3
    assert parsed(dest,'memory-entry','show',entry)['attachments'] == expected
    assert parsed(None,*args)['new_entries'] == 0

    for index, (field, value, err) in enumerate([
        ('cover','../escape','unsafe PocketBase storage path'),
        ('cover','C:relative','unsafe PocketBase storage path'),
        ('pages','{}','invalid PocketBase file list'),
    ]):
        bad = root/f'bad-pb-{index}.db'
        bad.write_bytes(original)
        with closing(sqlite3.connect(bad)) as db:
            db.execute(f'UPDATE memory_entries SET {field}=? WHERE id=?',(value,entry))
            db.commit()
        call(None,'migration','import-entries',bad,'--storage',storage,'--into',dest,failure=err)


def verify_relationship_import(binary, root, env, parsed, call):
    def encoded(value):
        if isinstance(value, float):
            return {'sqlite_real_bits': struct.pack('>d', value).hex()}
        if isinstance(value, bytes):
            return {'sqlite_blob_base64': base64.b64encode(value).decode()}
        return value

    def compare(db, dest, row, source_field, target_field, receipt):
        fields = {k: encoded(v) for k,v in dict(row).items()}
        args = ('relationship', 'show')
        show = parsed(dest,*args,body=row['id'].encode())
        assert show['legacy_fields'] == fields and show['relationship_id'] == row['id']
        strength = row['strength']
        if isinstance(strength, bytes) or strength == float('inf'):
            strength = encoded(strength)
        assert show['source_assessments'] == source_assessments(receipt['source_sha256'],
                'relationships', row['id'], strength=strength)
        assert show['engagement_id'] == receipt['engagement_id'] and show['source_sha256'] == receipt['source_sha256']
        missing = []
        for role,col in [('source',source_field),('target',target_field)]:
            ref = row[col]
            owner = db.execute('SELECT session_id FROM memory_entries WHERE id=? COLLATE BINARY',(ref,)).fetchone()
            if owner is None:
                missing.append(role)
            assert show[role]['entry_id'] == ref and show[role]['session_id'] == (owner[0] if owner else None)
        assert show['missing_endpoints'] == missing
        return show

    for source, dest, left, right in [
        (root/'legacy/from-v3.db',root/'v3-entry-engagement','source_entry_id','target_entry_id'),
        (root/'pb-uploads/data.db',root/'pb-with-files','source_id','target_id'),
    ]:
        original = source.read_bytes()
        args = ('migration','import-relationships',source,'--into',dest)
        receipt = parsed(None,*args)
        assert receipt['source_sha256'] == hashlib.sha256(original).hexdigest()
        with closing(sqlite3.connect(source)) as db:
            db.row_factory = sqlite3.Row
            records = db.execute('SELECT * FROM relationships').fetchall()
            assert receipt['verified_relationships'] == receipt['new_relationships'] == len(records)
            assert receipt['cross_session_relationships'] == receipt['resolved_relationships'] == 1
            assert receipt['missing_source_endpoints'] == 0
            assert receipt['missing_target_endpoints'] == len(records)-1
            for row in records:
                compare(db,dest,row,left,right,receipt)
        retry = parsed(None,*args)
        assert retry['new_relationships'] == 0 and retry['already_committed'] == len(records)
        assert source.read_bytes() == original
    call(None,'migration','import-relationships',source,'--into',root/'v3-entry-engagement',failure='digest differs')

    source = root/'relationship-batch.db'
    dest = root/'relationship-batch'
    schema = (Path(__file__).resolve().parents[2]/'internal/database/schema.sql').read_text(encoding='utf-8')
    with closing(sqlite3.connect(source)) as db:
        db.executescript(schema)
        db.execute('PRAGMA foreign_keys=OFF')
        db.executemany("INSERT INTO sessions(id,name,task_type) VALUES (?,'Notebook','general')",[('s0',),('s1',)])
        db.executemany("INSERT INTO memory_entries(id,session_id,title,content,category) VALUES (?,?,'Page','Sketch','note')",
                       [(f'e{i:02}',f's{i%2}') for i in range(40)])
        db.execute('ALTER TABLE relationships ADD COLUMN provenance BLOB')
        db.execute('ALTER TABLE relationships ADD COLUMN target_id TEXT')
        rows = [(f'r{i:04}',f'e{i//40:02}',f'e{i%40:02}','references') for i in range(998)]
        rows += [('parallel','e00','e01','supports'), ('orphan-source','unknown','e00','references'),
                 ('orphan-target','e00','','references'), ('r\x00both','absent-a','absent-b','references')]
        db.executemany("INSERT INTO relationships(id,source_entry_id,target_entry_id,relationship_type,provenance,target_id) VALUES (?,?,?,?,X'00FF','extra')",rows)
        db.execute("UPDATE relationships SET strength=NULL WHERE id='orphan-target'")
        # Imported sources may contain values written with constraint checking disabled.
        db.execute('PRAGMA ignore_check_constraints=ON')
        db.execute("UPDATE relationships SET strength=X'00FF' WHERE id='parallel'")
        db.execute("UPDATE relationships SET strength=? WHERE id='r0001'", (float('inf'),))
        db.commit()
    original = source.read_bytes()
    parsed(None,'migration','import-sessions',source,'--into',dest)
    args = ('migration','import-relationships',source,'--into',dest)
    call(None,*args,failure='complete the memory entry import first')
    parsed(None,'migration','import-entries',source,'--into',dest)
    scratch = root/'relationship-crash'
    scratch.mkdir()
    kill_after_batch(binary,args,env,scratch)
    # Debug builds under syscall tracing traverse both roles and their session owners for every row.
    receipt = parsed(None,*args,timeout=180)
    assert 0 < receipt['already_committed'] < 1002
    assert receipt['new_relationships'] + receipt['already_committed'] == receipt['verified_relationships'] == 1002
    assert receipt['resolved_relationships'] == 999 and receipt['relationships_with_missing_endpoints'] == 3
    assert receipt['missing_target_endpoints'] == receipt['missing_source_endpoints'] == 2
    assert receipt['source_sha256'] == hashlib.sha256(original).hexdigest()
    retry = parsed(None,*args,timeout=180)
    assert retry['new_relationships'] == 0 and retry['already_committed'] == 1002
    with closing(sqlite3.connect(source)) as db:
        db.row_factory = sqlite3.Row
        cross = db.execute('SELECT count(*) FROM relationships r JOIN memory_entries a ON a.id=r.source_entry_id JOIN memory_entries b ON b.id=r.target_entry_id WHERE a.session_id!=b.session_id').fetchone()[0]
        assert receipt['cross_session_relationships'] == cross
        for id_ in ['r0000','r0001','r0040','r0997','parallel','orphan-source','orphan-target','r\x00both']:
            row = db.execute('SELECT * FROM relationships WHERE id=?',(id_,)).fetchone()
            compare(db,dest,row,'source_entry_id','target_entry_id',receipt)
    backup, restored = root/'relationship-backup',root/'restored-relationships'
    parsed(dest,'backup','--into',backup)
    parsed(restored,'restore','--from',backup)
    for id_ in ['r0001','r\x00both']:
        assert parsed(dest,'relationship','show',body=id_.encode()) == parsed(restored,'relationship','show',body=id_.encode())
    assert source.read_bytes() == original

    invalid, empty_dest = root/'invalid-relations.db', root/'invalid-relations'
    invalid.write_bytes(original)
    with closing(sqlite3.connect(invalid)) as db:
        db.execute("UPDATE relationships SET target_entry_id=X'FF' WHERE id='r0997'")
        db.commit()
    parsed(None,'migration','import-sessions',invalid,'--into',empty_dest)
    parsed(None,'migration','import-entries',invalid,'--into',empty_dest)
    call(None,'migration','import-relationships',invalid,'--into',empty_dest,failure='endpoint ID must be UTF-8')
    call(empty_dest,'relationship','show','r0000',failure='not found')
    call(empty_dest,'relationship','show','orphan-target',failure='not found')

    empty = root/'no-relationships.db'
    with closing(sqlite3.connect(empty)) as db:
        db.executescript(schema)
    empty_dest = root/'no-relationships'
    parsed(None,'migration','import-sessions',empty,'--into',empty_dest)
    parsed(None,'migration','import-entries',empty,'--into',empty_dest)
    empty_receipt = parsed(None,'migration','import-relationships',empty,'--into',empty_dest)
    assert all(empty_receipt[k] == 0 for k in ('new_relationships','verified_relationships','resolved_relationships',
               'relationships_with_missing_endpoints','missing_source_endpoints','missing_target_endpoints','cross_session_relationships'))


def compare_session_record(parsed, dest, command, row, digest, engagement):
    fields = dict(row)
    for key, value in fields.items():
        if isinstance(value, bytes):
            fields[key] = {'sqlite_blob_base64': base64.b64encode(value).decode()}
        elif isinstance(value, float):
            fields[key] = {'sqlite_real_bits': struct.pack('>d', value).hex()}
    shown = parsed(dest, command, 'show', body=row['id'].encode())
    id_field = command.replace('-', '_') + '_id'
    assert shown == {id_field: row['id'], 'engagement_id': engagement, 'session_id': row['session_id'],
                     'source_sha256': digest, 'legacy_fields': fields}
    return shown


def verify_context_snapshots(binary, root, env, parsed, call):
    command = ('migration', 'import-context-snapshots')
    empty = root/'legacy/from-v3.db'
    assert parsed(None, *command, empty, '--into', root/'v3-entry-engagement')['verified_snapshots'] == 0

    # The v3 MCP server produced these snapshots and summaries from two separate notebooks.
    v3 = root/'baf594f-v3-context-snapshots.sqlite.db'
    v3_dest = root/'baf594f-v3-context-snapshots.sqlite-engagement'
    v3_digest = hashlib.sha256(v3.read_bytes()).hexdigest()
    assert v3_digest == '3d5baaaf580e0f5e2908cd2b34d5673cb7a709864179e2ef480d3df6e5a49877'
    v3_receipt = parsed(None, *command, v3, '--into', v3_dest)
    assert v3_receipt['new_snapshots'] == v3_receipt['verified_snapshots'] == 2
    with closing(sqlite3.connect(v3)) as db:
        db.row_factory = sqlite3.Row
        for row in db.execute('SELECT * FROM context_snapshots'):
            location = json.loads(row['context_data'])['location']
            assert location + ' sample' in row['memory_summary']
            compare_session_record(parsed, v3_dest, 'context-snapshot', row, v3_digest, v3_receipt['engagement_id'])

    # The source is a real PocketBase fixture, including its SQLite JSON column and both timestamps.
    pb = root/'pb-uploads/data.db'
    pb_dest = root/'pb-with-files'
    receipt = parsed(None, *command, pb, '--into', pb_dest)
    assert receipt['new_snapshots'] == receipt['verified_snapshots'] == 1
    with closing(sqlite3.connect(pb)) as db:
        db.row_factory = sqlite3.Row
        row = db.execute('SELECT * FROM context_snapshots').fetchone()
    compare_session_record(parsed, pb_dest, 'context-snapshot', row, hashlib.sha256(pb.read_bytes()).hexdigest(), receipt['engagement_id'])

    custom = root/'pb-custom-snapshot.db'
    custom.write_bytes(pb.read_bytes())
    with closing(sqlite3.connect(custom)) as db:
        db.row_factory = sqlite3.Row
        fields = json.loads(db.execute("SELECT schema FROM _collections WHERE name='context_snapshots'").fetchone()[0])
        fields.append({'name': 'photo', 'type': 'file', 'id': 'photo', 'options': {'maxSelect': 1}})
        db.execute("UPDATE _collections SET schema=? WHERE name='context_snapshots'", (json.dumps(fields),))
        db.execute("ALTER TABLE context_snapshots ADD COLUMN photo TEXT NOT NULL DEFAULT ''")
        db.execute("UPDATE context_snapshots SET photo='notebook-cover.jpg',context_data=NULL")
        db.commit()
        custom_row = db.execute('SELECT * FROM context_snapshots').fetchone()
    custom_dest = root/'pb-custom-snapshot-engagement'
    parsed(None, 'migration', 'import-sessions', custom, '--into', custom_dest)
    custom_receipt = parsed(None, *command, custom, '--into', custom_dest)
    assert custom_receipt['file_reference_only_fields'] == ['photo']
    compare_session_record(parsed, custom_dest, 'context-snapshot', custom_row, hashlib.sha256(custom.read_bytes()).hexdigest(), custom_receipt['engagement_id'])

    source = root/'v3-snapshots.db'
    source.write_bytes(empty.read_bytes())
    with closing(sqlite3.connect(source)) as db:
        owners = [r[0] for r in db.execute('SELECT id FROM sessions ORDER BY id')]
        db.execute('ALTER TABLE context_snapshots ADD COLUMN legacy_value BLOB')
        db.executemany('INSERT INTO context_snapshots(id,session_id,name,description,context_data,memory_summary,created_at,legacy_value) VALUES (?,?,?,?,?,?,?,?)',
                       [(f'snap{i:04}', owners[i%2], 'Field notes', None, f' {{ "page" : {i} }}\n',
                         'original summary', '2025-01-02T03:04:05.006Z', b'\x00\xff') for i in range(1001)])
        db.execute('INSERT INTO context_snapshots(id,session_id,name,context_data,legacy_value) VALUES (?,?,?,?,?)',
                   ('snapshot\0é', owners[1], 'Raw payload', b'\xff\0', 0.25))
        db.commit()
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    dest = root/'snapshot-engagement'
    # Deliberately import only sessions. Snapshot ownership is independent of memory entries.
    identity = parsed(None, 'migration', 'import-sessions', source, '--into', dest)['engagement_id']
    args = (*command, source, '--into', dest)
    tmp = root/'interrupted-snapshots'
    tmp.mkdir()
    kill_after_batch(binary, args, env, tmp)
    receipt = parsed(None, *args, timeout=180)
    assert receipt['format'] == 'tinybrain.context-snapshot-import.v1'
    assert receipt['source_sha256'] == digest and receipt['engagement_id'] == identity
    assert 0 < receipt['already_committed'] < 1002
    assert receipt['already_committed'] + receipt['new_snapshots'] == receipt['verified_snapshots'] == 1002
    retry = parsed(None, *args, timeout=180)
    assert retry['already_committed'] == 1002 and retry['new_snapshots'] == 0
    with closing(sqlite3.connect(source)) as db:
        db.row_factory = sqlite3.Row
        sample = db.execute("SELECT * FROM context_snapshots WHERE id IN ('snap0000','snap0001','snap1000',?)",
                            ('snapshot\0é',)).fetchall()
    assert len(sample) == 4 and hashlib.sha256(source.read_bytes()).hexdigest() == digest
    for row in sample:
        compare_session_record(parsed, dest, 'context-snapshot', row, digest, identity)
    backup, restored = root/'snapshots-backup', root/'snapshots-restored'
    parsed(dest, 'backup', '--into', backup)
    parsed(restored, 'restore', '--from', backup)
    call(None, *command, empty, '--into', dest, failure='digest differs')
    source.rename(root/'snapshot-source-archived.db')
    for row in sample:
        compare_session_record(parsed, restored, 'context-snapshot', row, digest, identity)

    with mcp_client(binary, restored, env) as request:
        session = owners[1]
        with closing(sqlite3.connect(root/'snapshot-source-archived.db')) as db:
            ids = [r[0] for r in db.execute('SELECT id FROM context_snapshots WHERE session_id=? '
                                          'ORDER BY created_at DESC, id COLLATE BINARY ASC', (session,))]
        offset = 0
        # Follow the returned offset. The first page includes the snapshot with a NUL in its ID.
        for _ in range(2):
            args = {'session_id': session, 'limit': 2, 'offset': offset}
            page = request('tools/call', {'name': 'list_context_snapshots', 'arguments': args})['result']['structuredContent']
            assert [r['context_snapshot_id'] for r in page['context_snapshots']] == ids[offset:offset + 2]
            assert all(r['session_id'] == session for r in page['context_snapshots'])
            assert page['next_offset'] == offset + 2
            offset = page['next_offset']

    # A bad row late in the source must leave the destination without even the first snapshot.
    bad = root/'unmappable-snapshots.db'
    bad.write_bytes((root/'snapshot-source-archived.db').read_bytes())
    with closing(sqlite3.connect(bad)) as db:
        db.execute("UPDATE context_snapshots SET session_id='missing' WHERE id='snap1000'")
        db.commit()
    bad_dest = root/'bad-snapshot-engagement'
    parsed(None, 'migration', 'import-sessions', bad, '--into', bad_dest)
    call(None, *command, bad, '--into', bad_dest, failure='no matching source session')
    call(bad_dest, 'context-snapshot', 'show', 'snap0000', failure='not found')


def verify_task_progress(binary, root, env, parsed, call):
    command = ('migration', 'import-task-progress')
    for fixture, expected in [('baf594f-v3-task-progress', 2), ('ff724f1-pb022', 1), ('baf594f-v3', 0)]:
        source = root / (fixture + '.sqlite.db')
        dest = root / (fixture + '.sqlite-engagement')
        receipt = parsed(None, *command, source, '--into', dest)
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        assert receipt['format'] == 'tinybrain.task-progress-import.v1' and receipt['source_sha256'] == digest
        assert receipt['already_committed'] == 0 and receipt['new_tasks'] == receipt['verified_tasks'] == expected
        with closing(sqlite3.connect(source)) as db:
            db.row_factory = sqlite3.Row
            for row in db.execute('SELECT * FROM task_progress'):
                compare_session_record(parsed, dest, 'task-progress', row, digest, receipt['engagement_id'])

    # PocketBase permits fractional progress and user-defined statuses. Reuse a snapshot ID to
    # check that the two record types keep independent Helix indexes, ownership and checkpoints.
    source = root/'task-batch.db'
    source.write_bytes((root/'ff724f1-pb022.sqlite.db').read_bytes())
    with closing(sqlite3.connect(source)) as db:
        owners = [r[0] for r in db.execute('SELECT id FROM sessions ORDER BY id')]
        snap_id, snap_owner = db.execute('SELECT id,session_id FROM context_snapshots').fetchone()
        other_owner = next(owner for owner in owners if owner != snap_owner)
        schema = json.loads(db.execute("SELECT schema FROM _collections WHERE name='task_progress'").fetchone()[0])
        schema.append({'name':'receipt', 'type':'file', 'id':'receipt', 'options':{'maxSelect':1}})
        db.execute("UPDATE _collections SET schema=? WHERE name='task_progress'", (json.dumps(schema),))
        db.execute("ALTER TABLE task_progress ADD COLUMN receipt TEXT NOT NULL DEFAULT ''")
        db.execute("UPDATE task_progress SET id=?,session_id=?,receipt='catalogue.pdf'", (snap_id,other_owner))
        db.executemany('INSERT INTO task_progress(id,session_id,task_name,stage,status,progress_percentage,notes) '
                       'VALUES (?,?,?,?,?,?,?)',
                       [(f'task{i:04}', owners[i % 2], 'Catalogue', 'review', 'awaiting-signoff', 37.5, 'page '+str(i))
                        for i in range(1000)])
        db.execute('INSERT INTO task_progress(id,session_id,notes) VALUES (?,?,?)', ('task\0é',owners[0],b'\xff\0'))
        db.commit()
    dest = root/'tasks'
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    identity = parsed(None, 'migration', 'import-sessions', source, '--into', dest)['engagement_id']
    parsed(None, 'migration', 'import-context-snapshots', source, '--into', dest)
    snap = parsed(dest, 'context-snapshot', 'show', snap_id)
    args = (*command, source, '--into', dest)
    scratch = root/'interrupted-tasks'
    scratch.mkdir()
    kill_after_batch(binary, args, env, scratch)
    receipt = parsed(None, *args, timeout=180)
    assert receipt['engagement_id'] == identity and receipt['file_reference_only_fields'] == ['receipt']
    assert 0 < receipt['already_committed'] < 1002
    assert receipt['new_tasks'] + receipt['already_committed'] == receipt['verified_tasks'] == 1002
    again = parsed(None, *args, timeout=180)
    assert again['new_tasks'] == 0 and again['already_committed'] == again['verified_tasks'] == 1002
    with closing(sqlite3.connect(source)) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute('SELECT * FROM task_progress WHERE id IN (?,?,?,?)',
                          (snap_id,'task0000','task0999','task\0é')).fetchall()
    assert len(rows) == 4 and hashlib.sha256(source.read_bytes()).hexdigest() == digest
    for row in rows:
        compare_session_record(parsed, dest, 'task-progress', row, digest, identity)
    assert parsed(dest, 'context-snapshot', 'show', snap_id) == snap and snap['session_id'] == snap_owner
    call(None, *command, root/'ff724f1-pb022.sqlite.db', '--into', dest, failure='digest differs')
    backup, restored = root/'task-backup', root/'tasks-restored'
    parsed(dest, 'backup', '--into', backup)
    parsed(restored, 'restore', '--from', backup)
    archived = root/'archived-tasks.db'
    source.rename(archived)
    for row in rows:
        compare_session_record(parsed, restored, 'task-progress', row, digest, identity)

    # One unmappable task late in the source must prevent every task write.
    bad, bad_dest = root/'orphan-task.db', root/'orphan-task-engagement'
    bad.write_bytes(archived.read_bytes())
    with closing(sqlite3.connect(bad)) as db:
        db.execute("UPDATE task_progress SET session_id='absent' WHERE id='task0999'")
        db.commit()
    parsed(None, 'migration', 'import-sessions', bad, '--into', bad_dest)
    call(None, *command, bad, '--into', bad_dest, failure='no matching source session')
    call(bad_dest, 'task-progress', 'show', snap_id, failure='not found')


def verify_mcp_import_reads(binary, root, env, parsed):
    records = [('context_snapshots', 'context-snapshot', 'get_context_snapshot', 'snapshot_id'),
               ('task_progress', 'task-progress', 'get_task_progress', 'task_id')]
    for fixture in ('baf594f-v3-task-progress', 'ff724f1-pb022'):
        source = root / (fixture + '.sqlite.db')
        dest = root / (fixture + '.sqlite-engagement')
        receipt = parsed(None, 'migration', 'import-context-snapshots', source, '--into', dest)
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        with closing(sqlite3.connect(source)) as db, mcp_client(binary, dest, env) as request:
            db.row_factory = sqlite3.Row
            for table, command, name, field in records:
                rows = db.execute(f'SELECT * FROM {table}').fetchall()
                assert rows
                for row in rows:
                    expected = compare_session_record(parsed, dest, command, row, digest, receipt['engagement_id'])
                    result = request('tools/call', {'name': name, 'arguments': {field: row['id']}})['result']
                    assert result['structuredContent'] == expected

            for session, in db.execute('SELECT id FROM sessions'):
                for table, command, _, _ in records:
                    ids = [row[0] for row in db.execute(f'SELECT id FROM {table} WHERE session_id=?', (session,))]
                    args = {'name': 'list_' + table, 'arguments': {'session_id': session}}
                    result = request('tools/call', args)['result']['structuredContent']
                    assert result == {'engagement_id': receipt['engagement_id'], 'session_id': session,
                                      'source_sha256': digest, 'next_offset': None,
                                      table: [parsed(dest, command, 'show', body=key.encode()) for key in ids]}

    # This restored engagement contains a task and snapshot with the same ID in different
    # sessions, as well as a task with an embedded NUL in its ID and binary notes.
    dest = root / 'tasks-restored'
    with closing(sqlite3.connect(root / 'archived-tasks.db')) as db:
        shared_id = db.execute('SELECT id FROM context_snapshots').fetchone()[0]
    with mcp_client(binary, dest, env) as request:
        for command, name, field, key in [('context-snapshot', 'get_context_snapshot', 'snapshot_id', shared_id),
                                          ('task-progress', 'get_task_progress', 'task_id', shared_id),
                                          ('task-progress', 'get_task_progress', 'task_id', 'task\0é')]:
            expected = parsed(dest, command, 'show', body=key.encode())
            result = request('tools/call', {'name': name, 'arguments': {field: key}})['result']
            assert result['structuredContent'] == expected

        # The released PocketBase layout does not have separate status or creation-time indexes.
        # Compare offset pages to SQLite with and without a case-sensitive status filter.
        with closing(sqlite3.connect(root / 'archived-tasks.db')) as db:
            session = db.execute("SELECT session_id FROM task_progress WHERE id='task0000'").fetchone()[0]
            def task_page(**args):
                result = request('tools/call', {'name': 'list_task_progress', 'arguments': {'session_id': session, **args}})['result']
                assert not result.get('isError'), result
                return result['structuredContent']
            for status, limit, offset in [(None, 20, 0), ('', 2, 0), ('awaiting-signoff', 100, 99),
                                          ('awaiting-signoff', 3, 497), ('AWAITING-SIGNOFF', 3, 0), (None, 1, 9999)]:
                query = 'SELECT id FROM task_progress WHERE session_id=?'
                params = [session]
                if status:
                    query += ' AND status=?'
                    params.append(status)
                ids = [r[0] for r in db.execute(query + ' ORDER BY created DESC, id COLLATE BINARY ASC', params)]
                args = {} if status is None else {'status': status}
                # Omit both pagination arguments once to exercise the documented defaults.
                if (limit, offset) != (20, 0):
                    args.update(limit=limit, offset=offset)
                page = task_page(**args)
                assert [r['task_progress_id'] for r in page['task_progress']] == ids[offset:offset + limit]
                assert all(r['session_id'] == session for r in page['task_progress'])
                assert page['next_offset'] == (offset + limit if offset + limit < len(ids) else None)


def verify_native_tasks(binary, root, env, parsed):
    source = root / 'baf594f-v3-task-progress.sqlite.db'
    dest = root / 'native-tasks'
    engagement = parsed(None, 'migration', 'import-sessions', source, '--into', dest)['engagement_id']
    with closing(sqlite3.connect(source)) as db:
        owners = [r[0] for r in db.execute('SELECT id FROM sessions ORDER BY id')]
        imported = db.execute('SELECT id FROM task_progress WHERE session_id=?', (owners[0],)).fetchone()[0]
    create = dict(session_id=owners[0], task_name='Review notebook', stage='reading', status='in_progress',
                  notes='Page 2', progress_percentage=25, request_id='notebook-1')

    def call(request, tool, **args):
        return request('tools/call', {'name': tool, 'arguments': args})

    def ok(request, tool, **args):
        reply = call(request, tool, **args)['result']
        assert not reply.get('isError'), reply
        return reply['structuredContent']

    with mcp_client(binary, dest, env) as request:
        rejected = call(request, 'create_task_progress', **create)
        assert 'error' in rejected or rejected['result']['isError']
    with mcp_client(binary, dest, env, allow_write=True) as request:
        tools = {t['name']:t for t in request('tools/list')['result']['tools']}
        tool = tools['create_task_progress']
        assert not tool['annotations']['readOnlyHint']
        assert set(tool['inputSchema']['required']) == {'session_id', 'task_name', 'stage', 'status'}
        for changes in ({'status':'unknown'}, {'session_id':'missing'}, {'progress_percentage':101},
                        {'task_name':'   '}, {'request_id':''}, {'data_dir':'elsewhere'}):
            reply = call(request, 'create_task_progress', **{**create, **changes})
            assert 'error' in reply or reply['result']['isError'], changes
        assert ok(request, 'list_task_progress', session_id=owners[0])['task_progress'] == []
        first = ok(request, 'create_task_progress', **create)
        assert first['engagement_id'] == engagement and first['session_id'] == owners[0]
        assert first['origin'] == 'native' and 'legacy_fields' not in first and 'source_sha256' not in first
        task = first['task']
        assert all(task[key] == value for key, value in create.items() if key != 'request_id')
        assert first['task_progress_id'] == task['id'] and task['created_at'] == task['started_at'] == task['updated_at']
        assert task['completed_at'] is None
        assert ok(request, 'create_task_progress', **create) == first
        conflict = call(request, 'create_task_progress', **{**create, 'stage':'changed'})['result']
        assert conflict['isError'] and 'retry key' in conflict['structuredContent']['error']
        other = ok(request, 'create_task_progress', **{**create, 'session_id':owners[1]})
        assert other['task_progress_id'] != task['id']
        basic = {'session_id':owners[1], 'task_name':'Second', 'stage':'review', 'status':'completed'}
        completed = ok(request, 'create_task_progress', **basic)
        assert completed['task']['completed_at'] == completed['task']['created_at']
        assert completed['task_progress_id'] != ok(request, 'create_task_progress', **basic)['task_progress_id']

    # Import after native writes, then verify the original rows on retry alongside the native records.
    assert parsed(None, 'migration', 'import-task-progress', source, '--into', dest)['new_tasks'] == 2
    assert parsed(None, 'migration', 'import-task-progress', source, '--into', dest)['already_committed'] == 2
    legacy = parsed(dest, 'task-progress', 'show', imported)
    assert legacy['source_sha256'] == hashlib.sha256(source.read_bytes()).hexdigest()
    backup, restored = root / 'native-task-backup', root / 'native-task-restored'
    parsed(dest, 'backup', '--into', backup)
    parsed(restored, 'restore', '--from', backup)
    for location in (dest, restored):
        assert parsed(location, 'task-progress', 'show', task['id']) == first
        with mcp_client(binary, location, env) as request:
            assert ok(request, 'get_task_progress', task_id=task['id']) == first
            page1 = ok(request, 'list_task_progress', session_id=owners[0], limit=1)
            assert page1['next_offset'] == 1
            page2 = ok(request, 'list_task_progress', session_id=owners[0], limit=1, offset=page1['next_offset'])
            assert page2['next_offset'] is None
            both = page1['task_progress'] + page2['task_progress']
            assert {r['task_progress_id']:r for r in both} == {task['id']:first, imported:legacy}
            expected = [r for r in both if r.get('task', r.get('legacy_fields'))['status'] == 'in_progress']
            assert ok(request, 'list_task_progress', session_id=owners[0], status='in_progress')['task_progress'] == expected
        with mcp_client(binary, location, env, allow_write=True) as request:
            assert ok(request, 'create_task_progress', **create) == first



def verify_task_updates(binary, root, env, parsed):
    # Exercise a name beyond the legacy 100-row lookup cutoff, and duplicate names.
    source = root / 'revision-source.db'
    source.write_bytes((root / 'baf594f-v3-task-progress.sqlite.db').read_bytes())
    with closing(sqlite3.connect(source)) as db:
        session, other = [r[0] for r in db.execute('SELECT id FROM sessions ORDER BY id')]
        imported, name = db.execute('SELECT id, task_name FROM task_progress WHERE session_id=?', (session,)).fetchone()
        db.executemany("INSERT INTO task_progress(id,session_id,task_name,stage,status,created_at) VALUES(?,?,?,'test','pending','9999-12-31T00:00:00Z')",
                       [(f'paged-{i}', session, 'Duplicate') for i in range(101)] + [('other-name', other, name)])
        db.commit()
    live = root / 'task-updates'
    parsed(None, 'migration', 'import-sessions', source, '--into', live)
    parsed(None, 'migration', 'import-task-progress', source, '--into', live)
    payload = b'Notebook page 3'
    subprocess.run([binary, '--data-dir', live, 'observation', 'put', 'page-3', '--source', 'notebook'], input=payload, check=True, stdout=subprocess.PIPE)
    digest = hashlib.sha256(payload).hexdigest()
    def call(request, tool, **args):
        return request('tools/call', {'name':tool, 'arguments':args})
    def ok(request, tool, **args):
        result = call(request, tool, **args)['result']
        assert not result.get('isError'), result
        return result['structuredContent']
    def reject(request, **args):
        reply = call(request, 'update_task_progress', **args)
        assert 'error' in reply or reply['result']['isError'], args

    base = parsed(live, 'task-progress', 'show', imported)
    with mcp_client(binary, live, env) as request:
        assert 'update_task_progress' not in {t['name'] for t in request('tools/list')['result']['tools']}
        reject(request, task_id=imported, stage='review', status='in_progress')
        first_page = ok(request, 'list_task_progress', session_id=session, limit=100)
        assert imported not in [r['task_progress_id'] for r in first_page['task_progress']]
        resumed = ok(request, 'resume_session', session_id=session)
        assert resumed['tasks']['next_offset'] == 20 and resumed['tasks']['task_progress'] == first_page['task_progress'][:20]
        assert ok(request, 'get_task_progress_history', task_id=imported) == {
            'original':base,'latest_revision':0,'revisions':[],'next_after':None}
    create = dict(session_id=session, task_name='Local task', stage='start', status='pending', request_id='local')
    with mcp_client(binary, live, env, allow_write=True) as request:
        common = dict(stage='review', status='in_progress', base_revision=0)
        for selector in ({'session_id':session,'task_name':'Duplicate'}, {'session_id':session,'task_name':'missing'},
                         {'session_id':other,'task_id':imported}, {}, {'task_id':'missing'}, {'task_id':imported,'observation_id':'missing'}):
            reject(request, **selector, **common)
        assert ok(request, 'get_task_progress_history', task_id=imported)['latest_revision'] == 0
        edited = ok(request, 'update_task_progress', session_id=session, task_name=name, **common,
                    observation_id='page-3', notes='Checked evidence', progress_percentage=55)
        assert edited['task_progress_id'] == imported and edited['revision'] == 1
        assert edited['legacy_fields'] == base['legacy_fields'] and edited['source_sha256'] == base['source_sha256']
        assert edited['task']['status'] == 'in_progress' and edited['task']['progress_percentage'] == 55
        assert ok(request, 'get_task_progress', task_id='other-name').get('revision') is None
        reject(request, task_id=imported, **common)
        native = ok(request, 'create_task_progress', **create)
        task_id = native['task_progress_id']
        states = []
        for revision, status in enumerate(['in_progress','blocked','completed','in_progress'], 1):
            updated = ok(request, 'update_task_progress', task_id=task_id, stage='review', status=status, base_revision=revision-1)
            assert updated['revision'] == revision and updated['task']['status'] == status
            states.append(updated['task'])
            if status == 'completed':
                reject(request, task_id=task_id, stage='review', status='blocked', base_revision=revision)
        assert states[0]['started_at'] and all(row['started_at'] == states[0]['started_at'] for row in states)
        assert states[2]['completed_at'] == states[2]['updated_at'] and states[3]['completed_at'] is None
        assert ok(request, 'create_task_progress', **create) == native
        assert ok(request, 'list_task_progress', session_id=session, status='completed')['task_progress'] == []
        current = ok(request, 'list_task_progress', session_id=session, status='in_progress')['task_progress']
        assert {r['task_progress_id'] for r in current} == {imported, task_id}
    # Revalidating migration still compares original columns and ownership after edits.
    assert parsed(None, 'migration', 'import-task-progress', source, '--into', live)['new_tasks'] == 0
    backup, restored = root / 'revision-backup', root / 'revision-restored'
    parsed(live, 'backup', '--into', backup)
    parsed(restored, 'restore', '--from', backup)
    source.rename(root / 'archived-revision-source.db')
    for location in (live, restored):
        assert parsed(location, 'task-progress', 'show', imported) == edited
        with mcp_client(binary, location, env) as request:
            history = ok(request, 'get_task_progress_history', task_id=imported)
            assert history['original'] == base and history['latest_revision'] == 1
            assert history['revisions'][0]['evidence'] == {'observation_id':'page-3','sha256':digest}
            revisions = []
            after = 0
            while after is not None:
                page = ok(request, 'get_task_progress_history', task_id=task_id, after=after, limit=2)
                assert page['original'] == native and page['latest_revision'] == len(states)
                revisions.extend(page['revisions'])
                after = page['next_after']
            assert [r['number'] for r in revisions] == [1,2,3,4]
            assert [{**native['task'], **r['progress']} for r in revisions] == states
            assert ok(request, 'get_task_progress_history', task_id=task_id, after=4)['revisions'] == []


def verify_native_sessions(binary, root, env, parsed):
    live, other, backup, restored = (root/name for name in
                                     ('new-notebook', 'other-notebook', 'notebook-backup', 'notebook-restored'))
    engagement = parsed(live, 'init')['engagement_id']
    parsed(other, 'init')
    assert parsed(live, 'session', 'list') == {'engagement_id':engagement, 'sessions':[], 'next_offset':None}

    def call(req, tool, **args):
        return req('tools/call', {'name':tool, 'arguments':args})

    def ok(req, tool, **args):
        result = call(req, tool, **args)['result']
        assert not result.get('isError'), result
        return result['structuredContent']

    create = dict(name='Field notebook', task_type='general', description='Spring notes',
                  metadata='{"shelf":4,"classification":"old"}', classification='internal', request_id='north')
    with mcp_client(binary, live, env) as req:
        assert 'create_session' not in {t['name'] for t in req('tools/list')['result']['tools']}
        reply = call(req, 'create_session', **create)
        assert 'error' in reply or reply['result']['isError']
    with mcp_client(binary, live, env, allow_write=True) as req:
        tool = next(t for t in req('tools/list')['result']['tools'] if t['name'] == 'create_session')
        assert set(tool['inputSchema']['required']) == {'name','task_type'}
        for changes in ({'metadata':'[]'}, {'name':'  '}, {'task_type':''}, {'request_id':'  '}, {'data_dir':str(other)}):
            reply = call(req, 'create_session', **{**create, **changes})
            assert 'error' in reply or reply['result']['isError'], changes
        original = ok(req, 'create_session', **create)
        sid = original['session_id']
        fields = original['session']
        assert original['engagement_id'] == engagement and original['origin'] == 'native'
        assert 'source_sha256' not in original and 'legacy_fields' not in original
        assert fields['id'] == sid and fields['status'] == 'active' and fields['created_at'] == fields['updated_at']
        assert fields['metadata'] == {'shelf':4,'classification':'internal'}
        assert ok(req, 'create_session', **create) == original
        assert call(req, 'create_session', **{**create,'name':'Changed'})['result']['isError']
        first = ok(req, 'create_task_progress', session_id=sid, task_name='Check page', stage='reading', status='pending')
        task = ok(req, 'update_task_progress', task_id=first['task_progress_id'], stage='review', status='in_progress', base_revision=0)
        raw = b'Page seven\x00field sample'
        ok(req, 'store_observation', id='sample-note', source='Field notebook', content_base64=base64.b64encode(raw).decode())
        task_id = task['task_progress_id']
        capture = dict(session_id=sid, name='Handoff', description='Page seven',
                       context_data={'next':'catalogue the sample'}, task_ids=[task_id],
                       observation_ids=['sample-note'], omissions=['Page eight has not been transcribed'], request_id='handoff')
        frozen = ok(req, 'create_context_snapshot', **capture)
        snapshot_id = frozen['context_snapshot_id']
        fields = frozen['snapshot']
        assert frozen['origin'] == 'native' and frozen['session_id'] == sid and frozen['engagement_id'] == engagement
        assert fields['name'] == capture['name'] and fields['context_data'] == capture['context_data']
        assert fields['tasks'] == [dict(task_id=task_id, revision=1, stage='review', status='in_progress', source_sha256=None)]
        assert fields['evidence'] == [dict(observation_id='sample-note', sha256=hashlib.sha256(raw).hexdigest())]
        assert fields['omissions'] == capture['omissions']
        task = ok(req, 'update_task_progress', task_id=task_id, stage='done', status='completed', base_revision=1)
        assert ok(req, 'create_context_snapshot', **{**capture,'context_data':json.dumps(capture['context_data'])}) == frozen
        for changed in ({'name':'Changed'}, {'request_id':None,'observation_ids':['missing']},
                        {'request_id':None,'task_ids':['missing']}, {'request_id':None,'omissions':['']},
                        {'context_data':'[]'}, {'observation_ids':['sample-note','sample-note']}):
            reply = call(req,'create_context_snapshot',**{**capture,**changed})
            assert 'error' in reply or reply['result']['isError']
    assert parsed(live, 'session','create','--name',create['name'],'--task-type','general','--request-id','north',
                  '--description','Spring notes','--classification','internal','--metadata','{"shelf":4}') == original
    duplicate = parsed(live,'session','create','--name',create['name'],'--task-type','followup')
    assert sid != duplicate['session_id']
    with mcp_client(binary, other, env) as req:
        for tool in ('get_session','resume_session'):
            assert call(req, tool, session_id=sid)['result']['isError']
        assert ok(req,'list_sessions')['sessions'] == []
    with mcp_client(binary, other, env, allow_write=True) as req:
        foreign = ok(req, 'create_session', name='Separate notebook', task_type='general')
        assert call(req,'get_context_snapshot',snapshot_id=snapshot_id)['result']['isError']
        assert call(req,'create_context_snapshot',session_id=foreign['session_id'],name='Foreign',observation_ids=['sample-note'])['result']['isError']
    with mcp_client(binary, live, env, allow_write=True) as req:
        assert call(req,'create_context_snapshot',session_id=duplicate['session_id'],name='Wrong owner',task_ids=[task_id])['result']['isError']
    empty = parsed(live, 'context-snapshot', 'create', '--session-id', duplicate['session_id'], '--name', 'Empty')
    assert all(empty['snapshot'][field] == [] for field in ('tasks','evidence','omissions'))
    assert parsed(live, 'context-snapshot', 'create', '--session-id', sid, '--name', 'Handoff',
                  '--description', 'Page seven', '--context-data', json.dumps(capture['context_data']),
                  '--task-id', task_id, '--observation-id', 'sample-note', '--omission', capture['omissions'][0],
                  '--request-id','handoff') == frozen
    parsed(live,'backup','--into',backup)
    parsed(restored,'restore','--from',backup)
    for dest in (live,restored):
        with mcp_client(binary,dest,env) as req:
            assert ok(req,'get_session',session_id=sid) == parsed(dest,'session','show',sid) == original
            page = ok(req,'list_sessions',limit=1)
            following = ok(req,'list_sessions',limit=1,offset=page['next_offset'])
            assert page['next_offset'] == 1 and following['next_offset'] is None
            assert {r['session_id'] for r in page['sessions']+following['sessions']} == {sid,duplicate['session_id']}
            assert ok(req,'list_sessions',task_type='general',status='active')['sessions'] == [original]
            assert parsed(dest,'session','list','--task-type','general','--status','paused')['sessions'] == []
            reopened = ok(req,'resume_session',session_id=sid)
            assert reopened == parsed(dest,'session','resume',sid)
            assert reopened['session'] == original
            assert reopened['tasks']['task_progress'] == [task] and reopened['tasks']['next_offset'] is None
            assert reopened['snapshots']['context_snapshots'] == [frozen] and reopened['tasks']['source_sha256'] is None
            assert ok(req, 'get_context_snapshot', snapshot_id=snapshot_id) == parsed(dest, 'context-snapshot', 'show', snapshot_id) == frozen
            assert ok(req, 'list_context_snapshots', session_id=sid)['context_snapshots'] == [frozen]
            assert base64.b64decode(ok(req,'read_artifact',id='sample-note')['content_base64']) == raw
            assert 'create_context_snapshot' not in {t['name'] for t in req('tools/list')['result']['tools']}
            denied = call(req, 'create_context_snapshot', **capture)
            assert 'error' in denied or denied['result']['isError']
            assert ok(req,'resume_session',session_id=duplicate['session_id'])['tasks']['task_progress'] == []
            assert ok(req,'get_task_progress_history',task_id=task['task_progress_id'])['original'] == first
        with mcp_client(binary,dest,env,allow_write=True) as req:
            assert ok(req,'create_session',**create) == original


def verify_session_import(binary, root, env, parsed, call):
    fixtures = Path(__file__).resolve().parents[1] / 'tests/fixtures'
    for archive in sorted(fixtures.glob('*.sqlite.gz')):
        source = root / (archive.stem + '.db')
        raw = gzip.decompress(archive.read_bytes())
        source.write_bytes(raw)
        dest = root / (archive.stem + '-engagement')
        args = ('migration', 'import-sessions', source, '--into', dest)
        digest = hashlib.sha256(raw).hexdigest()
        receipt = parsed(None, *args)
        retry = parsed(None, *args, '--resume')
        assert receipt['verified_sessions'] == receipt['new_sessions'] == retry['already_committed'] == 2
        assert receipt['source_sha256'] == digest and retry['new_sessions'] == 0
        with closing(sqlite3.connect(source)) as db:
            db.row_factory = sqlite3.Row
            for row in db.execute('SELECT * FROM sessions'):
                show = parsed(dest, 'session', 'show', row['id'])
                assert show == dict(engagement_id=receipt['engagement_id'], source_sha256=digest,
                                    session_id=row['id'], legacy_fields=dict(row))
        if archive.name.startswith('ff724f1'):
            call(None, 'migration', 'import-entries', source, '--into', dest, failure='no matching source session')
        assert source.read_bytes() == raw
        call(None, *args, failure='already exists')
        call(None, 'migration', 'import-sessions', source, '--into', str(source)+'-wal', failure='conflicts')
        assert not Path(str(source)+'-wal').exists()

    source = root/'session-batch.db'
    schema = (Path(__file__).resolve().parents[2] / 'internal/database/schema.sql').read_text(encoding='utf-8')
    with closing(sqlite3.connect(source)) as db:
        db.executescript(schema)
        db.execute('ALTER TABLE sessions ADD COLUMN notebook BLOB')
        db.executemany("INSERT INTO sessions(id,name,task_type,notebook) VALUES (?,?,'general',?)",
                       [(f's{i:04}', f'Notebook {i}', bytes([i % 256])) for i in range(1001)])
        db.execute("UPDATE sessions SET id=? WHERE id='s0001'", ("s\0key",))
        db.execute("INSERT INTO sessions(id,name,task_type) VALUES ('café / 1','Alpine','general')")
        db.commit()
    before = source.read_bytes()
    dest = root/'batch-engagement'
    args = ('migration', 'import-sessions', source, '--into', dest)
    crash_tmp = root / 'import-scratch'
    crash_tmp.mkdir()
    kill_after_batch(binary, args, env, crash_tmp)
    native = parsed(dest, 'session', 'create', '--name', 'Offline field notes', '--task-type', 'general')
    call(None, 'migration', 'import-entries', source, '--into', dest, failure='complete the session import first')
    completed = parsed(None, *args, '--resume')
    assert parsed(dest,'session','resume',native['session_id'])['session'] == native
    assert 0 < completed['already_committed'] < 1002
    assert completed['new_sessions'] + completed['already_committed'] == completed['verified_sessions'] == 1002
    assert source.read_bytes() == before
    for i in [0, 15, 500, 1000]:
        fields = parsed(dest, 'session', 'show', f's{i:04}')['legacy_fields']
        assert fields['name'] == f'Notebook {i}' and fields['notebook'] == {
            'sqlite_blob_base64': base64.b64encode(bytes([i % 256])).decode()}
    assert parsed(dest, 'session', 'show', 'café / 1')['legacy_fields']['name'] == 'Alpine'
    assert parsed(dest, 'session', 'show', body=b's\0key')['legacy_fields']['id'] == 's\0key'
    backup, restored = root/'sessions-backup', root/'sessions-restored'
    parsed(dest, 'backup', '--into', backup)
    parsed(restored, 'restore', '--from', backup)
    assert parsed(dest, 'session', 'show', 's0500') == parsed(restored, 'session', 'show', 's0500')
    other = root/'other-engagement'
    parsed(other, 'init')
    call(None, 'migration', 'import-sessions', source, '--into', other, '--resume', failure='not a session import')
    call(other, 'session', 'show', 's0000', failure='not found')
    with closing(sqlite3.connect(source)) as db:
        db.execute("UPDATE sessions SET name='changed' WHERE id='s0000'")
        db.commit()
    call(None, *args, '--resume', failure='digest differs')
    assert parsed(dest, 'session', 'show', 's0000')['legacy_fields']['name'] == 'Notebook 0'
    with closing(sqlite3.connect(source)) as db:
        db.execute("INSERT INTO sessions(name,task_type) VALUES ('Missing key','general')")
        db.commit()
    rejected = root/'rejected-sessions'
    call(None, 'migration', 'import-sessions', source, '--into', rejected, failure='session ID')
    assert not rejected.exists()
    with closing(sqlite3.connect(source)) as db:
        db.execute('DELETE FROM sessions')
        db.commit()
    empty = parsed(None, 'migration', 'import-sessions', source, '--into', rejected)
    assert empty['verified_sessions'] == empty['new_sessions'] == 0


def verify_kev(binary, root, env, call, parsed):
    db, other, source = root/'kev', root/'other-kev', root/'catalog.json'
    owner = parsed(db, 'init')['engagement_id']
    parsed(other, 'init')
    fixture = Path(__file__).resolve().parents[1]/'tests/kev/sample.json'
    raw = fixture.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    assert digest == '1f498becbab4b429715b60eaa9e5ef5b2ed17f6fe474c35932956e23e463dd25'
    catalog = json.loads(raw)
    rows = sorted(catalog['vulnerabilities'], key=lambda row: row['cveID'])
    first, second, third = rows
    origin = 'CISA KEV three-record test subset'

    def load(target, key, body, *, sha=None, label=origin, failure=None):
        source.write_bytes(body)
        args = ('kev', 'import', key, '--file', source, '--source', label,
                '--sha256', sha or hashlib.sha256(body).hexdigest())
        if failure is not None:
            return call(target, *args, failure=failure)
        return parsed(target, *args)

    # A bad final row must leave neither a partial snapshot nor an orphan blob.
    load(db, 'sample', raw, sha='0'*64, failure='KEV SHA-256 mismatch')
    load(db, 'sample', raw.ljust(4 * 1024 * 1024 + 1), failure='KEV catalog exceeds')
    for bad in (dict(catalog, count=4),
                dict(catalog, vulnerabilities=[first, second, first]),
                dict(catalog, vulnerabilities=[first, second, dict(third, dueDate='2026-02-29')])):
        load(db, 'sample', json.dumps(bad).encode(), failure='')
    call(db, 'artifact', 'verify', 'sample', failure='artifact not found')
    assert parsed(db, 'artifact', 'reconcile')['clean']
    receipt = load(db, 'sample', raw)
    snap = receipt['snapshot']
    expected = dict(engagement_id=owner, snapshot_id='sample', source=origin, sha256=digest,
                    bytes=len(raw), catalog_version=catalog['catalogVersion'], count=len(rows),
                    date_released=catalog['dateReleased'], license='CC0-1.0', parser='tinybrain.kev.v1')
    assert receipt['created'] is True and snap['acquired_unix_ms'] > 0
    assert all(snap[key] == value for key, value in expected.items()), snap
    assert load(db, 'sample', raw) == dict(receipt, created=False)
    load(db, 'sample', raw, label='conflicting origin', failure='')
    parsed(db, 'artifact', 'put', 'untyped', '--source', origin, body=raw)
    load(db, 'untyped', raw, failure='')
    call(db, 'kev', 'search', 'untyped', failure='')

    # A synthetic second edition changes one row and omits another. Keep both originals.
    edited = dict(second, product='Revised test product', extraField='preserved')
    update = json.dumps(dict(catalog, catalogVersion='2026.12.19', dateReleased='2026-12-19T00:00:00Z',
                             count=2, vulnerabilities=[third, edited])).encode()
    load(db, 'sample', update, failure='')
    load(db, 'updated', update, label='synthetic revision')
    load(other, 'sample', raw)
    source.unlink()
    editions = parsed(db, 'datasets', 'list')['snapshots']
    assert [s['snapshot_id'] for s in editions] == ['sample', 'updated']
    delta = parsed(db, 'datasets', 'diff', 'sample', 'updated')
    assert delta['counts'] == dict(added=0, removed=1, changed=1, unchanged=1)
    assert delta['changes'] == [dict(id=first['cveID'], change='removed'), dict(id=second['cveID'], change='changed')]
    query = ('kev', 'search', 'sample')
    assert parsed(db, 'kev', 'search', 'updated', '--cve', second['cveID'])['records'] == [edited]
    assert parsed(db, 'kev', 'search', 'updated', '--cve', first['cveID'])['records'] == []
    assert parsed(db, *query, '--cve', second['cveID'])['records'] == [second]
    assert parsed(db, *query, '--cve', 'CVE-2000-0000')['records'] == []
    assert parsed(db, *query, '--text', 'aCrOnIs')['records'] == [second, third]
    assert parsed(db, *query, '--text', 'Acronis*')['records'] == []
    page = parsed(db, *query, '--limit', '1')
    cursor = page['next_after']
    assert page['snapshot'] == snap and page['records'] == [first] and cursor
    call(db, *query, '--after', cursor, '--text', 'Acronis', failure='')
    call(db, 'kev', 'search', 'updated', '--after', cursor, failure='')
    call(other, *query, '--after', cursor, failure='')
    backup, restored = root/'kev-backup', root/'kev-restore'
    saved = parsed(db, 'backup', '--into', backup)
    assert parsed(restored, 'restore', '--from', backup) == saved
    for target in (db, restored):
        before = file_hashes(target)
        assert call(target, 'artifact', 'get', 'sample') == raw
        assert parsed(target, 'kev', 'verify', 'sample')['snapshot'] == snap
        assert parsed(target, *query, '--limit', '1') == page
        tail = parsed(target, *query, '--after', cursor, '--limit', '2')
        assert tail['records'] == [second, third] and tail['next_after'] is None
        assert tail['snapshot'] == snap and file_hashes(target) == before

    with mcp_client(binary, restored, env) as request:
        def search(**params):
            return request('tools/call', dict(name='search_kev', arguments=dict(snapshot_id='sample', **params)))

        assert search(limit=1)['result']['structuredContent'] == page
        assert search(after=cursor, limit=2)['result']['structuredContent'] == tail
        for params in (dict(data_dir=str(other)), dict(limit=0), dict(limit=101),
                       dict(cve=first['cveID'], text='Acronis'), dict(after='invalid')):
            reply = search(**params)
            assert 'error' in reply or reply['result']['isError']
    with mcp_client(binary, other, env) as request:
        reply = request('tools/call', dict(name='search_kev', arguments=dict(snapshot_id='updated')))
        assert reply['result']['isError']
    (restored/'originals-v1'/digest).write_bytes(raw.replace(b'Acronis', b'Altered'))
    call(restored, 'kev', 'verify', 'sample', failure='')
    call(restored, *query, failure='')
    return digest


def verify_datasets(binary, root, env, call, parsed):
    db, other, source = root/'datasets', root/'other-datasets', root/'local-input'
    owner = parsed(db, 'init')['engagement_id']
    parsed(other, 'init')
    label = 'Local review checklist'

    def load(target, key, body, *flags, origin=label, sha=None, failure=None):
        source.write_bytes(body)
        command = 'import-lines' if flags else 'import'
        args = ('datasets', command, key, '--file', source, '--source', origin,
                '--sha256', sha or hashlib.sha256(body).hexdigest(), *flags)
        if failure is not None:
            return call(target, *args, failure=failure)
        return parsed(target, *args)

    def catalog(edition, *records, namespace='acme'):
        return json.dumps(dict(format='tinybrain.catalog.v1', namespace=namespace, edition=edition,
                               license='internal', records=records)).encode()

    links = [dict(relation='maps_to', target='nist:PR.AA-01'), dict(relation='see_also', target='acme:B')]
    a = dict(id='A.1', kind='control', text='Review logs', links=links)
    b = dict(id='B', kind='control', text='Review backups')
    c = dict(id='C', kind='note', text='Review quarterly')
    d = dict(id='D', kind='note', text='Archive')
    original = catalog('1', c, a, b)
    updated = catalog('2', d, c, dict(a, links=links[:1]))
    absent = root/'no-notebook'
    source.write_bytes(original)
    preview = ('datasets', 'import', 'first', '--file', source, '--source', label)
    report = parsed(absent, *preview, '--dry-run')
    assert report['dry_run'] and report['metadata']['count'] == 3
    assert report['sha256'] == hashlib.sha256(original).hexdigest()
    call(absent, *preview, failure='--sha256')
    assert not absent.exists()
    load(db, 'first', original, sha='0'*64, failure='')
    load(db, 'first', catalog('1', a, b, a), failure='duplicate ID at record 3')
    load(db, 'first', catalog('1', a, dict(b, text=42)), failure='invalid catalog JSON')
    call(db, 'artifact', 'verify', 'first', failure='artifact not found')
    assert parsed(db, 'artifact', 'reconcile')['clean']
    saved = load(db, 'first', original)
    snap = saved['snapshot']
    expected = dict(snapshot_id='first', namespace='acme', edition='1', license='internal', kind=None,
                    count=3, sha256=hashlib.sha256(original).hexdigest(), bytes=len(original),
                    source=label, engagement_id=owner)
    assert saved['created'] and snap['parser'] and all(snap[k] == v for k, v in expected.items()), snap
    assert load(db, 'first', original) == dict(saved, created=False)
    load(db, 'first', original, origin='Other source', failure='')
    load(db, 'first', updated, failure='')
    next_snap = load(db, 'second', updated)['snapshot']
    load(db, 'other', catalog('1', a, namespace='other'))
    load(other, 'first', original)
    parsed(db, 'artifact', 'put', 'ignored', '--source', label, body=original)
    call(db, 'datasets', 'search', 'ignored', failure='')

    lines = ['# checklist', 'Review', '', 'Review']
    body = ('\r\n'.join(lines) + '\r\n').encode()
    flags = ('--namespace', 'acme', '--edition', 'v1', '--license', 'Internal', '--kind', 'term')
    source.write_bytes(body)
    report = parsed(absent, 'datasets', 'import-lines', 'lines', '--file', source, '--source', label,
                    *flags, '--dry-run')
    assert report['dry_run'] and report['metadata']['kind'] == 'term'
    assert report['sha256'] == hashlib.sha256(body).hexdigest() and not absent.exists()
    terms = load(db, 'lines', body, *flags)['snapshot']
    assert terms['kind'] == 'term' and terms['count'] == len(lines)
    load(db, 'lines', body, *flags[:-1], 'changed', failure='')
    source.unlink()
    rows = []
    for index, text in enumerate(lines):
        digest = hashlib.sha256(text.encode()).hexdigest()
        rows.append(dict(id=f'{digest}.{lines[:index].count(text)+1}', kind='term', text=text, links=[]))
    rows.sort(key=lambda row: row['id'])
    assert parsed(db, 'datasets', 'search', 'lines')['records'] == rows
    listed = parsed(db, 'datasets', 'list', '--limit', '2')
    assert listed['engagement_id'] == owner and listed['next_after'] == 'lines'
    rest = parsed(db, 'datasets', 'list', '--limit', '2', '--after', listed['next_after'])
    assert [s['snapshot_id'] for s in listed['snapshots'] + rest['snapshots']] == ['first', 'lines', 'other', 'second']
    assert listed['snapshots'][0]['sha256'] == snap['sha256'] and rest['next_after'] is None

    reordered = b'Review\n-NEW\nReview\n# checklist\n\n'
    load(db, 'lines-next', reordered, *flags[:3], 'v2', *flags[4:])
    plus = parsed(db, 'datasets', 'search', 'lines-next', '--text', '-NEW')['records']
    assert len(plus) == 1
    diff = parsed(db, 'datasets', 'diff', 'lines', 'lines-next')
    assert diff['counts'] == dict(added=1, removed=0, changed=0, unchanged=4)
    assert diff['changes'] == [dict(id=plus[0]['id'], change='added')]
    load(other, 'hyphens', catalog('1', dict(b, id='-B'), a))
    hyphens = ('datasets', 'search', 'hyphens')
    first = parsed(other, *hyphens, '--limit', '1')
    assert parsed(other, *hyphens, '--id', '-B')['records'] == first['records']
    assert parsed(other, *hyphens, '--after', first['next_after'])['records'] == [a]

    query = ('datasets', 'search', 'first')
    assert parsed(db, *query, '--id', 'A.1')['records'] == [a]
    assert parsed(db, *query, '--id', 'unknown')['records'] == []
    assert parsed(db, *query, '--text', 'Review*')['records'] == []
    assert parsed(db, *query, '--relation', 'maps_to', '--target', 'nist:PR.AA-01')['records'] == [a]
    assert parsed(db, *query, '--relation', 'maps_to', '--target', 'acme:B')['records'] == []
    filters = ('--text', 'rEvIeW', '--kind', 'control', '--limit', '1')
    page = parsed(db, *query, *filters)
    cursor = page['next_after']
    assert page['records'] == [a] and page['snapshot'] == snap and cursor
    call(other, *query, *filters, '--after', cursor, failure='')
    call(db, *query, '--text', 'rEvIeW', '--after', cursor, failure='')
    call(db, 'datasets', 'search', 'second', *filters, '--after', cursor, failure='')
    for incompatible in ('other', 'lines'):
        call(db, 'datasets', 'diff', 'first', incompatible, failure='')
    compare = ('datasets', 'diff', 'first', 'second', '--limit', '2')
    delta = parsed(db, *compare)
    assert delta['before'] == snap and delta['after'] == next_snap
    assert delta['counts'] == dict(added=1, removed=1, changed=1, unchanged=1)
    assert delta['changes'] == [dict(id='A.1', change='changed'), dict(id='B', change='removed')]
    token = delta['next_after']
    assert token
    call(db, 'datasets', 'diff', 'second', 'first', '--after', token, failure='')
    backup, restored = root/'dataset-backup', root/'dataset-restore'
    receipt = parsed(db, 'backup', '--into', backup)
    assert parsed(restored, 'restore', '--from', backup) == receipt
    before = file_hashes(restored)
    assert call(restored, 'artifact', 'get', 'first') == original
    assert call(restored, 'artifact', 'get', 'lines') == body
    assert parsed(restored, 'datasets', 'verify', 'lines')['snapshot'] == terms
    tail = parsed(restored, *query, *filters, '--after', cursor)
    assert tail['records'] == [dict(b, links=[])] and tail['next_after'] is None
    final = parsed(restored, *compare, '--after', token)
    assert final['changes'] == [dict(id='D', change='added')] and final['next_after'] is None
    assert final['counts'] == delta['counts']
    with mcp_client(binary, restored, env) as request:
        for tool, args, result in [
            ('list_datasets', dict(limit=2), listed),
            ('search_dataset', dict(snapshot_id='first', text='rEvIeW', kind='control', limit=1, after=cursor), tail),
            ('diff_datasets', dict(before_id='first', after_id='second', limit=2, after=token), final),
        ]:
            reply = request('tools/call', dict(name=tool, arguments=args))
            assert reply['result']['structuredContent'] == result
            reply = request('tools/call', dict(name=tool, arguments=dict(args, data_dir=str(other))))
            assert 'error' in reply or reply['result']['isError']
    assert file_hashes(restored) == before
    (restored/'originals-v1'/snap['sha256']).write_bytes(original.replace(b'logs', b'data'))
    call(restored, 'datasets', 'verify', 'first', failure='')
    call(restored, *query, failure='')
    call(restored, *compare, failure='')


def verify_native_artifacts(binary, root, env, parsed, call):
    directory = root / 'native-originals'
    owner = parsed(directory, 'init')['engagement_id']
    original = bytes(range(256)) * 8193
    digest = hashlib.sha256(original).hexdigest()
    put = ('artifact', 'put', 'capture-1', '--source', 'offline sensor export', '--sha256', digest)
    # Keep the pipe open so killing the process interrupts an actual in-progress copy.
    with subprocess.Popen([binary, '--data-dir', directory, *put], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env) as child:
        try:
            child.stdin.write(original[:262144])
            child.stdin.flush()
            call(directory, 'artifact', 'put', 'other', '--source', 'review', failure='busy')
        finally:
            child.kill()
            child.communicate(timeout=30)
    assert parsed(directory, 'artifact', 'reconcile')['staged']
    call(directory, 'artifact', 'verify', 'capture-1', failure='artifact not found')
    call(directory, *put, body=b'wrong', failure='expected SHA-256')
    assert parsed(directory, 'artifact', 'reconcile')['clean']
    assert parsed(directory, 'doctor')['schema'] == '1' and not (directory / 'originals-v1').exists()
    receipt = parsed(directory, *put, body=original)
    assert receipt.pop('created') and receipt['engagement_id'] == owner
    assert receipt['artifact_id'] == 'capture-1' and receipt['source'] == 'offline sensor export'
    assert receipt['sha256'] == digest and receipt['bytes'] == len(original)
    assert parsed(directory, 'doctor')['schema'] == '2'
    # Hold a reader inside the verified stream by leaving its output pipe full.
    # A writer must be excluded until the OS releases the killed reader's lock.
    before = file_hashes(directory)
    with subprocess.Popen([binary, '--data-dir', directory, 'artifact', 'get', 'capture-1'],
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env) as child:
        with ThreadPoolExecutor(max_workers=1) as pool:
            try:
                assert pool.submit(child.stdout.read, 1).result(timeout=60) == original[:1]
                call(directory, *put, body=original, failure='busy')
                assert child.poll() is None
            finally:
                child.kill()
                child.wait(timeout=30)
    assert file_hashes(directory) == before
    assert parsed(directory, *put, body=original) == dict(receipt, created=False)
    # A prior receipt still requires both the input and the stored bytes.
    assert parsed(directory, *put[:-2], body=original) == dict(receipt, created=False)
    call(directory, *put[:-2], body=original[::-1], failure='different evidence')
    call(directory, *put[:-1], '0' * 64, body=original, failure='expected SHA-256')
    call(directory, 'artifact', 'put', 'alias', '--source', 'new', '--sha256', digest,
         body=original[::-1], failure='expected SHA-256')
    call(directory, 'artifact', 'verify', 'alias', failure='artifact not found')
    assert file_hashes(directory) == before
    call(directory, 'artifact', 'put', 'capture-1', '--source', 'changed', body=original, failure='different evidence')
    file = root / 'original-source.bin'
    file.write_bytes(original)
    second = parsed(directory, 'artifact', 'put', 'separate-acquisition', '--source', 'review copy', '--file', file)
    assert second['created'] and second['sha256'] == digest and second['artifact_id'] != receipt['artifact_id']
    blobs = directory / 'originals-v1'
    assert [p.name for p in blobs.iterdir()] == [digest]
    backup, restored = root / 'native-backup', root / 'native-restore'
    assert parsed(directory, 'backup', '--into', backup)['format'] == 'tinybrain.backup.v3'
    assert parsed(None, 'verify-backup', backup)['engagement_id'] == owner
    assert verify_storage(parsed, backup)['components']['originals'] == dict(files=1, bytes=len(original))
    assert parsed(restored, 'restore', '--from', backup)['format'] == 'tinybrain.backup.v3'
    for notebook in (directory, restored):
        before = file_hashes(notebook)
        assert parsed(notebook, 'artifact', 'verify', 'capture-1') == receipt
        assert call(notebook, 'artifact', 'get', 'separate-acquisition') == original
        report = parsed(notebook, 'artifact', 'reconcile')
        assert report['clean'] and report['verified_blobs'] == 1
        assert file_hashes(notebook) == before
    other = root / 'unrelated-owner'
    parsed(other, 'init')
    call(other, 'artifact', 'verify', 'capture-1', failure='artifact not found')
    # Model the durable blob left by an interruption before the graph commit.
    orphan = hashlib.sha256(b'pending').hexdigest()
    (blobs / orphan).write_bytes(b'pending')
    report = parsed(directory, 'artifact', 'reconcile')
    assert not report['clean'] and report['orphans'] == [orphan]
    call(directory, 'backup', '--into', root / 'orphan-backup', failure='unreferenced native artifact')
    recover = ('artifact', 'put', 'recovered', '--source', 'original submission', '--sha256', orphan)
    before = file_hashes(directory)
    call(directory, *recover, body=b'differs', failure='expected SHA-256')
    assert file_hashes(directory) == before
    file.write_bytes(b'pending')
    assert parsed(directory, *recover, '--file', file)['sha256'] == orphan
    assert parsed(directory, 'artifact', 'reconcile')['clean']
    (blobs / digest).write_bytes(b'changed')
    assert parsed(directory, 'artifact', 'reconcile')['corrupt'] == [digest]
    call(directory, 'artifact', 'get', 'capture-1', failure='integrity mismatch')
    call(directory, *put[:-2], body=original, failure='integrity mismatch')
    assert (blobs / digest).read_bytes() == b'changed'
    call(directory, 'backup', '--into', root / 'damaged-backup', failure='SHA-256 mismatch')
    (blobs / digest).unlink()
    assert parsed(directory, 'artifact', 'reconcile')['missing'] == [digest]
    call(directory, *put, body=original, failure='tinybrain:')
    assert parsed(directory, 'artifact', 'reconcile')['missing'] == [digest]
    assert not (blobs / digest).exists()
    call(directory, 'backup', '--into', root / 'missing-backup', failure='missing native artifact')


def verify_finding_history(root, call, parsed):
    notebook, other = root/'case-review', root/'foreign-case'
    for directory in (notebook, other):
        parsed(directory, 'init')

    def original(directory, key, text):
        return parsed(directory, 'artifact', 'put', key, '--source', 'fixture', body=text.encode())['sha256']

    hashes = {key: original(notebook, key, key) for key in ('initial', 'patch', 'failed', 'new-pass')}
    original(other, 'elsewhere', 'different engagement')
    open_args = ('finding', 'open', 'header', '--author', 'agent', '--role', 'model', '--asset', 'example-report',
                 '--location', 'report.py:20', '--confidence', 'high', '--title', 'Cache policy review', '--evidence')
    call(notebook, *open_args, 'elsewhere', failure='artifact not found')
    opened = parsed(notebook, *open_args, 'initial')
    assert opened['event']['role'] == 'model' and opened['event']['confidence'] == 'high'
    assert opened['event']['evidence_sha256'] == hashes['initial'] and opened['created']
    call(other, 'finding', 'history', 'header', failure='finding not found')

    def decision(action, base, author, *args, failure=None):
        command = ('finding', action, 'header', '--base', str(base), '--author', author, '--note', action, *args)
        if failure:
            call(notebook, *command, failure=failure)
        else:
            return parsed(notebook, *command)

    decision('close', 1, 'reviewer', failure='passing retest')
    decision('remediate', 1, 'developer', '--evidence', 'patch')
    decision('remediate', 1, 'another', '--evidence', 'patch', failure='revision conflict')
    decision('retest', 2, 'developer', '--outcome', 'passed', '--evidence', 'new-pass', failure='differ from remediator')
    decision('retest', 2, 'tester', '--outcome', 'passed', '--evidence', 'initial', failure='distinct acquisition')
    decision('retest', 2, 'tester', '--outcome', 'failed', '--evidence', 'failed')
    decision('close', 3, 'reviewer', failure='passing retest')
    decision('remediate', 3, 'developer', '--evidence', 'patch')
    decision('retest', 4, 'tester', '--outcome', 'passed', '--evidence', 'failed', failure='distinct acquisition')
    passed = decision('retest', 4, 'tester', '--outcome', 'passed', '--evidence', 'new-pass')
    for actor in ('developer', 'tester'):
        decision('close', 5, actor, failure='reviewer must differ')
    decision('close', 5, 'assistant', '--role', 'model', failure='human reviewer')
    passed_blob = notebook/'originals-v1'/hashes['new-pass']
    passed_blob.write_bytes(b'changed')
    decision('close', 5, 'reviewer', failure='integrity mismatch')
    passed_blob.write_bytes(b'new-pass')
    closed = decision('close', 5, 'reviewer')
    assert closed['event']['evidence_sha256'] == passed['event']['evidence_sha256'] == hashes['new-pass']
    assert not parsed(notebook, *open_args, 'initial')['created']
    assert not decision('close', 5, 'reviewer')['created']
    decision('remediate', 6, 'developer', '--evidence', 'patch', failure='open finding or a failed retest')
    history = parsed(notebook, 'finding', 'history', 'header')
    events = history['events']
    assert [e['action'] for e in events] == ['open', 'remediate', 'retest', 'remediate', 'retest', 'close']
    assert [e['revision'] for e in events] == list(range(1, 7))
    assert [e['outcome'] for e in events if e['action'] == 'retest'] == ['failed', 'passed']
    assert parsed(notebook, 'finding', 'history', 'header', '--limit', '2')['next_after'] == 2
    assert parsed(notebook, 'finding', 'history', 'header', '--after', '2')['events'] == events[2:]
    backup, restored = root/'case-backup', root/'case-restored'
    parsed(notebook, 'backup', '--into', backup)
    parsed(restored, 'restore', '--from', backup)
    assert parsed(restored, 'finding', 'history', 'header') == history
    for event in events:
        assert parsed(restored, 'artifact', 'verify', event['evidence_id'])['sha256'] == event['evidence_sha256']


def verify_finding_assessments(binary, root, env, call, parsed):
    # The existing lifecycle fixture has a human closure and a passing retest at revision 5.
    db = root/'case-review'
    history = parsed(db, 'finding', 'history', 'header')
    list_args = ('finding', 'assessments', 'header', '--revision', '5')
    assert parsed(db, *list_args)['latest_sequence'] == 0
    call(db, 'finding', 'assessments', 'header', '--revision', '7', failure='finding revision not found')
    common = ('finding', 'assess', 'header', '--revision', '5', '--author', 'sam', '--role', 'human')
    claim = ('--stance', 'supports', '--confidence', 'medium', '--note', 'Header in captured report')
    call(db, *common, '--base', '0', *claim, '--evidence', 'elsewhere', failure='artifact not found')
    call(db, *common, '--base', '4', *claim, '--evidence', 'new-pass', failure='base is ahead')
    first = parsed(db, *common, '--base', '0', *claim, '--evidence', 'new-pass')
    assert first['created'] and first['assessment']['sequence'] == 1 and first['assessment']['supersedes'] is None
    assert first['assessment']['evidence_sha256'] == history['events'][4]['evidence_sha256']
    args = dict(finding_id='header', revision=5, base=1, author='reader', role='model',
                stance='contradicts', confidence='high', evidence='failed', note='Independent capture differs')

    def tool(req, name, **arguments):
        return req('tools/call', {'name': name, 'arguments': arguments})

    with mcp_client(binary, db, env) as req:
        assert 'append_finding_assessment' not in {t['name'] for t in req('tools/list')['result']['tools']}
        denied = tool(req, 'append_finding_assessment', **args)
        assert 'error' in denied or denied['result']['isError']
        assert tool(req, 'get_finding_history', finding_id='header')['result']['structuredContent'] == history
        for bad in ({'revision': 0}, {'limit': 101}, {'data_dir': str(root/'foreign-case')}):
            reply = tool(req, 'list_finding_assessments', **(dict(finding_id='header', revision=5) | bad))
            assert 'error' in reply or reply['result']['isError']

    with mcp_client(binary, db, env, allow_write=True) as req:
        second = tool(req, 'append_finding_assessment', **args)['result']['structuredContent']
        assert second['created'] and second['assessment']['sequence'] == 2 and second['assessment']['supersedes'] is None
        assert second['assessment']['role'] == 'model' and second['assessment']['stance'] == 'contradicts'
        assert tool(req, 'append_finding_assessment', **(args | {'note': 'different claim'}))['result']['isError']
        assert tool(req, 'append_finding_assessment', **args)['result']['structuredContent'] == dict(second, created=False)
        assert tool(req, 'append_finding_assessment', **(args | {'revision': 6, 'role': 'admin'}))['result']['isError']

    third = parsed(db, *common, '--base', '2', '--stance', 'contradicts', '--confidence', 'low',
                   '--evidence', 'initial', '--note', 'Updated my interpretation after another review')
    assert third['assessment']['supersedes'] == 1 and third['assessment']['sequence'] == 3
    assert parsed(db, *common, '--base', '0', *claim, '--evidence', 'new-pass') == dict(first, created=False)
    page = parsed(db, *list_args, '--limit', '2')
    assert page['assessments'] == [first['assessment'], second['assessment']] and page['next_after'] == 2
    assert parsed(db, *list_args, '--after', '2')['assessments'] == [third['assessment']]
    assert parsed(db, 'finding', 'assessments', 'header', '--revision', '6')['assessments'] == []
    call(root/'foreign-case', *list_args, failure='finding revision not found')
    assert parsed(db, 'finding', 'history', 'header') == history

    blob = db/'originals-v1'/first['assessment']['evidence_sha256']
    original = blob.read_bytes()
    blob.write_bytes(b'damaged')
    call(db, *common, '--base', '3', *claim, '--evidence', 'new-pass', failure='integrity mismatch')
    blob.write_bytes(original)
    expected = parsed(db, *list_args)
    assert expected['latest_sequence'] == 3 and expected['next_after'] is None
    backup, restored = root/'assessment-backup', root/'assessment-restored'
    parsed(db, 'backup', '--into', backup)
    parsed(restored, 'restore', '--from', backup)
    with mcp_client(binary, restored, env) as req:
        assert tool(req, 'list_finding_assessments', finding_id='header', revision=5)['result']['structuredContent'] == expected
    for item in expected['assessments']:
        assert parsed(restored, 'artifact', 'verify', item['evidence'])['sha256'] == item['evidence_sha256']


def verify_subject_links(binary, root, env, call, parsed):
    db, other = root/'linked-findings', root/'unrelated-findings'
    for directory in (db, other):
        parsed(directory, 'init')
    receipt = parsed(db, 'artifact', 'put', 'inventory', '--source', 'build inventory', body=b'Atlas 1.2')
    parsed(other, 'artifact', 'put', 'foreign', '--source', 'other engagement', body=b'Atlas 1.2')
    for key, label in [('zone', 'report export'), ('alpha', 'Atlas reports'), ('beta', 'Atlas reports')]:
        parsed(db, 'finding', 'open', key, '--asset', label, '--author', 'sam', '--title', 'Review '+label,
               '--confidence', 'medium', '--evidence', 'inventory')
    history = parsed(db, 'finding', 'history', 'alpha')
    assert parsed(db, 'finding', 'subjects')['subjects'] == []
    assert parsed(db, 'finding', 'list', '--limit', '2')['next_after'] == 'beta'
    all_findings = parsed(db, 'finding', 'list')
    assert [row['finding_id'] for row in all_findings['findings']] == ['alpha', 'beta', 'zone']
    by_alpha = ('finding', 'links', '--finding-id', 'alpha')
    by_library = ('finding', 'links', '--subject-id', 'lib-12')
    assert parsed(db, *by_alpha)['links'] == []
    call(db, 'finding', 'links', failure='exactly one')
    call(db, *by_alpha, '--subject-id', 'lib-12', failure='exactly one')

    def link(key, subject, version='1.2', evidence='inventory', *options, failure=None):
        args = ['finding', 'link', key, subject, '--author', 'sam', '--basis', 'observed',
                '--evidence', evidence, '--name', 'Atlas', '--kind', 'component', '--version', version, *options]
        if failure:
            return call(db, *args, failure=failure)
        return parsed(db, *args)

    link('missing', 'lib-12', failure='finding not found')
    link('alpha', 'lib-12', evidence='foreign', failure='artifact not found')
    link('alpha', 'lib-12', '1.2', 'inventory', '--state', 'withdrawn', failure='first link must be active')
    assert parsed(db, 'finding', 'subjects')['subjects'] == []
    first = link('alpha', 'lib-12')
    assert first['created'] and first['link']['evidence_sha256'] == receipt['sha256']
    assert first['link']['revision'] == 1 and first['link']['state'] == 'active'
    assert link('alpha', 'lib-12') == dict(first, created=False)
    link('zone', 'lib-12', version='2', failure='different identity')
    link('zone', 'lib-12')
    link('beta', 'lib-20', version='2')
    assert [r['finding_id'] for r in parsed(db, *by_library)['links']] == ['alpha', 'zone']
    assert parsed(db, *by_library, '--limit', '1')['next_after'] == 'alpha'
    assert parsed(db, *by_library, '--after', 'alpha')['links'][0]['finding_id'] == 'zone'
    assert parsed(db, *by_library, '--after', 'zone')['links'] == []
    assert parsed(db, *by_alpha)['links'] == [first['link']]
    asset = ('finding', 'link', 'alpha', 'app', '--kind', 'asset', '--name', 'Atlas',
             '--evidence', 'inventory', '--author', 'analyst', '--basis', 'asserted')
    call(db, *asset, '--version', '1', failure='only to a component')
    parsed(db, *asset)
    assert parsed(db, *by_alpha, '--limit', '1')['next_after'] == 'app'
    assert parsed(db, *by_alpha, '--after', 'app')['links'] == [first['link']]
    catalog = parsed(db, 'finding', 'subjects')
    assert [r['subject_id'] for r in catalog['subjects']] == ['app', 'lib-12', 'lib-20']
    assert parsed(db, 'finding', 'subjects', '--kind', 'asset')['subjects'] == catalog['subjects'][:1]
    assert parsed(db, 'finding', 'subjects', '--kind', 'component', '--limit', '1')['next_after'] == 'lib-12'
    assert parsed(db, 'finding', 'subjects', '--after', 'lib-12')['subjects'] == catalog['subjects'][2:]
    call(other, *by_library, failure='finding or subject not found')
    assert parsed(other, 'finding', 'subjects')['subjects'] == []

    correction = ('--base', '1', '--state', 'withdrawn', '--note', 'Reviewed inventory')
    corrected = link('alpha', 'lib-12', '1.2', 'inventory', *correction)
    assert corrected['link']['revision'] == 2
    assert link('alpha', 'lib-12') == dict(first, created=False)
    link('alpha', 'lib-12', '1.2', 'inventory', '--base', '1', failure='link revision conflict')
    assert [r['finding_id'] for r in parsed(db, *by_library)['links']] == ['zone']
    assert [r['subject_id'] for r in parsed(db, *by_alpha)['links']] == ['app']
    withdrawn = parsed(db, *by_library, '--include-withdrawn')
    assert withdrawn['links'][0] == corrected['link']
    audit = ('finding', 'link-history', 'alpha', 'lib-12')
    timeline = parsed(db, *audit)
    assert timeline['revisions'] == [first['link'], corrected['link']]
    assert parsed(db, *audit, '--limit', '1')['next_after'] == 1
    assert parsed(db, *audit, '--after', '1')['revisions'] == [corrected['link']]
    assert parsed(db, 'finding', 'history', 'alpha') == history
    blob = db/'originals-v1'/receipt['sha256']
    blob.write_bytes(b'changed')
    link('alpha', 'lib-12', '1.2', 'inventory', '--base', '2', failure='integrity mismatch')
    blob.write_bytes(b'Atlas 1.2')
    assert parsed(db, *audit) == timeline
    backup, restored = root/'subject-backup', root/'subject-restored'
    parsed(db, 'backup', '--into', backup)
    parsed(restored, 'restore', '--from', backup)
    assert parsed(restored, *audit) == timeline
    assert parsed(restored, *by_library, '--include-withdrawn') == withdrawn
    with mcp_client(binary, restored, env) as req:
        def invoke(name, **params):
            return req('tools/call', {'name': name, 'arguments': params})
        for name, args, expected in [
            ('list_findings', {}, all_findings), ('list_finding_subjects', {}, catalog),
            ('list_finding_links', dict(subject_id='lib-12', include_withdrawn=True), withdrawn),
            ('list_finding_links', dict(finding_id='alpha'), parsed(db, *by_alpha)),
            ('get_finding_link_history', dict(finding_id='alpha', subject_id='lib-12'), timeline),
        ]:
            assert invoke(name, **args)['result']['structuredContent'] == expected
            for bad in (dict(limit=0), dict(data_dir=str(other))):
                reply = invoke(name, **args, **bad)
                assert 'error' in reply or reply['result']['isError']
        assert invoke('list_finding_subjects', kind='component', after='lib-12')['result']['structuredContent']['subjects'] == catalog['subjects'][2:]


def verify_code_locations(binary, root, env, call, parsed):
    db, other = root/'code-locations', root/'other-locations'
    for directory in (db, other):
        parsed(directory, 'init')
    first = b'// ' + b'x' * (1024 * 1024) + b'\r\n'
    excerpt = 'fn title() {\r\n    print!("café");\r\n}'.encode()
    raw = first + excerpt
    source = parsed(db, 'artifact', 'put', 'src', '--source', 'supplied source', body=raw)
    report = parsed(db, 'artifact', 'put', 'memo', '--source', 'review', body=b'Review\n')
    parsed(other, 'artifact', 'put', 'foreign', '--source', 'other case', body=raw)
    for key in ('a', 'b'):
        parsed(db, 'finding', 'open', key, '--asset', 'report', '--location', 'old:22',
               '--title', 'Rendered title', '--author', 'sam', '--confidence', 'medium', '--evidence', 'memo')
    history = parsed(db, 'finding', 'history', 'a')
    commit = 'a1' * 20
    path = 'src/Display Name.rs'

    def locate(key='title', finding='a', failure=None, **overrides):
        fields = dict(repository_id='atlas', repository_name='Atlas', commit=commit, path=path,
                      symbol='ui::title', source_id='src', start_line=2, end_line=4, author='sam',
                      basis='observed', evidence='memo') | overrides
        args = ['finding', 'locate', finding, key]
        for name, value in fields.items():
            if value is not None:
                args.extend(['--' + name.replace('_', '-'), str(value)])
        if failure:
            return call(db, *args, failure=failure)
        return parsed(db, *args)

    for invalid in ('../file', 'src/./lib', '/abs', 'a//b', 'C:/work', 'a\\b'):
        locate(path=invalid, failure='repository-relative')
    for invalid in ('main', commit[:8], '0'*40, 'G'*64):
        locate(commit=invalid, failure='Git commit ID')
    locate(start_line=0, failure='positive inclusive')
    locate(end_line=1, failure='positive inclusive')
    locate(end_line=5, failure='exceeds source')
    locate(start_line=1, failure='exceeds 1 MiB')
    locate(source_id='memo', start_line=1, end_line=2, failure='exceeds source')
    locate(source_id='foreign', failure='artifact not found')
    locate(evidence='foreign', failure='artifact not found')
    locate(finding='missing', failure='finding not found')
    assert parsed(db, 'finding', 'repositories')['repositories'] == []
    assert parsed(db, 'finding', 'subjects')['subjects'] == []

    event = locate()
    location = event['link']['location']
    assert event['created'] and event['link']['evidence_sha256'] == report['sha256']
    assert location['source_sha256'] == source['sha256'] and location['path'] == path
    assert location['range_sha256'] == hashlib.sha256(excerpt).hexdigest()
    assert (location['byte_offset'], location['byte_length']) == (len(first), len(excerpt))
    assert locate() == dict(event, created=False)
    locate('other', repository_name='Elsewhere', failure='repository ID')
    locate(commit='b'*40, failure='different identity')
    locate(end_line=3, failure='different identity')
    locate(finding='b')
    locate('body', start_line=3, end_line=3, symbol=None)
    locate('next', commit='c'*64)
    locate('fork', repository_id='fork')
    read = ('finding', 'source', 'title')
    call(other, *read, failure='code subject not found')
    snippet = parsed(db, *read)
    assert snippet['location'] == location and base64.b64decode(snippet['content_base64']) == excerpt
    single = parsed(db, 'finding', 'source', 'body')
    assert base64.b64decode(single['content_base64']) == excerpt.splitlines(keepends=True)[1]
    repos = parsed(db, 'finding', 'repositories')
    assert [r['repository_id'] for r in repos['repositories']] == ['atlas', 'fork']
    assert parsed(db, 'finding', 'repositories', '--limit', '1')['next_after'] == 'atlas'
    assert parsed(db, 'finding', 'repositories', '--after', 'atlas')['repositories'] == repos['repositories'][1:]
    filters = ['finding', 'subjects', '--repository-id', 'atlas', '--commit', commit, '--path', path]
    call(db, *filters, '--kind', 'asset', failure='only to code')
    assert parsed(db, *filters, '--limit', '1')['next_after'] == 'body'
    matches = parsed(db, *filters, '--symbol', 'ui::title')
    assert [r['subject_id'] for r in matches['subjects']] == ['title']
    assert parsed(db, *filters, '--after', 'body') == matches
    assert parsed(db, *filters, '--symbol', 'ui::Title')['subjects'] == []
    reverse = ('finding', 'links', '--subject-id', 'title')
    assert [r['finding_id'] for r in parsed(db, *reverse)['links']] == ['a', 'b']
    blob = db/'originals-v1'/source['sha256']
    blob.write_bytes(b'!' + raw[1:])
    call(db, *read, failure='integrity mismatch')
    locate(base=1, state='withdrawn', failure='integrity mismatch')
    blob.write_bytes(raw)
    withdrawn = locate(base=1, state='withdrawn', note='Review correction')
    locate(base=1, state='active', failure='link revision conflict')
    assert locate() == dict(event, created=False)
    by_subject = parsed(db, *reverse)
    assert [r['finding_id'] for r in by_subject['links']] == ['b']
    timeline = parsed(db, 'finding', 'link-history', 'a', 'title')
    assert timeline['revisions'] == [event['link'], withdrawn['link']]
    assert parsed(db, 'finding', 'history', 'a') == history
    backup, restored = root/'code-backup', root/'code-restored'
    parsed(db, 'backup', '--into', backup)
    parsed(restored, 'restore', '--from', backup)
    assert parsed(restored, *read) == snippet
    with mcp_client(binary, restored, env) as req:
        for name, args, expected in [
            ('list_finding_repositories', {}, repos),
            ('list_finding_subjects', dict(kind='code', repository_id='atlas', commit=commit,
                                           path=path, symbol='ui::title', limit=1), matches),
            ('list_finding_links', dict(subject_id='title'), by_subject),
            ('get_finding_link_history', dict(finding_id='a', subject_id='title'), timeline),
            ('read_finding_source', dict(subject_id='title'), snippet),
        ]:
            reply = req('tools/call', {'name': name, 'arguments': args})
            assert reply['result']['structuredContent'] == expected, (name,reply)
            bad = req('tools/call', {'name': name, 'arguments': dict(args, data_dir=str(other))})
            assert 'error' in bad or bad['result']['isError']
        (restored/'originals-v1'/source['sha256']).write_bytes(b'changed')
        bad = req('tools/call', {'name': 'read_finding_source', 'arguments': {'subject_id':'title'}})
        assert bad['result']['isError'] and 'integrity mismatch' in bad['result']['structuredContent']['error']


def verify_templates(binary, root, env, call, parsed):
    db, other = root/'templates', root/'other-templates'
    owner = parsed(db, 'init')['engagement_id']
    parsed(other, 'init')
    artifact = parsed(db, 'artifact', 'put', 'log', '--source', 'Fixture {{author}}', body=b'two times')
    for key, time, basis in [('a','12:00','observed'), ('b','13:00','inferred')]:
        parsed(db, 'timeline', 'record', key, '--at', '2026-03-01T'+time+':00Z', '--author', 'qa',
               '--role', 'software', '--note', 'See {{title}}\nnext', '--basis', basis, '--evidence', 'log')

    def canonical(value):
        return (json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'))+'\n').encode()

    def put(key='brief', base=0):
        return ('template', 'put', key, '--base', str(base), '--author', 'editor',
                '--role', 'human', '--note', 'Revision '+str(base+1))

    def create(key, pin):
        return ('report', 'create', key, '--as-of', '2', '--event', 'b', '--event', 'a',
                '--author', 'reviewer', '--role', 'human', '--title', 'Clock review', '--template', pin)

    def section(scope, heading, text):
        return dict(scope=scope, heading=heading, text=text)

    spec = dict(format='tinybrain.timeline.template.v1', name='QA – brief', sections=[
        section('report','Overview','{{title}} by {{author}} at {{as_of}}\n{{observed}} observed, {{inferred}} inferred'),
        section('event','Events','{{event_id}}@{{revision}} {{basis}} {{note}}'),
        section('comparison','Order','{{left}} {{relation}} {{right}}'),
        section('original','Sources','{{artifact_id}} {{source}} {{sha256}}')])
    portable = canonical(spec)
    digest = hashlib.sha256(portable).hexdigest()
    for invalid, reason in [
        (dict(spec, format='unknown'), 'unsupported template format'),
        (dict(spec, name='{{title}}'), 'name or heading'),
        (dict(spec, sections=[]), '1 to 12'),
        (dict(spec, sections=spec['sections']*4), '1 to 12'),
        (dict(spec, command='example'), 'invalid template JSON'),
        (dict(spec, sections=[dict(spec['sections'][0], extra=True)]), 'invalid template JSON'),
        (dict(spec, sections=[section('report','Overview','{{note}}')]), 'unknown template placeholder'),
        (dict(spec, sections=[section('event','Events','{{event_id')]), 'malformed template placeholder'),
        (dict(spec, sections=[section('original','Sources','{{source}}}')]), 'malformed template placeholder'),
        (dict(spec, sections=[section('comparison','Pairs','{{left + right}}')]), 'unknown template placeholder'),
        (dict(spec, sections=[section('event','Rows','\x1b[2J')]), 'invalid template text'),
    ]:
        call(db, *put(), body=canonical(invalid), failure=reason)
    call(db, *put(), body=b' '*16385, failure='exceeds 16 KiB')
    call(db, *put(), body=b'{"name":"extra",'+portable[1:], failure='invalid template JSON')
    call(db, *put(), '--sha256', '0'*64, body=portable, failure='template digest mismatch')
    call(db, *put(base=1), body=portable, failure='revision conflict')
    assert parsed(db, 'template', 'list')['templates'] == []

    show = ('template', 'show', 'brief', '--revision', '1')
    export = ('template', 'export', 'brief', '--revision', '1')
    history = ('template', 'history', 'brief')
    first = parsed(db, *put(), body=json.dumps(spec, indent=2).encode())
    assert first['created'] and first['template']['sha256'] == digest and first['engagement_id'] == owner
    shown = parsed(db, *show)
    assert shown['template']['definition'] == spec
    assert dict({k:v for k,v in shown['template'].items() if k!='definition'}, name=spec['name']) == first['template']
    assert call(db, *export) == portable
    call(other, *show, failure='template revision not found')
    call(other, *export, failure='template revision not found')
    call(db, *show[:-1], '0', failure='starts at 1')
    call(db, *create('invalid', 'brief'), failure='TEMPLATE_ID@REVISION')
    call(db, *create('invalid', 'brief@0'), failure='starts at 1')
    call(db, *create('invalid', 'brief@2'), failure='template revision not found')
    assert parsed(db, 'report', 'list')['reports'] == []
    report = create('early', 'brief@1')
    old = parsed(db, *report)
    raw = call(db, 'report', 'export', 'early')
    doc = json.loads(raw)
    assert doc['format'] == 'tinybrain.timeline.report.v2'
    assert doc['selection']['template'] == dict(template_id='brief', revision=1)
    assert doc['inputs']['template'] == shown['template']
    assert hashlib.sha256(canonical(doc['inputs'])).hexdigest() == doc['inputs_sha256']
    assert canonical(doc) == raw and hashlib.sha256(raw).hexdigest() == old['sha256']
    text = ('Overview\nClock review by reviewer at 2\n1 observed, 1 inferred\n\n'
            'Events\na@1 observed See {{title}}\\nnext\nb@1 inferred See {{title}}\\nnext\n\n'
            'Order\na before b\n\nSources\nlog Fixture {{author}} '+artifact['sha256']+'\n').encode()
    assert call(db, 'report', 'render', 'early') == text
    assert doc['presentation'] == dict(method='tinybrain.timeline.text.v1',
        sha256=hashlib.sha256(text).hexdigest(), text=text.decode())
    checked = parsed(db, 'report', 'verify', 'early')
    assert checked['template_sha256'] == digest and checked['rendered_sha256'] == doc['presentation']['sha256']
    call(db, 'report', 'verify', 'early', '--stdin', body=raw.replace(b'Overview', b'Summary'), failure='report digest mismatch')

    edit = dict(spec, name='Short', sections=[section('report','Summary','{{event_count}} events by {{author}}')])
    second = parsed(db, *put(base=1), body=canonical(edit))
    assert second['created'] and second['template']['revision'] == 2
    assert parsed(db, *put(), '--sha256', digest, body=portable) == dict(first, created=False)
    assert parsed(db, *put(base=1), body=canonical(edit)) == dict(second, created=False)
    call(db, *put(), body=canonical(edit), failure='revision conflict')
    call(db, *put(base=1), body=portable, failure='revision conflict')
    call(db, *create('early', 'brief@2'), failure='report ID conflict')
    assert parsed(db, *report) == dict(old, created=False)
    assert parsed(db, *show) == shown
    assert call(db, *export) == portable
    changes = parsed(db, *history)
    assert changes['latest_revision'] == 2 and changes['revisions'] == [first['template'], second['template']]
    assert parsed(db, *history, '--limit', '1')['next_after'] == 1
    assert parsed(db, *history, '--after', '1')['revisions'] == [second['template']]
    parsed(db, *create('late', 'brief@2'))
    assert call(db, 'report', 'render', 'late') == b'Summary\n2 events by reviewer\n'
    assert call(db, 'report', 'render', 'early') == text
    assert call(db, 'report', 'export', 'early') == raw
    # Reimport assigns local IDs and editor metadata. It carries no graph links.
    parsed(other, *put('foreign'), '--sha256', digest, body=portable)
    assert call(other, 'template', 'export', 'foreign', '--revision', '1') == portable
    call(db, *create('bad', 'foreign@1'), failure='template revision not found')
    assert parsed(other, 'report', 'list', '--template-id', 'foreign')['reports'] == []
    parsed(db, *put('copy'), '--sha256', digest, body=portable)
    parsed(db, *create('copy-report', 'copy@1'))
    assert call(db, 'report', 'render', 'copy-report') == text
    plain = create('plain', 'brief@1')[:-2]
    parsed(db, *plain)
    assert parsed(db, 'report', 'export', 'plain')['format'] == 'tinybrain.timeline.report.v1'
    call(db, 'report', 'render', 'plain', failure='no template')
    templates = parsed(db, 'template', 'list')
    assert [t['template_id'] for t in templates['templates']] == ['brief','copy']
    assert templates['templates'][0] == dict(template_id='brief', name='Short',
        latest_revision=2, sha256=second['template']['sha256'])
    assert parsed(db, 'template', 'list', '--limit', '1')['next_after'] == 'brief'
    assert parsed(db, 'template', 'list', '--after', 'brief')['templates'] == templates['templates'][1:]
    reports = parsed(db, 'report', 'list', '--template-id', 'brief')
    assert [r['report_id'] for r in reports['reports']] == ['early','late']
    call(db, 'report', 'list', '--event-id', 'a', '--template-id', 'brief', failure='choose event_id')
    large = dict(spec, sections=[section('report', 'Summary', '{{title}}'*65)])
    parsed(db, *put('large'), body=canonical(large))
    huge = create('too-large', 'large@1')
    call(db, *('x'*2048 if a=='Clock review' else a for a in huge), failure='rendered report exceeds')
    assert parsed(db, 'report', 'list', '--template-id', 'large')['reports'] == []
    fixtures = {}
    for key, expected in [('handoff', b'a  before  b'), ('evidence-register', artifact['sha256'].encode())]:
        filename = 'templates/'+key+'.json'
        content = (Path(__file__).resolve().parents[1]/filename).read_bytes()
        fixtures[filename] = hashlib.sha256(content).hexdigest()
        parsed(db, *put(key), body=content)
        parsed(db, *create(key, key+'@1'))
        original_text = call(db, 'report', 'render', key)
        assert expected in original_text
        definition = json.loads(content)
        definition['sections'][0]['heading'] = 'Updated heading'
        parsed(db, *put(key, 1), body=canonical(definition))
        assert call(db, 'report', 'render', key) == original_text
        exported = call(db, 'template', 'export', key, '--revision', '2')
        assert exported == canonical(definition)
        parsed(db, *put(key+'-copy'), body=exported)
        parsed(db, *create(key+'-copy', key+'-copy@1'))
        assert call(db, 'report', 'render', key+'-copy').startswith(b'Updated heading\n')
    templates = parsed(db, 'template', 'list')
    parsed(db, 'timeline', 'withdraw', 'b', '--base', '1', '--author', 'qa',
           '--role', 'human', '--note', 'Clock update', '--evidence', 'log')
    backup, restored = root/'templates-backup', root/'templates-restored'
    parsed(db, 'backup', '--into', backup)
    parsed(restored, 'restore', '--from', backup)
    assert call(restored, 'report', 'export', 'early') == raw
    assert call(restored, 'report', 'render', 'early') == text
    assert call(restored, *export) == portable
    with mcp_client(binary, restored, env) as req:
        def invoke(name, args):
            return req('tools/call', dict(name=name, arguments=args))
        for name, args, expected in [
            ('list_report_templates', {}, templates),
            ('get_report_template', dict(template_id='brief', revision=1), shown),
            ('get_report_template_history', dict(template_id='brief'), changes),
            ('list_reports', dict(template_id='brief'), reports),
            ('verify_report', dict(report_id='early'), checked),
        ]:
            assert invoke(name, args)['result']['structuredContent'] == expected
            reply = invoke(name, dict(args, data_dir=str(other)))
            assert 'error' in reply or reply['result']['isError']
        assert invoke('get_report', dict(report_id='early'))['result']['structuredContent']['report'] == doc
    original = restored/'originals-v1'/artifact['sha256']
    assert original.read_bytes() == b'two times'
    original.write_bytes(b'damaged')
    for mode in ('render','verify','export'):
        call(restored, 'report', mode, 'early', failure='integrity mismatch')
    assert parsed(restored, 'report', 'show', 'early')['report'] == doc
    return fixtures


def verify_reports(binary, root, env, call, parsed):
    db, other = root/'reports', root/'other-reports'
    owner = parsed(db, 'init')['engagement_id']
    parsed(other, 'init')
    raw = b'fixture payload outside the report'
    sha = hashlib.sha256(raw).hexdigest()
    for target, key in [(db,'log'), (db,'calibration'), (other,'private')]:
        parsed(target, 'artifact', 'put', key, '--source', 'synthetic '+key, body=raw)
    parsed(db, 'finding', 'open', 'delay', '--asset', 'reports', '--title', 'Export',
           '--confidence', 'medium', '--author', 'qa', '--evidence', 'log')

    def record(target, key, start, basis, *args):
        return parsed(target, 'timeline', 'record', key, '--at', start, '--basis', basis, '--author', 'qa',
                      '--role', 'human', '--note', 'Event '+key, *args)['event']

    def canonical(value):
        return (json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'))+'\n').encode()

    start, end = '2026-03-01T13:00:00Z', '2026-03-01T13:30:00Z'
    close = record(db, 'close', end, 'reported', '--evidence', 'log')
    window = record(db, 'window', start, 'observed', '--end', end, '--decision', 'delay@1')
    finish = record(db, 'finish', '2026-03-01T06:10:00-07:00', 'inferred', '--evidence', 'calibration')
    record(other, 'local-only', start, 'observed', '--evidence', 'private')
    parsed(db, 'finding', 'remediate', 'delay', '--base', '1', '--author', 'ops',
           '--note', 'Clock update', '--evidence', 'calibration')
    common = ('--title', 'QA "clock" – example', '--author', 'reviewer', '--role', 'human')
    selection = ('--event', 'finish', '--event', 'close', '--event', 'window')
    create = ('report', 'create', 'review', '--as-of', '3', *common)
    verify = ('report', 'verify', 'review')
    show = ('report', 'show', 'review')
    export = ('report', 'export', 'review')
    for args, reason in [
        (selection[:2], 'select 2 to 16'),
        (selection[:2]*2, 'duplicate report event'),
        ((*selection, '--event', 'local-only'), 'must be active'),
        ((*selection, '--event', '../bad'), 'ID must be'),
        (tuple(a for i in range(17) for a in ('--event',str(i))), 'select 2 to 16'),
    ]:
        call(db, *create, *args, failure=reason)
    for seq, reason in [('0','positive timeline sequence'), ('1','must be active'), ('4','future')]:
        call(db, *create[:4], seq, *common, *selection, failure=reason)
    assert parsed(db, 'report', 'list')['reports'] == []
    receipt = parsed(db, *create, *selection)
    assert receipt['created'] and receipt['engagement_id'] == owner and receipt['as_of'] == 3
    saved = parsed(db, *show)
    doc = saved['report']
    data = call(db, *export)
    assert data == canonical(doc) and raw not in data
    assert hashlib.sha256(data).hexdigest() == receipt['sha256'] == saved['sha256']
    assert len(data) == receipt['bytes'] == saved['bytes']
    assert doc['method'] == 'tinybrain.timeline.pairs.v1' and doc['engagement_id'] == owner
    assert doc['selection'] == dict(report_id='review', title=common[1], author='reviewer',
                                    role='human', as_of=3, event_ids=['close','finish','window'])
    inputs = doc['inputs']
    assert doc['inputs_sha256'] == hashlib.sha256(canonical(inputs)).hexdigest()
    assert inputs['events'] == [window, finish, close]
    # The same file can be acquired twice. Distinct provenance must survive.
    assert [(r['artifact_id'], r['source'], r['sha256']) for r in inputs['originals']] == [
        (k,'synthetic '+k,sha) for k in ('calibration','log')]
    assert doc['analysis'] == dict(basis_counts=dict(observed=1, reported=1, inferred=1),
        comparisons=[dict(left='window', right='finish', relation='contains'),
                     dict(left='window', right='close', relation='before'),
                     dict(left='finish', right='close', relation='before')])
    checked = parsed(db, *verify, '--sha256', receipt['sha256'])
    assert checked['matched_external_digest'] and checked['verified_events'] == 3 and checked['verified_originals'] == 2
    assert not parsed(db, *verify)['matched_external_digest']
    assert parsed(db, *verify, '--stdin', body=data) == checked
    for changed in [data.rstrip(), data+b'\n', b'', data.replace(b'contains', b'overlaps')]:
        call(db, *verify, '--stdin', body=changed, failure='report digest mismatch')
    call(db, *verify, '--stdin', body=b'x'*(1024*1024+1), failure='exceeds 1 MiB')
    call(db, *verify, '--sha256', 'xyz', failure='invalid report SHA-256')
    call(db, *verify, '--stdin', '--sha256', receipt['sha256'], failure='cannot be used with')
    for args in [show, export, verify]:
        call(other, *args, failure='report not found')
    assert parsed(other, 'report', 'list', '--event-id', 'finish')['reports'] == []
    edited = record(db, 'finish', end, 'reported', '--base', '1', '--evidence', 'log')
    parsed(db, 'timeline', 'withdraw', 'window', '--base', '1', '--role', 'human',
           '--author', 'qa', '--note', 'Old schedule', '--evidence', 'log')
    record(db, 'late', start, 'observed', '--evidence', 'calibration')
    assert parsed(db, *create, *selection[2:], *selection[:2]) == dict(receipt, created=False)
    call(db, *create, *selection[:4], failure='report ID conflict')
    call(db, *create[:5], '--title', 'Revision', *common[2:], *selection, failure='report ID conflict')
    call(db, 'report', 'create', 'bad', '--as-of', '6', *common, *selection, failure='must be active')
    parsed(db, 'report', 'create', 'alpha', '--as-of', '6', *common, *selection[:4])
    new = parsed(db, 'report', 'show', 'alpha')['report']
    assert new['inputs']['events'] == [close, edited]
    assert new['analysis']['comparisons'] == [dict(left='close', right='finish', relation='same_interval')]
    assert call(db, *export) == data and parsed(db, *show) == saved
    assert parsed(db, *verify, '--stdin', body=data) == checked
    catalog = parsed(db, 'report', 'list')
    assert [r['report_id'] for r in catalog['reports']] == ['alpha','review']
    assert catalog['reports'][1]['sha256'] == receipt['sha256']
    assert parsed(db, 'report', 'list', '--event-id', 'window')['reports'] == catalog['reports'][1:]
    reverse = ('report', 'list', '--event-id', 'finish')
    assert parsed(db, *reverse) == catalog
    assert parsed(db, *reverse, '--limit', '1')['next_after'] == 'alpha'
    assert parsed(db, *reverse, '--after', 'alpha')['reports'] == catalog['reports'][1:]
    backup, restored = root/'reports-backup', root/'reports-restored'
    parsed(db, 'backup', '--into', backup)
    parsed(restored, 'restore', '--from', backup)
    assert call(restored, *export) == data
    with mcp_client(binary, restored, env) as req:
        def invoke(name, args):
            return req('tools/call', dict(name=name, arguments=args))

        def denied(reply):
            assert 'error' in reply or reply['result']['isError'], reply

        tools = {t['name']:t for t in req('tools/list')['result']['tools']}
        assert 'stdin' not in tools['verify_report']['inputSchema']['properties']
        for name, args, expected in [
            ('list_reports', dict(event_id='finish'), catalog),
            ('get_report', dict(report_id='review'), saved),
            ('verify_report', dict(report_id='review', sha256=receipt['sha256']), checked),
        ]:
            assert invoke(name, args)['result']['structuredContent'] == expected
            denied(invoke(name, dict(args, data_dir=str(other))))
        denied(invoke('verify_report', dict(report_id='review', stdin=True)))
        denied(invoke('verify_report', dict(report_id='review', sha256='0'*64)))
        denied(invoke('list_reports', dict(limit=101)))
        (restored/'originals-v1'/sha).write_bytes(b'damaged')
        denied(invoke('verify_report', dict(report_id='review')))
        assert invoke('get_report', dict(report_id='review'))['result']['structuredContent'] == saved
    for args in [verify, export, (*create,*selection), ('report','create','extra',*create[3:],*selection)]:
        call(restored, *args, failure='integrity mismatch')
    assert parsed(restored, 'report', 'list') == catalog
    assert parsed(restored, *show) == saved


def verify_timeline(binary, root, env, call, parsed):
    db, other = root/'chronology', root/'other-chronology'
    owner = parsed(db, 'init')['engagement_id']
    parsed(other, 'init')
    for key, target in [('log', db), ('clock', db), ('foreign', other)]:
        parsed(target, 'artifact', 'put', key, '--source', 'synthetic QA', body=key.encode())
    digest = hashlib.sha256(b'log').hexdigest()
    parsed(db, 'finding', 'open', 'batch', '--title', 'Delayed export', '--asset', 'report',
           '--confidence', 'medium', '--author', 'qa', '--evidence', 'log')
    parsed(db, 'finding', 'remediate', 'batch', '--base', '1', '--author', 'ops',
           '--note', 'Adjust clock', '--evidence', 'clock')
    decisions = parsed(db, 'finding', 'history', 'batch')

    def timeline(*args):
        return parsed(db, 'timeline', *args)

    def ids(page):
        return [row['event_id'] for row in page['events']]

    def record(key, at, *extra):
        return ('record', key, '--author', 'qa', '--role', 'software', '--note', 'Export fixture',
                '--basis', 'observed', '--at', at, *extra)

    start, mid, end = '2026-02-01T00:00:00Z', '2026-02-01T00:00:01Z', '2026-02-01T00:00:02Z'
    point = record('export', '2026-01-31T17:00:01-07:00', '--decision', 'batch@1')
    source = ('--evidence', 'clock')
    for args, reason in [
        (record('bad', start, '--evidence', 'foreign'), 'artifact not found'),
        (record('bad', start, '--decision', 'batch@3'), 'finding revision not found'),
        (record('bad', start, '--decision', 'batch@0'), 'starts at 1'),
        ((*point, *source), 'cannot be used with'),
        (record('bad', start, '--end', start, *source), 'end must follow'),
        (record('bad', end, '--end', start, *source), 'end must follow'),
        (('list', '--from', mid, '--until', start), 'until must follow'),
        (('list', '--limit', '101'), 'limit must be'),
        (('list', '--as-of', '1'), 'future'),
        (('list', '--after', 'garbage'), 'cursor'),
        (('verify', 'export', '--revision', '0'), 'starts at 1'),
    ]:
        call(db, 'timeline', *args, failure=reason)
    for invalid in [start[:-1], '2026-02-30T13:00:00Z', start[:-1]+'-00:00',
                    start[:-1]+'.0001Z', '2016-12-31T23:59:60Z', '2026-02-01 00:00:00Z']:
        call(db, 'timeline', *record('bad', invalid, *source), failure='RFC 3339')
    assert timeline('list')['as_of'] == 0
    first = timeline(*point)
    event = first['event']
    assert first['created'] and first['engagement_id'] == owner
    assert event['sequence'] == event['revision'] == 1 and event['recorded_unix_ms'] > 0
    assert event['evidence_id'] == 'log' and event['evidence_sha256'] == digest
    assert event['decision'] == dict(finding_id='batch', revision=1)
    assert event['occurrence'] == dict(at=point[11], end=None, basis='observed')
    timeline(*record('batch', start, '--end', end, *source))
    timeline(*record('copy', mid, *source))
    timeline(*record('finish', end, *source))
    history = ('history', 'export')
    verify = ('verify', 'export', '--revision', '1')
    checked = timeline(*verify)
    assert checked['evidence_sha256'] == digest and checked['decision'] == event['decision']
    assert timeline('list', '--as-of', '0')['events'] == []
    assert timeline('list', '--finding-id', 'batch')['events'] == [event]
    assert ids(timeline('list', '--from', mid, '--until', end)) == ['batch', 'copy', 'export']
    assert ids(timeline('list', '--from', end)) == ['finish']
    assert ids(timeline('list', '--until', mid)) == ['batch']
    for a, b, relation in [('export','copy','same_interval'), ('batch','export','contains'),
                           ('export','batch','during'), ('batch','finish','before'), ('finish','batch','after')]:
        assert timeline('compare', a, b)['relation'] == relation
    original = timeline('list')
    assert ids(original) == ['batch', 'copy', 'export', 'finish'] and original['as_of'] == 4
    page = timeline('list', '--limit', '2')
    assert page['events'] == original['events'][:2]
    cursor = page['next_after']
    for suffix in [('--as-of', '3'), ('--finding-id', 'batch'), ('--from', start)]:
        call(db, 'timeline', 'list', '--after', cursor, *suffix, failure='cursor')
    call(other, 'timeline', 'list', '--after', cursor, failure='cursor')
    call(other, 'timeline', *history, failure='event not found')
    call(other, 'timeline', *verify, failure='revision not found')
    call(other, 'timeline', *point, failure='finding revision not found')
    timeline(*record('late', '1969-12-31T23:59:59.999Z', *source))
    correction = ('record', 'export', '--base', '1', '--at', mid, '--end', '2026-02-01T00:00:02.001Z',
                  '--basis', 'inferred', '--decision', 'batch@2', '--author', 'analyst', '--role', 'model',
                  '--note', 'Clock correction')
    edited = timeline(*correction)['event']
    assert edited['sequence'] == 6 and edited['revision'] == 2 and edited['evidence_id'] == 'clock'
    assert edited['role'] == 'model' and edited['occurrence']['basis'] == 'inferred'
    assert timeline('compare', 'batch', 'export')['relation'] == 'overlaps'
    assert timeline('list', '--finding-id', 'batch')['events'] == [edited]
    withdraw = ('withdraw', 'export', '--base', '2', '--author', 'qa', '--role', 'human',
                '--note', 'Duplicate', *source)
    removed = timeline(*withdraw)
    assert removed['event']['occurrence'] is None
    assert timeline(*withdraw) == dict(removed, created=False)
    assert timeline(*point) == dict(first, created=False)
    call(db, 'timeline', *withdraw[:3], '3', *withdraw[4:], failure='already withdrawn')
    call(db, 'timeline', *correction[:-1], 'Other', failure='revision conflict')
    call(db, 'timeline', *point, '--base', '4', failure='revision conflict')
    call(db, 'timeline', 'compare', 'batch', 'export', failure='active event')
    comparison = timeline('compare', 'batch', 'export', '--as-of', '4')
    assert comparison['relation'] == 'contains' and comparison['right'] == event
    assert timeline('list', '--as-of', '4') == original
    rest = timeline('list', '--after', cursor)
    assert rest['events'] == original['events'][2:] and rest['as_of'] == 4 and rest['next_after'] is None
    current = timeline('list')
    assert ids(current) == ['late', 'batch', 'copy', 'finish'] and current['as_of'] == 7
    assert timeline('list', '--finding-id', 'batch')['events'] == []
    edits = timeline(*history)
    assert edits['revisions'] == [event, edited, removed['event']] and edits['latest_revision'] == 3
    assert timeline(*history, '--limit', '2')['next_after'] == 2
    assert timeline(*history, '--after', '2')['revisions'] == [removed['event']]
    assert timeline(*verify) == checked
    assert parsed(db, 'finding', 'history', 'batch') == decisions
    backup, restored = root/'chronology-backup', root/'chronology-restored'
    parsed(db, 'backup', '--into', backup)
    parsed(restored, 'restore', '--from', backup)
    assert parsed(restored, 'timeline', 'list') == current
    with mcp_client(binary, restored, env) as req:
        def invoke(name, args):
            return req('tools/call', dict(name=name, arguments=args))

        def denied(reply):
            assert 'error' in reply or reply['result']['isError'], reply

        for name, args, expected in [
            ('list_timeline_events', dict(after=cursor), rest),
            ('list_timeline_events', dict(as_of=4), original),
            ('get_timeline_event_history', dict(event_id='export'), edits),
            ('compare_timeline_events', dict(left='batch', right='export', as_of=4), comparison),
            ('verify_timeline_event', dict(event_id='export', revision=1), checked),
        ]:
            assert invoke(name, args)['result']['structuredContent'] == expected
            denied(invoke(name, dict(args, data_dir=str(other))))
        denied(invoke('list_timeline_events', dict(limit=0)))
        denied(invoke('compare_timeline_events', dict(left='batch', right='export')))
        (restored/'originals-v1'/digest).write_bytes(b'broken')
        denied(invoke('verify_timeline_event', dict(event_id='export', revision=1)))
    call(restored, 'timeline', *verify, failure='integrity mismatch')
    call(restored, 'timeline', *point, failure='integrity mismatch')
    call(restored, 'timeline', *point, '--base', '3', failure='integrity mismatch')
    assert parsed(restored, 'timeline', *history) == edits
    revived = timeline(*point, '--base', '3')['event']
    assert revived['revision'] == 4 and revived['sequence'] == 8
    assert timeline('list', '--as-of', '7') == current
    assert timeline('list', '--finding-id', 'batch')['events'] == [revived]


def verify_hypotheses(binary, root, env, call, parsed):
    db, other = root/'claims', root/'other-claims'
    owner = parsed(db, 'init')['engagement_id']
    parsed(other, 'init')
    digests = {}
    for key, target in [('report', db), ('export', db), ('build', db), ('foreign', other)]:
        receipt = parsed(target, 'artifact', 'put', key, '--source', 'synthetic QA', body=key.encode())
        digests[key] = receipt['sha256']
        if key != 'build':
            parsed(target, 'finding', 'open', key, '--title', key, '--asset', key, '--author', 'qa',
                   '--confidence', 'high', '--evidence', key)
    claim = 'Both outputs came from the same build.'
    proposal = ('hypothesis', 'propose', 'shared', '--claim', claim, '--author', 'reviewer',
                '--role', 'model', '--stance', 'uncertain', '--confidence', 'low', '--note', 'Matching titles')
    refs = ('--supports', 'report@1', '--supports', 'export@1')
    history = ('hypothesis', 'history', 'shared')
    verify = ('hypothesis', 'verify', 'shared', '--sequence', '1')
    call(db, *proposal, failure='cite 1 to 16')
    call(db, *proposal, '--supports', 'report', failure='FINDING_ID@REVISION')
    call(db, *proposal, '--supports', 'report@0', failure='starts at 1')
    call(db, *proposal, *refs, '--contradicts', 'report@1', failure='only once')
    call(db, *proposal, *refs, '--contradicts', 'foreign@1', failure='finding revision not found')
    call(db, *proposal, *refs, '--contradicts', 'report@2', failure='finding revision not found')
    call(db, *proposal, *('--supports', 'report@1')*17, failure='cite 1 to 16')
    assert parsed(db, 'hypothesis', 'list')['hypotheses'] == []
    first = parsed(db, *proposal, *refs)
    assert first['created'] and first['claim'] == claim and first['engagement_id'] == owner
    review = first['review']
    assert review['sequence'] == 1 and review['role'] == 'model' and review['stance'] == 'uncertain'
    assert review['supersedes'] is None and review['citations'] == [
        dict(finding_id=k, revision=1, direction='supports', evidence_id=k, evidence_sha256=digests[k])
        for k in ('export', 'report')]
    call(other, *history, failure='hypothesis not found')
    call(other, *verify, failure='review not found')
    assert parsed(other, 'hypothesis', 'list', '--finding-id', 'report')['hypotheses'] == []
    parsed(db, 'finding', 'remediate', 'report', '--base', '1', '--author', 'dev',
           '--note', 'Rebuild', '--evidence', 'build')
    decisions = parsed(db, 'finding', 'history', 'report')
    assert parsed(db, *proposal, *refs[2:], *refs[:2]) == dict(first, created=False)
    call(db, *proposal, '--contradicts', 'report@2', failure='sequence conflict')
    call(db, *(arg if arg != claim else 'Another claim' for arg in proposal), *refs, failure='claim conflict')
    checked = parsed(db, *verify)
    assert checked['verified_citations'] == review['citations'] and checked['verified_originals'] == 2
    update = dict(hypothesis_id='shared', base=1, role='human', author='reviewer',
                  stance='contradicts', confidence='high', note='The build labels differ',
                  supports=[dict(finding_id='report', revision=1)],
                  contradicts=[dict(finding_id='report', revision=2), dict(finding_id='export', revision=1)])

    def invoke(req, name, **args):
        return req('tools/call', {'name':name, 'arguments':args})

    def denied(reply):
        assert 'error' in reply or reply['result']['isError'], reply

    with mcp_client(binary, db, env) as req:
        assert 'append_hypothesis_review' not in {t['name'] for t in req('tools/list')['result']['tools']}
        denied(invoke(req, 'append_hypothesis_review', **update))
    with mcp_client(binary, db, env, allow_write=True) as req:
        for invalid in [dict(base=0), dict(base=2), dict(role='admin'), dict(claim='changed'),
                        dict(hypothesis_id='absent'), dict(data_dir=str(other)), dict(supports=[], contradicts=[]),
                        dict(contradicts=update['supports']), dict(supports=[dict(finding_id='report',revision=0)]),
                        dict(supports=[dict(finding_id='report',revision=1,evidence_id='foreign')])]:
            denied(invoke(req, 'append_hypothesis_review', **(update | invalid)))
        response = invoke(req, 'append_hypothesis_review', **update)
        assert not response['result'].get('isError'), response
        second = response['result']['structuredContent']
        assert second['created'] and second['review']['sequence'] == 2
        assert second['review']['supersedes'] is None
        assert [(c['direction'],c['evidence_id']) for c in second['review']['citations']] == [
            ('supports','report'), ('contradicts','export'), ('contradicts','build')]
        assert invoke(req, 'append_hypothesis_review', **update)['result']['structuredContent'] == dict(second, created=False)
        denied(invoke(req, 'append_hypothesis_review', **(update | dict(confidence='low'))))

    revise = ('hypothesis', 'review', 'shared', '--base', '2', '--author', 'reviewer', '--role', 'model',
              '--stance', 'contradicts', '--confidence', 'medium', '--note', 'Read the build record',
              '--contradicts', 'report@2')
    third = parsed(db, *revise)['review']
    assert third['supersedes'] == 1
    assert parsed(db, *history, '--limit', '2')['next_after'] == 2
    assert parsed(db, *history, '--after', '2')['reviews'] == [third]
    assert parsed(db, *history, '--after', '3')['reviews'] == []
    timeline = parsed(db, *history)
    assert timeline['reviews'] == [review, second['review'], third] and timeline['latest_sequence'] == 3
    assert parsed(db, 'finding', 'history', 'report') == decisions
    for key, ref in [('alpha','report@1'), ('beta','export@1')]:
        parsed(db, 'hypothesis', 'propose', key, '--claim', key, *proposal[5:], '--supports', ref)
    reverse = ('hypothesis', 'list', '--finding-id', 'report')
    catalog = parsed(db, *reverse)
    assert [h['hypothesis_id'] for h in catalog['hypotheses']] == ['alpha','shared']
    assert catalog['hypotheses'][1]['sequence'] == 3
    assert parsed(db, *reverse, '--limit', '1')['next_after'] == 'alpha'
    assert parsed(db, *reverse, '--after', 'alpha')['hypotheses'] == catalog['hypotheses'][1:]
    backup, restored = root/'claim-backup', root/'claim-restored'
    parsed(db, 'backup', '--into', backup)
    parsed(restored, 'restore', '--from', backup)
    assert parsed(restored, *history) == timeline
    with mcp_client(binary, restored, env) as req:
        for name, args, expected in [
            ('list_hypotheses', dict(finding_id='report'), catalog),
            ('get_hypothesis_history', dict(hypothesis_id='shared'), timeline),
            ('verify_hypothesis_review', dict(hypothesis_id='shared', sequence=1), checked),
        ]:
            assert invoke(req, name, **args)['result']['structuredContent'] == expected
            denied(invoke(req, name, **args, data_dir=str(other)))
        denied(invoke(req, 'verify_hypothesis_review', hypothesis_id='shared', sequence=4))
        (restored/'originals-v1'/digests['report']).write_bytes(b'broken')
        denied(invoke(req, 'verify_hypothesis_review', hypothesis_id='shared', sequence=1))
    call(restored, *verify, failure='integrity mismatch')
    call(restored, *proposal, *refs, failure='integrity mismatch')
    call(restored, *revise[:4], '3', *revise[5:], '--supports', 'report@1', failure='integrity mismatch')
    assert parsed(restored, *history) == timeline


def verify_storage(parsed, backup):
    plain = parsed(None, 'verify-backup', backup)
    measured = parsed(None, 'verify-backup', backup, '--storage')
    storage = measured.pop('storage')
    assert measured == plain
    payload = backup / 'payload'
    components = {}
    for path in payload.rglob('*'):
        if not path.is_file():
            continue
        first, second, *_ = path.relative_to(payload).parts
        if first == 'engagement':
            group = second if second in {'compacted', 'compactions', 'manifest', 'wal', 'fts'} else 'other_engine'
        else:
            group = {'originals-v1': 'originals', 'artifacts': 'imported_artifacts'}[first]
        component = components.setdefault(group, dict(files=0, bytes=0))
        component['files'] += 1
        component['bytes'] += path.stat().st_size
    count = sum(c['files'] for c in components.values())
    size = sum(c['bytes'] for c in components.values())
    manifest = (backup / 'manifest.json').stat().st_size
    assert count == plain['files']
    assert storage == dict(components=components, payload_bytes=size, manifest_bytes=manifest,
                           total_bytes=size + manifest, remaining_files=50000 - count,
                           remaining_manifest_bytes=16*1024*1024 - manifest)
    return storage


def manifests(directory):
    return {p.name for p in (directory / 'engagement' / 'manifest').glob('*.manifest')}


def verify_batch_reads(binary, path, env, owner, items, expected, call, parsed):
    # Read the exact 1 MiB fixture in reverse order, including empty and binary originals.
    keys = [entry['id'] for entry in reversed(items)]
    get = ('observation', 'get-batch')
    before = manifests(path)
    original = file_hashes(path)
    bundle = parsed(path, *get, *keys)
    created = len(manifests(path) - before)
    assert before and created == 0 and file_hashes(path) == original
    assert set(bundle) == {'engagement_id', 'observations'} and bundle['engagement_id'] == owner
    for row, item, receipt in zip(bundle['observations'], reversed(items), reversed(expected), strict=True):
        fields = {k: v for k, v in receipt.items() if k != 'created'}
        assert type(row['ingested_unix_ms']) is int and row['ingested_unix_ms'] > 0
        assert row == dict(fields, ingested_unix_ms=row['ingested_unix_ms'], content_base64=item['content_base64'])

    for invalid, message in [([keys[0], 'missing'], 'observation not found'),
                             ([keys[1], keys[1]], 'duplicate observation ID'),
                             ([keys[0], 'bad id'], 'ID must be')]:
        call(path, *get, *invalid, failure=message)
    with mcp_client(binary, path, env) as req:
        tool = next(t for t in req('tools/list')['result']['tools'] if t['name'] == 'read_artifacts')
        assert tool['annotations']['readOnlyHint']
        schema = tool['inputSchema']
        assert schema['required'] == ['ids'] and schema['additionalProperties'] is False
        assert schema['properties']['ids']['minItems'] == 1 and schema['properties']['ids']['maxItems'] == 32

        def fetch(ids, **extra):
            return req('tools/call', dict(name='read_artifacts', arguments=dict(ids=ids, **extra)))

        reply = fetch(keys)['result']
        assert reply['structuredContent'] == bundle
        assert file_hashes(path) == original
        for invalid in ([], keys + ['extra'], [keys[0], 'missing'], ['bad id'], [keys[0], keys[0]]):
            denied = fetch(invalid)
            assert 'error' in denied or denied['result']['isError']
            assert 'content_base64' not in json.dumps(denied)
        denied = fetch(keys, data_dir=str(path))
        assert 'error' in denied or denied['result']['isError']
        assert file_hashes(path) == original
        # A different process can write between calls. The same MCP client must see the new ID.
        parsed(path, 'observation', 'put', 'extra', '--source', 'new', body=b'x')
        updated = file_hashes(path)
        assert updated != original
        assert fetch(['extra'])['result']['structuredContent']['observations'][0]['content_base64'] == 'eA=='
        overflow = [key for key in keys if key != 'batch-30'] + ['extra']
        call(path, *get, *overflow, failure='batch exceeds 1 MiB')
        denied = fetch(overflow)['result']
        assert denied['isError'] and 'batch exceeds 1 MiB' in denied['structuredContent']['error']
        assert 'content_base64' not in json.dumps(denied)
        assert fetch(keys)['result']['structuredContent'] == bundle
    assert file_hashes(path) == updated
    return created


def verify_observation_batches(binary, root, env, call, parsed):
    live, backup, restored = (root / name for name in ('batch', 'batch-backup', 'batch-restored'))
    owner = parsed(live, 'init')['engagement_id']
    put = ('observation', 'put-batch')

    def document(items):
        return json.dumps(dict(observations=items)).encode()

    def item(index, body):
        return dict(id=f'batch-{index}', source=f'Log {index}', content_base64=base64.b64encode(body).decode())

    bodies = [f'batchquartz{i:03}\n'.encode() for i in range(30)] + [b'']
    bodies.append(b'\xff' * (1024 * 1024 - sum(map(len, bodies))))
    items = [item(i, body) for i, body in enumerate(bodies)]
    expected = [dict(engagement_id=owner, observation_id=entry['id'], source=entry['source'],
                     bytes=len(body), sha256=hashlib.sha256(body).hexdigest(), created=True)
                for entry, body in zip(items, bodies, strict=True)]
    first, second = items[:2]
    for invalid, error in [
        ([], '1 to 32'), ([first] * 33, '1 to 32'), ([first, first], 'duplicate observation ID'),
        ([first, dict(second, source=' ')], 'source must contain'),
        ([first, dict(second, id='not valid')], 'ID must be'),
        ([first, dict(second, content_base64='?')], 'invalid base64'),
        ([first, dict(second, data_dir='other')], 'unknown field'),
        ([*items[:-2], item(30, b'x'), items[-1]], 'batch exceeds 1 MiB'),
    ]:
        call(live, *put, body=document(invalid), failure=error)
    call(live, *put, body=document([first]) + b' ' * (2 * 1024 * 1024), failure='JSON exceeds 2 MiB')
    call(live, *put, body=document([first]) + b'{}', failure='trailing characters')
    assert parsed(live, 'doctor')['counts'] == dict(observations=0, artifacts=0)

    # Seed an existing ID in the middle of the next request. A late conflict
    # must not commit any preceding items, including when only the source differs.
    assert parsed(live, *put, body=document([second])) == dict(engagement_id=owner, observations=[expected[1]])
    expected[1]['created'] = False
    call(live, *put, body=document([first, item(1, b'changed')]), failure='different evidence or source')
    # A bad operator setting must not silently fall back to another encoding.
    invalid = subprocess.run([binary, '--data-dir', live, *put], input=document([first]),
                             env=dict(env, TINYBRAIN_SST_COMPRESSION='invalid'), capture_output=True, timeout=45)
    assert invalid.returncode != 0 and not invalid.stdout and b'TINYBRAIN_SST_COMPRESSION' in invalid.stderr
    # Exercise the default, even when the parent shell set an override.
    assert 'TINYBRAIN_SST_COMPRESSION' not in env
    with mcp_client(binary, live, env, allow_write=True, kill_after_calls=True) as request:
        tool = next(t for t in request('tools/list')['result']['tools'] if t['name'] == 'store_observations')
        assert tool['annotations']['idempotentHint'] and not tool['annotations']['readOnlyHint']
        schema = tool['inputSchema']['properties']['observations']
        assert schema['minItems'] == 1 and schema['maxItems'] == 32

        def store(entries, **extra):
            return request('tools/call', dict(name='store_observations', arguments=dict(observations=entries, **extra)))

        invalid = store([first], data_dir=str(restored))
        assert 'error' in invalid or invalid['result']['isError']
        conflict = store([first, dict(second, source='another')])['result']
        assert conflict['isError'] and 'different evidence or source' in conflict['structuredContent']['error']
        assert parsed(live, 'doctor')['counts'] == dict(observations=1, artifacts=1)
        reply = store(items)['result']
        assert reply['structuredContent'] == dict(engagement_id=owner, observations=expected)

    wal = wal_files(live)
    assert wal
    retry = dict(engagement_id=owner, observations=[dict(row, created=False) for row in expected])
    assert parsed(live, *put, body=document(items)) == retry
    assert wal_files(live) == wal
    before = manifests(live)
    original = file_hashes(live)
    saved = parsed(live, 'backup', '--into', backup)
    backup_growth = len(manifests(live) - before)
    assert before and backup_growth == 0 and file_hashes(live) == original == file_hashes(backup / 'payload')
    assert saved['engagement_id'] == owner and parsed(None, 'verify-backup', backup) == saved
    # Prove compression was applied to the repeated binary fixture by comparing
    # all table and WAL bytes with the original length before base64 encoding.
    groups = verify_storage(parsed, backup)['components']
    table_bytes = sum(groups.get(name, {}).get('bytes', 0) for name in ('compacted', 'wal'))
    assert 0 < table_bytes < len(bodies[-1])
    assert parsed(restored, 'restore', '--from', backup) == saved
    assert file_hashes(restored) == original == file_hashes(backup / 'payload')
    live.rename(root / 'batch-offline')
    assert parsed(restored, 'doctor')['counts'] == dict(observations=len(items), artifacts=len(items))
    assert parsed(restored, *put, body=document(items)) == retry
    assert call(restored, 'observation', 'get', items[-1]['id']) == bodies[-1]
    with mcp_client(binary, restored, env) as request:
        for i, body in enumerate(bodies[:30]):
            result = request('tools/call', dict(name='search_observations', arguments={'query': body.decode().strip()}))
            hits = result['result']['structuredContent']['hits']
            assert [(h['key'], h['source']) for h in hits] == [(items[i]['id'], items[i]['source'])]
    assert file_hashes(restored) == original
    read_growth = verify_batch_reads(binary, restored, env, owner, items, expected, call, parsed)
    return dict(restored_after_kill=len(items), decoded_bytes=sum(map(len, bodies)),
                read_batch_manifests=read_growth, backup_manifests=backup_growth, read_files_unchanged=True,
                late_conflicts_rejected=True, retry_wal_unchanged=True, compressed_table_bytes=table_bytes)


def wal_files(live):
    return {p.name: hashlib.sha256(p.read_bytes()).digest()
            for p in (live / 'engagement' / 'wal').glob('*.sst')}


def verify_acknowledged_writes(binary, root, env, call, parsed):
    live, backup, restored = (root / name for name in ('writer', 'writer-backup', 'writer-restored'))
    owner = parsed(live, 'init')['engagement_id']
    source = 'restart fixture'
    samples, expected = [], {}

    def tool(request, name, **arguments):
        reply = request('tools/call', {'name': name, 'arguments': arguments})['result']
        assert not reply.get('isError'), reply
        return reply['structuredContent']

    # Cross multiple compaction cycles with one short-lived writer per call.
    # Stop the server after its last reply, without a graceful stdin shutdown.
    with mcp_client(binary, live, env, allow_write=True, kill_after_calls=True) as request:
        for i in range(WRITES):
            key, token = f'record-{i}', f'quartz{i:07}'
            body = f'Synthetic log entry {token}\n'.encode()
            payload = base64.b64encode(body).decode()
            digest = hashlib.sha256(body).hexdigest()
            start = time.perf_counter_ns()
            receipt = tool(request, 'store_observation', id=key, source=source, content_base64=payload)
            samples.append(time.perf_counter_ns() - start)
            assert receipt == dict(engagement_id=owner, observation_id=key, source=source,
                                   sha256=digest, bytes=len(body), created=True)
            expected[key] = (token, body, digest)

    # An immutable retry or conflict must leave the whole notebook untouched,
    # including WAL files and reader checkpoint metadata.
    original = file_hashes(live)
    last = next(reversed(expected))
    put = ('observation', 'put', last, '--source', source)
    wal = wal_files(live)
    assert wal
    retry = parsed(live, *put, body=expected[last][1])
    assert retry == dict(receipt, created=False)
    call(live, *put, body=b'conflict', failure='different evidence or source')
    call(live, *put[:-1], 'other', body=expected[last][1], failure='different evidence or source')
    assert wal_files(live) == wal and file_hashes(live) == original

    saved = parsed(live, 'backup', '--into', backup)
    assert saved['engagement_id'] == owner and parsed(None, 'verify-backup', backup) == saved
    # Independently enumerate the payload and check every copied file.
    manifest = json.loads((backup / 'manifest.json').read_bytes())
    payload = backup / 'payload'
    hashes = {p.relative_to(payload).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in payload.rglob('*') if p.is_file()}
    assert len(hashes) == saved['files'] and hashes == manifest['files']
    assert parsed(restored, 'restore', '--from', backup) == saved
    live.rename(root / 'writer-offline')
    state = parsed(restored, 'doctor')
    assert state['engagement_id'] == owner
    assert state['counts'] == dict(observations=WRITES, artifacts=WRITES)

    assert parsed(restored, *put, body=expected[last][1]) == retry
    call(restored, *put, body=b'conflict', failure='different evidence or source')
    with mcp_client(binary, restored, env) as request:
        for key, (token, body, digest) in expected.items():
            artifact = tool(request, 'read_artifact', id=key)
            assert artifact['engagement_id'] == owner and artifact['observation_id'] == key
            assert artifact['source'] == source and artifact['sha256'] == digest
            assert base64.b64decode(artifact['content_base64'], validate=True) == body
            hits = tool(request, 'search_observations', query=token)['hits']
            assert [(hit['key'], hit['source']) for hit in hits] == [(key, source)]
    return dict(restored_after_kill=len(expected), store_ns=samples,
                retry_wal_unchanged=True, backup_files_rehashed=len(hashes))


def run_checks(binary, root, *, traced_imports=False):
    home = root / 'home'
    home.mkdir()
    env = {**os.environ, 'HOME': str(home), 'XDG_CONFIG_HOME': str(home / 'config'),
           'HELIX_TELEMETRY_LEVEL': 'basic'}
    env.pop('DO_NOT_TRACK', None)
    env.pop('TINYBRAIN_SST_COMPRESSION', None)

    def call(path, *command, body=b'', failure=None, timeout=45):
        # Tracing every process can dominate the 1,002-row migration tests.
        # Only the local strace launcher requests additional time for imports.
        if traced_imports and len(command) >= 2 and command[0] == 'migration' and command[1].startswith('import-'):
            timeout = 900
        prefix = [binary, '--data-dir', path] if path is not None else [binary]
        proc = subprocess.run([*prefix, *command], input=body,
                              capture_output=True, env=env, timeout=timeout)
        if failure is not None:
            assert proc.returncode != 0 and not proc.stdout, command
            assert failure in proc.stderr.decode(), (command, proc.stderr)
        else:
            assert proc.returncode == 0, (command, proc.stderr.decode())
        return proc.stdout

    def parsed(path, *command, **options):
        return json.loads(call(path, *command, **options))

    assert call(None, '--version').decode().strip() == f'tinybrain {VERSION}'
    observation_batch = verify_observation_batches(binary, root, env, call, parsed)
    writer_restart = verify_acknowledged_writes(binary, root, env, call, parsed)
    template_digests = verify_templates(binary, root, env, call, parsed)
    verify_reports(binary, root, env, call, parsed)
    verify_timeline(binary, root, env, call, parsed)
    verify_hypotheses(binary, root, env, call, parsed)
    verify_code_locations(binary, root, env, call, parsed)
    verify_subject_links(binary, root, env, call, parsed)
    kev_digest = verify_kev(binary, root, env, call, parsed)
    verify_datasets(binary, root, env, call, parsed)
    verify_feeds(binary, root, env, call, parsed)
    verify_native_artifacts(binary, root, env, parsed, call)
    verify_finding_history(root, call, parsed)
    verify_finding_assessments(binary, root, env, call, parsed)
    verify_migration_inventory(root, call, parsed)
    verify_pocketbase_inventory(root, call, parsed)
    verify_session_import(binary, root, env, parsed, call)
    verify_entry_import(binary, root, env, parsed, call)
    verify_entry_files(binary, root, env, parsed, call)
    verify_relationship_import(binary, root, env, parsed, call)
    verify_context_snapshots(binary, root, env, parsed, call)
    verify_task_progress(binary, root, env, parsed, call)
    verify_mcp_import_reads(binary, root, env, parsed)
    verify_native_sessions(binary, root, env, parsed)
    verify_native_tasks(binary, root, env, parsed)
    verify_task_updates(binary, root, env, parsed)
    a, b = root / 'a', root / 'b'
    aid = parsed(a, 'init')['engagement_id']
    bid = parsed(b, 'init')['engagement_id']
    assert aid != bid
    catalog = ('observation', 'list')
    assert parsed(a, *catalog) == {'engagement_id': aid, 'observations': [], 'next_after': None}
    call(a, 'init', failure='already exists')
    assert parsed(a, 'doctor')['engagement_id'] == aid
    evidence = b'\x00\xffsample\noriginal\x00'
    digest = hashlib.sha256(evidence).hexdigest()
    put = ('observation', 'put', 'obs.1', '--source', 'synthetic fixture')
    receipt = parsed(a, *put, body=evidence)
    assert receipt == {'engagement_id': aid, 'observation_id': 'obs.1',
                       'source': 'synthetic fixture', 'sha256': digest,
                       'bytes': len(evidence), 'created': True}
    assert parsed(a, *put, body=evidence)['created'] is False
    call(a, *put, body=b'other', failure='different evidence or source')
    call(a, 'observation', 'put', 'obs.1', '--source', 'new source',
         body=evidence, failure='different evidence or source')
    assert call(a, 'observation', 'get', 'obs.1') == evidence
    metadata = parsed(a, 'observation', 'show', 'obs.1')
    assert metadata['sha256'] == digest and metadata['source'] == 'synthetic fixture'
    assert metadata['ingested_unix_ms'] > 0 and metadata['engagement_id'] == aid
    call(b, 'observation', 'get', 'obs.1', failure='not found')
    parsed(b, *put, body=b'separate engagement')
    assert call(b, 'observation', 'get', 'obs.1') == b'separate engagement'
    for key, content in [('report-a', b'quartz laboratory evidence'),
                         ('report-b', b'graphite inventory')]:
        parsed(a, 'observation', 'put', key, '--source', 'report', body=content)
    assert [h['key'] for h in parsed(a, 'search', 'quartz')['hits']] == ['report-a']
    assert not parsed(b, 'search', 'quartz')['hits']
    assert not parsed(a, 'search', 'absentterm')['hits']
    assert parsed(a, 'doctor')['counts'] == {'observations': 3, 'artifacts': 3}
    call(a, 'observation', 'put', 'oversized', '--source', 'test',
         body=b'x'*(1024*1024+1), failure='exceeds')
    call(a, 'observation', 'put', 'bad/id', '--source', 'test', failure='ID must')
    with locked(a):
        call(a, 'doctor', failure='busy')
        call(a, *put, body=evidence, failure='busy')
    if os.name == 'nt':
        subprocess.run(['icacls', a, '/grant', '*S-1-1-0:(RX)'], check=True, capture_output=True)
        call(a, 'doctor', failure='private')
        subprocess.run(['icacls', a, '/remove:g', '*S-1-1-0'], check=True, capture_output=True)
    else:
        a.chmod(0o755)
        call(a, 'doctor', failure='private')
        a.chmod(0o700)
    alias = root / 'alias'
    directory_link(alias, a)
    call(alias, 'doctor', failure='tinybrain:')
    assert parsed(a, 'doctor')['counts'] == {'observations': 3, 'artifacts': 3}
    note_put = ('annotation','put','obs.1','analysis')
    note_history = ('annotation','history','obs.1','analysis')
    list_notes = ('annotation','list','obs.1')
    assert parsed(a, *list_notes)['annotations'] == []
    call(a, *note_history, failure='annotation not found')
    call(a, 'annotation','list','missing', failure='observation not found')
    first = (*note_put, '--base','0','--author','Morgan','--kind','analyst')
    second = (*note_put, '--base','1','--author','Model A','--kind','ai')
    text = 'Attribution “unconfirmed”.\n'.encode()
    # Insert names in reverse lexical order to exercise the native sort.
    parsed(a,'annotation','put','obs.1','review','--base','0','--author','Alex','--kind','analyst', body=b'Review.')
    r1 = parsed(a, *first, body=text)
    r2 = parsed(a, *second, body=b'Second interpretation.')
    assert r1['created'] and r2['created'] and r2['number'] == 2
    assert parsed(a, *first, body=text) == {**r1, 'created': False}
    call(a, *first, body=b'Other text', failure='revision conflict')
    call(a, *note_put,'--base','0','--author','Other','--kind','analyst',body=text,failure='revision conflict')
    call(a, *note_put,'--base','0','--author','Morgan','--kind','ai',body=text,failure='revision conflict')
    call(a, *note_put,'--base','9','--author','Morgan','--kind','analyst',body=text,failure='revision conflict')
    call(a, *first, body=b'x'*8193, failure='8192')
    call(a, *first, body=b'\xff', failure='UTF-8')
    call(a, *note_history, '--limit','0', failure='limit')
    call(a, 'annotation','put','missing','orphan','--base','0','--author','Morgan','--kind','analyst',
         body=text, failure='observation not found')
    history = parsed(a, *note_history)
    assert history['latest_revision'] == 2 and history['evidence_sha256'] == digest
    assert [r['text'] for r in history['revisions']] == [text.decode(), 'Second interpretation.']
    previous = None
    for i, rev in enumerate(history['revisions'], 1):
        assert rev['number'] == i and rev['previous_sha256'] == previous
        payload = ['tinybrain.annotation.v1', aid, 'obs.1', 'analysis', digest, i, rev['kind'],
                   rev['author'], rev['text'], rev['recorded_unix_ms'], previous]
        previous = hashlib.sha256(json.dumps(payload, ensure_ascii=False, separators=(',',':')).encode()).hexdigest()
        assert rev['sha256'] == previous
    p1 = parsed(a, *note_history, '--limit', '1')
    p2 = parsed(a, *note_history, '--after', str(p1['next_after']), '--limit','1')
    assert p1['revisions'] + p2['revisions'] == history['revisions'] and p2['next_after'] is None
    assert parsed(a, *note_history, '--after','10')['revisions'] == []
    names1 = parsed(a, *list_notes, '--limit','1')
    names2 = parsed(a, *list_notes, '--after',names1['next_after'])
    assert names1['annotations'] == [{'key':'analysis','latest_revision':2}]
    assert names2['annotations'] == [{'key':'review','latest_revision':1}] and names2['next_after'] is None
    parsed(a,'annotation','put','report-a','analysis','--base','0','--author','Morgan','--kind','analyst',
           body=b'Independent note on another observation.')
    other = parsed(a,'annotation','history','report-a','analysis')
    assert len(other['revisions']) == 1 and other['revisions'][0]['sha256'] != r1['sha256']
    assert parsed(a, *note_history) == history
    assert parsed(b, *list_notes)['annotations'] == []
    call(b, *note_history, failure='annotation not found')
    assert call(a,'observation','get','obs.1') == evidence
    assert parsed(a,'observation','show','obs.1') == metadata
    assert not parsed(a,'search','unconfirmed')['hits']
    backup, restored = root/'backup', root/'restored'
    received = parsed(a, 'backup', '--into', str(backup))
    assert received['engagement_id'] == aid and received['files'] > 0
    for _ in range(2):
        assert parsed(None, 'verify-backup', str(backup)) == received
    call(backup, 'doctor', failure='uninitialized engagement')
    call(a, 'backup', '--into', str(a/'nested'), failure='outside the source')
    call(b, 'restore', '--from', str(backup), failure='already exists')
    assert parsed(restored, 'restore', '--from', str(backup)) == received
    assert parsed(restored, *note_history) == history
    assert parsed(restored, *list_notes) == parsed(a, *list_notes)
    assert parsed(restored, 'doctor') == parsed(a, 'doctor')
    assert call(restored, 'observation', 'get', 'obs.1') == evidence
    assert parsed(restored, 'search', 'quartz') == parsed(a, 'search', 'quartz')
    def ids(page):
        return [row['observation_id'] for row in page['observations']]

    initial = parsed(a, *catalog)
    assert ids(initial) == ['obs.1', 'report-a', 'report-b'] and initial['next_after'] is None
    assert parsed(restored, *catalog) == initial
    assert parsed(restored, *catalog, '--sha256', digest) == parsed(a, *catalog, '--sha256', digest)
    assert not ids(parsed(b, *catalog, '--sha256', digest))
    filters = ('--sha256', digest.upper(), '--source', 'synthetic fixture')
    def add_copy(key, source):
        parsed(restored, 'observation', 'put', key, '--source', source, body=evidence)

    literal = 'Lab * "é"'
    add_copy('2', 'synthetic fixture')
    add_copy('10', 'synthetic fixture')
    add_copy('other', literal)
    assert ids(parsed(restored, *catalog, '--sha256', digest)) == ['10', '2', 'obs.1', 'other']
    assert ids(parsed(restored, *catalog, '--source', literal)) == ['other']
    assert not ids(parsed(restored, *catalog, '--source', 'lab * "é"'))
    assert not ids(parsed(restored, *catalog, '--source', 'Lab *'))
    assert not ids(parsed(restored, *catalog, '--sha256', '0'*64))
    assert not ids(parsed(restored, *catalog, '--sha256', digest, '--source', 'report'))
    first = parsed(restored, *catalog, *filters, '--limit', '2')
    assert ids(first) == ['10', '2'] and first['next_after'] == '2'
    # Resume after intervening inserts on either side of the cursor.
    add_copy('1', 'synthetic fixture')
    add_copy('3', 'synthetic fixture')
    last = parsed(restored, *catalog, *filters, '--after', first['next_after'], '--limit', '2')
    assert ids(last) == ['3', 'obs.1'] and last['next_after'] is None
    assert not ids(parsed(restored, *catalog, *filters, '--after', 'z'))
    for key in ('-b', '-a'):
        parsed(restored, 'observation', 'put', '--source=--literal', '--', key, body=b'cursor example')
    dash = parsed(restored, *catalog, '--source', '--literal', '--limit', '1')
    assert ids(dash) == ['-a'] and dash['next_after'] == '-a'
    assert ids(parsed(restored, *catalog, '--source', '--literal', '--after', dash['next_after'])) == ['-b']
    for option, value, error in [('--sha256', 'f'*63, 'SHA-256'), ('--sha256','g'*64,'SHA-256'),
                                 ('--source','  ','source'), ('--source','s'*2049,'source'),
                                 ('--after','bad/id','ID'), ('--limit','101','limit')]:
        call(a, *catalog, option, value, failure=error)
    link = backup/'payload'/'engagement'/'outside'
    directory_link(link, a)
    call(None, 'verify-backup', str(backup), failure='link or special file')
    call(None, 'verify-backup', str(backup), '--storage', failure='link or special file')
    link.rmdir() if os.name == 'nt' else link.unlink()
    manifest = json.loads((backup/'manifest.json').read_text())
    member = backup/'payload'/next(iter(manifest['files']))
    with member.open('ab') as out:
        out.write(b'corruption')
    call(None, 'verify-backup', str(backup), failure='SHA-256 mismatch')
    call(None, 'verify-backup', str(backup), '--storage', failure='SHA-256 mismatch')
    failed = root/'rejected-restore'
    call(failed, 'restore', '--from', str(backup), failure='SHA-256 mismatch')
    assert not failed.exists()
    if os.name == 'nt':
        # Read SIDs directly so this check also works on localized installations.
        powershell = '''
        $sid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
        $items = @(Get-Item -LiteralPath $env:TINYBRAIN_FIXTURE) + @(Get-ChildItem -Recurse -Force -LiteralPath $env:TINYBRAIN_FIXTURE)
        foreach ($item in $items) {
            $acl = Get-Acl -LiteralPath $item.FullName -ErrorAction Stop
            foreach ($ace in $acl.GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier])) {
                if ($ace.IdentityReference.Value -notin @($sid, 'S-1-5-18')) { throw "Unexpected ACL on $item" }
            }
        }
        '''
        subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', powershell],
                       env={**env, 'TINYBRAIN_FIXTURE': str(a)}, check=True)
    else:
        for path in [a, *a.rglob('*')]:
            assert stat.S_IMODE(path.stat().st_mode) & 0o077 == 0, path
    assert not any(p.is_file() for p in home.rglob('*')), 'unexpected files in isolated home'
    boundary = bytes(range(256)) * 4096
    for key, original in [('max-inline', boundary), ('empty-artifact', b'')]:
        receipt = parsed(b, 'observation', 'put', key, '--source', 'size boundary', body=original)
        assert receipt['bytes'] == len(original)
        assert call(b,'observation','get',key) == original
    # A pair of independent CLI writers compete for the same ID.
    originals = (b'first candidate', b'second candidate')

    def race(command, conflict):
        barrier = threading.Barrier(2, timeout=10)

        def submit(original):
            barrier.wait()
            return subprocess.run([binary, '--data-dir', b, *command], input=original,
                                  capture_output=True, env=env, timeout=45)

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(submit, originals))
        winners = [i for i, proc in enumerate(results) if proc.returncode == 0]
        assert len(winners) == 1, [proc.stderr for proc in results]
        winner = winners[0]
        assert json.loads(results[winner].stdout)['created'] is True
        rejected = results[1 - winner]
        assert not rejected.stdout
        assert b'busy' in rejected.stderr or conflict in rejected.stderr
        return winner

    competing_put = ('observation', 'put', 'competing', '--source', 'concurrency fixture')
    winner = race(competing_put, b'different evidence')
    assert call(b, 'observation', 'get', 'competing') == originals[winner]
    assert parsed(b, *competing_put, body=originals[winner])['created'] is False
    call(b, *competing_put, body=originals[1 - winner], failure='different evidence')
    edit = ('annotation','put','competing','review','--author','Morgan','--kind','analyst','--base','0')
    parsed(b,*edit,body=b'Initial')
    update = (*edit[:-1], '1')
    winner = race(update, b'revision conflict')
    assert parsed(b,*update,body=originals[winner])['created'] is False
    call(b,*update,body=originals[1-winner], failure='revision conflict')
    revisions = parsed(b,'annotation','history','competing','review')['revisions']
    assert [r['text'] for r in revisions] == ['Initial', originals[winner].decode()]
    verify_mcp(binary,a,b,root,env,evidence)
    assert parsed(b,'annotation','history','mcp-write','check')['revisions'][0]['author'] == 'MCP test model'
    assert call(b,'observation','get','mcp-write') == b'feldspar'
    call(a,'observation','get','mcp-write',failure='not found')
    return {'schema': 1, 'cli_version': VERSION, 'mcp_version': VERSION,
            'observation_batch': observation_batch,
            'writer_restart': writer_restart,
            'v3_sqlite_inventory_and_orphans': True, 'v3_sqlite_source_preserved': True,
            'v2_pocketbase_inventory_and_orphans': True, 'v2_pocketbase_metadata_and_source_verified': True,
            'legacy_session_import': True, 'session_crash_resume_verified': 1002,
            'v3_memory_entry_content_and_owner_verified': True, 'entry_crash_resume_verified': 1002,
            'pocketbase_entry_files_and_restore': True, 'pocketbase_file_import_resume_verified': 1002,
            'live_and_restored_attachment_receipts': True,
            'native_artifact_stream_recovery_and_backup': True, 'evidence_linked_finding_lifecycle': True,
            'kev_snapshot_sha256': kev_digest,
            'local_dataset_editions': True,
            'feed_checks_sha256': hashlib.sha256(Path(__file__).with_name('feed_checks.py').read_text(encoding='utf-8').encode()).hexdigest(),
            'nvd_helper_sha256': hashlib.sha256(Path(__file__).with_name('nvd-feed.py').read_text(encoding='utf-8').encode()).hexdigest(),
            'attributed_finding_assessments_and_mcp': True,
            'finding_subject_links_and_history': True,
            'verified_source_locations_and_history': True,
            'hypothesis_reviews_and_citation_verification': True,
            'evidence_timeline_and_temporal_relations': True,
            'reproducible_timeline_reports_and_export': True,
            'versioned_report_templates_and_rendering': True,
            'report_template_sha256': template_digests,
            'both_legacy_relationship_layouts_verified': True, 'relationship_crash_resume_verified': 1002,
            'legacy_entry_and_relationship_source_assessments': True,
            'context_snapshot_crash_resume_verified': 1002, 'both_context_snapshot_layouts_verified': True,
            'task_progress_crash_resume_verified': 1002, 'both_task_progress_layouts_verified': True,
            'mcp_imported_snapshots_and_tasks': True, 'mcp_session_record_lists': True, 'native_task_creation_and_restore': True, 'task_updates_and_history': True, 'native_session_create_and_resume': True,
            'native_snapshot_capture_and_restore': True,
            f'{platform.system().lower()}_cli': 'passed', 'mcp_stdio': 'passed', 'mcp_identity_rebinding_rejected': True, 'restarted_byte_sha256': digest,
            'retrieved_binary_bytes': len(evidence), 'counts': {'observations': 3, 'artifacts': 3},
            'distinct_engagements': 2, 'full_text_hit': 'report-a', 'idempotent_retry': True,
            'conflict_preserved_original': True, 'lock_contention_rejected': True,
            'competing_processes_preserved_single_original': True,
            'annotation_hash_chain_and_pagination': True, 'annotation_retry_and_conflict': True,
            'annotation_isolation_and_restoration': True, 'annotation_competing_writers': True,
            'observation_exact_source_and_digest': True, 'observation_keyset_pagination': True,
            'observation_list_mcp_isolation_and_restore': True,
            'backup_restored_bytes_graph_and_fts': True, 'corrupt_restore_rejected': True,
            'unsafe_permissions_rejected': True, 'foreign_lookup_empty': True}


def directory_link(link, target):
    if os.name == 'nt':
        # Junction creation does not require the developer-mode symlink privilege.
        subprocess.run(['cmd', '/d', '/c', 'mklink', '/J', str(link), str(target)],
                       check=True, capture_output=True)
    else:
        link.symlink_to(target, target_is_directory=True)


@contextmanager
def locked(directory):
    if os.name == 'nt':
        # Use the same documented volume and file index as the native guard.
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
            wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        kernel.CreateFileW.restype = wintypes.HANDLE
        kernel.GetFileInformationByHandle.argtypes = [wintypes.HANDLE, wintypes.LPVOID]
        kernel.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
        kernel.CreateMutexW.restype = wintypes.HANDLE
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = kernel.CreateFileW(str(directory), 128, 3, None, 3, 0x02000000, None)
        assert handle != wintypes.HANDLE(-1).value
        try:
            info = (wintypes.DWORD * 13)()  # BY_HANDLE_FILE_INFORMATION
            assert kernel.GetFileInformationByHandle(handle, ctypes.byref(info))
            name = f'Global\\Tinybrain-v4-{info[7]:08x}-{info[11]:08x}{info[12]:08x}'
            mutex = kernel.CreateMutexW(None, False, name)
            assert mutex and ctypes.get_last_error() != 183
            try:
                yield
            finally:
                kernel.CloseHandle(mutex)
        finally:
            kernel.CloseHandle(handle)
        return
    import fcntl
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Acceptance checks require Python assertions to be enabled')
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('binary', type=Path)
    args.add_argument('--traced-imports', action='store_true',
                      help='allow longer bulk imports in the local strace harness')
    options = args.parse_args()
    binary = options.binary.resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix='tinybrain-v4-tests-') as tmp:
        print(json.dumps(run_checks(binary, Path(tmp), traced_imports=options.traced_imports), indent=2))
