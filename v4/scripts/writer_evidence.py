"""Validate the native MCP write, abrupt stop and restore exercise."""
WRITES = 32


def check_writer(report):
    result = report.get('writer_restart')
    if not isinstance(result, dict) or result.get('restored_after_kill') != WRITES:
        raise ValueError('Missing acknowledged writes after process kill and restore')
    samples = result.get('store_ns')
    if (not isinstance(samples, list) or len(samples) != WRITES or
            any(type(value) is not int or value <= 0 for value in samples)):
        raise ValueError('Expected one elapsed time per acknowledged write')
