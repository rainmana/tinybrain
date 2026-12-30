"""A successful handshake alone cannot prove a clean server shutdown."""
import os
import sys
import unittest

from mcp_test_client import VERSION, mcp_client

SERVER = """
import json, sys
request = json.loads(input())
result = dict(serverInfo=dict(name='tinybrain', version=sys.argv[1]), capabilities=dict(tools={}))
print(json.dumps(dict(id=request['id'], result=result)), flush=True)
for line in sys.stdin:
    pass
sys.exit(int(sys.argv[2]))
"""


def server(status, *, kill=False):
    return mcp_client('unused', 'unused', os.environ.copy(), kill_after_calls=kill,
                      command_prefix=[sys.executable, '-c', SERVER, VERSION, str(status)])


class ShutdownTests(unittest.TestCase):
    def test_success(self):
        with server(0):
            pass

    def test_shutdown_error_after_valid_reply(self):
        with self.assertRaisesRegex(AssertionError, 'status 7'):
            with server(7):
                pass

    def test_request_failure_takes_precedence(self):
        with self.assertRaisesRegex(RuntimeError, 'first error'):
            with server(7):
                raise RuntimeError('first error')

    def test_expected_abrupt_stop(self):
        with server(0, kill=True):
            pass


if __name__ == '__main__':
    unittest.main()
