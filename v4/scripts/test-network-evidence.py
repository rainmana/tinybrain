"""Only aggregate results may leave the temporary Linux network check."""
from pathlib import Path
import tempfile
import unittest

from network_evidence import verify_trace


class NetworkEvidenceTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'trace'

    def test_only_counts_are_returned(self):
        self.path.write_bytes(
            b'12 socketpair(AF_UNIX, SOCK_STREAM, 0, [4, 5]) = 0\n'
            b'12 --- SIGCHLD {si_pid=34} ---\n'
            b'12 socketpair(AF_UNIX, SOCK_STREAM, 0, <unfinished ...>\n'
            b'12 <... socketpair resumed>[6, 7]) = 0\n')
        self.assertEqual(verify_trace(self.path), dict(traced_network_calls=2, local_socket_pairs=2,
                                                      internet_socket_or_connect_attempts=0))

    def test_rejects_attempts_even_when_the_call_failed(self):
        for attempt in (b'socket(AF_INET, SOCK_STREAM, 0)', b'socket(AF_INET6, SOCK_DGRAM, 0)',
                        b'socket(AF_PACKET, SOCK_RAW, 0)', b'connect(3, {sa_family=AF_UNIX}, 24)'):
            with self.subTest(attempt=attempt):
                self.path.write_bytes(b'socketpair(AF_UNIX, SOCK_STREAM, 0, [4, 5]) = 0\n'
                                      + attempt + b' = -1 EPERM\n')
                with self.assertRaisesRegex(ValueError, 'Unexpected network attempt'):
                    verify_trace(self.path)

    def test_rejects_empty_trace_or_signals_alone(self):
        for data in (b'', b'12 --- SIGCHLD {si_pid=34} ---\n'):
            self.path.write_bytes(data)
            with self.assertRaisesRegex(ValueError, 'No network system calls'):
                verify_trace(self.path)


if __name__ == '__main__':
    unittest.main()
