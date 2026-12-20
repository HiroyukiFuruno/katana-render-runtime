from __future__ import annotations

import tempfile
from collections.abc import Callable
from pathlib import Path
from proof_build_artifact_argv_test_fixture import BuildArtifactArgvTestFixture
from performance_gate_fixture import gate


class BuildArtifactArgvTestBuildReaderReusesPolicyCases(BuildArtifactArgvTestFixture):
    def test_build_reader_reuses_policy_without_matching_consumer_volatile_environment(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            harness = root / "scripts/html/performance-harness"
            harness.mkdir(parents=True)
            binary_directory = root / "bin"
            binary_directory.mkdir()
            cargo = binary_directory / "cargo"
            cargo.write_text("cargo fixture")
            cargo.chmod(0o755)
            home = root / "home"
            home.mkdir()
            environment = {"PATH": str(binary_directory), "HOME": str(home),
                           "CARGO_HOME": str(home / ".cargo"), "CARGO_TARGET_DIR": str(root / "target"),
                           "TERM": "build-terminal", "SHLVL": "2"}
            proof = {"buildEnvironmentSha256": "a" * 64}
            gate._validate_build_environment(proof, root, harness, cargo, environment)
            environment.update({"TERM": "consumer-terminal", "SHLVL": "7"})
            gate._validate_build_environment(proof, root, harness, cargo, environment)
            environment["CARGO_BUILD_TARGET"] = "aarch64-unknown-linux-gnu"
            with self.assertRaisesRegex(RuntimeError, "environment target selection"):
                gate._validate_build_environment(proof, root, harness, cargo, environment)

    def test_guarded_build_argv_accepts_only_exact_capacity_and_cargo_tokens(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            harness = root / "scripts/html/performance-harness"
            harness.mkdir(parents=True)
            cargo = root / "cargo"
            cargo.write_bytes(b"cargo")
            state = root / "capacity-state.json"
            state.write_bytes(b"state")
            profile = root / "target/release"
            profile.mkdir(parents=True)
            refs = []
            for index in range(40):
                reference = root / f"protected-{index}"
                reference.write_bytes(str(index).encode())
                refs.append(str(reference))
            argv = gate.guarded_build_argv(root, harness, cargo, "candidate", state,
                gate.sha256(state), refs, [str(profile)])
            recorded_state_sha = gate.sha256(state)
            old_python = root / "old-uv" / "python"
            recorded = gate.guarded_build_argv(root, harness, cargo, "candidate", state,
                recorded_state_sha, refs, [str(profile)], guard_python=old_python)
            gate.validate_guarded_build_argv(recorded, root, harness, cargo, "candidate", state,
                recorded_state_sha, refs, guard_python=old_python)
            changed_python = [str(root / "unbound-python"), *recorded[1:]]
            with self.assertRaisesRegex(ValueError, "guard prefix differs"):
                gate.validate_guarded_build_argv(changed_python, root, harness, cargo, "candidate", state,
                    recorded_state_sha, refs, guard_python=old_python)
            gate.validate_guarded_build_argv(argv, root, harness, cargo, "candidate", state,
                recorded_state_sha, refs)
            changed_state_path = list(argv)
            changed_state_path[changed_state_path.index("--state") + 1] = str(root / "different-state.json")
            with self.assertRaisesRegex(ValueError, "recorded capacity state/factor differs"):
                gate.validate_guarded_build_argv(changed_state_path, root, harness, cargo, "candidate",
                    state, recorded_state_sha, refs)
            state.write_bytes(b"post-build capacity state")
            Path(refs[0]).unlink()
            profile.rmdir()
            gate.validate_guarded_build_argv(argv, root, harness, cargo, "candidate", state,
                recorded_state_sha, refs)
            mutations: tuple[Callable[[list[str]], None], ...] = (
                lambda changed: changed.insert(changed.index("--features"), "--config"),
                lambda changed: changed.insert(changed.index("--features"), "--target"),
                lambda changed: changed.insert(changed.index("--features") + 1, "--all-features"),
                lambda changed: changed.insert(changed.index("--release"), "--profile"),
            )
            for mutation in mutations:
                changed = list(argv)
                mutation(changed)
                with self.assertRaisesRegex(ValueError, "canonical guarded Cargo command"):
                    gate.validate_guarded_build_argv(changed, root, harness, cargo, "candidate", state,
                        recorded_state_sha, refs)
            changed = list(argv)
            changed[changed.index(refs[0])] = str(root / "unrecorded-protected-ref")
            with self.assertRaisesRegex(ValueError, "unbound capacity references"):
                gate.validate_guarded_build_argv(changed, root, harness, cargo, "candidate", state,
                    recorded_state_sha, refs)

    def test_guarded_build_argv_accepts_one_bound_reference_and_rejects_bad_sets(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            harness = root / "scripts/html/performance-harness"
            harness.mkdir(parents=True)
            cargo = root / "cargo"
            cargo.write_bytes(b"cargo fixture")
            state = root / "capacity-state.json"
            state.write_bytes(b"state fixture")
            paths = [root / name for name in ("protected", "unbound")]
            for path in paths:
                path.write_bytes(path.name.encode())
            protected, unbound = (str(path) for path in paths)
            expected = [protected]
            profiles: list[str] = []
            accepted = gate.guarded_build_argv(root, harness, cargo, "candidate", state,
                                               gate.sha256(state), expected, profiles)
            gate.validate_guarded_build_argv(accepted, root, harness, cargo, "candidate", state,
                                             gate.sha256(state), expected)
            cases: tuple[tuple[str, list[str], list[str]], ...] = (("zero", [], []), ("missing", expected, []),
                     ("duplicate", expected, [protected, protected]),
                     ("unbound", expected, [unbound]))
            for label, bound, argv_references in cases:
                with self.subTest(case=label):
                    argv = gate.guarded_build_argv(root, harness, cargo, "candidate", state,
                                                   gate.sha256(state), argv_references, profiles)
                    with self.assertRaisesRegex(ValueError, "missing/duplicate/unbound capacity references"):
                        gate.validate_guarded_build_argv(argv, root, harness, cargo, "candidate", state,
                                                         gate.sha256(state), bound)
