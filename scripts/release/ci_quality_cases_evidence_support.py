from __future__ import annotations

import argparse
import copy
import unittest
from unittest import mock
from ci_quality_cases_evidence_base import MODULE_PATH, MODULE, REPOSITORY, BASE, HEAD, HEAD_REF, string_mapping, run_imported_main, payloads


class SequenceFetcher:
    def __init__(self, responses: dict[str, object]) -> None:
        self.responses = responses
        self.calls: list[str] = []

    def __call__(self, path: str) -> object:
        self.calls.append(path)
        value = self.responses[path]
        if isinstance(value, list):
            if not value:
                raise AssertionError(f"no response left for {path}")
            return copy.deepcopy(value.pop(0))
        return copy.deepcopy(value)


def run_main_with_fixture_responses(
    responses: dict[str, object], args: argparse.Namespace, *, stub_html_source: bool = False
) -> int:
    with (
        mock.patch.object(MODULE, "_api_fetch", SequenceFetcher(responses)),
        mock.patch.object(MODULE, "_api_download", SequenceFetcher(responses)),
        mock.patch.object(MODULE, "parse_args", return_value=args),
    ):
        if stub_html_source:
            with (
                mock.patch.object(MODULE.HTML_POLICY, "assert_head_source_binding"),
                mock.patch.object(MODULE.HTML_POLICY, "workspace_version", return_value="0.4.22"),
            ):
                return run_imported_main()
        return run_imported_main()

class EvidenceVerificationBase(unittest.TestCase):
    def verify(self, responses: dict[str, object] | None = None) -> dict[str, str]:
        data = responses or payloads()
        fetcher = SequenceFetcher(data)
        result = MODULE.verify_quality_evidence(
            fetcher,
            SequenceFetcher(data),
            repository=REPOSITORY,
            pull_request=90,
            base_sha=BASE,
            head_sha=HEAD,
            head_ref=HEAD_REF,
        )
        self.assertEqual(fetcher.calls.count("repos/owner/repository/pulls/90"), 4)
        return string_mapping(result)


class WorkflowContractBase(unittest.TestCase):
    ROOT = MODULE_PATH.parents[2]
    V8_RESET_CONDITION = (
        "matrix.os != 'ubuntu-latest' && (matrix.platform != 'mac-arm64' "
        "|| steps.mac_proof.outcome != 'success' || steps.mac_proof.outputs.reuse != 'true')"
    )

    @staticmethod
    def workflow_step(workflow: str, name: str) -> str:
        start = workflow.index(f"      - name: {name}\n")
        end = workflow.find("\n      - ", start + 1)
        return workflow[start:] if end == -1 else workflow[start:end]

    def assert_v8_rebuild_precedes_link_steps(
        self,
        workflow: str,
        setup_name: str,
        platform_condition: str,
        smoke_name: str,
        *,
        windows: bool = False,
    ) -> None:
        setup_start = workflow.index(f"- name: {setup_name}")
        setup = self.workflow_step(workflow, setup_name)
        self.assertIn(f"if: {platform_condition}", setup)
        if windows:
            self.assertIn("shell: pwsh", setup)
        build = "cargo build -p katana-render-runtime-cli --locked"
        commands = [line.strip() for line in setup.splitlines() if line.strip().startswith("cargo ")]
        self.assertEqual(commands, [build])

        type_check = workflow.index("- name: Check Rust types")
        run_tests = workflow.index("- name: Run tests")
        smoke_check = workflow.index(f"- name: {smoke_name}")
        self.assertLess(type_check, setup_start)
        self.assertLess(setup_start, run_tests)
        self.assertLess(setup_start, smoke_check)

    def assert_v8_reset_precedes_type_check(
        self, workflow: str, reset_condition: str, rebuild_name: str,
    ) -> None:
        reset = self.workflow_step(workflow, "Reset V8 build state on macOS and Windows")
        self.assertIn(f"if: {reset_condition}", reset)
        self.assertIn("shell: bash", reset)
        commands = [line.strip() for line in reset.splitlines() if line.strip().startswith("cargo ")]
        self.assertEqual(commands, ["cargo clean -p katana-js-runtime"])
        reset_start = workflow.index("- name: Reset V8 build state on macOS and Windows")
        type_check = workflow.index("- name: Check Rust types")
        rebuild = workflow.index(f"- name: {rebuild_name}")
        self.assertLess(reset_start, type_check)
        self.assertLess(type_check, rebuild)
