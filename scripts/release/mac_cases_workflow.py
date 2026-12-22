from __future__ import annotations

from ci_contract_workflow import expanded_ci

from local_macos_workflow_contract_test import workflow_job
from local_macos_workflow_contract_test import workflow_steps
from pathlib import Path
import json
import subprocess
import tempfile

from mac_fixture_api import EVIDENCE, MODULE_PATH, comment_body
from mac_fixture_base import EvidenceCase
from mac_fixture_metadata import BASE, HEAD, NOW, REPOSITORY
from mac_fixture_receipt import snapshots, valid_comment


class WorkflowEvidenceTest(EvidenceCase):
    def test_managed_workflows_and_local_scope_pin_cargo_layout_compatibility(self) -> None:
        name = "__CARGO_TEMPORARY_BUILD_DIR_NEW_LAYOUT_OPT_OUT"
        setting = f'  {name}: "1"\n'
        for workflow in ("test-and-build.yml", "release-preflight.yml", "release.yml",
                         "release-publish-retry.yml"):
            with self.subTest(workflow=workflow):
                content = (EVIDENCE.ROOT / ".github/workflows" / workflow).read_text(encoding="utf8")
                self.assertEqual(content.count(setting), 1)
                self.assertIn(setting, content.split("\njobs:", 1)[0].split("\nenv:\n", 1)[1])
        self.assertEqual(EVIDENCE.SCOPE_PARAMETERS[name], "1")
        self.assertTrue(EVIDENCE.workflow_scope_supported())
        self.assertNotEqual(EVIDENCE.SUPPORTED_WORKFLOW_SHA256,
                            "373352f4f8dcb8d97a7161139eb22ecaf1e743cc3db9faf687c274e4067d9694")
        self.assertNotEqual(EVIDENCE.SUPPORTED_WORKFLOW_SHA256,
                            "2a66ca31212293ce045597858b053160f4721c12cab35a7afc970c919275c729")
        self.assertNotEqual(EVIDENCE.SUPPORTED_WORKFLOW_SHA256,
                            "91de47a9d53c30419203891af107595e0a0551d86804e586002fd7023a88eac2")

    def test_formatter_and_cargo_dispatcher_are_independently_required(self) -> None:
        tools = json.loads(comment_body(valid_comment()).split("\n", 1)[1])["tools"]
        EVIDENCE.validate_pinned_tools(tools)
        for executable in ("cargo-fmt", "rustfmt", "rustup"):
            with self.subTest(executable=executable):
                binding = json.loads(tools["command_binding"])
                del binding["executables"][executable]
                with self.assertRaisesRegex(EVIDENCE.EvidenceError, "command path binding"):
                    EVIDENCE.validate_pinned_tools({**tools, "command_binding": json.dumps(binding)})

    def test_nextest_binding_is_required_and_official(self) -> None:
        payload = json.loads(comment_body(valid_comment()).split("\n", 1)[1])
        tools = payload["tools"]
        binding = json.loads(tools["command_binding"])
        for replacement in (None, "0" * 64):
            modified = json.loads(json.dumps(binding))
            if replacement is None:
                del modified["executables"]["cargo-nextest"]
            else:
                modified["executables"]["cargo-nextest"][1] = replacement
            with self.subTest(replacement=replacement), self.assertRaises(EVIDENCE.EvidenceError):
                EVIDENCE.validate_pinned_tools({**tools, "command_binding": json.dumps(modified)})


    def test_graphviz_workflow_step_is_satisfied_by_authenticated_preinstalled_tree(self) -> None:
        self.assertTrue(EVIDENCE.workflow_scope_supported())
        self.assertEqual(
            EVIDENCE.MAC_WORKFLOW_STEP_COMMANDS[
                "Install Graphviz for PlantUML on macOS"
            ],
            ("graphviz-install",),
        )
        self.assertIn(
            ("graphviz-install", ("brew", "install", "graphviz")), EVIDENCE.COMMANDS,
        )


    def test_accepts_current_owner_proof_bound_to_base_head_workflow_and_full_scope(self) -> None:
        self.assertTrue(EVIDENCE.verify_from_api(
            REPOSITORY, 7, expected_base=BASE, expected_head=HEAD,
            fetch=snapshots(valid_comment()), now=NOW, expected_workflow_digest="d" * 64,
        ))

    def test_old_workflow_bun_and_build_commands_are_not_reused(self) -> None:
        good = valid_comment()
        payload = json.loads(comment_body(good).split("\n", 1)[1])
        old_workflow = "010f13ba94f941836c1ce116ce6c9ff10fa026b10a8eefe109ccacf8debb907b"
        old_scope = {**payload, "workflow_sha256": old_workflow,
                     "scope_sha256": EVIDENCE.scope_digest(old_workflow)}
        old_bun = {**payload, "tools": {**payload["tools"], "bun": "1.4.3"}}
        old_commands = {**payload, "commands": [
            {**command, "argv": ["cargo", "clean", "-p", "v8"]}
            if command["id"] == "rebuild-v8" else command
            for command in payload["commands"]
        ]}
        for stale in (old_scope, old_bun, old_commands):
            comment = {**good, "body": EVIDENCE.MARKER + "\n" + json.dumps(stale)}
            self.assertFalse(EVIDENCE.verify_from_api(
                REPOSITORY, 7, expected_base=BASE, expected_head=HEAD,
                fetch=snapshots(comment), now=NOW, expected_workflow_digest="d" * 64,
            ))

    def test_old_workflow_bytes_do_not_match_supported_scope(self) -> None:
        old = subprocess.check_output([
            "git", "-C", str(MODULE_PATH.parents[2]), "show",
            "b62e80f27b40f669b6c0497db28130da4d06eaab^:.github/workflows/test-and-build.yml",
        ])
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "workflow.yml"
            path.write_bytes(old)
            self.assertFalse(EVIDENCE.workflow_scope_supported(path))

    def test_macos_chrome_lane_requires_the_browser_result_for_reuse(self) -> None:
        workflow = expanded_ci()
        steps = {
            "Install Chrome for the macOS official producer browser test":
                "bunx playwright install chrome chromium",
            "Run macOS official producer browser test": "just macos-browser-contract-test",
        }
        def assert_chrome_lane(source: str) -> None:
            parsed = workflow_steps(workflow_job(source, "test"))
            for name, command in steps.items():
                matches = [step for step in parsed if step.get("name") == name]
                self.assertEqual(len(matches), 1)
                self.assertEqual(matches[0].get("if"), "matrix.platform == 'mac-arm64' && (steps.mac_proof.outcome != 'success' || steps.mac_proof.outputs.reuse != 'true')")
                self.assertEqual(matches[0].get("run"), command)
                commands = ("macos-browser",) if name.startswith("Run ") else ()
                self.assertEqual(EVIDENCE.MAC_WORKFLOW_STEP_COMMANDS[name], commands)

        assert_chrome_lane(workflow)
        guarded = workflow.replace(
            "if: matrix.platform == 'mac-arm64' && (steps.mac_proof.outcome != 'success' || steps.mac_proof.outputs.reuse != 'true')\n        shell: bash\n        run: just macos-browser-contract-test",
            "if: matrix.platform == 'mac-arm64' && steps.mac_proof.outputs.reuse != 'true'\n"
            "        shell: bash\n        run: just macos-browser-contract-test",
            1,
        )
        self.assertNotEqual(guarded, workflow)
        with self.assertRaises(AssertionError):
            assert_chrome_lane(guarded)
        self.assertTrue(EVIDENCE.workflow_scope_supported())

    def test_rejects_proof_from_scope_without_lint_child_environment_policy(self) -> None:
        comment = valid_comment()
        payload = json.loads(comment_body(comment).split("\n", 1)[1])
        old_scope = EVIDENCE.sha256_bytes(EVIDENCE.canonical({
            "schema": EVIDENCE.SCHEMA,
            "commands": EVIDENCE.COMMANDS,
            "environment": EVIDENCE.SCOPE_PARAMETERS,
            "workflow_sha256": "d" * 64,
        }))
        payload["scope_sha256"] = old_scope
        stale_comment = {**comment, "body": EVIDENCE.MARKER + "\n" + json.dumps(payload)}

        self.assertNotEqual(old_scope, EVIDENCE.scope_digest("d" * 64))
        self.assertFalse(EVIDENCE.verify_from_api(
            REPOSITORY, 7, expected_base=BASE, expected_head=HEAD,
            fetch=snapshots(stale_comment), now=NOW, expected_workflow_digest="d" * 64,
        ))
