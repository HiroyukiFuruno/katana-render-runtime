from __future__ import annotations

import unittest

import macos_bottle_paths as PATHS
import macos_tool_model as MODEL
from macos_macho import NativeImage


class LogicalPathTest(unittest.TestCase):
    def test_supported_homebrew_tokens_are_canonicalized(self) -> None:
        self.assertEqual(
            PATHS.logical_path("@@HOMEBREW_PREFIX@@/bin/dot"),
            "/opt/homebrew/bin/dot",
        )
        self.assertEqual(
            PATHS.logical_path("@@HOMEBREW_CELLAR@@/graphviz/12.0/bin/dot"),
            "/opt/homebrew/Cellar/graphviz/12.0/bin/dot",
        )

    def test_absolute_and_loader_relative_paths_are_unchanged(self) -> None:
        for path in (
            "/usr/lib/libSystem.B.dylib",
            "/opt/homebrew/lib/libcairo.2.dylib",
            "@loader_path/../lib/libgvc.dylib",
            "@rpath/libjli.dylib",
        ):
            with self.subTest(path=path):
                self.assertEqual(PATHS.logical_path(path), path)

    def test_unknown_or_noncanonical_tokens_are_rejected(self) -> None:
        for path in (
            "@@HOMEBREW_PREFIX@@/../bin/dot",
            "@@HOMEBREW_PREFIX@@//bin/dot",
            "@@HOMEBREW_PREFIX@@/./bin/dot",
            "@@OTHER_PREFIX@@/bin/dot",
            "@@HOMEBREW_PREFIX/bin/dot",
            "@@HOMEBREW_PREFIX@@bin/dot",
        ):
            with self.subTest(path=path), self.assertRaises(MODEL.ProvenanceError):
                PATHS.logical_path(path)


class LinkedLibrariesTest(unittest.TestCase):
    def test_direct_opt_homebrew_library_links_to_unique_cellar_file(self) -> None:
        files = {
            "/opt/homebrew/Cellar/cairo/1.18.0/lib/libcairo.2.dylib": MODEL.InventoryEntry(
                "file", 0, "cairo-sha"
            ),
            "/opt/homebrew/Cellar/graphviz/12.0/lib/libgvc.6.dylib": MODEL.InventoryEntry(
                "file", 0, "gvc-sha"
            ),
        }
        natives = {
            "/opt/homebrew/bin/dot": NativeImage(
                ["/opt/homebrew/lib/libcairo.2.dylib", "/usr/lib/libSystem.B.dylib"], [], None,
            )
        }

        links = PATHS.linked_libraries(files, natives)

        self.assertEqual(
            links,
            {
                "/opt/homebrew/lib/libcairo.2.dylib": MODEL.InventoryEntry(
                    "symlink", 0, "/opt/homebrew/Cellar/cairo/1.18.0/lib/libcairo.2.dylib"
                )
            },
        )

    def test_opt_alias_is_not_a_direct_link_candidate(self) -> None:
        files = {
            "/opt/homebrew/Cellar/cairo/1.18.0/lib/libcairo.2.dylib": MODEL.InventoryEntry(
                "file", 0, "cairo-sha"
            )
        }
        natives = {
            "/opt/homebrew/bin/dot": NativeImage(
                ["/opt/homebrew/opt/cairo/lib/libcairo.2.dylib"], [], None,
            )
        }

        self.assertEqual(PATHS.linked_libraries(files, natives), {})

    def test_missing_and_ambiguous_cellar_matches_are_rejected(self) -> None:
        native = NativeImage(["/opt/homebrew/lib/libx.dylib"], [], None)
        files: dict[str, MODEL.InventoryEntry]
        for files in (
            {},
            {
                "/opt/homebrew/Cellar/x/1.0/lib/libx.dylib": MODEL.InventoryEntry("file", 0, "x1"),
                "/opt/homebrew/Cellar/x/2.0/lib/libx.dylib": MODEL.InventoryEntry("file", 0, "x2"),
            },
        ):
            with self.subTest(files=files), self.assertRaises(MODEL.ProvenanceError):
                PATHS.linked_libraries(files, {"/opt/homebrew/bin/dot": native})


if __name__ == "__main__":
    unittest.main()
