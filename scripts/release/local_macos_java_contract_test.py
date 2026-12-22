from pathlib import Path
import re
import unittest

from macos_temurin import JAVA_LTS, matches_java_lts, matches_release

ROOT = Path(__file__).resolve().parents[2]


class JavaVersionContract(unittest.TestCase):
    def test_every_active_setup_java_uses_the_same_temurin_lts(self) -> None:
        workflows = ROOT / ".github/workflows"
        actions = ROOT / ".github/actions"
        seen = set()
        for path in (*workflows.glob("*.yml"), *actions.glob("*/action.yml")):
            source = path.read_text()
            for step in re.split(r"(?m)^ +-[ ]", source):
                if "uses: actions/setup-java@" not in step:
                    continue
                with self.subTest(path=path):
                    self.assertRegex(step, r"(?m)^ +distribution: temurin$")
                    self.assertEqual(re.findall(r'(?m)^ +java-version: "(\d+)"$', step), [str(JAVA_LTS)])
                    seen.add(path)
        self.assertTrue({
            workflows / "release-preflight.yml", workflows / "os-limited-fix.yml",
            actions / "preflight-tools/action.yml", actions / "native-tools/action.yml",
        }.issubset(seen))

    def test_old_or_unrelated_versions_cannot_satisfy_the_runtime_check(self) -> None:
        self.assertTrue(matches_java_lts('openjdk version "25.0.5.1"'))
        for value in ('openjdk version "21.0.13"', 'java version "250"', 'java version "27"', None):
            with self.subTest(value=value):
                self.assertFalse(matches_java_lts(value))

    def test_archive_name_and_download_belong_to_the_exact_release(self) -> None:
        tag = "jdk-25.0.5.1+2"
        name = "OpenJDK25U-jdk_aarch64_mac_hotspot_25.0.5.1_2.tar.gz"
        url = "https://github.com/adoptium/temurin25-binaries/releases/download/jdk-25.0.5.1%2B2/" + name
        self.assertTrue(matches_release(tag, name, url))
        self.assertFalse(matches_release(tag, name, url.replace("temurin25", "temurin21")))
        self.assertFalse(matches_release(tag.replace("+2", "+3"), name, url))
        self.assertFalse(matches_release(tag, name.replace("aarch64", "x64"), url))
