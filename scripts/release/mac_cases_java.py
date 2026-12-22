from __future__ import annotations

from pathlib import Path
from unittest.mock import patch
import json
import subprocess
import tempfile

from mac_fixture_api import EVIDENCE, comment_body, require_object_dict, require_string_dict
from mac_fixture_base import EvidenceCase
from mac_fixture_metadata import BASE, HEAD, NOW, REPOSITORY
from mac_fixture_receipt import snapshots, valid_comment


class JavaEvidenceTest(EvidenceCase):
    def test_rejects_java_vendor_other_than_temurin_and_java_other_than_25(self) -> None:
        good = valid_comment()
        payload = json.loads(comment_body(good).split("\n", 1)[1])
        for java, bun in (
            ('openjdk version "17.0.13" 2024-10-15', "1.4.5"),
            ('openjdk version "22.0.1" 2024-10-15', "1.4.5"),
            ("Java runtime unknown", "1.4.5"),
            ('openjdk version "21.0.12" 2025-01-21', "1.4.5"),
            ('openjdk version "25.0.5"', "1.4.1"),
        ):
            changed = {**payload, "tools": {**payload["tools"], "java": java, "bun": bun}}
            comment = {**good, "body": EVIDENCE.MARKER + "\n" + json.dumps(changed)}
            with self.subTest(java=java, bun=bun):
                self.assertFalse(EVIDENCE.verify_from_api(
                    REPOSITORY, 7, expected_base=BASE, expected_head=HEAD,
                    fetch=snapshots(comment), now=NOW, expected_workflow_digest="d" * 64,
                ))

        for vendor in ("Oracle Corporation", "Azul Systems, Inc.", "", None):
            changed = {**payload, "tools": {**payload["tools"], "java_vendor": vendor}}
            comment = {**good, "body": EVIDENCE.MARKER + "\n" + json.dumps(changed)}
            with self.subTest(vendor=vendor):
                self.assertFalse(EVIDENCE.verify_from_api(
                    REPOSITORY, 7, expected_base=BASE, expected_head=HEAD,
                    fetch=snapshots(comment), now=NOW, expected_workflow_digest="d" * 64,
                ))

        valid_tools = require_string_dict(
            require_object_dict(json.loads(comment_body(valid_comment()).split("\n", 1)[1]))["tools"],
        )
        command = json.loads(valid_tools["command_binding"])
        command["executables"]["java"][0] = "/jdk/25/bin/java"
        EVIDENCE.validate_pinned_tools({**valid_tools,
            "java": 'java version "25.0.5"', "java_home": "/jdk/25",
            "java_vendor": "Eclipse Adoptium", "bun": "1.4.5",
            "command_binding": json.dumps(command),
        })
        for java, bun in (
            ('java version "17.0.13"', "1.4.5"),
            ('java version "22.0.1"', "1.4.5"),
            ("unparseable", "1.4.5"),
            ('java version "21.0.12"', "1.4.5"),
            ('java version "25.0.5"', "1.4.1"),
        ):
            with self.subTest(collection_java=java, collection_bun=bun):
                with self.assertRaises(EVIDENCE.EvidenceError):
                    EVIDENCE.validate_pinned_tools({
                        "java": java, "java_home": "/jdk/25", "java_vendor": "Eclipse Adoptium", "bun": bun,
                    })
        for vendor in ("Oracle Corporation", "", None):
            with self.subTest(collection_vendor=vendor):
                with self.assertRaises(EVIDENCE.EvidenceError):
                    EVIDENCE.validate_pinned_tools({
                        "java": 'java version "25.0.5"', "java_home": "/jdk/25",
                        "java_vendor": vendor, "bun": "1.4.5",
                    })

    def test_java_home_is_derived_from_and_matches_the_java_25_runtime(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory) / "jdk-25"
            (home / "bin").mkdir(parents=True)
            executable = home / "bin/java"
            executable.write_text("fixture", encoding="utf-8")
            libjvm = home / "lib/server/libjvm.dylib"
            libjvm.parent.mkdir(parents=True)
            libjvm.write_text("fixture", encoding="utf-8")
            settings = f'    java.home = {home}\n    java.vendor = Eclipse Adoptium\nopenjdk version "25.0.5" 2026-10-20\n'
            with patch.object(EVIDENCE.subprocess, "run", side_effect=(
                subprocess.CompletedProcess([], 0, "", settings),
                subprocess.CompletedProcess([], 0, "", settings),
            )) as run:
                detected = EVIDENCE.detect_java_home({"PATH": "/safe/bin"})
            self.assertEqual(detected, str(home.resolve()))
            self.assertEqual(run.call_args_list[1].args[0], (str(executable.resolve()), "-XshowSettings:properties", "-version"))
            for bad_output in (
                f"java.home = {home}\njava.vendor = Eclipse Adoptium\nopenjdk version \"17.0.13\"",
                'java.home = /jdk/25\njava.vendor = Oracle Corporation\nopenjdk version "25.0.5"',
                f"java.home = {home}\njava.vendor = Eclipse Adoptium\njava.vendor = Oracle Corporation\nopenjdk version \"25.0.5\"",
                'openjdk version "25.0.5"',
                "java.home = relative/home\njava.vendor = Eclipse Adoptium\nopenjdk version \"25.0.5\"",
            ):
                with self.subTest(output=bad_output):
                    with self.assertRaises(EVIDENCE.EvidenceError):
                        EVIDENCE.java_home_from_settings(bad_output)
            with patch.object(EVIDENCE.subprocess, "run", side_effect=(
                subprocess.CompletedProcess([], 0, "", settings),
                subprocess.CompletedProcess([], 0, "", 'java.home = /jdk/25\njava.vendor = Eclipse Adoptium\nopenjdk version "21.0.12"\n'),
            )):
                with self.assertRaisesRegex(EVIDENCE.EvidenceError, "JAVA_HOME does not identify Java 25"):
                    EVIDENCE.detect_java_home({"PATH": "/safe/bin"})
            libjvm.unlink()
            with patch.object(EVIDENCE.subprocess, "run", side_effect=(
                subprocess.CompletedProcess([], 0, "", settings),
            )):
                with self.assertRaisesRegex(EVIDENCE.EvidenceError, "no PlantUML JVM library"):
                    EVIDENCE.detect_java_home({"PATH": "/safe/bin"})

    def test_only_macos_27_and_arm64_rust_host_are_accepted(self) -> None:
        good = valid_comment()
        payload = json.loads(comment_body(good).split("\n", 1)[1])
        for macos, rust_host in (
            ("13.7.8", "aarch64-apple-darwin"),
            ("14.7.8", "aarch64-apple-darwin"),
            ("26.0", "aarch64-apple-darwin"),
            ("15.foo", "aarch64-apple-darwin"),
            ("15.7junk", "aarch64-apple-darwin"),
            ("15.0", "x86_64-apple-darwin"),
            (None, "aarch64-apple-darwin"),
            ("15.0", None),
        ):
            changed = {
                **payload,
                "tools": {**payload["tools"], "macos": macos, "rust_host": rust_host},
            }
            comment = {**good, "body": EVIDENCE.MARKER + "\n" + json.dumps(changed)}
            with self.subTest(macos=macos, rust_host=rust_host):
                self.assertFalse(EVIDENCE.verify_from_api(
                    REPOSITORY, 7, expected_base=BASE, expected_head=HEAD,
                    fetch=snapshots(comment), now=NOW, expected_workflow_digest="d" * 64,
                ))
