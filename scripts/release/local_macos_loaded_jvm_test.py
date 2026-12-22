from __future__ import annotations

import unittest

from mac_tool_fixture import macho
from macos_macho import NativeImage, parse_image
from macos_native_libraries import _verify_native_closure
from macos_tool_model import JAVA_ANCHOR, InventoryEntry, ProvenanceError

JVM = "@rpath/libjvm.dylib"
LIBRARY = "/lib/server/libjvm.dylib"
NETWORK = "/lib/libnet.dylib"


def image(*names: str) -> NativeImage:
    value = parse_image(macho(names=names, filetype=6))
    assert value is not None
    return value


def verify(images: dict[str, NativeImage], *, root: str = JAVA_ANCHOR) -> None:
    java = NativeImage(["@rpath/libjli.dylib"], ["@loader_path/../lib"], None)
    tree = {"/bin/java": java, "/lib/libjli.dylib": image(), **images}
    natives = {root + k: v for k, v in tree.items()}
    files = {k: InventoryEntry("file", 0o111, "1" * 64) for k in natives}
    _verify_native_closure(files, natives, root + "/bin/java")


class LoadedJvmTest(unittest.TestCase):
    def setUp(self) -> None:
        self.images = {
            LIBRARY: image(JVM),
            NETWORK: NativeImage([JVM], ["@loader_path/."], "@rpath/libnet.dylib"),
        }

    def test_uses_authenticated_jvm_with_the_same_install_name(self) -> None:
        verify(self.images)

    def test_runtime_must_be_an_authenticated_image_at_the_expected_location(self) -> None:
        for files in ({NETWORK: self.images[NETWORK]}, {**self.images, LIBRARY: image()},
                      {**self.images, LIBRARY: image("@rpath/other.dylib")},
                      {**self.images, "/lib/unrelated.dylib": image(JVM)}):
            with self.subTest(files=files), self.assertRaises(ProvenanceError):
                verify(files)

    def test_ambiguous_install_names_and_executable_ids_are_invalid(self) -> None:
        with self.assertRaises(ProvenanceError):
            image(JVM, JVM)
        with self.assertRaises(ProvenanceError):
            parse_image(macho(names=(JVM,)))

    def test_jvm_reference_does_not_exempt_unsafe_paths_or_shadowing(self) -> None:
        for extra in ({"/lib/libjvm.dylib": image()},
                      {NETWORK: NativeImage([JVM], ["/tmp/unverified"], None)},
                      {NETWORK: NativeImage([JVM, "@rpath/unverified.dylib"], [], None)}):
            with self.subTest(extra=extra), self.assertRaises(ProvenanceError):
                verify({**self.images, **extra})

    def test_launcher_and_jvm_cannot_depend_on_the_preload_they_establish(self) -> None:
        for owner in ("/bin/java", "/lib/libjli.dylib", LIBRARY):
            ident = JVM if owner == LIBRARY else None
            with self.subTest(owner=owner), self.assertRaises(ProvenanceError):
                verify({**self.images, owner: NativeImage([JVM], [], ident)})
