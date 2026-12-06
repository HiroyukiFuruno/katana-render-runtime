use super::super::html_browser::HtmlBrowserViewport;
use super::super::html_document::HtmlDocument;
use super::layout::HtmlLayoutRenderer;
use super::layout_measurement_cache::FlowMeasurementCache;
use super::svg::strip_generated_background;
use std::{
    cell::RefCell,
    collections::{HashMap, HashSet},
    rc::Rc,
};

/// 静的HTMLを既存のネイティブレイアウトに渡す。V8や外部資源の取得は行わない。
/// 親SVGへの配置・クリップ・背景合成と、書体scopeの共有は呼び出し側が担う。
pub(crate) struct StaticHtmlFragmentRenderer;

impl StaticHtmlFragmentRenderer {
    pub(crate) fn render(source: &str, viewport: HtmlBrowserViewport) -> Result<String, String> {
        let document = HtmlDocument::parse(source);
        let projection = document.interactive_projection_with_styles_at_width_and_focus(
            &HashMap::new(),
            viewport.logical_width(),
            &HashSet::new(),
            &HashSet::new(),
            &HashSet::new(),
        );
        let layout =
            HtmlLayoutRenderer::render_with_clickable_nodes_and_cache_and_input_frame_sources(
                &projection.nodes,
                viewport,
                (0.0, 0.0),
                (&HashMap::new(), None),
                &HashSet::new(),
                &projection.input_author_frame_sources,
                Rc::new(RefCell::new(FlowMeasurementCache::default())),
            )?;
        strip_generated_background(&layout.svg, viewport)
    }
}

#[cfg(test)]
mod tests {
    type RowBounds = Vec<(f32, f32, f32)>;
    type TextExtents = Vec<(f32, f32)>;
    type ExactTextExtents<const N: usize> = [(f32, f32); N];

    use super::StaticHtmlFragmentRenderer;
    use crate::markdown::svg_rasterize::SvgRasterizeOps;
    use crate::renderer::backends::HtmlBrowserViewport;

    fn viewport() -> Result<HtmlBrowserViewport, String> {
        HtmlBrowserViewport::new(240, 120, 1.0).map_err(|error| error.to_string())
    }

    fn render(source: &str) -> Result<String, String> {
        SvgRasterizeOps::with_html_font_render_scope(|| {
            #[cfg(windows)]
            SvgRasterizeOps::enable_windows_font_snapshots();
            StaticHtmlFragmentRenderer::render(source, viewport()?)
        })
    }

    #[test]
    fn preserves_rich_text_and_layout_primitives() -> Result<(), String> {
        let svg = render(
            r#"<!doctype html><body style="margin:0;background:transparent"><div style="width:240px;height:120px;color:#fff;text-align:center"><p style="margin:4px 0"><strong>Header</strong></p><hr><p style="margin:0">Body</p></div></body>"#,
        )?;
        assert!(svg.contains("Header"));
        assert!(svg.contains("Body"));
        assert!(svg.contains("<path") || svg.contains("<rect"));
        Ok(())
    }

