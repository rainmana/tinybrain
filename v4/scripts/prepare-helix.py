"""Materialize the reviewed embedded Helix and SlateDB sources on Linux, macOS or Windows."""
from contextlib import contextmanager
import os
from pathlib import Path
import subprocess
import tempfile

from engine_sources import ENGINES

ROOT = Path(__file__).resolve().parents[1]


def git(directory, *args):
    return subprocess.check_output(['git', '-C', directory, *args], text=True).strip()


def verify(directory, engine):
    if (git(directory, 'rev-parse', 'HEAD') != engine.commit or git(directory, 'write-tree') != engine.tree
            or git(directory, 'diff', '--name-only') or git(directory, 'ls-files', '--others', '--exclude-standard')):
        raise SystemExit(f'Existing {engine.name} checkout differs from the pinned patched source. '
                         f'Move v4/.deps/{engine.name} aside and rerun this script to refresh it.')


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


def prepare(deps, engine):
    destination = deps / engine.name
    if destination.exists():
        verify(destination, engine)
        return
    with tempfile.TemporaryDirectory(dir=deps, prefix='prepare.') as tmp:
        checkout = Path(tmp) / 'source'
        checkout.mkdir()
        git(checkout, 'init', '-q')
        git(checkout, 'config', 'core.autocrlf', 'false')
        git(checkout, 'config', 'core.longpaths', 'true')
        source = os.getenv(engine.name.upper() + '_GIT_SOURCE', engine.repository + '.git')
        git(checkout, 'fetch', '--quiet', '--depth=1', source, engine.commit)
        git(checkout, 'checkout', '--quiet', '--detach', engine.commit)
        git(checkout, 'apply', '--index', str(ROOT / 'patches' / engine.patch))
        verify(checkout, engine)
        checkout.rename(destination)


def main():
    deps = ROOT / '.deps'
    deps.mkdir(exist_ok=True)
    with preparation_lock(deps / 'prepare.lock'):
        for engine in ENGINES:
            prepare(deps, engine)


if __name__ == '__main__':
    main()
