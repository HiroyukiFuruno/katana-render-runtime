use std::collections::BTreeMap;

use katana_render_runtime_assets::{
    DRAWIO_ARISTA_RESOURCES_INDEX, DRAWIO_ARISTA_RESOURCES_UNCOMPRESSED_LENGTH,
};

type DrawioResourceArchiveEntry = (&'static str, usize, usize);

pub(super) struct DrawioResourceArchiveGroup {
    compressed_start: usize,
    compressed_length: usize,
    uncompressed_length: usize,
    index: &'static [DrawioResourceArchiveEntry],
}

include!("../../src/markdown/drawio_renderer/generated/drawio-resources-index.rs");

const RESOURCES: &str = include_str!(
    "../../src/markdown/drawio_renderer/js_runtime/resources/drawio-resource-manifest.json"
);

type TestResult<T> = Result<T, Box<dyn std::error::Error>>;

fn resource_sizes() -> TestResult<BTreeMap<String, u64>> {
    let catalog: serde_json::Value = serde_json::from_str(RESOURCES)?;
    let mut sizes = BTreeMap::new();
    for entry in catalog["resources"].as_array().ok_or("missing resources")? {
        let name = entry["logicalPath"].as_str().ok_or("missing path")?;
        let size = entry["byteSize"].as_u64().ok_or("missing size")?;
        assert_eq!(sizes.insert(name.to_owned(), size), None, "{name}");
    }
    Ok(sizes)
}

fn verify_offsets(entries: &[DrawioResourceArchiveEntry], expected: usize) {
    let mut offset = 0;
    assert!(!entries.is_empty());
    for &(name, start, length) in entries {
        assert_eq!(start, offset, "{name}");
        assert!(length > 0, "{name}");
        offset += length;
    }
    assert_eq!(offset, expected);
}

#[test]
fn drawio_groups_cover_the_archive_and_every_catalog_resource_once() -> TestResult<()> {
    let mut sizes = resource_sizes()?;
    let mut offset = 0;
    for group in DRAWIO_RESOURCE_ARCHIVE_GROUPS {
        assert_eq!(group.compressed_start, offset);
        assert!(group.compressed_length > 0);
        offset += group.compressed_length;
        verify_offsets(group.index, group.uncompressed_length);
        for &(name, _, length) in group.index {
            assert_eq!(sizes.remove(name), Some(u64::try_from(length)?), "{name}");
        }
    }
    let archive = concat!(
        env!("CARGO_MANIFEST_DIR"),
        "/src/markdown/drawio_renderer/generated/drawio-resources.bin.br"
    );
    assert_eq!(std::fs::metadata(archive)?.len(), u64::try_from(offset)?);

    verify_arista_resources(&mut sizes);
    assert!(sizes.is_empty(), "missing resources: {sizes:?}");
    Ok(())
}

fn verify_arista_resources(sizes: &mut BTreeMap<String, u64>) {
    // Arista は変換後の SVG を別に格納するため、公開版の範囲と原本のパスを照合する。
    verify_offsets(
        DRAWIO_ARISTA_RESOURCES_INDEX,
        DRAWIO_ARISTA_RESOURCES_UNCOMPRESSED_LENGTH,
    );
    for &(name, _, _) in DRAWIO_ARISTA_RESOURCES_INDEX {
        assert!(name.starts_with("drawio-libs/libs/arista/"));
        assert!(sizes.remove(name).is_some(), "{name}");
    }
}