    #[test]
    fn keeps_fragment_background_transparent() -> Result<(), String> {
        let svg = render(
            r#"<!doctype html><body style="margin:0;background:transparent"><div style="color:#fff">text</div></body>"#,
        )?;
        assert!(roxmltree::Document::parse(&svg).is_ok());
        assert!(!svg.contains(r##"<rect width="100%" height="100%" fill="#ffffff"/>"##));
        Ok(())
    }

    #[test]
    fn explicit_image_dimensions_are_not_clamped_to_narrow_parent() -> Result<(), String> {
        let markup = render(
            "<div style=\"width:1px\"><img width=\"32\" height=\"32\" src=\"data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAAB\"></div>",
        )?;
        let svg = roxmltree::Document::parse(&markup).map_err(|error| error.to_string())?;
        let image = svg
            .descendants()
            .find(|node| node.has_tag_name("image"))
            .ok_or("image missing")?;
        assert_eq!(image.attribute("width"), Some("32"));
        assert_eq!(image.attribute("height"), Some("32"));
        Ok(())
    }

    #[test]
    fn vertical_overflow_hidden_flex_child_uses_actual_block_intrinsic_size()
    -> Result<(), Box<dyn std::error::Error>> {
        let source = r#"<body style="margin:0"><div style="display:flex;align-items:unsafe flex-end;justify-content:unsafe flex-start;writing-mode:vertical-rl;width:158px;height:200px;padding-top:218px;margin-left:777px;"><div style="box-sizing:border-box;font-size:0;text-align:left;max-height:200px;overflow:hidden;color:#000000"><div style="display:inline-block;font-size:12px;font-family:Helvetica;line-height:1.2;white-space:normal;word-wrap:normal"><h1>Vertical - Right to Left</h1><p>五月のしまいの日曜でした。わたくしは賑にぎやかな市の教会の鐘の音で眼をさましました。もう日はよほど登って、まわりはみんなきらきらしていました。時計を見るとちょうど六時でした。</p></div></div></div></body>"#;
        let viewport = HtmlBrowserViewport::new(1496, 453, 1.0)?;
        let svg = SvgRasterizeOps::with_html_font_render_scope(|| {
            StaticHtmlFragmentRenderer::render(source, viewport)
        })?;
        let doc = roxmltree::Document::parse(&svg)?;
        let clip = doc
            .descendants()
            .find(|n| n.has_tag_name("clipPath"))
            .ok_or("clip missing")?;
        let rect = clip
            .children()
            .find(|n| n.has_tag_name("rect"))
            .ok_or("width missing")?;
        let width = required_f32(rect, "width", "width missing")?;
        assert!((160.0..220.0).contains(&width), "width={width}");
        Ok(())
    }

    #[test]
    fn nbsp_keeps_next_inline_span_word_with_previous_word()
    -> Result<(), Box<dyn std::error::Error>> {
        let svg = render(
            r#"<body style="margin:0"><div style="width:100px;font-family:Helvetica;font-size:12px;text-align:justify"><span>Some default text and&nbsp;</span><span>something more</span></div></body>"#,
        )?;
        let doc = roxmltree::Document::parse(&svg)?;
        let baseline = |needle| {
            doc.descendants()
                .find(|n| n.has_tag_name("text") && n.text().is_some_and(|t| t.starts_with(needle)))
                .and_then(|n| n.attribute("y"))
        };
        let and = baseline("and").ok_or("and must move to next line")?;
        let next = baseline("something").ok_or("missing next inline word")?;
        assert_eq!(and, next, "{svg}");
        Ok(())
    }

    #[test]
    fn mixed_wrapped_paragraph_aligns_each_visual_line() -> Result<(), Box<dyn std::error::Error>> {
        for (align, right) in [("center", false), ("right", true)] {
            let svg = render(&format!(
                r#"<body style="margin:0"><div style="width:80px;font-size:12px;text-align:{align}"><span>One</span> <b>two three four five six</b></div></body>"#
            ))?;
            let rows = visual_text_row_bounds(&svg)?;
            assert!(rows.len() > 1, "{rows:?}");
            for (_, left, end) in rows {
                let expected = if right { end } else { left + end };
                assert!(
                    (expected - 80.0).abs() < 1.0,
                    "{align}: {left}..{end}, {svg}"
                );
            }
        }
        Ok(())
    }

    fn visual_text_row_bounds(svg: &str) -> Result<RowBounds, Box<dyn std::error::Error>> {
        let document = roxmltree::Document::parse(svg)?;
        let mut rows: Vec<(f32, f32, f32)> = Vec::new();
        for node in document.descendants().filter(|n| n.has_tag_name("text")) {
            let x = required_f32(node, "x", "missing x")?;
            let y = required_f32(node, "y", "missing y")?;
            let w = required_f32(node, "textLength", "missing width")?;
            if let Some(row) = rows.iter_mut().find(|row| (row.0 - y).abs() < 0.01) {
                row.1 = row.1.min(x);
                row.2 = row.2.max(x + w);
            } else {
                rows.push((y, x, x + w));
            }
        }
        Ok(rows)
    }

    #[test]
    fn legacy_one_pixel_rule_keeps_nonempty_block_margins() -> Result<(), Box<dyn std::error::Error>>
    {
        let svg = render(
            r#"<!doctype html><body style="margin:0;background:transparent"><div style="font-size:12px;line-height:1.2"><p style="margin:0">first</p><hr size="1"><p style="margin:0">second</p></div></body>"#,
        )?;
        let doc = roxmltree::Document::parse(&svg)?;
        let [first, second] = baseline_pair(&doc)?;
        assert!((second - first - 27.390625).abs() < 0.01);
        Ok(())
    }

    #[test]
    fn default_horizontal_rule_reserves_both_border_pixels()
    -> Result<(), Box<dyn std::error::Error>> {
        let svg = render(
            r#"<!doctype html><body style="margin:0;background:transparent"><div style="font-size:12px;line-height:1.2"><p style="margin:0">first</p><hr><p style="margin:0">second</p></div></body>"#,
        )?;
        let document = roxmltree::Document::parse(&svg)?;
        let [first, second] = baseline_pair(&document)?;
        assert!((second - first - 28.390625).abs() < 0.01);
        let rule = document
            .descendants()
            .filter(|node| node.has_tag_name("rect") && node.attribute("height") == Some("1"))
            .count();
        assert_eq!(rule, 2);
        Ok(())
    }

    #[test]
    fn wrapped_single_inline_span_centers_each_line() -> Result<(), Box<dyn std::error::Error>> {
        let svg = render(
            r#"<!doctype html><body style="margin:0;background:transparent"><div style="width:88px;text-align:center;font-size:12px;font-family:Arial;line-height:1.2"><p style="margin:0"><span>Victor jagt zwölf Boxkämpfer quer über den großen Sylter Deich</span></p></div></body>"#,
        )?;
        let document = roxmltree::Document::parse(&svg)?;
        let lines = text_extents(&document)?;
        assert!(lines.len() > 2);
        assert!(
            lines
                .iter()
                .all(|(x, width)| (x + width / 2.0 - 44.0).abs() < 0.1),
            "{lines:?}"
        );
        Ok(())
    }

    #[test]
    fn centered_unwrapped_mixed_inline_run_keeps_one_group()
    -> Result<(), Box<dyn std::error::Error>> {
        let svg = render(
            r#"<!doctype html><body style="margin:0;background:transparent"><div style="width:200px;text-align:center;font-size:12px;font-family:Arial;white-space:nowrap"><span>plain</span><strong>bold</strong></div></body>"#,
        )?;
        let document = roxmltree::Document::parse(&svg)?;
        let lines = text_extents(&document)?;
        let [(first, width), (second, next_width)] =
            exact_runs::<2>(&lines, "expected two inline runs")?;
        assert!((first + width - second).abs() < 0.1, "{lines:?}");
        assert!(
            (first + (width + next_width) / 2.0 - 100.0).abs() < 0.1,
            "{lines:?}"
        );
        Ok(())
    }

    #[test]
    fn nested_inline_run_advances_following_text() -> Result<(), Box<dyn std::error::Error>> {
        let svg = render(
            r#"<!doctype html><body style="margin:0;background:transparent"><div style="width:560px;font-size:30px;font-family:Lato;white-space:nowrap"><span>FORCES THAT <span style="color:#bd6300">PROMOTE</span> CHANGE</span></div></body>"#,
        )?;
        let document = roxmltree::Document::parse(&svg)?;
        let lines = text_extents(&document)?;
        let [(first, first_width), (second, second_width), _] =
            exact_runs::<3>(&lines, "expected three nested inline text runs")?;
        assert!((first + first_width - second).abs() < 0.1, "{lines:?}");
        assert!(
            (second + second_width - lines[2].0).abs() < 0.1,
            "{lines:?}"
        );
        Ok(())
    }

    #[test]
    fn nested_inline_break_preserves_right_aligned_first_line()
    -> Result<(), Box<dyn std::error::Error>> {
        let svg = render(
            r#"<!doctype html><body style="margin:0;background:transparent"><div style="width:249px;text-align:right;font:12px Helvetica"><span><span><b>First line</b><br></span><span>Longer second line</span></span></div></body>"#,
        )?;
        let document = roxmltree::Document::parse(&svg)?;
        let extents = text_extents(&document)?;
        let [(x, width), _] =
            exact_runs::<2>(&extents, "expected two independently aligned lines")?;
        assert!((x + width - 249.0).abs() < 0.5, "{extents:?}");
        Ok(())
    }

    #[test]
    fn narrow_flex_label_keeps_non_wrapping_text_right_aligned()
    -> Result<(), Box<dyn std::error::Error>> {
        let svg = render(
            r#"<!doctype html><body style="margin:0;background:transparent"><div style="margin-left:89px;width:1px;display:flex;justify-content:unsafe flex-end"><div style="font-size:0;text-align:right"><span style="font-size:12px;white-space:nowrap">Cloud service</span></div></div></body>"#,
        )?;
        let document = roxmltree::Document::parse(&svg)?;
        let extents = text_extents(&document)?;
        let [(x, width)] = exact_runs::<1>(&extents, "expected one unwrapped text run")?;
        assert!(x < 89.0, "{extents:?}");
        assert!((x + width - 90.0).abs() < 1.0, "{extents:?}");
        Ok(())
    }

    fn text_extents(
        document: &roxmltree::Document<'_>,
    ) -> Result<TextExtents, Box<dyn std::error::Error>> {
        document
            .descendants()
            .filter(|node| node.has_tag_name("text"))
            .map(|node| {
                Ok((
                    required_f32(node, "x", "missing x")?,
                    required_f32(node, "textLength", "missing textLength")?,
                ))
            })
            .collect()
    }

    fn required_f32(
        node: roxmltree::Node<'_, '_>,
        attribute: &str,
        missing: &'static str,
    ) -> Result<f32, Box<dyn std::error::Error>> {
        Ok(node.attribute(attribute).ok_or(missing)?.parse()?)
    }

    fn exact_runs<const N: usize>(
        runs: &[(f32, f32)],
        error: &'static str,
    ) -> Result<ExactTextExtents<N>, Box<dyn std::error::Error>> {
        runs.try_into().map_err(|_| error.into())
    }

    fn baseline_pair(document: &roxmltree::Document<'_>) -> Result<[f32; 2], String> {
        let values = ["first", "second"].map(|text| {
            document
                .descendants()
                .find(|node| node.has_tag_name("text") && node.text() == Some(text))
                .and_then(|node| node.attribute("y"))
                .and_then(|value| value.parse::<f32>().ok())
        });
        match values {
            [Some(first), Some(second)] => Ok([first, second]),
            _ => Err("missing text baselines".to_string()),
        }
    }

    #[test]
    fn numeric_attributes_preserve_missing_and_invalid_errors()
    -> Result<(), Box<dyn std::error::Error>> {
        let document = roxmltree::Document::parse(r#"<svg><text x="12" y="bad"/></svg>"#)?;
        let node = document
            .descendants()
            .find(|node| node.has_tag_name("text"))
            .ok_or("missing text")?;
        assert_eq!(required_f32(node, "x", "missing x")?, 12.0);
        assert_eq!(
            required_f32(node, "width", "width missing")
                .err()
                .ok_or("accepted missing width")?
                .to_string(),
            "width missing"
        );
        let error = required_f32(node, "y", "missing y")
            .err()
            .ok_or("accepted invalid y")?;
        assert!(error.downcast_ref::<std::num::ParseFloatError>().is_some());
        Ok(())
    }

    #[test]
    fn exact_runs_reject_missing_and_extra_extents() -> Result<(), Box<dyn std::error::Error>> {
        let runs = [(1.0, 2.0), (3.0, 4.0)];
        assert_eq!(exact_runs::<2>(&runs, "expected two")?, runs);
        for invalid in [&runs[..1], &[(1.0, 2.0), (3.0, 4.0), (5.0, 6.0)][..]] {
            assert_eq!(
                exact_runs::<2>(invalid, "expected two")
                    .err()
                    .ok_or("accepted wrong count")?
                    .to_string(),
                "expected two"
            );
        }
        Ok(())
    }

    #[test]
    fn exact_run_errors_preserve_each_requested_count() {
        let runs = [(1.0, 2.0), (3.0, 4.0)];
        assert_eq!(
            exact_runs::<1>(&runs, "expected one")
                .err()
                .map(|error| error.to_string()),
            Some("expected one".to_string())
        );
        assert_eq!(
            exact_runs::<3>(&runs, "expected three")
                .err()
                .map(|error| error.to_string()),
            Some("expected three".to_string())
        );
    }

    #[test]
    fn baseline_pair_rejects_missing_or_invalid_positions() -> Result<(), Box<dyn std::error::Error>>
    {
        let valid = roxmltree::Document::parse(
            r#"<svg><text y="2">first</text><text y="5">second</text></svg>"#,
        )?;
        assert_eq!(baseline_pair(&valid)?, [2.0, 5.0]);
        for markup in [
            r#"<svg><text y="2">first</text></svg>"#,
            r#"<svg><text y="bad">first</text><text y="5">second</text></svg>"#,
        ] {
            let invalid = roxmltree::Document::parse(markup)?;
            assert_eq!(
                baseline_pair(&invalid),
                Err("missing text baselines".to_string())
            );
        }
        Ok(())
    }
}
