use super::archive::{
    DrawioResourceArchiveGroup, compressed_group_contents, group_bytes_for_test, resource_contents,
    selected_groups, validate_resource_archive,
};
use super::selector::{
    DrawioResourceSelector, drawio_prefix, extract_resource_groups, resource_groups,
};
use super::{DrawioResourceCatalog, encoding_for_path, mime_type_for_path};
use crate::markdown::runtime_asset_archive::RuntimeAssetArchive;
use std::time::Instant;

#[path = "js_runtime_resources_arista_tests.rs"]
mod arista_tests;

const FIRST_BUILTIN_GROUP: &DrawioResourceArchiveGroup =
    &super::archive::DRAWIO_RESOURCE_ARCHIVE_GROUPS[0];

#[test]
fn builtin_selects_basic_stencil_shape_scripts_and_referenced_images() -> Result<(), String> {
    let source = r#"
        <mxCell style="shape=mxgraph.ios7ui.button;image=img/lib/azure2/general/File.svg"/>
    "#;
    let resources = DrawioResourceCatalog::builtin(source)?;

    assert!(resources.iter().any(|it| it.path == "stencils/basic.xml"));
    assert!(
        resources
            .iter()
            .any(|it| it.path == "stencils/ios7/misc.xml")
    );
    assert!(resources.iter().any(|it| it.path.starts_with("shapes/")));
    assert!(
        resources
            .iter()
            .any(|it| it.path == "img/lib/azure2/general/File.svg")
    );
    Ok(())
}

#[test]
fn resource_archive_validation_reports_length_and_bounds_errors() -> Result<(), String> {
    assert!(validate_resource_archive(vec![1], 2).is_err());
    assert!(validate_resource_archive(vec![1], 1).is_ok());
    assert!(resource_contents(&[1], "overflow", usize::MAX, 2).is_err());
    assert!(resource_contents(&[1], "out-of-bounds", 0, 2).is_err());
    assert!(matches!(resource_contents(&[1], "valid", 0, 1), Ok([1])));
    assert!(compressed_group_contents(&[1], usize::MAX, 2).is_err());
    assert!(compressed_group_contents(&[1], 0, 2).is_err());
    let empty_group = compressed_group_contents(&[], 0, 0)?;
    assert!(RuntimeAssetArchive::brotli(empty_group).is_err());
    Ok(())
}

#[test]
fn invalid_resource_group_stops_before_brotli_decompression() {
    let invalid_group = DrawioResourceArchiveGroup {
        compressed_start: usize::MAX,
        compressed_length: 1,
        uncompressed_length: 0,
        index: &[],
    };

    assert!(group_bytes_for_test(&invalid_group).is_err());
}

#[test]
fn truncated_builtin_group_is_rejected_during_decompression() -> Result<(), String> {
    let truncated = DrawioResourceArchiveGroup {
        compressed_length: FIRST_BUILTIN_GROUP.compressed_length - 1,
        ..*FIRST_BUILTIN_GROUP
    };
    let error = group_bytes_for_test(&truncated)
        .err()
        .ok_or("truncated Draw.io group was accepted")?;
    assert!(!error.contains("length mismatch"), "{error}");
    Ok(())
}

#[test]
fn builtin_group_rejects_inconsistent_uncompressed_length() -> Result<(), String> {
    let wrong_length = DrawioResourceArchiveGroup {
        uncompressed_length: FIRST_BUILTIN_GROUP.uncompressed_length + 1,
        ..*FIRST_BUILTIN_GROUP
    };
    let error = group_bytes_for_test(&wrong_length)
        .err()
        .ok_or("incorrect Draw.io group length was accepted")?;
    assert!(
        error.contains("Draw.io resource archive length mismatch"),
        "{error}"
    );
    Ok(())
}

