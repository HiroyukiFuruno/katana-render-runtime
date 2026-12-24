from __future__ import annotations
import json
import os
import subprocess

from pathlib import Path
from types import SimpleNamespace
from typing import cast
from unittest.mock import patch
import native_cli_build_bindings as bindings
import cargo_capacity_guard_native_cli_observation as guard
from cargo_capacity_guard import validate_build_executable
import produce_native_cli_build_receipt as producer
import produce_html_performance_evidence as owner
from native_build_cases_fixture import AdmissionFixture


class Toolchain(AdmissionFixture):
    def test_explicit_alternate_target_is_still_rejected(self) -> None:
        with patch.dict(os.environ, {"CARGO_TARGET_DIR": str(self.root / "elsewhere")}):
            with self.assertRaisesRegex(RuntimeError, "alternate Cargo target is unsupported"):
                bindings.base_environment([])

    def test_constructor_binds_rustup_toolchain_without_mutating_proxy_parent(self) -> None:
        attempt = self.root / "tmp" / ("c" * 64)
        attempt.mkdir(parents=True)
        toolchain = self.root / "toolchain"
        proxy = self.root / "proxy"
        toolchain.mkdir()
        proxy.mkdir()
        cargo_path = toolchain / "cargo"
        rustc_path = toolchain / "rustc"
        for name in ("cargo", "rustc"):
            path = toolchain / name
            path.write_text("controlled unit data; never executed\n")
            path.chmod(0o700)
        rustup = proxy / "rustup"
        rustup.write_text(
            "#!/bin/sh\n"
            'test "$1" = which || exit 9\n'
            'case "$2" in\n'
            f'  cargo) printf "%s\\n" "{cargo_path}" ;;\n'
            f'  rustc) printf "%s\\n" "{rustc_path}" ;;\n'
            '  *) exit 10 ;;\n'
            'esac\n'
        )
        rustup.chmod(0o700)
        (proxy / "cargo").symlink_to(rustup)
        (proxy / "rustc").symlink_to(rustup)
        native_just = proxy / "native-just"
        native_just.write_text('#!/bin/sh\nprintf "%s\\n" "$0"\n')
        native_just.chmod(0o700)
        selected_just = proxy / "selected-just"
        selected_just.symlink_to(native_just)
        just_dispatcher = proxy / "dispatcher"
        just_dispatcher.write_text(
            '#!/bin/sh\ncase "${0##*/}" in just) '
            f'exec "{selected_just}" "$@" ;; *) exit 8 ;; esac\n'
        )
        just_dispatcher.chmod(0o700)
        just_launcher = proxy / "just"
        just_launcher.symlink_to(just_dispatcher)
        (self.root / "Justfile").write_bytes((Path(__file__).resolve().parents[2] / "Justfile").read_bytes())
        expected = self.root / "tmp/expected.json"
        expected.write_text(json.dumps(self.expected))
        (self.root / "tmp/.cargo-capacity-guard-v2.json").write_text(json.dumps(guard.policy(self.root / "target")))
        stat = self.source.stat()
        registry = self.root / "tmp/registry.json"
        registry.write_text(json.dumps({"schema": "krr-protected-refs-successor-v1", "physicalRefCount": 1,
            "refs": [{**guard.file_record(self.source), "dev": stat.st_dev, "ino": stat.st_ino, "mode": stat.st_mode}]}))
        parent_path = str(proxy) + os.pathsep + os.environ["PATH"]
        def observe(argv: list[str], **kwargs: object) -> owner.NativeCliCommandEvidence:
            del kwargs
            self.assertEqual(argv[1:], ["proxy", str(just_launcher), "--evaluate", "NATIVE_JUST_EXECUTABLE"])
            result = subprocess.run(argv[2:], capture_output=True, check=True)
            output = self.root / "just-query.raw"
            output.write_bytes(result.stdout)
            return owner.NativeCliCommandEvidence({"stdout": guard.file_record(output)}, {})

        with (patch.dict(os.environ, {"PATH": parent_path}),
              patch.object(owner, "observe_native_cli_command", side_effect=observe)):
            result = bindings.construct_bindings(self.root, attempt, expected, str(guard.file_record(expected)["sha256"]),
                registry, str(guard.file_record(registry)["sha256"]), toolchain / "cargo", toolchain / "rustc")
            self.assertEqual(os.environ["PATH"], parent_path)
            self.assertEqual(result.child_environment["PATH"], parent_path)
            self.assertEqual(result.tools["cargo"], guard.file_record(toolchain / "cargo"))
            self.assertEqual(result.tools["rustc"], guard.file_record(toolchain / "rustc"))
            self.assertEqual(result.tool_launchers["cargo"]["path"], str(proxy / "cargo"))
            self.assertEqual(result.tool_launchers["cargo"]["resolvedPath"], str(rustup))
            self.assertEqual(result.tool_launchers["rustc"]["path"], str(proxy / "rustc"))
            self.assertEqual(result.tool_launchers["just"], {
                "path": str(just_launcher), "resolvedPath": str(just_dispatcher),
                "sha256": guard.file_record(just_dispatcher)["sha256"],
                "resolutionArgv": [str(just_launcher), "--evaluate", "NATIVE_JUST_EXECUTABLE"],
            })
            self.assertEqual(result.tools["just"], guard.file_record(native_just))
            invocation = subprocess.run([str(just_launcher), "krr-build"],
                                        capture_output=True, text=True, check=False)
            self.assertEqual((invocation.returncode, invocation.stdout), (0, str(selected_just) + "\n"))
            direct = subprocess.run([str(just_dispatcher), "krr-build"],
                                    capture_output=True, text=True, check=False)
            self.assertEqual(direct.returncode, 8)
            self.assertEqual(result.resolve_tool_launchers(), result.tool_launchers)
            other_native = proxy / "other-native"
            other_native.write_bytes(native_just.read_bytes())
            other_native.chmod(0o700)
            selected_just.unlink()
            selected_just.symlink_to(other_native)
            with self.assertRaisesRegex(RuntimeError, "identity changed"):
                result.resolve_tool_launchers()
            selected_just.unlink()
            selected_just.symlink_to(native_just)
            just_bytes = just_dispatcher.read_bytes()
            just_dispatcher.write_bytes(just_bytes + b"# changed\n")
            with self.assertRaisesRegex(RuntimeError, "identity changed"):
                result.resolve_tool_launchers()
            just_dispatcher.write_bytes(just_bytes)
            alternative = proxy / "alternative"
            alternative.write_bytes(just_bytes)
            alternative.chmod(0o700)
            just_launcher.unlink()
            just_launcher.symlink_to(alternative)
            with self.assertRaisesRegex(RuntimeError, "identity changed"):
                result.resolve_tool_launchers()
            just_launcher.unlink()
            just_launcher.symlink_to(just_dispatcher)
            other_proxy = self.root / "other-proxy"
            other_proxy.mkdir()
            (other_proxy / "just").symlink_to(just_dispatcher)
            with patch.dict(result.child_environment, {"PATH": str(other_proxy) + os.pathsep + parent_path}):
                with self.assertRaisesRegex(RuntimeError, "identity changed"):
                    result.resolve_tool_launchers()
            dispatcher = rustup.read_bytes()
            rustup.write_bytes(dispatcher + b"# identity mutation\n")
            with self.assertRaisesRegex(RuntimeError, "identity changed"):
                result.resolve_tool_launchers()
            rustup.write_bytes(dispatcher)
            command = [*guard.cargo_proxy_command(result.child_environment), *guard.BUILD_FLAGS]
            validate_build_executable(self.root, command, result.child_environment)
            with self.assertRaisesRegex(RuntimeError, "executable differs"):
                validate_build_executable(
                    self.root, [str(toolchain / "cargo"), *guard.BUILD_FLAGS], result.child_environment)
            state_path = self.root / "tmp/.cargo-capacity-guard-v2.json"
            for key, invalid in (("metric", "wrong"), ("metric_version", True),
                                 ("baseline_bytes", 8053063681), ("factor", 3), ("target", str(self.root))):
                state = {**guard.policy(self.root / "target"), key: invalid}
                state_path.write_text(json.dumps(state))
                with self.subTest(saved_state=key), patch.object(owner, "observe_native_cli_command") as run:
                    with self.assertRaisesRegex(RuntimeError, "fixed saved capacity state differs"):
                        producer.produce(self.root, expected, str(guard.file_record(expected)["sha256"]),
                            registry, str(guard.file_record(registry)["sha256"]), toolchain / "cargo", toolchain / "rustc", self.source)
                    run.assert_not_called()

    def test_rust_facts_host_bootstrap_precedes_request_tokens(self) -> None:
        calls: list[tuple[list[str], str, str]] = []
        marker = cast(owner.NativeCliCommandEvidence, object())

        def run(argv: list[str], role: owner.MeasurementRole, label: str,
                *, environment: dict[str, str] | None = None) -> owner.NativeCliCommandEvidence:
            self.assertIsNone(environment)
            calls.append((argv, role, label))
            return marker

        binding = SimpleNamespace(
            child_environment={"PATH": "/bin"},
            tools={"rtk": {"path": "/bin/rtk"}},
            tool_launchers={"just": {"path": "/bin/just"}},
            run=run,
        )
        result = producer._prebuild_rust_facts_host(cast(bindings.Bindings, binding))
        self.assertIs(result, marker)
        self.assertEqual(calls, [(["/bin/rtk", "proxy", "/bin/just", "rust-facts-host-prebuild"],
                                  "build", "rust-facts-host-prebuild")])
        binding.child_environment[guard.REQUEST_ENV] = "/tmp/request.json"
        with self.assertRaisesRegex(RuntimeError, "must precede the CLI request"):
            producer._prebuild_rust_facts_host(cast(bindings.Bindings, binding))
        self.assertEqual(len(calls), 1)
