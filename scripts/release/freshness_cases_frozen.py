import freshness_history
import freshness_js
from freshness_svg_case import CasesMixin
from types import SimpleNamespace
from freshness_test_support import freshness
import hashlib
from unittest.mock import patch


class FrozenCases(CasesMixin):
    def _assert_frozen_rust_requires_exact_inputs(
        self, constant_name: str, observed: str
    ) -> None:
        contents = {
            path: path.as_posix().encode() for path in getattr(freshness, constant_name)
        }
        expected = {path: hashlib.sha256(data).hexdigest() for path, data in contents.items()}
        for path, data in contents.items():
            target = self.root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)

        with (patch.object(freshness_history, constant_name, expected),
              patch.object(freshness.subprocess, "run") as resolver):
            resolver.return_value = SimpleNamespace(returncode=0, stdout=observed, stderr="")
            self.assertTrue(freshness.rust_lock_is_latest_compatible(self.root))
            resolver.assert_not_called()
            for path, data in contents.items():
                with self.subTest(path=path):
                    target = self.root / path
                    target.write_bytes(b"changed")
                    self.assertFalse(freshness.rust_lock_is_latest_compatible(self.root))
                    target.write_bytes(data)
            self.assertEqual(resolver.call_count, len(contents))

    def test_stale_rust_lock_rejects_release_with_repair_command(self) -> None:
        result, _, stderr = self.run_check(self.clean_responses(), rust_fresh=False)
        self.assertEqual(result, 1)
        self.assertIn("Rust Cargo.lock is not at the latest compatible resolution", stderr)
        self.assertIn("just depends-update-all", stderr)

    def test_v0425_frozen_rust_requires_exact_inputs(self) -> None:
        self._assert_frozen_rust_requires_exact_inputs(
            "V0425_FROZEN_RUST_CURRENT",
            "Locking 2 packages to latest compatible versions\n"
            "    Updating rustc-hash v2.1.3 -> v2.1.4\n"
            "    Updating which v8.0.6 -> v8.0.7\n",
        )

    def test_v0426_frozen_rust_requires_exact_inputs(self) -> None:
        self._assert_frozen_rust_requires_exact_inputs(
            "V0426_FROZEN_RUST_CURRENT",
            "     Locking 1 packages to latest compatible versions\n"
            "    Updating serde_json v1.0.154 -> v1.0.156\n",
        )

    def _assert_frozen_rust_and_runtime_require_exact_inputs(
        self,
        rust_constant_name: str,
        runtime_constant_name: str,
        *,
        verify_rust_resolution: bool,
        verify_runtime_on_rust_change: bool,
    ) -> None:
        rust_contents = {
            path: path.as_posix().encode()
            for path in getattr(freshness, rust_constant_name)
        }
        runtime_contents = {
            path: path.as_posix().encode()
            for path in getattr(freshness, runtime_constant_name)
        }
        for path, data in {**rust_contents, **runtime_contents}.items():
            destination = self.root / path
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
        rust_hashes = {
            path: hashlib.sha256(data).hexdigest() for path, data in rust_contents.items()
        }
        runtime_hashes = {
            path: hashlib.sha256(data).hexdigest() for path, data in runtime_contents.items()
        }

        with (patch.object(freshness_history, rust_constant_name, rust_hashes),
              patch.object(freshness_history, runtime_constant_name, runtime_hashes)):
            if verify_rust_resolution:
                self.assertTrue(freshness._is_verified_frozen_rust_resolution(self.root))
            self.assertTrue(freshness._is_verified_frozen_runtime_assets(self.root))
            for path, data in rust_contents.items():
                with self.subTest(rust_path=path):
                    (self.root / path).write_bytes(b"changed")
                    if verify_rust_resolution:
                        self.assertFalse(freshness._is_verified_frozen_rust_resolution(self.root))
                    if verify_runtime_on_rust_change:
                        self.assertFalse(freshness._is_verified_frozen_runtime_assets(self.root))
                    (self.root / path).write_bytes(data)

            for path, data in runtime_contents.items():
                with self.subTest(runtime_path=path):
                    (self.root / path).write_bytes(b"changed")
                    self.assertFalse(freshness._is_verified_frozen_runtime_assets(self.root))
                    (self.root / path).write_bytes(data)

    def test_frozen_rust_requires_exact_manifests_and_lockfiles(self) -> None:
        contents = {
            name: name.as_posix().encode() for name in freshness.V0424_FROZEN_RUST_CURRENT
        }
        expected = {name: hashlib.sha256(data).hexdigest() for name, data in contents.items()}
        for name, data in contents.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)

        with (patch.object(freshness_history, "V0424_FROZEN_RUST_CURRENT", expected),
              patch.object(freshness.subprocess, "run") as resolver):
            resolver.return_value.returncode = 0
            resolver.return_value.stdout = ""
            resolver.return_value.stderr = "Locking 1 package to latest compatible version"
            self.assertTrue(freshness.rust_lock_is_latest_compatible(self.root))
            resolver.assert_not_called()

            for name, data in contents.items():
                with self.subTest(path=name):
                    path = self.root / name
                    path.write_bytes(b"changed")
                    self.assertFalse(freshness.rust_lock_is_latest_compatible(self.root))
                    self.assertIn("--dry-run", resolver.call_args.args[0])
                    path.write_bytes(data)
                    resolver.reset_mock()

    def test_frozen_v0424_inputs_require_exact_rust_and_runtime_closures(self) -> None:
        self._assert_frozen_rust_and_runtime_require_exact_inputs(
            "V0424_FROZEN_RUST_CURRENT",
            "V0424_FROZEN_RUNTIME_CURRENT",
            verify_rust_resolution=True,
            verify_runtime_on_rust_change=True,
        )

    def test_frozen_v0426_inputs_require_exact_rust_and_runtime_assets(self) -> None:
        self._assert_frozen_rust_and_runtime_require_exact_inputs(
            "V0426_FROZEN_RUST_CURRENT",
            "V0426_FROZEN_RUNTIME_CURRENT",
            verify_rust_resolution=False,
            verify_runtime_on_rust_change=True,
        )
    def test_frozen_v0424_candidate_skips_direct_and_runtime_latest_queries(self) -> None:
        with (patch.object(freshness, "_is_verified_frozen_rust_resolution", return_value=True),
              patch.object(freshness, "_is_verified_frozen_runtime_assets", return_value=True)):
            result, _, stderr = self.run_check({})
        self.assertEqual(result, 0, stderr)

    def test_v0425_bun_retention_requires_exact_rust_and_javascript_inputs(self) -> None:
        current = (b"current manifest", b"current lock")
        with (patch.object(freshness_history, "_has_exact_frozen_inputs", return_value=True) as rust,
              patch.object(freshness_history, "V0425_FROZEN_BUN_CURRENT",
                           tuple(hashlib.sha256(data).hexdigest() for data in current))):
            self.assertTrue(freshness._is_verified_v0425_bun_freeze(self.root, current))
            for index in range(2):
                changed_current = tuple(b"changed" if i == index else data for i, data in enumerate(current))
                self.assertFalse(freshness._is_verified_v0425_bun_freeze(self.root, changed_current))
            rust.return_value = False
            self.assertFalse(freshness._is_verified_v0425_bun_freeze(self.root, current))

    def test_v0426_bun_retention_requires_exact_rust_and_javascript_inputs(self) -> None:
        current = (b"current manifest", b"current lock")
        with (patch.object(freshness_history, "_has_exact_frozen_inputs", return_value=True) as rust,
              patch.object(freshness_history, "V0426_FROZEN_BUN_CURRENT",
                           tuple(hashlib.sha256(data).hexdigest() for data in current))):
            self.assertTrue(freshness._is_verified_v0426_bun_freeze(self.root, current))
            for index in range(2):
                changed_current = tuple(b"changed" if i == index else data for i, data in enumerate(current))
                self.assertFalse(freshness._is_verified_v0426_bun_freeze(self.root, changed_current))
            rust.return_value = False
            self.assertFalse(freshness._is_verified_v0426_bun_freeze(self.root, current))

    def test_frozen_js_requires_exact_inputs_and_release_version(self) -> None:
        current = (b"current manifest", b"current lock")
        current_hashes = tuple(hashlib.sha256(data).hexdigest() for data in current)
        manifest = self.root / "Cargo.toml"
        manifest.write_text('[workspace.package]\nversion = "0.4.24"\n', encoding="utf-8")
        (self.root / "package.json").write_bytes(current[0])
        (self.root / "bun.lock").write_bytes(current[1])
        with (patch.object(freshness_history, "V0424_FROZEN_BUN_CURRENT", current_hashes),
              patch.object(freshness_js, "verify_moon_version_pins"),
              patch.object(freshness.subprocess, "run") as resolver):
            resolver.return_value.returncode = 0
            self.assertTrue(freshness.js_lock_is_latest_compatible(self.root))
            resolver.assert_not_called()
            for changed in ((b"different manifest", current[1]), (current[0], b"different lock")):
                self.assertFalse(freshness._is_verified_frozen_js_resolution(self.root, changed))
            manifest.write_text('[workspace.package]\nversion = "0.4.25"\n', encoding="utf-8")
            self.assertTrue(freshness.js_lock_is_latest_compatible(self.root))
            self.assertEqual(resolver.call_args.args[0], ["bun", "update", "--latest", "!@moonrepo/*"])
            resolver.reset_mock()
            (self.root / "bun.lock").write_bytes(b"different lock")
            manifest.unlink()
            self.assertTrue(freshness.js_lock_is_latest_compatible(self.root))
            self.assertEqual(resolver.call_args.args[0], ["bun", "update", "--latest", "!@moonrepo/*"])
