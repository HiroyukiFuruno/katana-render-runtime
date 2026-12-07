use super::{
    HtmlBrowserViewport, ROW_Y_EPSILON, RowBounds, StaticHtmlFragmentRenderer, SvgRasterizeOps,
    baseline_pair, render, required_f32,
};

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
fn nbsp_keeps_next_inline_span_word_with_previous_word() -> Result<(), Box<dyn std::error::Error>> {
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
        if let Some(row) = rows
            .iter_mut()
            .find(|row| (row.0 - y).abs() < ROW_Y_EPSILON)
        {
            row.1 = row.1.min(x);
            row.2 = row.2.max(x + w);
        } else {
            rows.push((y, x, x + w));
        }
    }
    Ok(rows)
}

#[test]
fn legacy_one_pixel_rule_keeps_nonempty_block_margins() -> Result<(), Box<dyn std::error::Error>> {
    let svg = render(
        r#"<!doctype html><body style="margin:0;background:transparent"><div style="font-size:12px;line-height:1.2"><p style="margin:0">first</p><hr size="1"><p style="margin:0">second</p></div></body>"#,
    )?;
    let doc = roxmltree::Document::parse(&svg)?;
    let [first, second] = baseline_pair(&doc)?;
    assert!((second - first - 27.390625).abs() < 0.01);
    Ok(())
}

#[test]
fn default_horizontal_rule_reserves_both_border_pixels() -> Result<(), Box<dyn std::error::Error>> {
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
