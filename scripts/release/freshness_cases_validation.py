"""共有検証は短縮SHAだけではなく、公開元と宣言した全桁を照合する。"""
import json
import subprocess
from unittest.mock import patch

import freshness_js
from freshness_js import js_lock_is_latest_compatible, js_packages
from freshness_model import Package
from freshness_svg_case import CasesMixin
import validation_revision as shared


class ValidationRevisionCases(CasesMixin):
    def test_validation_rejects_old_unknown_and_mixed_repository_owners(self) -> None:
        tip = "a" * 40
        owners = (shared.OWNER, "HiroyukiFuruno", "unknown-owner")
        for package_owner in owners:
            for lock_owner in owners:
                with self.subTest(package_owner=package_owner, lock_owner=lock_owner):
                    package_source = f"github:{package_owner}/{shared.NAME}#"
                    lock_source = f"github:{lock_owner}/{shared.NAME}#"
                    manifest = {"devDependencies": {shared.NAME: package_source + tip}}
                    lock = {
                        "workspaces": {"": {"devDependencies": {shared.NAME: lock_source + tip}}},
                        "packages": {shared.NAME: [f"{shared.NAME}@{lock_source}{tip[:7]}"]},
                    }
                    (self.root / "package.json").write_text(json.dumps(manifest), encoding="utf-8")
                    (self.root / "bun.lock").write_text(json.dumps(lock), encoding="utf-8")
                    with patch.object(shared, "main_revision", return_value=tip):
                        if package_owner == lock_owner == shared.OWNER:
                            self.assertEqual(js_packages(self.root), [])
                        else:
                            with self.assertRaisesRegex(ValueError, "shared validation"):
                                js_packages(self.root)

    def test_validation_rejects_stale_main_even_under_same_short_name(self) -> None:
        tip = "a" * 40
        stale = tip[:7] + "b" * 33
        for package, workspace, version, valid in (
            (tip, tip, tip, True), (stale, stale, stale, False), (tip, stale, tip, False),
            (stale, tip, tip, False), (tip, tip, "c" * 40, False),
        ):
            with self.subTest(package=package, workspace=workspace, version=version):
                manifest = {"devDependencies": {shared.NAME: shared.SOURCE + package}}
                lock = {
                    "workspaces": {"": {"devDependencies": {shared.NAME: shared.SOURCE + workspace}}},
                    "packages": {shared.NAME: [f"{shared.NAME}@{shared.SOURCE}{version[:7]}"]},
                }
                (self.root / "package.json").write_text(json.dumps(manifest), encoding="utf-8")
                (self.root / "bun.lock").write_text(json.dumps(lock), encoding="utf-8")
                with patch.object(shared, "main_revision", return_value=tip) as fetch_main:
                    if valid:
                        resolved = js_packages(self.root)
                        self.assertEqual(resolved, [])
                        with patch.object(subprocess, "run") as resolver:
                            resolver.return_value.returncode = 0
                            self.assertTrue(js_lock_is_latest_compatible(self.root, resolved=resolved))
                            resolver.assert_called_once()
                        fetch_main.assert_called_once_with()
                    else:
                        with self.assertRaisesRegex(ValueError, "shared validation"):
                            js_packages(self.root)

    def test_reused_packages_still_reject_moon_workspace_mismatch(self) -> None:
        (self.root / ".moon").mkdir(exist_ok=True)
        (self.root / ".moon/workspace.yml").write_text("versionConstraint: '=2.6.4'\n", encoding="utf-8")
        packages = [Package("JavaScript", "@moonrepo/cli", "2.6.8")]
        manifest = b'{"devDependencies":{"@moonrepo/cli":"2.6.8"}}'
        with self.assertRaisesRegex(ValueError, "Moon versions differ"):
            freshness_js.verify_moon_version_pins(self.root, manifest, packages)

    def test_validation_requires_one_complete_main_ref(self) -> None:
        tip = "c" * 40
        line = f"{tip}\trefs/heads/main\n"
        self.assertEqual(shared.parse_main(line), tip)
        for data in ("", line * 2, line.replace(tip, tip[:7]), line.replace("main", "other")):
            with self.subTest(data=data), self.assertRaises(ValueError):
                shared.parse_main(data)
