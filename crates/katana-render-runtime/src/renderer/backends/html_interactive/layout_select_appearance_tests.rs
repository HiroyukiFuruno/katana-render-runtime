use super::HtmlInteractiveSession;
use super::tests::test_error;
use crate::renderer::backends::html_browser::{HtmlBrowserSource, HtmlBrowserViewport};

#[path = "layout_select_appearance_arrow_tests.rs"]
mod arrow_tests;
#[path = "layout_select_appearance_chevron_tests.rs"]
mod chevron_tests;

const SELECT_WIDTH: f32 = 58.0;
const SELECT_HEIGHT: f32 = 19.0;
const SELECT_APPEARANCE_VIEWPORT_WIDTH: u32 = 160;
const SELECT_APPEARANCE_VIEWPORT_HEIGHT: u32 = 277;
const DEVICE_SCALE: f32 = 1.0;
const RGBA_CHANNELS: usize = 4;
const UA_FILL: [u8; RGBA_CHANNELS] = [255, 255, 255, 255];
const UA_BORDER: [u8; RGBA_CHANNELS] = [118, 118, 118, 255];
const BORDERED_SELECT_WIDTH: f32 = 62.0;
const BORDERED_SELECT_HEIGHT: f32 = 23.0;
const NO_APPEARANCE_SELECT_WIDTH: f32 = 42.0;
const NO_APPEARANCE_SELECT_HEIGHT: f32 = 17.0;
const SIDE_WIDTH_SELECT_HEIGHT: f32 = 22.0;
const TEXT_MEASUREMENT_TOLERANCE: f32 = 1.0 / 64.0;
const EXPECTED_BLACK_ARROWS: usize = 7;
const EXPECTED_DEFAULT_DISABLED_SELECTS: usize = 2;
const EXPECTED_AUTHORED_DISABLED_SELECTS: usize = 1;
const SELECT_DISABLED_COLOR: &str = "#808080";
const AUTHOR_DISABLED_COLOR: &str = "#123456";
const EXPECTED_AUTHOR_COLOR_ARROWS: usize = 3;
const DISABLED_SELECT_OPACITY: f32 = 0.7;
const AUTHOR_DISABLED_OPACITY: f32 = 0.4;
const CASCADE_BACKGROUND: &str = "#123456";
const URL_FALLBACK_BACKGROUND: &str = "#234567";
/* Chrome 158で選択文字のAAを避けて白を確認した、arrow手前の背景座標。 */
const UA_FILL_OFFSET: (u32, u32) = (32, 9);
const UA_BORDER_OFFSET: (u32, u32) = (0, 9);
const HTML: &str = r#"<style>
html,body{margin:0}select{display:block;margin:0 0 4px}
</style>
<select id="native"><option>未選択</option><option selected>標準</option></select>
<select id="background" style="background:#123456"><option>未選択</option><option selected>標準</option></select>
<select id="border" style="border:3px solid #abcdef"><option>未選択</option><option selected>標準</option></select>
<select id="none" style="appearance:none"><option>未選択</option><option selected>標準</option></select>
<select id="disabled" disabled><option>未選択</option><option selected>標準</option></select>
<select id="disabled-color" disabled style="color:#123456;opacity:.4"><option>未選択</option><option selected>標準</option></select>
<select id="color-cascade" style="color:#123456;color:invalid"><option>未選択</option><option selected>標準</option></select>
<select id="disabled-color-cascade" disabled style="color:#123456;color:invalid"><option>未選択</option><option selected>標準</option></select>
<select id="invalid" style="background:invalid;border:invalid"><option>未選択</option><option selected>標準</option></select>
<select id="side-width" style="border-top-width:4px"><option>未選択</option><option selected>標準</option></select>
<select id="background-cascade" style="background:#123456;background:invalid"><option>未選択</option><option selected>標準</option></select>
<select id="url-fallback" style="background:url(missing.png) #234567"><option>未選択</option><option selected>標準</option></select>"#;

#[test]
fn select_author_values_and_disabled_state_match_the_chrome_layout_contract() -> Result<(), String>
{
    let mut session = session()?;
    let layout = session.layout().map_err(test_error)?;
    assert_author_select_dimensions(&mut session)?;
    assert_invalid_select_uses_ua_border(&mut session)?;
    assert_select_paint_contract(&layout.svg);
    arrow_tests::assert_select_arrow_colors(&mut session, &layout.svg)?;
    assert!(target_for(&mut session, "disabled").is_none());
    assert!(target_for(&mut session, "disabled-color").is_none());
    assert!(target_for(&mut session, "disabled-color-cascade").is_none());
    Ok(())
}

