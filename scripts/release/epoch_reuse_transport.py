from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import html_performance_epoch_reuse as epoch
import verify_html_performance_evidence as gate
from epoch_reuse_fixture import EpochFixture


class EpochTransportCases(EpochFixture):
    def test_identical_transport_pins_and_context_are_accepted(self) -> None:
        epoch.compare_declared_inputs(self.bundle, self.declared(), self.bundle, self.declared())

    def test_reviewed_added_programs_require_exact_transport_membership(self) -> None:
        from html_performance_source_reuse import VALIDATION_COHORT_ADDITIONS

        repo = Path(__file__).resolve().parents[2]
        root = self.bundle.directory
        document = gate.read_json(root / "bundle.json")
        files = gate._array(document["files"], "files")
        additions: dict[str, gate.JsonObject] = {}
        for index, (name, (checksum, size)) in enumerate(VALIDATION_COHORT_ADDITIONS.items()):
            data = subprocess.run(["git", "-C", str(repo), "show", "637cd465:" + name],
                                  check=True, capture_output=True).stdout
            self.assertEqual((hashlib.sha256(data).hexdigest(), len(data)), (checksum, size))
            relative = f"added-{index}"
            (root / relative).write_bytes(data)
            logical = str(root / "tmp/html-performance-programs" / checksum / name)
            files.append({"originalPath": logical, "relativePath": relative, "sha256": checksum})
            additions[name] = {"path": logical, "sha256": checksum}
        (root / "bundle.json").write_text(json.dumps(document))
        reader = gate.Bundle(root)
        old = self.declared()
        new = self.declared()
        new["programs"] = {**new["programs"], **additions}
        epoch.compare_declared_inputs(reader, old, reader, new)
        name = "scripts/drawio/candidate-svg-rasterize.ts"
        data = subprocess.run(
            ["git", "-C", str(repo), "show", "e1bc9abde2507fdbd6cee7cd66306506aa7b4399:" + name],
            check=True, capture_output=True).stdout
        checksum = hashlib.sha256(data).hexdigest()
        relative = "added-formatted"
        (root / relative).write_bytes(data)
        logical = str(root / "tmp/html-performance-programs" / checksum / name)
        files.append({"originalPath": logical, "relativePath": relative, "sha256": checksum})
        (root / "bundle.json").write_text(json.dumps(document))
        reader = gate.Bundle(root)
        new["programs"] = {**new["programs"], name: {"path": logical, "sha256": checksum}}
        epoch.compare_declared_inputs(reader, old, reader, new)
        prior = self.declared()
        prior["programs"] = {**prior["programs"], **additions}
        with self.assertRaisesRegex(ValueError, "epoch programs differs"):
            epoch.compare_declared_inputs(reader, prior, reader, new)
        epoch.compare_declared_inputs(reader, prior, reader, new, program_changes=frozenset({name}))
        # Native rasterの実装変更は過去の整形だけの許可と同一視しない。
        changed = (repo / name).read_bytes()
        changed_sha = hashlib.sha256(changed).hexdigest()
        self.assertNotEqual(changed_sha, checksum)
        changed_relative = "added-native-raster"
        (root / changed_relative).write_bytes(changed)
        changed_path = str(root / "tmp/html-performance-programs" / changed_sha / name)
        files.append({"originalPath": changed_path, "relativePath": changed_relative, "sha256": changed_sha})
        (root / "bundle.json").write_text(json.dumps(document))
        reader = gate.Bundle(root)
        new["programs"] = {**new["programs"], name: {"path": changed_path, "sha256": changed_sha}}
        with self.assertRaisesRegex(ValueError, "epoch programs differs"):
            epoch.compare_declared_inputs(reader, old, reader, new)
        new["programs"] = {**new["programs"], name: self.pins["program"]}
        with self.assertRaisesRegex(ValueError, "epoch programs differs"):
            epoch.compare_declared_inputs(reader, old, reader, new)
        new["programs"] = {**new["programs"], name: {"path": logical, "sha256": checksum}}
        new["programs"] = {key: value for key, value in new["programs"].items()
                           if key != next(iter(additions))}
        with self.assertRaisesRegex(ValueError, "epoch programs differs"):
            epoch.compare_declared_inputs(reader, old, reader, new)
        new["programs"] = {**new["programs"], "scripts/unknown.py": self.pins["program"]}
        with self.assertRaisesRegex(ValueError, "epoch programs differs"):
            epoch.compare_declared_inputs(reader, old, reader, new)

    def test_changed_role_pin_or_inventory_is_rejected(self) -> None:
        for group, role in (("workers", "candidate"), ("programs", "producer"),
                            ("inputs", "fixture"), ("resources", "image"), ("fonts", "font")):
            with self.subTest(group=group):
                changed = self.declared()
                if group == "workers":
                    changed["workers"] = {**changed["workers"], role: self.pins["baseline"]}
                elif group == "programs":
                    changed["programs"] = {role: self.pins["baseline"]}
                elif group == "inputs":
                    changed["inputs"] = {role: self.pins["baseline"]}
                elif group == "resources":
                    changed["resources"] = {role: self.pins["baseline"]}
                else:
                    changed["fonts"] = {role: self.pins["baseline"]}
                with self.assertRaises(ValueError):
                    epoch.compare_declared_inputs(self.bundle, self.declared(), self.bundle, changed)

    def test_changed_context_or_missing_worker_is_rejected(self) -> None:
        changed = self.declared()
        changed["tool_context"] = {**changed["tool_context"], "cpuCount": 8}
        with self.assertRaises(ValueError):
            epoch.compare_declared_inputs(self.bundle, self.declared(), self.bundle, changed)
        changed = self.declared()
        changed["workers"] = {"candidate": self.pins["candidate"]}
        with self.assertRaises(ValueError):
            epoch.compare_declared_inputs(self.bundle, self.declared(), self.bundle, changed)

    def test_mutated_transported_bytes_are_rejected(self) -> None:
        path = self.bundle.file(self.pins["fixture"])
        path.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            epoch.compare_declared_inputs(self.bundle, self.declared(), self.bundle, self.declared())
