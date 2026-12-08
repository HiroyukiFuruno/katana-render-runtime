use super::*;

#[test]
fn svg_viewport_uses_lengths_and_rejects_invalid_viewbox() -> Result<(), String> {
    let document = roxmltree::Document::parse("<svg width='120px' height='80'/>")
        .map_err(|error| error.to_string())?;
    assert_eq!(svg_viewport(document.root_element())?, (120.0, 80.0));
    for xml in ["<svg viewBox='0 0 bad 20'/>", "<svg viewBox='0 0 10'/>"] {
        let document = roxmltree::Document::parse(xml).map_err(|error| error.to_string())?;
        assert!(svg_viewport(document.root_element()).is_err());
    }
    Ok(())
}

#[test]
fn label_dimensions_reject_invalid_and_non_finite_values() -> Result<(), String> {
    for width in ["bad", "bad%", "NaN", "0", "-1", "1e20"] {
        let xml = format!("<foreignObject width='{width}' height='10'/>");
        let document = roxmltree::Document::parse(&xml).map_err(|error| error.to_string())?;
        assert!(
            label_geometry(document.root_element(), (100.0, 100.0)).is_err(),
            "{width}"
        );
    }
    Ok(())
}

#[test]
fn label_geometry_reports_percent_placement_and_rejects_invalid_coordinates() -> Result<(), String>
{
    let document =
        roxmltree::Document::parse("<foreignObject x='10%' y='25%' width='50%' height='24.5px'/>")
            .map_err(|error| error.to_string())?;
    let geometry = label_geometry(document.root_element(), (200.0, 80.0))?;
    assert_eq!((geometry.x, geometry.y), (20.0, 20.0));
    assert_eq!(
        (geometry.viewport.width, geometry.viewport.height),
        (100, 25)
    );
    assert!(geometry.viewport.validate().is_ok());
    for attributes in [
        "x='bad' height='10'",
        "x='bad%' height='10'",
        "y='bad' height='10'",
        "height='-1'",
        "height='NaN'",
        "height='bad'",
    ] {
        let xml = format!("<foreignObject width='10' {attributes}/>");
        let document = roxmltree::Document::parse(&xml).map_err(|error| error.to_string())?;
        assert!(label_geometry(document.root_element(), (100.0, 100.0)).is_err());
    }
    Ok(())
}
