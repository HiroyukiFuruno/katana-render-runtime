use super::{VIEWPORT_WIDTH, probe_parts, render_probe, svg_attribute, svg_text_element};

const FONT_STYLE: &str = "font-family:'Hiragino Sans';font-size:16px;line-height:24px";
const CHROME_HALF_ADVANCE: f32 = 8.0;
const CHROME_FULL_ADVANCE: f32 = 16.0;
const SUBPIXEL: f32 = 1.0 / 64.0;

#[test]
fn parsed_han_close_boundary_across_strong_matches_same_run_and_comma() -> Result<(), String> {
    for (markup, mark) in [
        ("<strong>）</strong>。", "。"),
        ("<strong>）</strong>、", "、"),
        ("<strong>）</strong><i><span>。</span></i>", "。"),
        ("<strong>）</strong><span hidden>に</span>。", "。"),
        (
            "<strong>）</strong><span style='display:none'>に</span>。",
            "。",
        ),
        ("<strong>）</strong><span></span>。", "。"),
    ] {
        assert_inline_x(markup, mark, CHROME_HALF_ADVANCE)?;
    }
    Ok(())
}

#[test]
fn parsed_han_close_boundary_does_not_cross_space_or_left_space_all() -> Result<(), String> {
    assert_inline_x(
        "<strong style='text-spacing-trim:space-all'>）</strong>。",
        "。",
        CHROME_FULL_ADVANCE,
    )?;
    assert_inline_x("<strong>）</strong>に", "に", CHROME_FULL_ADVANCE)?;
    let markup = html("<strong>）</strong> 。");
    let (style, _) = probe_parts(&markup)?;
    let space = super::super::super::super::InlineMeasurement::text_width(" ", &style);
    assert_inline_x("<strong>）</strong> 。", "。", CHROME_FULL_ADVANCE + space)
}

#[test]
fn parsed_han_close_boundary_does_not_cross_atomic_or_break() -> Result<(), String> {
    const ATOMIC_WIDTH: f32 = 8.0;
    assert_inline_x(
        "<strong>）</strong><span style='display:inline-flex;width:8px;height:16px'>x</span>。",
        "。",
        CHROME_FULL_ADVANCE + ATOMIC_WIDTH,
    )?;
    assert_inline_x("<strong>）</strong><br>。", "。", 0.0)
}

fn html(markup: &str) -> String {
    format!("<div class=probe lang=ja style=\"{FONT_STYLE}\">{markup}</div>")
}

fn assert_inline_x(markup: &str, punctuation: &str, expected: f32) -> Result<(), String> {
    let (style, children) = probe_parts(&html(markup))?;
    let (renderer, _) = render_probe(&children, &style, VIEWPORT_WIDTH as f32);
    let actual = svg_attribute(svg_text_element(&renderer.svg, punctuation)?, "x")?;
    assert!(
        (actual - expected).abs() <= SUBPIXEL,
        "{markup}: expected x={expected}, got x={actual}"
    );
    Ok(())
}
