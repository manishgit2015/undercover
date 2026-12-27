"""One run at a time on this machine: a dispatch, an evaluation or the command. Two
at once could carry on with the same claim (NFR-CONC-01)."""

import errno
import socket

# Whoever holds this port on localhost is running. The system frees it however the
# process ends, and nothing listens on it.
LOCK_PORT = 8004


class AlreadyRunningError(Exception):
    """Another run holds the lock."""


def take() -> socket.socket:
    """Take the lock, which closing it gives back, or say that a run is going."""
    lock = socket.socket()
    try:
        lock.bind(("127.0.0.1", LOCK_PORT))
    except OSError as error:
        lock.close()
        if error.errno != errno.EADDRINUSE:
            raise
        raise AlreadyRunningError from error
    return lock
