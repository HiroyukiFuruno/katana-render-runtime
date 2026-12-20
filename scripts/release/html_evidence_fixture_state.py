from __future__ import annotations

import json
import re
from pathlib import Path
from html_evidence_values import require


def _fixture_expected_state(fixture: Path) -> object:
    matches = re.findall(
        r'<script type="application/json" id="expected-state">([^<]*)</script>',
        fixture.read_text(encoding="utf-8"),
    )
    require(len(matches) == 1, "catalog fixture must contain one expected-state JSON script")
    return json.loads(matches[0])


def _same_json(left: object, right: object) -> bool:
    return json.dumps(left, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False) == json.dumps(
        right, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )
