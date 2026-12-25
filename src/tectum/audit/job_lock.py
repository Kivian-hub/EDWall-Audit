"""Process-owned lock for an Audit worker attempt."""

import os
from pathlib import Path


if os.name == "nt":
    from msvcrt import LK_NBLCK, locking
else:
    from fcntl import LOCK_EX, LOCK_NB, flock


class WorkerActive(ValueError):
    def __init__(self):
        super().__init__("WORKER_ACTIVE")


def acquire(directory: Path, job_id: str):
    """The OS releases the lock when this file or its owning process closes."""
    directory.mkdir(exist_ok=True)
    file = (directory / (job_id + ".lock")).open("a+b")
    try:
        file.seek(0)
        if os.name == "nt":
            locking(file.fileno(), LK_NBLCK, 1)
        else:
            flock(file.fileno(), LOCK_EX | LOCK_NB)
    except OSError as exc:
        file.close()
        raise WorkerActive() from exc
    return file
