from __future__ import annotations

import unittest
from collections.abc import Callable
from performance_gate_fixture import JsonObject
from performance_gate_fixture import gate


class PerformanceJsonBoundaryTestJsonContainerAndTextCases(unittest.TestCase):
    def test_json_container_and_text_shapes_reject_invalid_values(self) -> None:
        document: JsonObject = {"field": "value"}
        array: list[object] = [document]
        self.assertIs(gate._object(document, "document"), document)
        self.assertIs(gate._array(array, "array"), array)
        self.assertEqual(gate._text("0", "text"), "0")
        scenarios: tuple[tuple[Callable[[object, str], object], tuple[object, ...]], ...] = (
            (gate._object, (None, [], "{}", {1: "value"})),
            (gate._array, (None, {}, "[]", (1,))),
            (gate._text, (None, 0, True, [], b"text")),
        )
        for validator, values in scenarios:
            for value in values:
                with self.subTest(validator=validator.__name__, value=value), self.assertRaises(ValueError):
                    validator(value, "boundary")

    def test_integer_boundaries_reject_bool_and_coercion(self) -> None:
        for value in (True, False, 1.0, "1", None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                gate._integer(value, "integer")
            with self.subTest(source_size=value), self.assertRaises(ValueError):
                gate.records_map([{"path": "source.rs", "sha256": "a" * 64, "size": value}])
        for value in (0, -1, 7):
            self.assertEqual(gate._integer(value, "integer"), value)
        self.assertEqual(gate.records_map([{"path": "source.rs", "sha256": "a" * 64, "size": 0}]),
                         {"source.rs": ("a" * 64, 0)})

    def test_numeric_boundaries_preserve_numbers_and_reject_weak_coercion(self) -> None:
        invalid_values: tuple[object, ...] = (True, False, "1", "1.5", None, {})
        for value in invalid_values:
            with self.subTest(value=value), self.assertRaises(ValueError):
                gate._numeric(value, "numeric")
        for value in (0, -1, 1, 1.5):
            self.assertIs(gate._numeric(value, "numeric"), value)
        for value in (True, "1", None, 0, -1, float("nan"), float("inf")):
            sample: JsonObject = {"phases": {"cold_open": {"elapsed_ms": value, "peak_rss_bytes": 1}}}
            with self.subTest(elapsed_ms=value), self.assertRaises(ValueError):
                gate._phase_sample(sample, "cold_open")
        self.assertEqual(gate._number(1, "positive measurement"), 1.0)
