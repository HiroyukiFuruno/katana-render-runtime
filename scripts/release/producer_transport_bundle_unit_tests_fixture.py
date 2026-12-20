from __future__ import annotations

import unittest
from pathlib import Path
import produce_html_performance_evidence as typed_producer
import verify_html_performance_evidence as gate
from producer_gate_fixture import producer


class TransportBundleUnitTestsFixture(unittest.TestCase):
    def capacity_binding(self, root: Path) -> typed_producer.CapacityBinding:
        document, state, registry = (root / name for name in
                                     ("binding.json", "state.json", "registry.json"))
        for path in (document, state, registry):
            path.write_text(path.name)
        return producer.CapacityBinding(
            document, gate.sha256(document), state, gate.sha256(state),
            registry, gate.sha256(registry), (),
        )
