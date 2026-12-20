from __future__ import annotations

import json

from fingerprint_cases_fixture import ToolFingerprintFixture


class OrchestrationCases(ToolFingerprintFixture):
    def test_node_repl_metadata_is_bound_without_exposing_its_value(self) -> None:
        name = "NODE_REPL_TRUSTED_BROWSER_CLIENT_SHA256S"
        self.environment[name] = "first-fixture-value"
        first = self.collect()
        self.environment[name] = "second-fixture-value"
        second = self.collect()
        self.assertTrue(first["inputsCollected"])
        self.assertFalse(first["cacheable"])
        self.assertNotEqual(first["inventorySha256"], second["inventorySha256"])
        self.assertNotIn("first-fixture-value", json.dumps(first))
        self.assertNotIn("second-fixture-value", json.dumps(second))

    def test_diagnostics_expose_only_aggregate_digests_and_key_names(self) -> None:
        self.environment["CUSTOM_SECRET"] = "private-fixture"
        report = self.collect()
        self.assertTrue(report["inputsCollected"])
        self.assertNotIn("private-fixture", json.dumps(report))
        components = report["componentDigests"]
        self.assertIsInstance(components, dict)
        if not isinstance(components, dict):
            self.fail("component digest record missing")
        self.assertEqual(set(components), {"sources", "packages", "resolver", "bun",
                                           "configurationAbsence", "adapter", "semanticEnvironment"})
        names = report["semanticEnvironmentNames"]
        self.assertIsInstance(names, list)
        if not isinstance(names, list):
            self.fail("environment key names missing")
        self.assertIn("CUSTOM_SECRET", names)

    def test_orchestration_metadata_is_not_semantic_input(self) -> None:
        first = self.collect()
        self.assertTrue(first["inputsCollected"])
        for name in (
            "MOON_TASK_HASH", "MOON_CACHE", "MOON_CACHE_CAS_VERIFY_INTEGRITY",
            "MOON_EXPERIMENT_CAS_OUTPUTS_CACHE", "CARGO_CAPACITY_PROTECTED_REFS",
        ):
            with self.subTest(name=name):
                self.environment[name] = "orchestration-fixture"
                second = self.collect()
                self.assertEqual(first["inventorySha256"], second["inventorySha256"])
                del self.environment[name]

    def test_cleanup_scope_is_not_a_tool_fingerprint_input(self) -> None:
        first = self.collect()
        self.assertTrue(first["inputsCollected"])
        for scope in ("run-one", "run-two"):
            with self.subTest(cleanup_scope=scope):
                self.environment["WORKSPACE_RUST_CLEANUP_SCOPE"] = scope
                self.assertEqual(first["inventorySha256"], self.collect()["inventorySha256"])
        del self.environment["WORKSPACE_RUST_CLEANUP_SCOPE"]
        self.environment["WORKSPACE_RUST_CLEANUP_SCOPE_OTHER"] = "run-one"
        self.assertNotEqual(first["inventorySha256"], self.collect()["inventorySha256"])

    def test_moon_color_zero_matches_absent_semantic_environment(self) -> None:
        without_color = self.collect()
        self.environment["MOON_COLOR"] = "0"
        with_color = self.collect()

        self.assertTrue(without_color["inputsCollected"])
        self.assertTrue(with_color["inputsCollected"])
        without_components = without_color["componentDigests"]
        with_components = with_color["componentDigests"]
        self.assertIsInstance(without_components, dict)
        self.assertIsInstance(with_components, dict)
        if not isinstance(without_components, dict) or not isinstance(with_components, dict):
            self.fail("component digest record missing")
        self.assertEqual(without_components["semanticEnvironment"],
                         with_components["semanticEnvironment"])
        self.assertEqual(without_color["semanticEnvironmentNames"],
                         with_color["semanticEnvironmentNames"])
        self.assertEqual(without_color["inventorySha256"], with_color["inventorySha256"])

    def test_dispatcher_roles_are_not_semantic_inputs(self) -> None:
        name = "KRR_RUNTIME_CAS_OPERATION"
        first = self.collect()
        self.assertTrue(first["inputsCollected"])
        for value in ("identity:runtime-unused-tool-fingerprint", "validate-all", "ensure-all"):
            with self.subTest(role=value):
                self.environment[name] = value
                report = self.collect()
                self.assertEqual(first["inventorySha256"], report["inventorySha256"])
        del self.environment[name]

    def test_retry_bookkeeping_is_not_semantic_input(self) -> None:
        first = self.collect()
        self.assertTrue(first["inputsCollected"])
        for attempt, total in (("0", "1"), ("1", "3")):
            with self.subTest(attempt=attempt, total=total):
                self.environment["MOON_TASK_RETRY_ATTEMPT"] = attempt
                self.environment["MOON_TASK_RETRY_TOTAL"] = total
                report = self.collect()
                self.assertEqual(first["inventorySha256"], report["inventorySha256"])
        del self.environment["MOON_TASK_RETRY_ATTEMPT"]
        del self.environment["MOON_TASK_RETRY_TOTAL"]

    def test_semantic_and_unknown_environment_changes_are_bound(self) -> None:
        first = self.collect()
        self.assertTrue(first["inputsCollected"])
        for name, value in (("PATH", "/other/bin"), ("TZ", "Asia/Tokyo"),
                            ("MOON_UNDECLARED", "fixture"), ("CARGO_UNDECLARED", "fixture"),
                            ("MOON_TASK_RETRY_UNKNOWN", "fixture"),
                            ("KRR_UNDECLARED", "fixture")):
            with self.subTest(name=name):
                old = self.environment.get(name)
                self.environment[name] = value
                changed = self.collect()
                self.assertNotEqual(first["inventorySha256"], changed["inventorySha256"])
                if old is None:
                    del self.environment[name]
                else:
                    self.environment[name] = old
