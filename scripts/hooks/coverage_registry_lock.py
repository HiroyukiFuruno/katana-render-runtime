"""Keep local Cargo metadata available from coverage preparation to final validation."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
import os
from pathlib import Path
import stat
import sys


@contextmanager
def registry_read_lock() -> Iterator[None]:
    if sys.platform != "darwin":
        yield
        return

    import fcntl

    # 読み出しと追加取得は並行可能にし、検査中の依存の削除だけを排他する。
    home = Path(os.environ.get("CARGO_HOME") or Path.home() / ".cargo")
    home.mkdir(parents=True, exist_ok=True)
    path = home / ".package-cache-mutate"
    flags = os.O_RDONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK
    descriptor = os.open(path, flags, 0o600)
    try:
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            raise OSError("Cargo registry lock must be a regular file")
        fcntl.flock(descriptor, fcntl.LOCK_SH)
        yield
    finally:
        os.close(descriptor)
