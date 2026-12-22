from __future__ import annotations

from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import local_macos_tool_provenance as PROVENANCE
import macos_archive_inventory as inventory_reader
import macos_installed_tools
from mac_tool_fixture import OfficialFixture, archive, digest, macho


class ArchiveInventoryTest(unittest.TestCase):
    def test_archive_digest_checked_before_parsing_and_inventory_bounds(self) -> None:
        with self.assertRaises(PROVENANCE.ProvenanceError):
            inventory_reader._archive_inventory(b"not tar", "0" * 64, "graphviz/1.0", inventory_reader._Budget())
        blob = archive({"graphviz/1.0/file": b"12345", "graphviz/1.0/second": b"x"})
        for limit in ("MAX_ENTRIES", "MAX_CONTENT_BYTES", "MAX_UNCOMPRESSED_ARCHIVE_BYTES", "MAX_TOTAL_ARCHIVE_BYTES", "MAX_FILE_BYTES"):
            with self.subTest(limit=limit), patch.object(inventory_reader, limit, 1), self.assertRaises(PROVENANCE.ProvenanceError):
                inventory_reader._archive_inventory(blob, digest(blob), "graphviz/1.0", inventory_reader._Budget())

    def test_authenticated_jdk_setgid_directories_are_metadata_not_privileged_files(self) -> None:
        directory = tarfile.TarInfo("jdk-25.0.5.1+1/Contents/Home/bin")
        directory.type = tarfile.DIRTYPE
        directory.mode = 0o2755
        blob = archive({"jdk-25.0.5.1+1/Contents/Home/bin/java": macho()}, extra=[directory])
        inventory, _ = inventory_reader._archive_inventory(blob, digest(blob), "jdk-25.0.5.1+1", inventory_reader._Budget())
        self.assertIn("Contents/Home/bin/java", inventory)
        with tempfile.TemporaryDirectory() as temporary:
            proof, java_home, cellar = OfficialFixture().install(Path(temporary))
            (java_home / "bin").chmod(0o2755)
            with patch.object(macos_installed_tools, "CELLAR", str(cellar)):
                PROVENANCE.verify_installed_host_tools(proof, java_home)
                (java_home / "bin/java").chmod(0o2755)
                with self.assertRaises(PROVENANCE.ProvenanceError):
                    PROVENANCE.verify_installed_host_tools(proof, java_home)
        privileged = tarfile.TarInfo("jdk-25.0.5.1+1/Contents/Home/privileged")
        privileged.mode = 0o2755
        privileged.size = 1
        blob = archive({"jdk-25.0.5.1+1/Contents/Home/bin/java": macho()}, extra=[privileged])
        with self.assertRaises(PROVENANCE.ProvenanceError):
            inventory_reader._archive_inventory(blob, digest(blob), "jdk-25.0.5.1+1", inventory_reader._Budget())

    def test_archive_unsafe_paths_links_duplicates_and_special_entries_decline(self) -> None:
        blobs = [archive({"../escaped": b"x"}), archive({"/absolute": b"x"}), archive({"graphviz/1.0/../escape": b"x"}),
                 archive({"foreign/1.0/file": b"x"}),
                 archive({"graphviz/1.0/link": ("symlink", "../../../escape")}),
                 archive({"graphviz/1.0/link": ("symlink", "/tmp/escape")})]
        for kind in (tarfile.LNKTYPE, tarfile.FIFOTYPE, tarfile.CHRTYPE):
            entry = tarfile.TarInfo("graphviz/1.0/special")
            entry.type = kind
            entry.linkname = "graphviz/1.0/file"
            blobs.append(archive({"graphviz/1.0/file": b"x"}, extra=[entry]))
        duplicate = tarfile.TarInfo("graphviz/1.0/file")
        duplicate.size = 1
        blobs.append(archive({"graphviz/1.0/file": b"x"}, extra=[duplicate]))
        for blob in blobs:
            with self.assertRaises(PROVENANCE.ProvenanceError):
                inventory_reader._archive_inventory(blob, digest(blob), "graphviz/1.0", inventory_reader._Budget())
