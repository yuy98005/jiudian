"""Host-local QA slot leases shared by the lifecycle CLI and browser gate."""

import fcntl
import os
from contextlib import contextmanager
from pathlib import Path

LOCK_ROOT = Path('/opt/ops/qa-env')
LEASE_FD = 'DAXIN_QA_SLOT_LEASE_FD'


class SlotBusy(RuntimeError):
    pass


@contextmanager
def slot_lease(group, inherited_fd=None):
    path = LOCK_ROOT / ('group%d.lock' % group)
    with path.open('a+b') as lock:
        fd = lock.fileno()
        if inherited_fd is not None:
            fd = int(inherited_fd)
            if not os.path.samestat(os.fstat(fd), os.fstat(lock.fileno())):
                raise ValueError('inherited QA lease does not match group%d' % group)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise SlotBusy('QA group%d is busy; retry after the current operation exits (%s)' % (group, path)) from exc
        yield fd
