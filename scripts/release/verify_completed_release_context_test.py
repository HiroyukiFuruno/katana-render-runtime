from __future__ import annotations

import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).parent))

from completed_release_cases_context_success import CompletedReleaseContextEvidenceTest as CompletedReleaseContextEvidenceTest
from completed_release_cases_context_mutations import CompletedReleaseContextMutationTest as CompletedReleaseContextMutationTest
from completed_release_cases_context_tree import CompletedReleaseContextTreeTest as CompletedReleaseContextTreeTest
from completed_release_cases_routing import ReleaseCompletionRoutingTest as ReleaseCompletionRoutingTest


if __name__ == "__main__":
    unittest.main()
