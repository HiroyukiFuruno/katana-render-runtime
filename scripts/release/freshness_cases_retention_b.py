from freshness_svg_case import CasesMixin
from types import SimpleNamespace
import contextlib
from freshness_test_support import freshness
import io
from unittest.mock import patch


class RetentionCasesB(CasesMixin):
    def test_dependency_freshness_reports_invalid_utf8_iter_retention(self) -> None:
        stdout, stderr = io.StringIO(), io.StringIO()
        with (
            patch.object(freshness, "verify_current_utf8_iter_retention",
                         side_effect=ValueError("root Cargo.lock does not retain the immutable utf8_iter package")),
            contextlib.redirect_stdout(stdout),
            contextlib.redirect_stderr(stderr),
        ):
            result = freshness.main([str(self.root)])
        self.assertEqual(result, 1)
        self.assertIn("utf8_iter package", stderr.getvalue())

    def test_cargo_update_dry_run_forces_plain_output_when_workflow_enables_color(self) -> None:
        completed = SimpleNamespace(
            returncode=0,
            stdout="Locking 1 package to latest compatible version\n",
            stderr="",
        )
        with patch.dict("os.environ", {"CARGO_TERM_COLOR": "always"}), patch.object(
            freshness.subprocess, "run", return_value=completed
        ) as run:
            self.assertFalse(freshness.rust_lock_is_latest_compatible(self.root))

        command = run.call_args.args[0]
        self.assertIn("--color=never", command)

    def test_rust_metadata_retains_direct_and_transitive_resolution(self) -> None:
        metadata = self.metadata_for_direct_serde()
        metadata["resolve"]["nodes"][0]["deps"][0]["name"] = "renamed-serde"
        metadata["packages"].append(
            {
                "id": "registry+https://github.com/rust-lang/crates.io-index#serde@2.0.0",
                "name": "serde",
                "version": "2.0.0",
                "source": "registry+https://github.com/rust-lang/crates.io-index",
            }
        )
        result, _, stderr = self.run_check(self.clean_responses(), metadata)
        self.assertEqual(result, 0, stderr)

    def test_transitive_rust_metadata_is_accepted_when_cargo_resolution_is_fresh(self) -> None:
        metadata = self.metadata_for_direct_serde()
        transitive_id = "registry+https://github.com/rust-lang/crates.io-index#itoa@1.0.0"
        metadata["packages"].append(
            {"id": transitive_id, "name": "itoa", "version": "1.0.0", "source": "registry+https://github.com/rust-lang/crates.io-index"}
        )
        serde_id = metadata["resolve"]["nodes"][0]["deps"][0]["pkg"]
        metadata["resolve"]["nodes"].extend(
            [{"id": serde_id, "deps": [{"name": "itoa", "pkg": transitive_id}]}, {"id": transitive_id, "deps": []}]
        )
        result, _, stderr = self.run_check(self.clean_responses(), metadata)
        self.assertEqual(result, 0, stderr)

    def test_direct_rust_dependency_uses_resolved_package_id_not_dependency_name(self) -> None:
        metadata = self.metadata_for_direct_serde()
        dependency = metadata["resolve"]["nodes"][0]["deps"][0]
        dependency["name"] = "serde_legacy"
        metadata["packages"].append(
            {
                "id": "registry+https://github.com/rust-lang/crates.io-index#serde@2.0.0",
                "name": "serde",
                "version": "2.0.0",
                "source": "registry+https://github.com/rust-lang/crates.io-index",
            }
        )
        result, _, stderr = self.run_check(self.clean_responses(), metadata)
        self.assertEqual(result, 0, stderr)

    def test_missing_direct_package_metadata_fails_closed(self) -> None:
        metadata = self.metadata_for_direct_serde()
        metadata["resolve"]["nodes"][0]["deps"][0]["pkg"] = "missing-package-id"
        result, _, stderr = self.run_check(self.clean_responses(), metadata)
        self.assertEqual(result, 1)
        self.assertIn("direct Rust package missing from cargo metadata", stderr)
