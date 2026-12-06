use super::super::HtmlInteractiveSession;
use super::super::tests::support::current_element_box as box_for;
use super::super::tests::test_error;
use super::super::types::ElementBox;
use crate::renderer::backends::html_browser::{
    HtmlBrowserInput, HtmlBrowserSource, HtmlBrowserViewport,
};

#[path = "layout_input_author_radius_tests_support.rs"]
mod author_radius;
#[path = "layout_input_native_frame_diagnostics.rs"]
mod diagnostics;

use author_radius::{AuthorRadius, assert_author_radius_pixels};
use diagnostics::{
    assert_dynamic_input_frame, assert_focus_outline, dynamic_input_diagnostic,
    frame_visibility_diagnostic, native_frame_diagnostic, visible_sample_y,
};

const VIEWPORT_WIDTH: u32 = 160;
const VIEWPORT_HEIGHT: u32 = 320;
const RESIZED_VIEWPORT_WIDTH: u32 = 240;
const DEVICE_SCALE_FACTOR: f32 = 1.0;
const RGBA_CHANNELS: usize = 4;
const NATIVE_BORDER: [u8; RGBA_CHANNELS] = [118, 118, 118, 255];
const NATIVE_FILL: [u8; RGBA_CHANNELS] = [255, 255, 255, 255];
const SCROLL_TO_LAST_INPUT: f32 = 120.0;
const CONTROL_CENTER_DIVISOR: f32 = 2.0;
const LEFT_MOUSE_BUTTON: u8 = 0;
const INNER_FRAME_X_OFFSET: usize = 1;
const HTML: &str = r#"<style>html,body{margin:0;height:500px}input{display:block;margin:0 0 8px}</style>
<input id="native-top"><input id="native-data" data-krr-input-author-frame><input id="invalid" style="border-radius:bogus"><input id="checkbox" type="checkbox"><input id="dynamic"><button id="mutate">change</button><input id="disabled" disabled><input id="radius" style="border-radius:0"><input id="radius-12" style="border-radius:12px"><input id="radius-50" style="border-radius:50%"><input id="native-scroll"><div style="height:80px"></div><script>document.getElementById('mutate').addEventListener('click',function(){document.getElementById('dynamic').setAttribute('style','border-radius:13px');this.setAttribute('id','mutated')})</script>"#;

#[cfg(target_os = "linux")]
#[test]
fn empty_inline_input_and_label_share_the_measured_line_height() -> Result<(), String> {
    let html = r#"<style>body{font-family:system-ui} label{display:block}</style>
<label id="row">名称<input id="name" placeholder="架空の名称"></label>"#;
    let source =
        HtmlBrowserSource::new(html, "https://example.test/inline-input").map_err(test_error)?;
    let viewport = HtmlBrowserViewport::new(620, 900, DEVICE_SCALE_FACTOR).map_err(test_error)?;
    let mut session = HtmlInteractiveSession::start(source, viewport).map_err(test_error)?;
    let row = box_for(&mut session, "row")?;
    let input = box_for(&mut session, "name")?;
    assert_eq!(input.y, row.y);
    assert_eq!(input.height, row.height);
    Ok(())
}

