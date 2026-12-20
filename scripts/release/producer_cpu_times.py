from __future__ import annotations

from typing import NamedTuple


class CpuTimes(NamedTuple):
    user: float
    idle: float
    system: float = 0.0
