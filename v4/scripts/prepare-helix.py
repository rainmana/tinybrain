"""Materialize the reviewed embedded Helix source on Linux, macOS or Windows."""
from contextlib import contextmanager
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
COMMIT = '5be60bdaa13ea8890ae35b65a0780ec8cce80dc8'
TREE = '00ea727cbcc2b5acab4938e3894a4ec45c2bbe1b'


def git(directory, *args):
    return subprocess.check_output(['git', '-C', directory, *args], text=True).strip()


def verify(directory):
    if (git(directory, 'rev-parse', 'HEAD') != COMMIT or git(directory, 'write-tree') != TREE
            or git(directory, 'diff', '--name-only') or git(directory, 'ls-files', '--others', '--exclude-standard')):
        raise SystemExit('Existing Helix checkout differs from the pinned patched source. '
                         'Move v4/.deps/helix aside and rerun this script to refresh it.')


@contextmanager
def preparation_lock(path):
    with path.open('a+b') as lock:
        if os.name == 'nt':
            import msvcrt
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        yield


def main():
    deps = ROOT / '.deps'
    deps.mkdir(exist_ok=True)
    destination = deps / 'helix'
    with preparation_lock(deps / 'prepare.lock'):
        if destination.exists():
            verify(destination)
            return
        with tempfile.TemporaryDirectory(dir=deps, prefix='prepare.') as tmp:
            checkout = Path(tmp) / 'source'
            checkout.mkdir()
            git(checkout, 'init', '-q')
            git(checkout, 'config', 'core.autocrlf', 'false')
            git(checkout, 'config', 'core.longpaths', 'true')
            git(checkout, 'fetch', '--quiet', '--depth=1',
                os.getenv('HELIX_GIT_SOURCE', 'https://github.com/HelixDB/helix-db.git'), COMMIT)
            git(checkout, 'checkout', '--quiet', '--detach', COMMIT)
            git(checkout, 'apply', '--index', str(ROOT / 'patches/helix-embedded.patch'))
            verify(checkout)
            checkout.rename(destination)


if __name__ == '__main__':
    main()
