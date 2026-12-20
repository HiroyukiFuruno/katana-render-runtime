from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path
from release_workflow_cases_base import ReleaseWorkflowContractBase


class ReleaseWorkflowPackagesTest(ReleaseWorkflowContractBase):
    def test_release_package_plan_preserves_dependency_order_and_checks(self) -> None:
        packages = (
            "katana-render-runtime-assets",
            "katana-render-runtime",
            "katana-render-runtime-cli",
        )
        self.assertIn(
            'required = ["katana-render-runtime", "katana-render-runtime-cli"]',
            self.publisher,
        )
        self.assertIn("if parts >= (0, 4, 23):", self.publisher)
        self.assertIn(
            'required = ["katana-render-runtime-assets", *required]', self.publisher
        )
        self.assertIn("for name in required:", self.publisher)
        self.assertIn(
            'publish_if_needed "${package}"\n  wait_for_crate "${package}"',
            self.publisher,
        )

        unpublished = (
            Path(__file__).parent / "assert-crates-not-published.sh"
        ).read_text(encoding="utf-8")
        self.assertIn("packages=(" + " ".join(packages) + ")", unpublished)
        internal = (
            Path(__file__).parent / "verify-internal-dependencies.sh"
        ).read_text(encoding="utf-8")
        for dependency in packages[:2]:
            self.assertIn(dependency, internal)

        release_verify = self.justfile[
            self.justfile.index("release-verify:") : self.justfile.index(
                "# Verify completed OpenSpec changes"
            )
        ]
        self.assertIn(
            "package -p " + " -p ".join(packages) + " --locked --allow-dirty",
            release_verify,
        )
        self.assertIn(
            "python3 scripts/release/test_packaged_runtime.py", release_verify
        )
        self.assertIn('--version "{{VERSION_BARE}}"', release_verify)
        for package in packages:
            self.assertIn(f"verify-crate-size.sh {package}", release_verify)
        self.assertNotIn("publish -p", release_verify)

    def test_post_merge_release_publishes_in_tag_package_and_release_order(self) -> None:
        tag = self.release.index("- name: Create release tag")
        package = self.release.index("- name: Publish crates.io")
        public = self.release.index("- name: Publish complete GitHub Release")
        cleanup = self.release.index("- name: Cleanup published release state")
        self.assertLess(tag, package)
        self.assertLess(package, public)
        self.assertLess(public, cleanup)
        self.assertNotIn("Release target check", self.release)
        self.assertNotIn("Verify release package", self.release)
        self.assertIn(
            'bash scripts/release/assert-crates-not-published.sh "{{VERSION}}"',
            self.justfile,
        )

        guard = Path(__file__).parent / "assert-crates-not-published.sh"
        packages = [
            "katana-render-runtime-assets",
            "katana-render-runtime",
            "katana-render-runtime-cli",
        ]
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            scripts = root / "scripts/release"
            scripts.mkdir(parents=True)
            (scripts / guard.name).write_bytes(guard.read_bytes())
            (scripts / "verify-version.sh").write_text(
                '#!/usr/bin/env bash\necho "version_bare=${1#v}"\n',
                encoding="utf-8",
            )
            cargo_bin = root / "bin"
            cargo_bin.mkdir()
            cargo = cargo_bin / "cargo"
            cargo.write_text(
                "#!/usr/bin/env python3\n"
                "import os, sys\n"
                "package = sys.argv[2].split('@')[0]\n"
                "published = os.environ.get('PUBLISHED', '').split(',')\n"
                "failed = os.environ.get('REGISTRY_FAILURE', '').split(',')\n"
                "if package in failed:\n"
                " print('error: registry request failed', file=sys.stderr); sys.exit(101)\n"
                "if package in published:\n"
                " sys.exit(0)\n"
                "print('error: could not find package in registry', file=sys.stderr); sys.exit(101)\n",
                encoding="utf-8",
            )
            cargo.chmod(0o755)

            def run(
                published: list[str],
                *,
                allow_prefix: bool = True,
                registry_failure: list[str] | None = None,
            ) -> subprocess.CompletedProcess[str]:
                environment = os.environ.copy()
                environment.update(
                    {
                        "PATH": f"{cargo_bin}:{environment['PATH']}",
                        "PUBLISHED": ",".join(published),
                        "REGISTRY_FAILURE": ",".join(registry_failure or []),
                    }
                )
                if allow_prefix:
                    environment["ALLOW_PUBLISHED_PREFIX"] = "true"
                else:
                    environment.pop("ALLOW_PUBLISHED_PREFIX", None)
                return subprocess.run(
                    ["bash", str(scripts / guard.name), "v0.4.23"],
                    cwd=root,
                    env=environment,
                    capture_output=True,
                    text=True,
                    check=False,
                )

            for prefix_length in range(4):
                with self.subTest(prefix_length=prefix_length):
                    result = run(packages[:prefix_length])
                    self.assertEqual(result.returncode, 0, result.stderr)
            for gap in (
                [packages[1]],
                [packages[2]],
                [packages[0], packages[2]],
                packages[1:],
            ):
                with self.subTest(gap=gap):
                    result = run(gap)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("already published", result.stderr)
            strict = run([packages[0]], allow_prefix=False)
            self.assertNotEqual(strict.returncode, 0)
            self.assertIn("already published", strict.stderr)
            for registry_package in packages:
                with self.subTest(registry_failure=registry_package):
                    registry_error = run([], registry_failure=[registry_package])
                    self.assertNotEqual(registry_error.returncode, 0)
                    self.assertIn("Could not determine", registry_error.stderr)
