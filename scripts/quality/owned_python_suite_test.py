"""分割したPythonテストの入口の欠落と置換を拒否する。"""
import unittest

from owned_python_suite import test_owners

ENTRY = "scripts/mermaid/native_cli_build_producer_test.py"
PART = "scripts/mermaid/native_build_cases_part.py"
BASE = "scripts/mermaid/native_build_cases_base.py"
INPUT = {
    ENTRY: "import native_build_cases_part as part\nclass All(part.Cases): pass",
    PART: "from native_build_cases_base import Fixture\nclass Cases(Fixture):\n def test_a(self): pass",
    BASE: "import unittest\nclass Fixture(unittest.TestCase): pass",
}


class PythonSuiteTest(unittest.TestCase):
    def test_entry_includes_the_complete_import_chain(self) -> None:
        links, broken = test_owners(INPUT)
        self.assertFalse(broken)
        self.assertEqual({name: owner[0] for name, owner in links.items()}, dict.fromkeys(INPUT, ENTRY))

    def test_rejects_unknown_shadowed_and_missing_bases(self) -> None:
        for mutation in [
            {ENTRY: "import native_build_cases_part as part"},
            {ENTRY: INPUT[ENTRY] + "\npart = None"},
            {ENTRY: INPUT[ENTRY].replace("part.Cases", "part.Cases, Foreign")},
            {BASE: INPUT[BASE].replace("unittest.TestCase", "object")},
            {BASE: INPUT[BASE] + "\nunittest.TestCase = object"},
            {PART: INPUT[PART].replace("class Cases", "@unittest.skip('all')\nclass Cases")},
            {PART: INPUT[PART].replace("Fixture):", "Cases):")},
            {"scripts/mermaid/native_build_cases_orphan.py": INPUT[PART]},
        ]:
            with self.subTest(mutation=mutation):
                owners, broken = test_owners(INPUT | mutation)
                self.assertFalse(owners)
                self.assertIn(ENTRY, broken)

    def test_deleting_the_suite_is_detected(self) -> None:
        sources = INPUT.copy()
        del sources[ENTRY]
        self.assertIn(PART, test_owners(sources)[1])

    def test_program_evidence_and_source_reuse_have_independent_entry_points(self) -> None:
        root = "scripts/release/"
        entries = {
            root + "verify_html_performance_evidence_test.py": "proof_measurement",
            root + "html_performance_source_reuse_test.py": "source_reuse_cases_checkout",
        }
        sources: dict[str, str] = {}
        for name, module in entries.items():
            sources[name] = f"from {module} import Cases as Cases"
            sources[root + module + ".py"] = "import unittest\nclass Cases(unittest.TestCase):\n def test_case(self): pass"
        owners, broken = test_owners(sources)
        self.assertFalse(broken)
        for name, module in entries.items():
            self.assertEqual(owners[root + module + ".py"][0], name)
        suite, reuse = entries
        owners, broken = test_owners(sources | {reuse: "import unittest"})
        self.assertIn(reuse, broken)
        self.assertNotIn(suite, broken)
        self.assertEqual(owners[suite][0], suite)
