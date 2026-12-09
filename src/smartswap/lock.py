"""One writer at a time.

Every change to the live login or the saved accounts runs inside
`switch_lock()`. It holds an exclusive `flock` on a file in the data folder,
so a second Smart-Swap process (the menu bar app and a terminal command, for
example) waits instead of writing at the same moment. The operating system
releases the lock if the process dies.
"""

import fcntl
import time
from collections.abc import Iterator
from contextlib import contextmanager

from . import paths


class LockTimeout(Exception):
    """Another Smart-Swap process held the lock for too long."""


@contextmanager
def switch_lock(timeout: float = 30.0, poll: float = 0.1) -> Iterator[None]:
    paths.ensure_data_dir()
    with open(paths.lock_file(), "a+") as handle:
        deadline = time.monotonic() + timeout
        while True:
            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise LockTimeout("Another Smart-Swap action is still running. Try again in a moment.") from None
                time.sleep(poll)
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
