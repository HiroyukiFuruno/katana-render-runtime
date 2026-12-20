from __future__ import annotations

import hashlib
import subprocess
from contextlib import nullcontext
import tempfile
from pathlib import Path
from unittest.mock import patch
from collections.abc import Sequence
import produce_html_performance_evidence as typed_producer
import verify_html_performance_evidence as gate
from producer_transport_bundle_unit_tests_fixture import TransportBundleUnitTestsFixture
from producer_gate_fixture import producer


class TransportBundleUnitTestsStagedTransportPublishesOnlyCases(TransportBundleUnitTestsFixture):
    def test_staged_transport_publishes_only_a_complete_bundle(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            source = root / "original.raw"
            source.write_bytes(b"original process evidence")
            pin: typed_producer.FilePin = {"path": str(source), "sha256": gate.sha256(source)}
            staging = root / "staging"
            staging.mkdir()
            bundle = root / "bundle"
            with patch.object(producer, "write", side_effect=OSError("manifest write failed")):
                with self.assertRaisesRegex(OSError, "manifest write failed"):
                    producer.write_transport_bundle(bundle, "a" * 40, [pin], [], staging=staging)
            self.assertFalse(bundle.exists())
            self.assertEqual(list(staging.iterdir()), [])
            producer.write_transport_bundle(bundle, "a" * 40, [pin], [], staging=staging)
            self.assertEqual(gate.Bundle(bundle).file(pin).read_bytes(), source.read_bytes())
            self.assertEqual(list(staging.iterdir()), [])
            with self.assertRaises(FileExistsError):
                producer.write_transport_bundle(bundle, "a" * 40, [pin], [], staging=staging)
            self.assertEqual(gate.Bundle(bundle).file(pin).read_bytes(), source.read_bytes())

    def test_incomplete_bundle_is_removed_and_source_is_preserved(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            source = root / "source.raw"
            source.write_bytes(b"original process evidence")
            pin: typed_producer.FilePin = {"path": str(source), "sha256": gate.sha256(source)}
            bundle = root / "bundle"
            with patch.object(producer, "write", side_effect=OSError("manifest write failed")):
                with self.assertRaisesRegex(OSError, "manifest write failed"):
                    producer.write_transport_bundle(bundle, "a" * 40, [pin], [])
            self.assertFalse(bundle.exists())
            self.assertEqual(source.read_bytes(), b"original process evidence")

            bundle.mkdir()
            existing = bundle / "existing"
            existing.touch()
            with self.assertRaises(FileExistsError):
                producer.write_transport_bundle(bundle, "a" * 40, [pin], [])
            self.assertTrue(existing.is_file())

    def test_program_transport_scratch_is_removed_after_success_and_failure(self) -> None:
        for fail in (False, True):
            with self.subTest(fail=fail), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary).resolve()
                output = root / "output"
                output.mkdir()
                name = "scripts/release/example.py"
                old, current = b"old program\n", b"new program\n"
                old_record = (hashlib.sha256(old).hexdigest(), len(old))
                new_record = (hashlib.sha256(current).hexdigest(), len(current))
                fixed = {name: old_record}
                checkouts = [("a" * 40, fixed), ("b" * 40, {name: new_record})]
                refs: list[typed_producer.FilePin] = []
                scratch_paths: list[Path] = []
                bundle_path = output / "bundle"

                expected_error = self.assertRaisesRegex(RuntimeError, "transport failure") if fail else nullcontext()
                blobs = [({name: content}, {name: "100644"}) for content in (old, current)]
                with patch.object(producer, "_program_transport_blobs", side_effect=blobs), expected_error:
                    with producer._program_transport_sources(output, root, checkouts, fixed, refs,
                                                             git_query=None) as sources:
                        old_logical = str(root / name)
                        new_logical = str(root / "tmp/html-performance-programs" / new_record[0] / name)
                        self.assertEqual(set(sources), {old_logical, new_logical})
                        scratch_paths = list(sources.values())
                        self.assertTrue(all(path.is_file() and path.is_relative_to(output) for path in scratch_paths))
                        self.assertEqual(sources[old_logical].read_bytes(), old)
                        self.assertEqual(sources[new_logical].read_bytes(), current)
                        self.assertEqual({(pin["path"], pin["sha256"]) for pin in refs},
                                         {(old_logical, old_record[0]), (new_logical, new_record[0])})
                        producer.write_transport_bundle(bundle_path, "a" * 40, refs, [], source_paths=sources)
                        if fail:
                            raise RuntimeError("transport failure")
                self.assertTrue(scratch_paths)
                self.assertTrue(all(not path.exists() for path in scratch_paths))
                bundle = gate.Bundle(bundle_path)
                for pin, content in zip(refs, (old, current), strict=True):
                    self.assertEqual(bundle.file(pin).read_bytes(), content)

    def test_program_transport_uses_one_git_batch_for_all_blobs(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            directory = root / "scripts/release"
            directory.mkdir(parents=True)
            for index in range(12):
                (directory / f"program-{index}.py").write_text(f"program {index}\n")
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            subprocess.run(["git", "-C", str(root), "add", "."], check=True)
            subprocess.run(["git", "-C", str(root), "-c", "user.name=Unit", "-c",
                            "user.email=unit@example.invalid", "commit", "-qm", "fixture"], check=True)
            head = gate.git(root, "rev-parse", "HEAD").strip()
            records = gate.committed_records(root, head)
            calls: list[tuple[str, ...]] = []

            def query(root: Path, args: Sequence[str], input_bytes: bytes | None, text: bool) -> str | bytes:
                calls.append(tuple(args))
                completed = subprocess.run(["git", "-C", str(root), *args], input=input_bytes,
                                           capture_output=True, check=True)
                return completed.stdout.decode() if text else completed.stdout

            blobs, modes = producer._program_transport_blobs(root, head, records, git_query=query)
            self.assertEqual(calls, [("ls-tree", "-r", "-z", head), ("cat-file", "--batch")])
            self.assertEqual(set(blobs), set(records))
            for path, data in blobs.items():
                self.assertEqual(data, (root / path).read_bytes())
                self.assertEqual(modes[path], "100644")
            wrong = dict(records)
            name = next(iter(wrong))
            wrong[name] = ("0" * 64, wrong[name][1])
            with self.assertRaises(ValueError):
                producer._program_transport_blobs(root, head, wrong, git_query=query)

    def test_epoch_origin_and_program_files_survive_transport_without_repinning(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            originals = {"/old/bundle.json": b"original origin manifest",
                         "/old/build.json": b"original candidate artifact",
                         "/old/scripts/measure.py": b"measurement program"}
            refs: list[typed_producer.FilePin] = []
            sources: dict[str, Path] = {}
            for index, (logical, data) in enumerate(originals.items()):
                physical = root / f"source-{index}"
                physical.write_bytes(data)
                refs.append({"path": logical, "sha256": gate.sha256(physical)})
                sources[logical] = physical
            destination = root / "bundle"
            producer.write_transport_bundle(destination, "a" * 40, refs, [], source_paths=sources)
            reader = gate.Bundle(destination)
            for ref in refs:
                self.assertEqual(reader.file(ref).read_bytes(), originals[ref["path"]])
            sources["/old/build.json"].write_bytes(b"later changed")
            self.assertEqual(reader.file(refs[1]).read_bytes(), originals["/old/build.json"])