#[test]
fn select_cascade_and_side_border_values_match_the_chrome_contract() -> Result<(), String> {
    /* Chrome 158: side-width is 58×22; both backgrounds are 58×19 with their fallback colors. */
    let mut session = session()?;
    let layout = session.layout().map_err(test_error)?;

    assert_dimensions(
        &mut session,
        "side-width",
        SELECT_WIDTH,
        SIDE_WIDTH_SELECT_HEIGHT,
    )?;
    assert_dimensions(
        &mut session,
        "background-cascade",
        SELECT_WIDTH,
        SELECT_HEIGHT,
    )?;
    assert_dimensions(&mut session, "url-fallback", SELECT_WIDTH, SELECT_HEIGHT)?;
    assert!(
        layout
            .svg
            .contains(r##"stroke="#767676" stroke-width="4""##)
    );
    assert!(layout.svg.contains(CASCADE_BACKGROUND));
    assert!(layout.svg.contains(URL_FALLBACK_BACKGROUND));
    Ok(())
}

fn assert_author_select_dimensions(session: &mut HtmlInteractiveSession) -> Result<(), String> {
    assert_dimensions(session, "background", SELECT_WIDTH, SELECT_HEIGHT)?;
    assert_dimensions_with_text_precision(
        session,
        "border",
        BORDERED_SELECT_WIDTH,
        BORDERED_SELECT_HEIGHT,
    )?;
    assert_dimensions_with_text_precision(
        session,
        "none",
        NO_APPEARANCE_SELECT_WIDTH,
        NO_APPEARANCE_SELECT_HEIGHT,
    )?;
    assert_dimensions(session, "disabled", SELECT_WIDTH, SELECT_HEIGHT)?;
    assert_dimensions(session, "invalid", SELECT_WIDTH, SELECT_HEIGHT)
}

fn assert_invalid_select_uses_ua_border(
    session: &mut HtmlInteractiveSession,
) -> Result<(), String> {
    let invalid = box_for(session, "invalid")?;
    assert_pixels(
        session,
        invalid.x,
        invalid.y,
        &[(UA_BORDER_OFFSET.0, UA_BORDER_OFFSET.1, UA_BORDER)],
    )
}

fn assert_select_paint_contract(svg: &str) {
    assert_eq!(
        svg.matches(r##"l 4 4 l 4 -4" fill="none" stroke="#000000" stroke-width="2"/>"##)
            .count(),
        EXPECTED_BLACK_ARROWS
    );
    assert_eq!(
        svg.matches(&format!(r##"<g opacity="{DISABLED_SELECT_OPACITY}">"##))
            .count(),
        EXPECTED_DEFAULT_DISABLED_SELECTS
    );
    assert_eq!(
        svg.matches(&format!(r##"<g opacity="{AUTHOR_DISABLED_OPACITY}">"##))
            .count(),
        EXPECTED_AUTHORED_DISABLED_SELECTS
    );
    assert!(svg.contains(&format!(
        r##"l 4 4 l 4 -4" fill="none" stroke="{SELECT_DISABLED_COLOR}" stroke-width="2"/>"##
    )));
    assert_eq!(
        svg.matches(&format!(
            r##"l 4 4 l 4 -4" fill="none" stroke="{AUTHOR_DISABLED_COLOR}" stroke-width="2"/>"##
        ))
        .count(),
        EXPECTED_AUTHOR_COLOR_ARROWS
    );
    assert!(svg.contains(r##"fill="#123456""##));
    assert!(svg.contains(r##"stroke="#abcdef" stroke-width="3""##));
    assert!(!svg.contains("invalid"));
}

fn session() -> Result<HtmlInteractiveSession, String> {
    session_at_device_scale(DEVICE_SCALE)
}

fn session_at_device_scale(device_scale: f32) -> Result<HtmlInteractiveSession, String> {
    let source = HtmlBrowserSource::new(HTML, "https://example.test/select-appearance")
        .map_err(test_error)?;
    let viewport = HtmlBrowserViewport::new(
        (SELECT_APPEARANCE_VIEWPORT_WIDTH as f32 * device_scale) as u32,
        (SELECT_APPEARANCE_VIEWPORT_HEIGHT as f32 * device_scale) as u32,
        device_scale,
    )
    .map_err(test_error)?;
    HtmlInteractiveSession::start(source, viewport).map_err(test_error)
}

fn box_for(
    session: &mut HtmlInteractiveSession,
    id: &str,
) -> Result<super::types::ElementBox, String> {
    let node_id = session
        .runtime
        .node_for_element_id(id)
        .ok_or(format!("missing select {id}"))?
        .0;
    session
        .element_boxes
        .iter()
        .find(|element| element.node_id == node_id)
        .cloned()
        .ok_or(format!("missing select box {id}"))
}

fn assert_dimensions(
    session: &mut HtmlInteractiveSession,
    id: &str,
    width: f32,
    height: f32,
) -> Result<(), String> {
    let element = box_for(session, id)?;
    assert_eq!((element.width, element.height), (width, height), "{id}");
    Ok(())
}

fn assert_dimensions_with_text_precision(
    session: &mut HtmlInteractiveSession,
    id: &str,
    width: f32,
    height: f32,
) -> Result<(), String> {
    let element = box_for(session, id)?;
    assert!(
        (element.width - width).abs() <= TEXT_MEASUREMENT_TOLERANCE,
        "{id} width: expected {width}, got {}",
        element.width
    );
    assert_eq!(element.height, height, "{id} height");
    Ok(())
}

fn target_for<'a>(
    session: &'a mut HtmlInteractiveSession,
    id: &str,
) -> Option<&'a super::types::HitTarget> {
    let node_id = session.runtime.node_for_element_id(id)?.0;
    session
        .hit_targets
        .iter()
        .find(|target| target.node_id == node_id)
}

fn assert_pixels(
    session: &HtmlInteractiveSession,
    x: f32,
    y: f32,
    samples: &[(u32, u32, [u8; RGBA_CHANNELS])],
) -> Result<(), String> {
    let frame = session.latest_frame().ok_or("missing select frame")?;
    for &(offset_x, offset_y, expected) in samples {
        let pixel_x = x as u32 + offset_x;
        let pixel_y = y as u32 + offset_y;
        let start =
            (pixel_y as usize * frame.viewport.width as usize + pixel_x as usize) * RGBA_CHANNELS;
        let actual = frame
            .pixels
            .get(start..start + RGBA_CHANNELS)
            .ok_or(format!("missing pixel ({pixel_x}, {pixel_y})"))?;
        assert_eq!(actual, expected, "pixel ({pixel_x}, {pixel_y})");
    }
    Ok(())
}
