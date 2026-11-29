"""Check a previously built v4 engagement and its backup with an annotation-capable build."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile


def digest(binary):
    with binary.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def execute(binary, directory, *args, data=b''):
    return subprocess.check_output([binary, '--data-dir', directory, *args], input=data, timeout=60)


def check(previous, current, root):
    orig, backup, clone = root/'original', root/'backup', root/'restored'
    payload = b'original captured bytes\x00\xff'
    header = json.loads(execute(previous, orig, 'init'))
    execute(previous, orig, 'observation','put','obs','--source','prior v4 fixture', data=payload)
    metadata = json.loads(execute(previous, orig, 'observation','show','obs'))
    execute(previous, orig, 'backup','--into',backup)
    execute(current, clone, 'restore','--from',backup)
    for directory in (orig, clone):
        assert json.loads(execute(current, directory, 'annotation','list','obs'))['annotations'] == []
        edit = ('annotation','put','obs','review','--base','0','--author','Morgan','--kind','analyst')
        note = json.loads(execute(current, directory, *edit, data=b'Reviewed'))
        assert note['created'] and note['number'] == 1
        history = json.loads(execute(current, directory, 'annotation','history','obs','review'))
        assert history['revisions'][0]['sha256'] == note['sha256']
        assert history['engagement_id'] == header['engagement_id']
        assert history['evidence_sha256'] == metadata['sha256'] == hashlib.sha256(payload).hexdigest()
        assert json.loads(execute(current, directory, 'observation','show','obs')) == metadata
        assert execute(current, directory, 'observation','get','obs') == payload
    return {'schema': header['schema'], 'previous_binary_sha256': digest(previous),
            'current_binary_sha256': digest(current), 'previous_engagement_open_and_append': True,
            'previous_backup_restore_and_append': True, 'original_bytes_and_metadata_preserved': True}


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Compatibility checks require Python assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('previous', type=Path)
    parser.add_argument('current', type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        print(json.dumps(check(args.previous.resolve(strict=True), args.current.resolve(strict=True),
                               Path(tmp)), indent=2))
