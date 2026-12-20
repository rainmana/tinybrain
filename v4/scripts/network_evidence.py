"""Check disposable Linux strace output without publishing host metadata."""
import re


def verify_trace(path):
    calls = pairs = 0
    with path.open('rb') as trace:
        for line in trace:
            if any(marker in line for marker in (b'AF_INET', b'AF_PACKET', b'connect(')):
                raise ValueError('Unexpected network attempt during acceptance tests')
            # strace -f also records signals, process exits and resumed calls.
            # Only count the initial syscall line and never retain arguments.
            if re.match(rb'\s*(?:[0-9]+\s+)?[a-z0-9_]+\(', line):
                calls += 1
                if b'socketpair(AF_UNIX,' in line:
                    pairs += 1
    if not calls:
        raise ValueError('No network system calls observed during acceptance tests')
    return dict(traced_network_calls=calls, local_socket_pairs=pairs, internet_socket_or_connect_attempts=0)
