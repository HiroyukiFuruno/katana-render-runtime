from __future__ import annotations

import ast
import subprocess
import tempfile
import textwrap
from pathlib import Path
from release_workflow_cases_base import ReleaseWorkflowContractBase


from module_asset_package import DRAWIO, MANIFESTS, PAYLOAD, verify_assets


class ReleaseWorkflowPackagesContractTest(ReleaseWorkflowContractBase):
    def test_preflight_keeps_strict_unpublished_package_gate(self) -> None:
        self.assertRegex(
            self.justfile,
            r"(?m)^release-verify: release-target-check html-performance-publication-check$",
        )
        for workflow, name in (
            (self.preflight, "Release check"),
            (self.ci, "Release preflight checks"),
        ):
            premerge_step = self.workflow_step(workflow, name)
            self.assertNotIn("ALLOW_PUBLISHED_PREFIX", premerge_step)

    def test_internal_dependency_check_rejects_package_version_drift(self) -> None:
        script = Path(__file__).parent / "verify-internal-dependencies.sh"
        manifests = {
            "Cargo.toml": """[workspace]
members = ["crates/katana-render-runtime-assets", "crates/katana-render-runtime", "crates/katana-render-runtime-cli"]

[workspace.package]
version = "0.4.23"

[workspace.dependencies]
katana-render-runtime-assets = { path = "crates/katana-render-runtime-assets", version = "=0.4.23" }
katana-render-runtime = { path = "crates/katana-render-runtime", version = "0.4.23" }
""",
            "crates/katana-render-runtime-assets/Cargo.toml": """[package]
name = "katana-render-runtime-assets"
version.workspace = true
""",
            "crates/katana-render-runtime/Cargo.toml": """[package]
name = "katana-render-runtime"
version.workspace = true

[dependencies]
katana-render-runtime-assets = { workspace = true }
""",
            "crates/katana-render-runtime-cli/Cargo.toml": """[package]
name = "katana-render-runtime-cli"
version.workspace = true

[dependencies]
katana-render-runtime = { workspace = true }
""",
        }

        def run_check(
            package_version_line: str = "version.workspace = true",
            asset_dependency_requirement: str = "=0.4.23",
        ) -> subprocess.CompletedProcess[str]:
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                for relative, content in manifests.items():
                    path = root / relative
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(content, encoding="utf-8")
                workspace_manifest = root / "Cargo.toml"
                workspace_manifest.write_text(
                    manifests["Cargo.toml"].replace(
                        'version = "=0.4.23"',
                        f'version = "{asset_dependency_requirement}"',
                    ),
                    encoding="utf-8",
                )
                cli_manifest = root / "crates/katana-render-runtime-cli/Cargo.toml"
                cli_manifest.write_text(
                    manifests["crates/katana-render-runtime-cli/Cargo.toml"].replace(
                        "version.workspace = true", package_version_line
                    ),
                    encoding="utf-8",
                )
                return subprocess.run(
                    ["bash", str(script), "0.4.23"],
                    cwd=root,
                    capture_output=True,
                    text=True,
                    check=False,
                )

        with self.subTest(case="matching workspace version"):
            passed = run_check("version.workspace = true")
            self.assertEqual(passed.returncode, 0, passed.stderr)
        with self.subTest(case="exact assets version requirement"):
            exact = run_check()
            self.assertEqual(exact.returncode, 0, exact.stderr)
        with self.subTest(case="bare caret assets version requirement"):
            bare_caret = run_check(asset_dependency_requirement="0.4.23")
            self.assertNotEqual(bare_caret.returncode, 0)
            self.assertIn("must use exact version =0.4.23", bare_caret.stderr)
        with self.subTest(case="stale exact assets version requirement"):
            stale_exact = run_check(asset_dependency_requirement="=0.4.24")
            self.assertNotEqual(stale_exact.returncode, 0)
            self.assertIn("must use exact version =0.4.23", stale_exact.stderr)
        with self.subTest(case="explicit stale package version"):
            mismatch = run_check(package_version_line='version = "0.4.24"')
            self.assertNotEqual(mismatch.returncode, 0)
            self.assertIn("inherit the workspace package version", mismatch.stderr)
        with self.subTest(case="missing package version"):
            missing = run_check(package_version_line="")
            self.assertNotEqual(missing.returncode, 0)
            self.assertIn("inherit the workspace package version", missing.stderr)

    def test_runtime_package_asset_check_rejects_drawio_source_and_compressed_copy(
        self,
    ) -> None:
        start = self.justfile.index("runtime-package-asset-check:")
        end = self.justfile.index(
            "# Verify repository hook and release cleanup contracts", start
        )
        recipe = self.justfile[start:end]
        self.assertIn("python3 -B scripts/release/module_packages.py assets", recipe)
        for name in ("drawio.min.js", "drawio.min.js.br"):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "duplicate Draw.io"):
                verify_assets(MANIFESTS | {f"{DRAWIO}/{name}"}, PAYLOAD)

        release_start = self.justfile.index("release-verify:")
        release_end = self.justfile.index(
            "# Verify completed OpenSpec changes", release_start
        )
        release_recipe = self.justfile[release_start:release_end]
        self.assertIn('"assets/licenses/drawio/LICENSE"', release_recipe)
        self.assertIn('"vendor/drawio/{{DRAWIO_JS_VERSION}}/LICENSE"', release_recipe)

    def test_installation_verifies_published_cli_on_clean_native_runners(self) -> None:
        workflow = Path(__file__).parents[2] / ".github/workflows/published-install.yml"
        install = workflow.read_text(encoding="utf-8")
        for owner, needs, tag in (
            (self.release, "[release-context, release]", "needs.release-context.outputs.version"),
            (self.retry, "publish", "inputs.version"),
        ):
            with self.subTest(route=needs):
                job = owner.split("\n  verify-installation:\n", 1)[1]
                self.assertIn(f"needs: {needs}\n", job)
                self.assertIn("uses: ./.github/workflows/published-install.yml", job)
                self.assertIn("tag: ${{ " + tag + " }}", job)
                self.assertIn("permissions: {}", job)
        self.assertIn("fail-fast: false", install)
        for os_name, cpu in (("ubuntu", "X64"), ("windows", "X64"), ("macos", "ARM64")):
            self.assertIn(f"os: {os_name}-latest, arch: {cpu}", install)
        self.assertNotIn("actions/checkout", install)
        self.assertNotIn("rust-cache", install)
        self.assertNotIn("secrets.", install)
        self.assertNotIn("continue-on-error", install)
        body = textwrap.dedent(install.rsplit("run: |\n", 1)[1])
        ast.parse(body.split("<<'PY'\n", 1)[1].rsplit("\nPY", 1)[0])
        for check in ('"cargo", "install", "katana-render-runtime-cli"', '"=" + version, "--locked"',
                      '"CARGO_HOME": str(root / "cargo")', 'exe, "--version"', 'exe, "mermaid", "render"',
                      'output.read_text(encoding="utf-8")'):
            self.assertIn(check, body)