#[test]
fn basic_diagram_selects_only_its_small_resource_group() -> Result<(), String> {
    let source = "<mxGraphModel><root/></mxGraphModel>";
    let selector = DrawioResourceSelector::new(source);
    let selected = selected_groups(&selector);
    let selected_bytes: usize = selected.iter().map(|group| group.uncompressed_length).sum();
    let archive_bytes: usize = super::archive::DRAWIO_RESOURCE_ARCHIVE_GROUPS
        .iter()
        .map(|group| group.uncompressed_length)
        .sum();

    assert_eq!(selected.len(), 1);
    assert_eq!(selected[0].index, [("stencils/basic.xml", 0, 43_925)]);
    assert_eq!(selected_bytes, 43_925);
    assert!(selected_bytes < archive_bytes);
    assert!(
        super::archive::DRAWIO_RESOURCE_ARCHIVE_GROUPS
            .iter()
            .filter(|group| !selected
                .iter()
                .any(|selected_group| std::ptr::eq(*selected_group, *group)))
            .any(|group| group.uncompressed_length > selected_bytes)
    );

    let resources = DrawioResourceCatalog::builtin(source)?;
    assert_eq!(resources.len(), 1);
    assert_eq!(resources[0].path, "stencils/basic.xml");
    assert_eq!(resources[0].content.len(), selected_bytes);
    Ok(())
}

#[test]
fn repeated_basic_diagram_collection_remains_small_and_deterministic() -> Result<(), String> {
    let source = "<mxGraphModel><root/></mxGraphModel>";
    let started = Instant::now();
    for _ in 0..8 {
        let resources = DrawioResourceCatalog::builtin(source)?;
        assert_eq!(resources.len(), 1);
        assert_eq!(resources[0].path, "stencils/basic.xml");
    }
    eprintln!(
        "eight basic Draw.io resource collections completed in {:?}",
        started.elapsed()
    );
    Ok(())
}

#[test]
fn mime_type_for_path_covers_supported_assets() {
    assert_eq!(mime_type_for_path("a.xml"), "text/xml");
    assert_eq!(mime_type_for_path("a.js"), "application/javascript");
    assert_eq!(mime_type_for_path("a.svg"), "image/svg+xml");
    assert_eq!(mime_type_for_path("a.png"), "image/png");
    assert_eq!(mime_type_for_path("a.jpg"), "image/jpeg");
    assert_eq!(mime_type_for_path("a.jpeg"), "image/jpeg");
    assert_eq!(mime_type_for_path("a.gif"), "image/gif");
    assert_eq!(mime_type_for_path("a.bin"), "application/octet-stream");
}

#[test]
fn encoding_for_path_covers_binary_and_text_assets() {
    assert!(matches!(
        encoding_for_path("a.png"),
        super::DrawioResourceEncoding::Base64
    ));
    assert_eq!(encoding_for_path("a.xml").as_str(), "text");
    assert_eq!(encoding_for_path("a.png").as_str(), "base64");
}

#[test]
fn resource_groups_and_prefix_handle_known_values() {
    assert_eq!(resource_groups("rackGeneral"), vec!["rack".to_string()]);
    assert_eq!(resource_groups("custom"), vec!["custom".to_string()]);
    assert!(extract_resource_groups("shape=mxgraph.rackGeneral.server").contains("rack"));
    assert_eq!(drawio_prefix(";"), None);
}

#[test]
fn selector_covers_stencil_and_shape_variants() {
    let selector =
        DrawioResourceSelector::new("shape=mxgraph.arrows2.arrow;shape=mxgraph.custom.group/item");

    assert!(selector.includes("stencils/basic.xml"));
    assert!(selector.includes("stencils/arrows.xml"));
    assert!(selector.includes("stencils/custom/group/item.xml"));
    assert!(!selector.includes("stencils/custom.xml.js"));
    assert!(!selector.includes("images/custom.svg"));
    assert!(selector.includes("shapes/custom.js"));
}

#[test]
fn selector_covers_image_reference_variants() {
    let selector = DrawioResourceSelector::new(
        "image=img/icon.svg;image=/img/photo.png;image=img/photo.jpg;image=img/photo.jpeg;image=img/photo.gif",
    );

    assert!(selector.includes("img/icon.svg"));
    assert!(selector.includes("img/photo.png"));
    assert!(selector.includes("img/photo.jpg"));
    assert!(selector.includes("img/photo.jpeg"));
    assert!(selector.includes("img/photo.gif"));
    assert!(!selector.includes("img/missing.webp"));
}

