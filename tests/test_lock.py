import fcntl

import pytest

from smartswap import paths
from smartswap.lock import LockTimeout, switch_lock


def test_lock_is_exclusive_and_released():
    with switch_lock():
        with open(paths.lock_file(), "a+") as other:
            with pytest.raises(BlockingIOError):
                fcntl.flock(other.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    with open(paths.lock_file(), "a+") as other:
        fcntl.flock(other.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        fcntl.flock(other.fileno(), fcntl.LOCK_UN)


def test_waiting_too_long_raises():
    paths.ensure_data_dir()
    with open(paths.lock_file(), "a+") as holder:
        fcntl.flock(holder.fileno(), fcntl.LOCK_EX)
        with pytest.raises(LockTimeout):
            with switch_lock(timeout=0.2, poll=0.05):
                pass


def test_lock_released_after_error():
    with pytest.raises(ValueError):
        with switch_lock():
            raise ValueError("boom")
    with switch_lock(timeout=0.2):
        pass
