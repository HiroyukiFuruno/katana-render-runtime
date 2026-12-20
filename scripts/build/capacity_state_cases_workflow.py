from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys

from pathlib import Path

from capacity_state_cases_base import CapacityStateCases


class CapacityWorkflowCases(CapacityStateCases):
    def write_recipe_python_shim(
        self, launcher: Path, script: Path, initializer_exit: int = 0
    ) -> None:
        script.write_text(
            "import json, os, sys\n"
            "from pathlib import Path\n"
            "args = sys.argv[1:]\n"
            "if args[0] == 'scripts/build/initialize_ci_capacity_state.py':\n"
            "    expected = ['--root', os.environ['KRR_TEST_ROOT'], '--interaction-report', "
            "os.environ['KRR_TEST_REPORT']]\n"
            "    if args[1:] != expected: raise SystemExit('initializer argv differs')\n"
            "    print('a' * 64)\n"
            f"    raise SystemExit({initializer_exit})\n"
            "elif args[:3] == ['scripts/release/run_html_performance.py', '--bootstrap', 'produce']:\n"
            "    root = os.environ['KRR_TEST_ROOT']\n"
            "    expected = [\n"
            "        'scripts/release/run_html_performance.py', '--bootstrap', 'produce',\n"
            "        '--repo', root,\n"
            "    ]\n"
            "    if os.environ['GITHUB_ACTIONS'] == 'true':\n"
            "        expected += ['--capacity-binding', str(Path(root) / 'tmp/html-performance-capacity/binding.json'),\n"
            "                     '--capacity-binding-sha256', 'a' * 64]\n"
            "    else: expected += ['--interaction-report', os.environ['KRR_TEST_REPORT']]\n"
            "    expected += ['--catalog-plan', os.environ['KRR_TEST_MANIFEST']]\n"
            "    if args != expected: raise SystemExit('producer argv differs')\n"
            "    Path(os.environ['KRR_TEST_CAPTURE']).write_text(json.dumps(args))\n"
            "    raise SystemExit(0)\n"
            "else: raise SystemExit('unexpected python command')\n",
            encoding="utf-8",
        )
        python_path = sys.executable.replace("\\", "/")
        launcher.write_text(
            "#!/usr/bin/env bash\n"
            f"exec {shlex.quote(python_path)} {shlex.quote(script.as_posix())} \"$@\"\n",
            encoding="utf-8",
        )
        launcher.chmod(0o755)

    def run_performance_recipe(
        self, initializer_exit: int = 0, *, manifest_exists: bool = True, github_actions: bool = True,
    ) -> tuple[subprocess.CompletedProcess[str], list[str] | None]:
        justfile = Path(__file__).resolve().parents[2] / "Justfile"
        fake_bin = self.root / "fake bin with spaces"
        fake_bin.mkdir()
        capture = fake_bin / "producer-argv.json"
        self.write_recipe_python_shim(
            fake_bin / "python3", fake_bin / "python shim.py", initializer_exit
        )
        manifest = self.root / "catalog-stage90-captures.json"
        if manifest_exists:
            manifest.write_text(
                json.dumps({"profile": "catalog-stage90-captures", "acceptance": False}),
                encoding="utf-8",
            )
        report = justfile.parent / "tmp" / "html-interaction-suite" / "krr.json"
        environment = os.environ.copy()
        environment["PATH"] = str(fake_bin) + os.pathsep + environment["PATH"]
        environment["KRR_TEST_ROOT"] = str(justfile.parent)
        environment["KRR_TEST_REPORT"] = str(report)
        environment["KRR_TEST_CAPTURE"] = str(capture)
        environment["KRR_TEST_MANIFEST"] = str(manifest)
        environment["GITHUB_ACTIONS"] = "true" if github_actions else "false"
        just_executable = shutil.which("just")
        if just_executable is None:
            raise FileNotFoundError("just executable was not found")
        just_path = Path(just_executable)
        just_command = [just_executable]
        with just_path.open("rb") as source:
            if source.read(128).startswith(b"#!/usr/bin/env python"):
                just_command.insert(0, sys.executable)
        result = subprocess.run(
            [
                *just_command,
                "--justfile",
                str(justfile),
                "html-performance-evidence-produce",
                str(manifest),
            ],
            cwd=justfile.parent,
            env=environment,
            text=True,
            capture_output=True,
            check=False,
        )
        forwarded = (
            json.loads(capture.read_text(encoding="utf-8")) if capture.exists() else None
        )
        return result, forwarded

    def assert_performance_workflow_order(self, justfile: Path) -> None:
        from ci_contract_workflow import legacy_ci

        workflow_source = legacy_ci()
        paired = workflow_source.split("  paired-performance:\n", 1)[1]
        setup_index = paired.index("      - name: Set up Python 3.13\n")
        initializer_index = paired.index(
            "      - name: Initialize fixed capacity reference before interaction Cargo\n"
        )
        interaction_index = paired.index(
            "      - name: Verify real interaction state for measurement fixture\n"
        )
        self.assertLess(setup_index, initializer_index)
        self.assertLess(initializer_index, interaction_index)
        self.assertIn(
            "uses: actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0 # v7.1.0",
            paired,
        )
        self.assertIn("python-version: '3.13'", paired)

    def test_performance_recipe_forwards_binding_path_and_digest(self) -> None:
        result, forwarded = self.run_performance_recipe()
        self.assertEqual(result.returncode, 0, result.stderr)
        justfile = Path(__file__).resolve().parents[2] / "Justfile"
        expected_binding = str(justfile.parent / "tmp/html-performance-capacity/binding.json")
        manifest = str(self.root / "catalog-stage90-captures.json")
        self.assertEqual(
            forwarded,
            [
                "scripts/release/run_html_performance.py",
                "--bootstrap",
                "produce",
                "--repo",
                str(justfile.parent),
                "--capacity-binding",
                expected_binding,
                "--capacity-binding-sha256",
                "a" * 64,
                "--catalog-plan",
                manifest,
            ],
        )
        self.assert_performance_workflow_order(justfile)

    def test_performance_recipe_rejects_missing_catalog_manifest(self) -> None:
        result, forwarded = self.run_performance_recipe(manifest_exists=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("catalog stage90 capture manifest is missing", result.stderr)
        self.assertIsNone(forwarded)

    def test_local_performance_recipe_lets_managed_producer_bind_the_report(self) -> None:
        result, forwarded = self.run_performance_recipe(initializer_exit=1, github_actions=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIsNotNone(forwarded)

    def test_performance_recipe_stops_if_initializer_fails(self) -> None:
        result, forwarded = self.run_performance_recipe(initializer_exit=1)
        self.assertNotEqual(result.returncode, 0)
        self.assertIsNone(forwarded)