#[test]
fn native_input_frame_keeps_chrome_core_pixels_after_resize_and_scroll() -> Result<(), String> {
    let mut session = start()?;
    assert_native_pixels(&mut session, "native-top")?;
    assert_native_pixels(&mut session, "native-data")?;
    assert_native_pixels(&mut session, "invalid")?;
    assert_control_box_matches_target(&mut session, "checkbox")?;
    assert_disabled_input_keeps_existing_frame(&mut session)?;
    assert_radius_input_keeps_existing_frame(&mut session)?;
    let layout = session.layout().map_err(test_error)?;
    assert!(layout.svg.contains(r#"rx="1.5" ry="1.5""#));

    let resized =
        HtmlBrowserViewport::new(RESIZED_VIEWPORT_WIDTH, VIEWPORT_HEIGHT, DEVICE_SCALE_FACTOR)
            .map_err(test_error)?;
    session.resize(resized).map_err(test_error)?;
    assert_native_pixels(&mut session, "native-top")?;

    session
        .dispatch_input(HtmlBrowserInput::Scroll {
            delta_x: 0.0,
            delta_y: SCROLL_TO_LAST_INPUT,
        })
        .map_err(test_error)?;
    let frame = session
        .latest_frame()
        .ok_or("missing scrolled input frame")?;
    assert!(frame.scroll_y > 0.0, "native input scroll was not applied");
    assert_native_pixels(&mut session, "native-scroll")
}

#[test]
fn author_radius_pixels_are_preserved_before_and_after_focus() -> Result<(), String> {
    let mut session = start()?;
    for radius in [AuthorRadius::Pixels, AuthorRadius::Percent] {
        let id = radius.element_id();
        assert_author_radius_pixels(&mut session, radius, NATIVE_BORDER)?;
        focus_input(&mut session, id)?;
        let node_id = session.runtime.node_for_element_id(id).ok_or(id)?.0;
        assert_eq!(session.focused_input, Some(node_id), "{id} focus target");
        assert_author_radius_pixels(&mut session, radius, NATIVE_BORDER)?;
        assert_focus_outline(&mut session, id)?;
    }
    Ok(())
}

#[test]
fn author_frame_sidecar_reprojects_after_dom_style_mutation() -> Result<(), String> {
    let mut session = start()?;
    assert_native_pixels(&mut session, "dynamic")?;
    click(&mut session, "mutate")?;
    let node_id = session
        .runtime
        .node_for_element_id("dynamic")
        .ok_or("missing dynamic input")?
        .0;
    let element = box_for(&mut session, "dynamic")?;
    let layout = session.layout().map_err(test_error)?;
    let diagnostic = dynamic_input_diagnostic(&mut session, &element, node_id, "dynamic");
    assert_dynamic_input_frame(&layout.svg, &diagnostic)?;
    Ok(())
}

fn start() -> Result<HtmlInteractiveSession, String> {
    let source =
        HtmlBrowserSource::new(HTML, "https://example.test/native-input").map_err(test_error)?;
    let viewport = HtmlBrowserViewport::new(VIEWPORT_WIDTH, VIEWPORT_HEIGHT, DEVICE_SCALE_FACTOR)
        .map_err(test_error)?;
    HtmlInteractiveSession::start(source, viewport).map_err(test_error)
}

fn assert_native_pixels(session: &mut HtmlInteractiveSession, id: &str) -> Result<(), String> {
    let input = box_for(session, id)?;
    assert_box_matches_target(session, id, &input)?;
    let diagnostic = native_frame_diagnostic(session, &input);
    let frame = session.latest_frame().ok_or("missing native input frame")?;
    let x = input.x as usize;
    let y = visible_sample_y(frame, &input, id)?;
    assert_eq!(
        pixel(frame, x, y).map_err(|error| format!(
            "{error}; {diagnostic}; {}",
            frame_visibility_diagnostic(frame, &input, y)
        ))?,
        NATIVE_BORDER,
        "{id} input border; {diagnostic}"
    );
    assert_eq!(
        pixel(frame, x + INNER_FRAME_X_OFFSET, y).map_err(|error| format!(
            "{error}; {diagnostic}; {}",
            frame_visibility_diagnostic(frame, &input, y)
        ))?,
        NATIVE_FILL,
        "{id} input fill; {diagnostic}"
    );
    assert_native_frame_geometry(session, &diagnostic)?;
    Ok(())
}

fn assert_native_frame_geometry(
    session: &mut HtmlInteractiveSession,
    diagnostic: &str,
) -> Result<(), String> {
    let layout = session.layout().map_err(test_error)?;
    assert!(
        layout
            .svg
            .contains(r##"rx="2.5" ry="2.5" fill="#767676"/><rect"##),
        "missing measured native outer corner geometry; {diagnostic}"
    );
    assert!(
        layout
            .svg
            .contains(r##"rx="1.5" ry="1.5" fill="#ffffff"/>"##),
        "missing measured native inner corner geometry; {diagnostic}"
    );
    Ok(())
}

fn assert_disabled_input_keeps_existing_frame(
    session: &mut HtmlInteractiveSession,
) -> Result<(), String> {
    let input = box_for(session, "disabled")?;
    let frame = session
        .latest_frame()
        .ok_or("missing disabled input frame")?;
    let x = input.x as usize;
    let y = visible_sample_y(frame, &input, "disabled")?;
    assert_eq!(
        pixel(frame, x, y)?,
        NATIVE_BORDER,
        "disabled input outer border"
    );
    assert_eq!(
        pixel(frame, x + INNER_FRAME_X_OFFSET, y)?,
        NATIVE_BORDER,
        "disabled input inner border"
    );
    Ok(())
}

fn assert_radius_input_keeps_existing_frame(
    session: &mut HtmlInteractiveSession,
) -> Result<(), String> {
    let input = box_for(session, "radius")?;
    let frame = session.latest_frame().ok_or("missing radius input frame")?;
    let x = input.x as usize;
    let y = visible_sample_y(frame, &input, "radius")?;
    assert_eq!(
        pixel(frame, x, y)?,
        NATIVE_BORDER,
        "radius input outer border"
    );
    assert_eq!(
        pixel(frame, x + INNER_FRAME_X_OFFSET, y)?,
        NATIVE_BORDER,
        "radius input inner border"
    );
    Ok(())
}

fn focus_input(session: &mut HtmlInteractiveSession, id: &str) -> Result<(), String> {
    click(session, id)
}

fn click(session: &mut HtmlInteractiveSession, id: &str) -> Result<(), String> {
    let input = box_for(session, id)?;
    let x = input.x + input.width / CONTROL_CENTER_DIVISOR;
    let y = input.y + input.height / CONTROL_CENTER_DIVISOR;
    for input in [
        HtmlBrowserInput::PointerDown {
            x,
            y,
            button: LEFT_MOUSE_BUTTON,
        },
        HtmlBrowserInput::PointerUp {
            x,
            y,
            button: LEFT_MOUSE_BUTTON,
        },
    ] {
        session.dispatch_input(input).map_err(test_error)?;
    }
    Ok(())
}

fn assert_control_box_matches_target(
    session: &mut HtmlInteractiveSession,
    id: &str,
) -> Result<(), String> {
    let input = box_for(session, id)?;
    assert_box_matches_target(session, id, &input)
}

fn assert_box_matches_target(
    session: &mut HtmlInteractiveSession,
    id: &str,
    input: &ElementBox,
) -> Result<(), String> {
    let node_id = session.runtime.node_for_element_id(id).ok_or(id)?.0;
    let target = session
        .hit_targets
        .iter()
        .find(|target| target.node_id == node_id)
        .ok_or(format!("missing input target: {id}"))?;
    assert_eq!(
        (input.x, input.y, input.width, input.height),
        (target.x, target.y, target.width, target.height),
        "{id} element box and hit target diverged"
    );
    Ok(())
}

fn pixel(
    frame: &crate::renderer::backends::html_browser::HtmlBrowserFrame,
    x: usize,
    y: usize,
) -> Result<[u8; RGBA_CHANNELS], String> {
    let start = (y * frame.viewport.width as usize + x) * RGBA_CHANNELS;
    frame
        .pixels
        .get(start..start + RGBA_CHANNELS)
        .and_then(|value| value.try_into().ok())
        .ok_or(format!("missing input pixel ({x}, {y})"))
}
