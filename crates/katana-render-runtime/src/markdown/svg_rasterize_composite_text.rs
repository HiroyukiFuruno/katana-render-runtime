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
    use crate::test_verdict::must;

    struct RejectingRasterizer;

    impl TextRasterizer for RejectingRasterizer {
        fn render(
            &self,
            _: &usvg::Text,
            _: Transform,
            _: &mut tiny_skia::PixmapMut<'_>,
        ) -> Result<bool, String> {
            Err("test rasterizer rejected text".to_owned())
        }
    }

    fn fixture_text(node: &usvg::Node) -> Result<&usvg::Text, String> {
        let usvg::Node::Text(text) = node else {
            return Err("fixture is not text".into());
        };
        Ok(text)
    }

    fn render_fixture(
        node: &usvg::Node,
        text: &usvg::Text,
        pixmap: &mut tiny_skia::PixmapMut<'_>,
        rasterizer: Option<&dyn TextRasterizer>,
    ) -> Result<(), String> {
        render_text_node(node, text, Transform::identity(), pixmap, rasterizer)?;
        Ok(())
    }

    fn fixture_tree() -> usvg::Tree {
        let mut database = usvg::fontdb::Database::new();
        database
            .load_font_data(crate::markdown::svg_rasterize::font_file_fixture::FONT_BYTES.to_vec());
        let options = usvg::Options {
            fontdb: std::sync::Arc::new(database),
            ..Default::default()
        };
        must(
            usvg::Tree::from_str(
                r#"<svg xmlns="http://www.w3.org/2000/svg"><rect id="shape" width="1" height="1"/><text id="capture" font-family="Noto Sans">AV</text></svg>"#,
                &options,
            ),
            "parse fixture",
        )
    }

    #[test]
    fn composite_route_records_resvg_when_no_custom_rasterizer() {
        let tree = fixture_tree();
        let node = must(tree.node_by_id("capture").ok_or("missing"), "fixture text");
        let text = must(fixture_text(node), "fixture text kind");
        let shape = must(tree.node_by_id("shape").ok_or("missing"), "fixture shape");
        assert!(fixture_text(shape).is_err());
        let scope = PaintCaptureScope::enter_for_svg_text("AV", "capture");
        let mut pixmap = must(
            tiny_skia::Pixmap::new(128, 64).ok_or("unavailable"),
            "fixture pixmap",
        );
        assert!(
            render_fixture(node, text, &mut pixmap.as_mut(), Some(&RejectingRasterizer)).is_err()
        );
        must(
            render_fixture(node, text, &mut pixmap.as_mut(), None),
            "render fixture",
        );
        assert_eq!(
            selected_route_projection(&scope.snapshot())[1]["outcome"],
            "composite-resvg"
        );
    }
}
