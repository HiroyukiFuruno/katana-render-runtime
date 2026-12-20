from __future__ import annotations

import os
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from collections.abc import Sequence
from unittest.mock import patch

from cargo_capacity_guard_library_alias_ownership import create_library_alias_ownership


class ActualLLVMFixture(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.target = self.root / "target"
        self.profile = self.target / "debug"
        self.cargo = Path(self.run_tool(["rustup", "which", "cargo"]).strip()).resolve()
        environment = dict(os.environ)
        environment.pop("CARGO_CAPACITY_PROTECTED_REFS", None)
        for name in (
            "CARGO_BUILD_TARGET",
            "CARGO_ENCODED_RUSTFLAGS",
            "RUSTC",
            "RUSTC_WRAPPER",
            "RUSTC_WORKSPACE_WRAPPER",
            "CARGO_INCREMENTAL",
        ):
            environment.pop(name, None)
        environment.update(
            {
                "PATH": str(self.cargo.parent) + os.pathsep + environment["PATH"],
                "RUSTFLAGS": "-D warnings",
                "CARGO_TARGET_DIR": str(self.target),
                "CARGO": "rtk cargo",
            }
        )
        self.enterContext(patch.dict(os.environ, environment, clear=True))
        (self.root / "Cargo.toml").write_text(
            '[workspace]\nmembers=["crates/katana-render-runtime",'
            '"crates/kdr-linter"]\nresolver="3"\n[profile.dev]\nsplit-debuginfo="unpacked"\n'
        )
        for name in ("katana-render-runtime", "kdr-linter"):
            crate = self.root / "crates" / name
            (crate / "src").mkdir(parents=True)
            (crate / "Cargo.toml").write_text(
                f'[package]\nname="{name}"\nversion="0.0.0"\nedition="2021"\n'
            )
            (crate / "src/lib.rs").write_text(
                '#[no_mangle]\npub extern "C" fn fixture_export() -> i32 {42}\n'
            )
        binary = self.root / "crates/kdr-linter/src/bin"
        binary.mkdir()
        (binary / "mathjax_consumer_facts.rs").write_text("fn main() {}\n")
        self.run_tool([str(self.cargo), "build", "--workspace", "--offline"])
        archive = next((self.profile / "deps").glob("libkatana_render_runtime-*.rlib"))
        original = next((self.profile / "deps").glob("katana_render_runtime-*.rcgu.o"))
        self.object = original.with_name(
            original.name.removesuffix(".rcgu.o") + ".retired.rcgu.o"
        )
        shutil.copyfile(original, self.object)
        source = self.root / "main.c"
        source.write_text(
            "extern int fixture_export(void); int main(void) {return fixture_export();}\n"
        )
        self.run_tool(
            ["xcrun", "clang", "-g", "-c", str(source), "-o", str(self.root / "main.o")]
        )
        self.endpoint = self.profile / "native_consumer"
        self.run_tool(
            [
                "xcrun",
                "clang",
                "-g",
                str(self.root / "main.o"),
                str(archive),
                "-o",
                str(self.endpoint),
            ]
        )
        metadata: object = json.loads(
            self.run_tool(
                [
                    str(self.cargo),
                    "metadata",
                    "--offline",
                    "--locked",
                    "--format-version",
                    "1",
                ]
            )
        )
        if not isinstance(metadata, dict):
            raise RuntimeError("fixture metadata is not an object")
        (self.root / "logs").mkdir()
        self.proof = create_library_alias_ownership(
            self.root,
            self.target,
            metadata,
            str(self.cargo),
            self.root / "logs",
            legacy_llvm_diagnostic=True,
        )

    def run_tool(self, argv: list[str]) -> str:
        return subprocess.run(
            argv, cwd=self.root, check=True, capture_output=True, text=True
        ).stdout

    def fixture_object_index_groups(
        self, files: Sequence[tuple[Path, os.stat_result]]
    ) -> tuple[frozenset[Path], ...]:
        flags = self.proof.different_flags
        if flags is None:
            return ()
        inodes: dict[tuple[int, int], set[Path]] = {}
        values: dict[Path, os.stat_result] = {}
        for path, value in files:
            inodes.setdefault((value.st_dev, value.st_ino), set()).add(path)
            values[path] = value
        groups = []
        for _identity, aliases in inodes.items():
            if len(aliases) != values[next(iter(aliases))].st_nlink:
                continue
            anchor = next(
                (path for path in aliases if path in flags.standalone_objects), None
            )
            objects = {
                path
                for path in aliases
                if path in flags.cargo_selected
                and path.suffix == ".o"
                and path.parent.parent.parent.name == "incremental"
            }
            if anchor is None or not objects:
                continue
            sessions = {path.parent for path in objects}
            indexes = {
                path
                for path in values
                if path.parent in sessions
                and path.name in {"dep-graph.bin", "query-cache.bin"}
            }
            if all(
                {path.name for path in indexes if path.parent == session}
                == {"dep-graph.bin", "query-cache.bin"}
                for session in sessions
            ):
                groups.append(frozenset(aliases | indexes))
        return tuple(groups)
