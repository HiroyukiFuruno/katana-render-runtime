"""Load all regression cases for unittest discovery and direct invocation."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    from release_history_cases import HistoryTests as HistoryTests
    from release_manifest_cases import ManifestTests as ManifestTests
    from release_squash_cases import SquashTests as SquashTests
finally:
    sys.path.pop(0)


if __name__ == "__main__":
    unittest.main()
