"""GitHub が親ステップだけを返す HTML 公開検査の確認。"""
from __future__ import annotations

from module_proof import object_value

# 名前だけが同じ空のアクションを受理しないよう、内部の検査内容をツリーに結びつける。
REVIEWED_FILES = {
    ".github/workflows/html-native.yml": "1566c17f2fd478a82342569d1dc8b77423e949e6",
    ".github/actions/html-visual/action.yml": "ad2cbc631338aec9b2c5be968dfbf346203ee22f",
    ".github/actions/html-performance-setup/action.yml": "27cfb94d52ed0285704d869158e2e30a2bc9fdd7",
    ".github/actions/html-performance-capture/action.yml": "35e4c85aa7f1e08776469b308bf0a3d0539e5d82",
    "scripts/release/html-performance-publication-mode.sh": "a1e81c833919b1c81c747ad94f93a1651f466d89",
    "scripts/release/html-fidelity-policy.json": "4036cf438826bebeb78c1ea933cdd28491c12d7c",
}
VISUAL = {
    "Run actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1",
    "Run ./.github/actions/html-visual",
}
SETUP = {"Checkout exact measurement source", "Run ./.github/actions/html-performance-setup"}
CAPTURE = "Measure HTML on Apple Silicon"
REPORT = "Report local HTML performance evidence"


def verify_tree(payload: object, tree: object) -> None:
    result = object_value(payload, "HTML actions tree")
    entries = result.get("tree")
    if result.get("sha") != tree or result.get("truncated") is not False or not isinstance(entries, list):
        raise ValueError("HTML workflow source tree is incomplete")
    matched: set[str] = set()
    for raw in entries:
        entry = object_value(raw, "Git entry")
        path = entry.get("path")
        if not isinstance(path, str) or path not in REVIEWED_FILES:
            continue
        if (path in matched or entry.get("type") != "blob" or entry.get("mode") != "100644"
                or entry.get("sha") != REVIEWED_FILES[path]):
            raise ValueError(f"HTML validation source differs: {path}")
        matched.add(path)
    if matched != REVIEWED_FILES.keys():
        raise ValueError("HTML validation source missing")


def verify_steps(performance: set[str], visual: set[str], verification: set[str] | None) -> None:
    if not VISUAL <= visual:
        raise ValueError("missing Chrome comparison or checkout")
    if "Report local HTML visual evidence" in performance:
        raise ValueError("visual evidence cannot prove HTML performance")
    if verification is not None:
        if not SETUP <= verification or REPORT not in performance or CAPTURE in performance:
            raise ValueError("missing verified HTML performance reuse")
    elif REPORT in performance or not (SETUP | {CAPTURE}) <= performance:
        raise ValueError("missing complete HTML measurement")
