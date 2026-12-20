from __future__ import annotations

import json

import cargo_capacity_guard_native_cli_observation as observation
from capacity_state_cases_base import CapacityStateCases
from initialize_ci_capacity_state import write_html_performance_binding
import produce_html_performance_evidence as typed_producer


class CapacityBindingCases(CapacityStateCases):
    def test_ci_initializer_binds_only_the_physical_interaction_report(self) -> None:
        initialized = self.run_initializer(CI="true", GITHUB_ACTIONS="true")
        self.assertEqual(initialized.returncode, 0, initialized.stderr)

        report = self.root / "tmp" / "html-interaction-suite" / "krr.json"
        report.parent.mkdir(parents=True)
        report.write_bytes(b"same-run interaction report")

        result = self.run_initializer(
            "--interaction-report", str(report), CI="true", GITHUB_ACTIONS="true"
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        binding_directory = self.root / "tmp" / "html-performance-capacity"
        registry_path = binding_directory / "protected-refs.json"
        binding_path = binding_directory / "binding.json"
        self.assert_physical_interaction_record(report, registry_path)
        binding = json.loads(binding_path.read_text(encoding="utf-8"))
        self.assertEqual(binding["schema"], "krr-html-performance-capacity-binding-v1")
        self.assertEqual(binding["state"]["path"], str(self.bootstrap_state_path))
        self.assertEqual(binding["protectedRegistry"]["path"], str(registry_path))
        binding_sha = observation.file_record(binding_path)["sha256"]
        if not isinstance(binding_sha, str):
            self.fail("binding digest was not recorded")
        self.assertEqual(result.stdout.strip(), binding_sha)
        self.assert_binding_roundtrip(report, binding_path, registry_path, binding_sha)

    def test_ci_initializer_rejects_noncanonical_or_existing_binding_output(self) -> None:
        initialized = self.run_initializer(CI="true", GITHUB_ACTIONS="true")
        self.assertEqual(initialized.returncode, 0, initialized.stderr)

        report = self.root / "tmp" / "html-interaction-suite" / "krr.json"
        report.parent.mkdir(parents=True)
        report.write_bytes(b"same-run interaction report")
        other = self.root / "tmp" / "other-report.json"
        other.write_bytes(report.read_bytes())

        wrong_path = self.run_initializer(
            "--interaction-report", str(other), CI="true", GITHUB_ACTIONS="true"
        )
        self.assertNotEqual(wrong_path.returncode, 0)
        binding_directory = self.root / "tmp" / "html-performance-capacity"
        self.assertFalse(binding_directory.exists())

        binding_directory.mkdir()
        sentinel = binding_directory / "sentinel.json"
        sentinel.write_bytes(b"preserve")
        collision = self.run_initializer(
            "--interaction-report", str(report), CI="true", GITHUB_ACTIONS="true"
        )
        self.assertNotEqual(collision.returncode, 0)
        self.assertEqual(sentinel.read_bytes(), b"preserve")

    def test_managed_bindings_use_current_report_without_replacing_prior_files(self) -> None:
        initialized = self.run_initializer(CI="true", GITHUB_ACTIONS="true")
        self.assertEqual(initialized.returncode, 0, initialized.stderr)
        original_state = self.bootstrap_state_path.read_bytes()
        report = self.root / "tmp/html-interaction-suite/krr.json"
        report.parent.mkdir()
        snapshots = []
        for i in range(2):
            directory = self.root / "tmp/html-performance-retained" / f"run-{i}" / "capacity"
            directory.parent.mkdir(parents=True)
            report.write_bytes(f"interaction report {i}".encode())
            digest = write_html_performance_binding(str(self.root), report, directory=directory)
            binding = directory / "binding.json"
            registry = directory / "protected-refs.json"
            self.assert_physical_interaction_record(report, registry)
            self.assert_binding_roundtrip(report, binding, registry, digest)
            snapshots.append((binding, binding.read_bytes(), digest))
        self.assertEqual(self.bootstrap_state_path.read_bytes(), original_state)
        for path, payload, _digest in snapshots:
            self.assertEqual(path.read_bytes(), payload)
        prior_binding, _payload, prior_digest = snapshots[0]
        with self.assertRaisesRegex(RuntimeError, "pinned file changed"):
            typed_producer.load_capacity_binding(self.root, prior_binding, prior_digest)

    def test_isolated_catalog_binding_preserves_legacy_and_physical_identity(self) -> None:
        initialized = self.run_initializer(CI="true", GITHUB_ACTIONS="true")
        self.assertEqual(initialized.returncode, 0, initialized.stderr)
        legacy = self.root / "tmp/html-interaction-suite/krr.json"
        legacy.parent.mkdir()
        legacy.write_bytes(b"protected legacy")
        legacy_before = (legacy.stat().st_ino, legacy.read_bytes())
        catalog = self.root / "tmp/html-performance-stage90/run-1"
        report = catalog / "interaction/krr.json"
        report.parent.mkdir(parents=True)
        report.write_bytes(b"isolated interaction")
        directory = catalog / "capacity"

        digest = write_html_performance_binding(
            str(self.root), report, directory=directory, catalog_root=catalog
        )

        self.assertEqual((legacy.stat().st_ino, legacy.read_bytes()), legacy_before)
        self.assert_physical_interaction_record(report, directory / "protected-refs.json")
        self.assert_binding_roundtrip(report, directory / "binding.json",
                                      directory / "protected-refs.json", digest)
        replacement = report.with_name("replacement.json")
        replacement.write_bytes(report.read_bytes())
        replacement.replace(report)
        with self.assertRaisesRegex(RuntimeError, "physical|identity|changed"):
            typed_producer.load_capacity_binding(self.root, directory / "binding.json", digest)

    def test_isolated_catalog_requires_exact_opted_in_run_and_path(self) -> None:
        initialized = self.run_initializer(CI="true", GITHUB_ACTIONS="true")
        self.assertEqual(initialized.returncode, 0, initialized.stderr)
        stage = self.root / "tmp/html-performance-stage90"
        catalog = stage / "run-1"
        report = catalog / "interaction/krr.json"
        report.parent.mkdir(parents=True)
        report.write_bytes(b"interaction")
        cases = [
            (report, None),
            (report, stage / "run-2"),
            (catalog / "interaction/other.json", catalog),
            (report, stage),
            (report, stage / "nested/run-1"),
            (stage / "run-1/../run-1/interaction/krr.json", catalog),
        ]
        for candidate, requested_catalog in cases:
            with self.subTest(candidate=candidate, catalog=requested_catalog):
                with self.assertRaises((RuntimeError, OSError)):
                    write_html_performance_binding(
                        str(self.root), candidate, catalog_root=requested_catalog
                    )
        self.assertFalse((self.root / "tmp/html-performance-capacity").exists())

    def test_isolated_catalog_rejects_symlinks_at_each_report_component(self) -> None:
        initialized = self.run_initializer(CI="true", GITHUB_ACTIONS="true")
        self.assertEqual(initialized.returncode, 0, initialized.stderr)
        stage = self.root / "tmp/html-performance-stage90"
        stage.mkdir()
        real = self.root / "tmp/real-catalog"
        (real / "interaction").mkdir(parents=True)
        (real / "interaction/krr.json").write_bytes(b"interaction")
        linked_run = stage / "linked-run"
        linked_run.symlink_to(real, target_is_directory=True)
        linked_parent = stage / "linked-parent"
        linked_parent.mkdir()
        (linked_parent / "interaction").symlink_to(real / "interaction", target_is_directory=True)
        linked_file = stage / "linked-file"
        (linked_file / "interaction").mkdir(parents=True)
        (linked_file / "interaction/krr.json").symlink_to(real / "interaction/krr.json")
        for catalog in (linked_run, linked_parent, linked_file):
            with self.subTest(catalog=catalog):
                with self.assertRaises((RuntimeError, OSError)):
                    write_html_performance_binding(
                        str(self.root), catalog / "interaction/krr.json", catalog_root=catalog
                    )
        self.assertFalse((self.root / "tmp/html-performance-capacity").exists())
