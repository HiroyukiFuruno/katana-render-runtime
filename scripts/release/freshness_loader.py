from __future__ import annotations

import sys
from pathlib import Path




_loader_root = str(Path(__file__).resolve().parent)
sys.path.insert(0, _loader_root)
try:
    from toml_loader import load_toml_parser as load_toml_parser
finally:
    sys.path.remove(_loader_root)

_expected_loader = Path(_loader_root, "toml_loader.py").resolve()
if any(Path(origin).resolve() != _expected_loader for origin in (sys.modules["toml_loader"].__file__ or "", load_toml_parser.__code__.co_filename)):
    raise ImportError("loaded TOML helper is outside the owned release directory")
tomllib = load_toml_parser()

sys.path.insert(0, _loader_root)
try:
    from html_performance_harness_dependency_closure import (
        RETAINED_UTF8_ITER_VERSION as RETAINED_UTF8_ITER_VERSION,
        _harness_closure as _harness_closure,
        _raw_packages as _raw_packages,
        load_pinned_parent_lock as load_pinned_parent_lock,
        verify_harness_closure as verify_harness_closure,
        verify_utf8_iter_retention as verify_utf8_iter_retention,
    )
    from update_html_performance_harness_lock import retention_plan as retention_plan, verify_retained_packages as verify_retained_packages
finally:
    sys.path.remove(_loader_root)
