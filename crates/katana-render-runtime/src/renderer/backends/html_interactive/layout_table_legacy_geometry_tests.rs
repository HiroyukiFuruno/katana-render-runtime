use super::*;

#[test]
fn static_table_layout_resolves_legacy_percent_columns_and_height() -> Result<(), String> {
    let viewport = HtmlBrowserViewport::new(200, 100, 1.0).map_err(|error| error.to_string())?;
    let svg = SvgRasterizeOps::with_html_font_render_scope(|| {
        StaticHtmlFragmentRenderer::render(
            r##"<!doctype html><body style="margin:0"><div style="width:200px;height:100px"><table border="1" width="100%" height="100%" style="border-collapse:collapse"><tr><th width="4%" bgcolor="#ff0000">A</th><th width="12%" bgcolor="#00ff00">B</th><th>C</th></tr></table></div></body>"##,
            viewport,
        )
    })?;
    let document = roxmltree::Document::parse(&svg).map_err(|error| error.to_string())?;
    let mut cells = table_geometry_cells(&document);
    cells.sort_by(|left, right| left.1.total_cmp(&right.1));
    assert_eq!(cells.len(), 2);
    assert_eq!(cells[0].0, "#ff0000");
    assert_eq!(cells[1].0, "#00ff00");
    assert!((cells[0].2 - 14.5625).abs() < 0.75);
    assert!((cells[1].2 - 23.875).abs() < 0.75);
    for cell in &cells {
        /* WHY: 共有borderの半幅を両端に含むpaint boundsと、DOM上のrow trackを区別する。 */
        assert!((cell.3 - 100.0).abs() < 0.01);
        assert!((cell.3 - 1.0 - 99.0).abs() < 0.01);
    }
    Ok(())
}

fn table_geometry_cells<'a>(
    document: &'a roxmltree::Document<'a>,
) -> Vec<(&'a str, f32, f32, f32)> {
    document
        .descendants()
        .filter_map(|node| {
            let fill = node.attribute("fill")?;
            let color = matches!(fill, "#ff0000" | "#00ff00").then_some(fill)?;
            Some((
                color,
                node.attribute("x")?.parse::<f32>().ok()?,
                node.attribute("width")?.parse::<f32>().ok()?,
                node.attribute("height")?.parse::<f32>().ok()?,
            ))
        })
        .collect()
}
