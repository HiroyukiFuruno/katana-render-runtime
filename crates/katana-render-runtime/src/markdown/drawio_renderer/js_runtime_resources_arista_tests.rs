use super::{DrawioResourceCatalog, DrawioResourceSelector};
use base64::Engine as _;

#[test]
fn arista_resource_archive_resolves_versioned_official_path() -> Result<(), String> {
    let path = "drawio-libs/libs/arista/DCS-7304.svg";
    let source = "image=/assets/arista/1/DCS-7304.svg";
    let resources = DrawioResourceCatalog::builtin(source)?;
    let resource = resources
        .iter()
        .find(|resource| resource.path == path)
        .ok_or("referenced Arista resource missing")?;
    let bytes = base64::engine::general_purpose::STANDARD
        .decode(&resource.content)
        .map_err(|error| error.to_string())?;
    assert!(String::from_utf8_lossy(&bytes).contains("<svg"));
    let incomplete = DrawioResourceSelector::new("image=/assets/arista/1");
    assert!(!incomplete.includes(path));
    Ok(())
}
