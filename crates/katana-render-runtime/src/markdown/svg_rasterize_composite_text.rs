use super::layers;
use resvg::usvg;
use tiny_skia::Transform;

pub(crate) trait TextRasterizer {
    fn render(
        &self,
        text: &usvg::Text,
        transform: Transform,
        pixmap: &mut tiny_skia::PixmapMut<'_>,
    ) -> Result<bool, String>;
}

pub(super) fn render_text_node(
    node: &usvg::Node,
    text: &usvg::Text,
    transform: Transform,
    pixmap: &mut tiny_skia::PixmapMut<'_>,
    text_rasterizer: Option<&dyn TextRasterizer>,
) -> Result<(), String> {
    #[cfg(all(test, target_os = "macos"))]
    super::super::html_glyph::record_route(
        text,
        if text_rasterizer.is_some() {
            "composite-rasterizer"
        } else {
            "composite-resvg"
        },
        None,
    );
    if let Some(text_rasterizer) = text_rasterizer
        && text_rasterizer.render(text, transform, pixmap)?
    {
        return Ok(());
    }
    layers::render_existing_node(node, transform, pixmap);
    Ok(())
}

#[cfg(all(test, target_os = "macos"))]
mod tests {
    use super::*;
    use crate::markdown::svg_rasterize::html_glyph::{
        PaintCaptureScope, selected_route_projection,
    };

    #[test]
    fn composite_route_records_resvg_when_no_custom_rasterizer() -> Result<(), String> {
        let mut database = usvg::fontdb::Database::new();
        database
            .load_font_data(crate::markdown::svg_rasterize::font_file_fixture::FONT_BYTES.to_vec());
        let options = usvg::Options {
            fontdb: std::sync::Arc::new(database),
            ..Default::default()
        };
        let tree = usvg::Tree::from_str(r#"<svg xmlns="http://www.w3.org/2000/svg"><text id="capture" font-family="Noto Sans">AV</text></svg>"#, &options).map_err(|error| error.to_string())?;
        let node = tree.node_by_id("capture").ok_or("fixture text missing")?;
        let usvg::Node::Text(text) = node else {
            return Err("fixture is not text".into());
        };
        let scope = PaintCaptureScope::enter_for_svg_text("AV", "capture");
        let mut pixmap = tiny_skia::Pixmap::new(128, 64).ok_or("pixmap unavailable")?;
        render_text_node(
            node,
            text,
            Transform::identity(),
            &mut pixmap.as_mut(),
            None,
        )?;
        assert_eq!(
            selected_route_projection(&scope.snapshot())[0]["outcome"],
            "composite-resvg"
        );
        Ok(())
    }
}
