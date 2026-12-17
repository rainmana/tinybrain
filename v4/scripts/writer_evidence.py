"""Validate the native MCP write, abrupt stop and restore exercise."""
WRITES = 32


def check_writer(report):
    result = report.get('writer_restart')
    if not isinstance(result, dict) or result.get('restored_after_kill') != WRITES:
        raise ValueError('Missing acknowledged writes after process kill and restore')
    if result.get('retry_wal_unchanged') is not True:
        raise ValueError('Missing original retry and conflict WAL check')
    files = result.get('backup_files_rehashed')
    if type(files) is not int or files <= 0:
        raise ValueError('Missing independent verification of the backup payload')
    samples = result.get('store_ns')
    if (not isinstance(samples, list) or len(samples) != WRITES or
            any(type(value) is not int or value <= 0 for value in samples)):
        raise ValueError('Expected one elapsed time per acknowledged write')

    batch = report.get('observation_batch')
    if (not isinstance(batch, dict) or batch.get('restored_after_kill') != 32 or
            batch.get('decoded_bytes') != 1024 * 1024 or batch.get('late_conflicts_rejected') is not True or
            batch.get('retry_wal_unchanged') is not True):
        raise ValueError('Missing batch conflict, retry or recovery evidence')
    size = batch.get('compressed_table_bytes')
    if type(size) is not int or not 0 < size < batch['decoded_bytes']:
        raise ValueError('Missing compressed table and WAL size check')
    if batch.get('read_files_unchanged') is not True:
        raise ValueError('Missing read-only notebook file verification')
    for name in ('read_batch_manifests', 'backup_manifests'):
        if type(batch.get(name)) is not int or batch[name] != 0:
            raise ValueError(f'Expected no new on-disk manifests for {name}')
