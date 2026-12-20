from __future__ import annotations

from types import ModuleType
from unittest.mock import Mock


class RetentionReaderModule(ModuleType):
    read_retained_rss: Mock
