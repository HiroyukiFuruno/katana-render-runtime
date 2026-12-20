from unittest import TestCase

from module_asset_package import verify_assets


class AssetPackageTest(TestCase):
    def setUp(self) -> None:
        self.runtime = {"vendor/drawio/32.8.0/LICENSE", "vendor/drawio/32.8.0/drawio.min.js.sha256"}
        self.assets = {
            "assets/drawio.min.js.br", "assets/drawio-arista-resources.bin.br", "assets/licenses/drawio/LICENSE",
        }

    def test_published_layout(self) -> None:
        verify_assets(self.runtime, self.assets)

    def test_each_file_is_required_in_its_package(self) -> None:
        for path in self.runtime | self.assets:
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, "missing"):
                verify_assets(self.runtime ^ {path}, self.assets ^ {path})

    def test_rejects_uncompressed_assets_and_duplicate_resources(self) -> None:
        with self.assertRaisesRegex(ValueError, "uncompressed"):
            verify_assets(self.runtime, self.assets | {"assets/drawio.min.js"})
        with self.assertRaisesRegex(ValueError, "duplicate"):
            verify_assets(self.runtime | {"assets/drawio-arista-resources.bin.br"}, self.assets)
