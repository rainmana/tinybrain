"""Write and compare the same evidence notebook with multiple published beta binaries."""
import base64
import hashlib
import json
import os
import subprocess

from mcp_test_client import VERSION, mcp_client
from upgrade_packages import ROOT, read, run


NOTE = b'Page one: quartz.\x00Original field notes.\n'
ORIGINAL = b'Page two, scan.\r\n' + bytes(range(256)) * 4097


def sha(data):
    return hashlib.sha256(data).hexdigest()


def expected_snapshot(frozen, version):
    # Only the candidate exposes a derived receipt. Compare *all* original fields
    # on both builds and leave the original response intact for rollback.
    if version != VERSION:
        return frozen
    owner = frozen['engagement_id']
    document = dict(format='tinybrain.handoff.v1', engagement_id=owner, snapshot=frozen['snapshot'])
    encoded = json.dumps(document, ensure_ascii=False, sort_keys=True, separators=(',', ':')) + '\n'
    return dict(frozen, handoff=dict(engagement_id=owner, session_id=frozen['session_id'],
                                    snapshot_id=frozen['context_snapshot_id'], sha256=sha(encoded.encode())))


def tool(request, name, /, **arguments):
    result = request('tools/call', {'name': name, 'arguments': arguments})['result']
    assert not result.get('isError'), result
    return result['structuredContent']


def seed(binary, live, version):
    with mcp_client(binary, live, os.environ.copy(), allow_write=True, expected_version=version) as req:
        session = tool(req, 'create_session', name='Field notes', task_type='general', request_id='field')
        sid = session['session_id']
        tool(req, 'store_observation', id='note', source='Fieldbook', content_base64=base64.b64encode(NOTE).decode())
        first = tool(req, 'create_task_progress', session_id=sid, task_name='Review', stage='start', status='pending')
        task_id = first['task_progress_id']
        tool(req, 'update_task_progress', task_id=task_id, base_revision=0, stage='review', status='in_progress')
        capture = dict(session_id=sid, name='Handoff', task_ids=[task_id], observation_ids=['note'],
                       omissions=['Page two awaiting scan'], request_id='page-one')
        frozen = tool(req, 'create_context_snapshot', **capture)
        assert frozen['snapshot']['tasks'][0]['revision'] == 1
        assert frozen['snapshot']['evidence'] == [{'observation_id': 'note', 'sha256': sha(NOTE)}]
        history = tool(req, 'get_task_progress_history', task_id=task_id)
        assert history['latest_revision'] == 1
    args = [binary, '--data-dir', live, 'annotation', 'put', 'note', 'reading', '--author', 'qa', '--kind', 'analyst']
    for base, body in enumerate([b'Provisional', b'Checked']):
        result = subprocess.check_output([*args, '--base', str(base)], input=body, timeout=60)
        assert json.loads(result)['number'] == base + 1
    annotations = read(binary, '--data-dir', live, 'annotation', 'history', 'note', 'reading')
    assert annotations['evidence_sha256'] == sha(NOTE)
    return session, task_id, capture, frozen, history, annotations


def compare(binary, directory, owner, files, saved, *, version, updated=None):
    session, task_id, _, frozen, history, annotations = saved
    path = ['--data-dir', directory]
    header = read(binary, *path, 'doctor')
    assert header['engagement_id'] == owner and header['schema'] == ('2' if updated else '1')
    assert run(binary, *path, 'observation', 'get', 'note') == NOTE
    assert read(binary, *path, 'annotation', 'history', 'note', 'reading') == annotations
    for key, content in files.items():
        assert run(binary, *path, 'memory-entry', 'get-file', *key) == content
        receipt = read(binary, *path, 'memory-entry', 'verify-file', *key)
        assert receipt['sha256'] == sha(content) and receipt['bytes'] == len(content)
    with mcp_client(binary, directory, os.environ.copy(), expected_version=version) as req:
        assert 'update_task_progress' not in {t['name'] for t in req('tools/list')['result']['tools']}
        state = tool(req, 'resume_session', session_id=session['session_id'])
        assert state['session'] == session and state['snapshots']['context_snapshots'] == [expected_snapshot(frozen, version)]
        if version == VERSION:
            receipt = state['snapshots']['context_snapshots'][0]['handoff']
            result = tool(req, 'recall_handoff', **receipt)
            assert result['verified'] and result['handoff'] == receipt and result['snapshot'] == frozen['snapshot']
            assert result['changed'] == bool(updated)
        current = tool(req, 'get_task_progress_history', task_id=task_id)
        if updated:
            task, report, text = updated
            assert state['tasks']['task_progress'] == [task]
            assert current['original'] == history['original'] and current['latest_revision'] == 2
            assert current['revisions'][:1] == history['revisions']
            verified = tool(req, 'verify_report', report_id='pages', sha256=sha(report))
            assert verified['rendered_sha256'] == sha(text)
        else:
            assert current == history
    if updated:
        assert run(binary, *path, 'report', 'export', 'pages') == report
        assert run(binary, *path, 'report', 'render', 'pages') == text
        assert run(binary, *path, 'artifact', 'get', 'scan') == ORIGINAL
        assert read(binary, *path, 'artifact', 'reconcile')['clean']


def extend(binary, directory, saved, version):
    _, task_id, capture, frozen, _, _ = saved
    with mcp_client(binary, directory, os.environ.copy(), allow_write=True, expected_version=version) as req:
        task = tool(req, 'update_task_progress', task_id=task_id, base_revision=1, stage='done', status='completed')
        assert task['revision'] == 2
        assert tool(req, 'create_context_snapshot', **capture) == expected_snapshot(frozen, version)
    path = ['--data-dir', directory]
    result = subprocess.check_output([binary, *path, 'artifact', 'put', 'scan', '--source', 'Fieldbook',
                                      '--sha256', sha(ORIGINAL)], input=ORIGINAL, timeout=60)
    assert json.loads(result)['created']
    author = ['--author', 'qa', '--role', 'human']
    for minute, event in enumerate(('received', 'reviewed')):
        read(binary, *path, 'timeline', 'record', event, '--at', f'2026-01-01T12:0{minute}:00Z',
             '--basis', 'reported', *author, '--note', event, '--evidence', 'scan')
    subprocess.run([binary, *path, 'template', 'put', 'brief', '--base', '0', *author, '--note', 'First layout'],
                   input=(ROOT / 'templates/handoff.json').read_bytes(), stdout=subprocess.PIPE, check=True, timeout=60)
    result = read(binary, *path, 'report', 'create', 'pages', '--title', 'Pages', *author, '--as-of', '2',
                  '--event', 'received', '--event', 'reviewed', '--template', 'brief@1')
    report = run(binary, *path, 'report', 'export', 'pages')
    text = run(binary, *path, 'report', 'render', 'pages')
    assert result['sha256'] == sha(report) and json.loads(report)['presentation']['sha256'] == sha(text)
    return task, report, text
