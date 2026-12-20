from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from unittest.mock import patch

import runtime_script_fingerprint_git as inputs
from fingerprint_cases_fixture import ToolFingerprintFixture


class GitCases(ToolFingerprintFixture):
    def test_quality_git_hashes_effective_configuration_without_disclosure(self) -> None:
        binary = self.write("git", b"fixture git")
        environment = {"PATH": str(self.root)}
        first = subprocess.CompletedProcess([], 0, stdout=b"secret-one", stderr=b"")
        second = subprocess.CompletedProcess([], 0, stdout=b"secret-two", stderr=b"")
        with (patch.object(shutil, "which", return_value=str(binary)),
              patch.object(inputs, "_quality_git_files", return_value=[]),
              patch.object(inputs, "_quality_git_conditions"),
              patch.object(subprocess, "run", side_effect=[first, second])):
            before = inputs._quality_git(self.root, environment)
            after = inputs._quality_git(self.root, environment)
        self.assertNotEqual(before, after)
        self.assertNotIn("secret", before)

    def test_quality_git_rejects_conditional_includes_without_disclosure(self) -> None:
        result = subprocess.CompletedProcess([], 0, stdout=b"includeif.onbranch:private.path\0", stderr=b"")
        with patch.object(subprocess, "run", return_value=result):
            with self.assertRaisesRegex(ValueError, "quality_git_conditional_include_not_admitted"):
                inputs._quality_git_conditions(self.root / "git", self.root, {"HOME": str(self.home)})

    def test_quality_git_conditions_only_accept_disjoint_absolute_anchors(self) -> None:
        temp = self.root / "temporary"
        roots = {temp, temp.resolve(strict=False)}
        environment = {"HOME": str(self.home)}
        workspace = (self.home / "work").as_posix()
        temp_path = temp.as_posix()
        anchor = Path(temp.anchor).as_posix()
        for condition in (f"gitdir:{workspace}/**", "gitdir/i:~/work/**"):
            inputs._quality_git_condition(f"includeif.{condition}.path", roots, environment)
        for condition in (f"gitdir:{temp_path}/**", f"gitdir/i:{temp_path.upper()}/**",
                          f"gitdir:{temp_path}/child/**", f"gitdir:{anchor}**",
                          "gitdir:relative/**", f"gitdir:{workspace}/../tmp/**", "onbranch:main"):
            with self.subTest(condition=condition):
                with self.assertRaisesRegex(ValueError, "quality_git_conditional_include_not_admitted"):
                    inputs._quality_git_condition(f"includeif.{condition}.path", roots, environment)

    def test_quality_git_files_bind_external_ignore_and_attributes(self) -> None:
        ignore = self.home / "external-ignore"
        attributes = self.home / "external-attributes"
        environment = {"HOME": str(self.home)}
        no_value = subprocess.CompletedProcess([], 1, stdout=b"", stderr=b"")
        values = [subprocess.CompletedProcess([], 0, stdout=bytes(path) + b"\0", stderr=b"")
                  for path in (ignore, attributes)]
        with patch.object(subprocess, "run", side_effect=values * 4 + [no_value, no_value] * 2):
            before = inputs._quality_git_files(self.root / "git", self.root, environment)
            ignore.write_text("scripts/helper.mts\n", encoding="utf8")
            added = inputs._quality_git_files(self.root / "git", self.root, environment)
            ignore.write_text("changed\n", encoding="utf8")
            changed = inputs._quality_git_files(self.root / "git", self.root, environment)
            attributes.write_text("*.mts text\n", encoding="utf8")
            changed_attributes = inputs._quality_git_files(self.root / "git", self.root, environment)
            default = inputs._quality_git_files(self.root / "git", self.root, environment)
            default_ignore = self.home / ".config/git/ignore"
            default_ignore.parent.mkdir(parents=True)
            default_ignore.write_text("scripts/helper.mts\n", encoding="utf8")
            changed_default = inputs._quality_git_files(self.root / "git", self.root, environment)
        self.assertNotEqual(before, added)
        self.assertNotEqual(added, changed)
        self.assertNotEqual(changed, changed_attributes)
        self.assertNotEqual(changed_attributes, default)
        self.assertNotEqual(default, changed_default)
        self.assertNotIn("scripts/helper.mts", str(added))

    def test_quality_git_files_reject_relative_config_path(self) -> None:
        relative = subprocess.CompletedProcess([], 0, stdout=b"relative-ignore\0", stderr=b"")
        with patch.object(subprocess, "run", return_value=relative):
            with self.assertRaisesRegex(ValueError, "quality_git_path_not_absolute"):
                inputs._quality_git_files(self.root / "git", self.root, {"HOME": str(self.home)})
