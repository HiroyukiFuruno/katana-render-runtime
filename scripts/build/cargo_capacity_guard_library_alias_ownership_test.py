import unittest

import cargo_capacity_guard_library_alias_ownership_test_classifier_cases as classifier
import cargo_capacity_guard_library_alias_ownership_test_eviction_cases as eviction
import cargo_capacity_guard_library_alias_ownership_test_ownership_cases as ownership


class LibraryAliasTests(classifier.LibraryAliasTests, ownership.LibraryAliasTests, eviction.LibraryAliasTests):
    """分割先の全ケースを元の入口に集約する。"""


if __name__ == "__main__":
    unittest.main()
