from __future__ import annotations

import importlib.util
from collections.abc import Callable
from pathlib import Path


spec = importlib.util.spec_from_file_location("performance_gate", Path(__file__).with_name("verify_html_performance_evidence.py"))
if spec is None or spec.loader is None:
    raise ImportError("performance evidence gate module is unavailable")
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)

JsonObject = dict[str, object]
JsonMutation = Callable[[JsonObject], None]
