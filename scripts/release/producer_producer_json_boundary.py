from __future__ import annotations

import json
import io
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import html_performance_frozen_binary as binary_freeze
import produce_html_performance_evidence as typed_producer
import verify_html_performance_evidence as gate


class ProducerJsonBoundaryUnitTests(unittest.TestCase):
    def test_missing_or_invalid_no_follow_api_rejects_without_open(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            source = root / "binary"
            source.write_bytes(b"portable unit input")
            for value in (None, False, True, 0, -1, "64"):
                with self.subTest(value=value), patch.object(os, "O_NOFOLLOW", value, create=True), \
                        patch.object(os, "open") as opened:
                    with self.assertRaisesRegex(ValueError, "no-follow"):
                        binary_freeze.freeze_binary(source, root / "frozen/binary")
                    opened.assert_not_called()
                    self.assertFalse((root / "frozen").exists())

    def test_worker_header_keeps_native_float_scale_and_rejects_bad_shapes(self) -> None:
        viewport: typed_producer.Viewport = {"width": 1280, "height": 900, "scale": 1}
        native: dict[str, object] = {"sample": 0, "viewport": {"width": 1280, "height": 900, "scale": 1.0},
                                     "native_extra": ["preserved"]}
        payload = typed_producer.worker_sample(json.dumps(native).encode(), 0, viewport)
        self.assertEqual(payload, native)
        self.assertIsInstance(gate._object(payload["viewport"], "viewport")["scale"], float)
        invalid: list[object] = [None, [], True]
        sample_cases: list[object] = [True, False, "0", 0.0, None, []]
        for sample in sample_cases:
            invalid.append({**native, "sample": sample})
        viewport_cases: list[object] = [None, [], True, {"width": "1280", "height": 900, "scale": 1},
                       {"width": 1280.0, "height": 900, "scale": 1},
                       {"width": 1280, "height": 900, "scale": True},
                       {"width": 1280, "height": 900, "scale": "1"}]
        for actual in viewport_cases:
            invalid.append({**native, "viewport": actual})
        for value in invalid:
            with self.subTest(value=value), self.assertRaises((ValueError, KeyError)):
                typed_producer.worker_sample(json.dumps(value).encode(), 0, viewport)
        duplicate = b'{"sample":0,"sample":0,"viewport":{"width":1280,"height":900,"scale":1}}'
        with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
            typed_producer.worker_sample(duplicate, 0, viewport)

    def test_command_preserves_channels_and_arguments_without_output_coercion(self) -> None:
        cases: list[tuple[bool, object, bool]] = [
            (True, "tool version", True), (False, b"worker JSON", True),
            (True, b"tool version", False), (False, "worker JSON", False),
            (True, None, False), (False, True, False), (False, [b"worker"], False),
        ]
        cwd = Path("/unit/root")
        environment = {"UNIT": "value"}
        for text, output, accepted in cases:
            with self.subTest(text=text, output=output), patch.object(typed_producer, "_measurement_command",
                    return_value=subprocess.CompletedProcess(["unit"], 0, b"raw" if text else output)) as run, \
                    patch.object(io, "TextIOWrapper") as decoder:
                decoder.return_value.__enter__.return_value.read.return_value = output
                def call(text_value: bool = text) -> str | bytes:
                    if text_value:
                        return typed_producer.command(["unit"], text=True, cwd=cwd, env=environment,
                                                      role="tool-query", log_directory=Path("/unit/logs"))
                    return typed_producer.command(["unit"], cwd=cwd, env=environment,
                                                  role="worker", log_directory=Path("/unit/logs"))
                if accepted:
                    self.assertIs(call(), output)
                else:
                    with self.assertRaises(ValueError):
                        call()
                run.assert_called_once_with(["unit"], cwd=cwd, env=environment,
                                            role="tool-query" if text else "worker",
                                            log_directory=Path("/unit/logs"))

    def test_interaction_state_rejects_boolean_integer_and_mapping_coercion(self) -> None:
        checksum = "a" * 64
        accepted = {"inputSha256": checksum, "states": {"js": {"expanded": True, "result": "opened"}}}
        typed_producer.validate_interaction(accepted, checksum)
        invalid: list[object] = [None, [], {"inputSha256": checksum, "states": []},
                                {"inputSha256": checksum, "states": {"js": False}},
                                {"inputSha256": "b" * 64, "states": accepted["states"]}]
        expanded_cases: list[object] = [1, "true", [], None, False]
        for expanded in expanded_cases:
            invalid.append({"inputSha256": checksum, "states": {"js": {"expanded": expanded, "result": "opened"}}})
        for value in invalid:
            with self.subTest(value=value), self.assertRaises((ValueError, KeyError)):
                typed_producer.validate_interaction(value, checksum)
