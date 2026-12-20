import json
import subprocess
import sys
import unittest
from pathlib import Path

import pre_split_rust_inputs as source


class PreSplitRustInputsTest(unittest.TestCase):
    root = Path(__file__).parents[2]

    def run_cli(self) -> dict[str, str]:
        result = subprocess.run(
            [sys.executable, "scripts/release/pre_split_rust_inputs.py"],
            cwd=self.root,
            capture_output=True,
            text=True,
            check=True,
        )
        value = json.loads(result.stdout)
        self.assertIsInstance(value, dict)
        return {str(key): str(body) for key, body in value.items()}

    def test_reads_exact_git_objects_as_utf8_json(self) -> None:
        value = self.run_cli()
        self.assertTrue(value)
        self.assertTrue(all(path.startswith(source.ROOT_PREFIX) for path in value))
        self.assertTrue(all(path.endswith(".rs") for path in value))
        path = "crates/katana-render-runtime/src/lib.rs"
        expected = subprocess.check_output(
            ["git", "--no-replace-objects", "show", f"{source.BASE}:{path}"],
            cwd=self.root,
            text=True,
        )
        self.assertEqual(value[path], expected)

    def test_rejects_unsafe_archive_paths(self) -> None:
        for path in ("../escape.rs", "/absolute.rs", "src/../escape.rs"):
            with self.subTest(path=path):
                with self.assertRaises(ValueError):
                    source.validate_member(path)

    def test_rejects_non_rust_or_outside_inputs(self) -> None:
        paths = source.input_paths(self.root)
        self.assertIn(source.ROOT_PREFIX + "markdown/mermaid_renderer", paths)
        self.assertTrue(all(path.startswith(source.ROOT_PREFIX) for path in paths))
        self.assertTrue(all(Path(name).suffix in {"", ".rs"} for name in paths))
        self.assertNotIn("scripts/runtime-bundles/runtime-bundle-definitions.ts", paths)


if __name__ == "__main__":
    unittest.main()