#[test]
fn selector_loads_er_markers_without_mxgraph_shape() -> Result<(), String> {
    let selector = DrawioResourceSelector::new(
        r#"<mxCell style="startArrow=ERmandOne;endArrow=ERoneToMany;" edge="1"/>"#,
    );

    assert!(selector.includes("shapes/er/mxER.js"));
    assert!(!selector.includes("shapes/mxBasic.js"));

    let resources = DrawioResourceCatalog::builtin(
        r#"<mxCell style="startArrow=ERmandOne;endArrow=ERoneToMany;" edge="1"/>"#,
    )?;
    let marker_script = resources
        .iter()
        .find(|resource| resource.path == "shapes/er/mxER.js")
        .ok_or("ER marker script was not packaged")?;
    assert!(marker_script.content.contains("ERmandOne"));
    assert!(marker_script.content.contains("ERoneToMany"));
    Ok(())
}

#[test]
fn selector_does_not_load_er_markers_for_plain_arrows() {
    let selector = DrawioResourceSelector::new(
        r#"<mxCell style="startArrow=none;endArrow=classic;" edge="1"/>"#,
    );

    assert!(!selector.includes("shapes/er/mxER.js"));
}

#[test]
fn selector_maps_official_arista_asset_url_to_packaged_library_path() {
    let selector = DrawioResourceSelector::new(
        r#"<mxCell style="image=https://icons.diagrams.net/assets/arista/1/DCS-7050S-52.svg;"/>"#,
    );

    assert!(selector.includes("drawio-libs/libs/arista/DCS-7050S-52.svg"));
    assert!(!selector.includes("drawio-libs/libs/arista/DCS-7050S-48.svg"));
    let invalid = DrawioResourceSelector::new(
        "image=https://icons.diagrams.net/assets/arista/invalid/DCS-7050S-52.svg",
    );
    assert!(!invalid.includes("drawio-libs/libs/arista/DCS-7050S-52.svg"));
}

#[test]
fn selector_rejects_unrelated_paths_without_drawio_shape() {
    let selector = DrawioResourceSelector::new("image=photo.svg");

    assert!(!selector.includes("stencils/custom.xml"));
    assert!(!selector.includes("shapes/custom.js"));
    assert!(selector.includes("photo.svg"));
    assert!(!selector.includes("img/other.svg"));
    assert!(!selector.includes("img/photo.svg.map"));
    assert!(!selector.includes("assets/photo.png"));
}

#[test]
fn resource_group_aliases_and_prefix_delimiters_are_normalized() {
    for (prefix, expected) in [
        ("arrows2", "arrows"),
        ("ios", "ios7"),
        ("ios7", "ios7"),
        ("ios7ui", "ios7"),
        ("pid2misc", "pid2"),
        ("pid2valves", "pid2"),
        ("rackGeneral", "rack"),
        ("veeam2", "veeam"),
    ] {
        assert_eq!(resource_groups(prefix), vec![expected.to_string()]);
    }

    for suffix in [".rest", ";rest", "\"rest", "'rest", "&rest", " rest"] {
        assert_eq!(drawio_prefix(&format!("prefix{suffix}")), Some("prefix"));
    }
    assert_eq!(drawio_prefix(""), None);
    assert_eq!(drawio_prefix(".rest"), None);
}

#[test]
fn extract_resource_groups_scans_all_shape_references_and_ignores_empty_prefixes() {
    let groups = extract_resource_groups(
        "shape=mxgraph.ios7ui.button shape=mxgraph..invalid shape=mxgraph.veeam2.server",
    );

    assert!(groups.contains("ios7"));
    assert!(groups.contains("veeam"));
    assert!(!groups.contains("invalid"));
    assert_eq!(groups.len(), 2);
}
