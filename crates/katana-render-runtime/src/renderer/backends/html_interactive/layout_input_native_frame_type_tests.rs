use super::super::HtmlInteractiveSession;
use super::super::tests::test_error;
use super::uses_native_text_input_frame;
use crate::renderer::backends::html_browser::{HtmlBrowserSource, HtmlBrowserViewport};
use crate::renderer::backends::html_interactive::types::HitTargetKind;

const VIEWPORT_WIDTH: u32 = 240;
const VIEWPORT_HEIGHT: u32 = 240;
const NATIVE_OUTER_FRAME: &str = r##"rx="2.5" ry="2.5" fill="#767676""##;
const GENERIC_INPUT_BORDER: &str = r##"fill="none" stroke="#767676" stroke-width="2""##;
const TEXT_INPUT_TYPES: [&str; 8] = [
    "text", "search", "email", "tel", "url", "password", "bogus", " text ",
];
const DEFAULT_TEXT_INPUTS: [(&str, &str); 2] = [("unknown", "bogus"), ("spaced", " text ")];
const NON_TEXT_INPUT_TYPES: [&str; 16] = [
    "button",
    "checkbox",
    "color",
    "date",
    "datetime-local",
    "file",
    "hidden",
    "image",
    "month",
    "number",
    "radio",
    "range",
    "reset",
    "submit",
    "time",
    "week",
];
const GENERIC_INPUT_TYPES: [&str; 15] = [
    "button",
    "color",
    "date",
    "datetime-local",
    "file",
    "hidden",
    "image",
    "month",
    "number",
    "radio",
    "range",
    "reset",
    "submit",
    "time",
    "week",
];

#[test]
fn native_frame_is_limited_to_text_like_input_types() {
    assert!(uses_native_text_input_frame(&[]));
    assert!(uses_native_text_input_frame(&attributes("  ")));
    for input_type in TEXT_INPUT_TYPES {
        assert!(uses_native_text_input_frame(&attributes(input_type)));
    }
    for input_type in NON_TEXT_INPUT_TYPES {
        assert!(!uses_native_text_input_frame(&attributes(input_type)));
    }
}

#[test]
fn non_text_input_types_keep_generic_frames_and_input_targets() -> Result<(), String> {
    let mut session = start_session()?;
    let layout = session.layout().map_err(test_error)?;
    assert_eq!(
        layout.svg.matches(NATIVE_OUTER_FRAME).count(),
        DEFAULT_TEXT_INPUTS.len() + 1
    );
    assert_eq!(
        layout.svg.matches(GENERIC_INPUT_BORDER).count(),
        GENERIC_INPUT_TYPES.len()
    );
    for input_type in GENERIC_INPUT_TYPES {
        assert_input_target(&mut session, input_type)?;
    }
    Ok(())
}

fn attributes(input_type: &str) -> Vec<(String, String)> {
    vec![("type".to_string(), input_type.to_string())]
}

fn start_session() -> Result<HtmlInteractiveSession, String> {
    let source = HtmlBrowserSource::new(test_html(), "https://example.test/input-types")
        .map_err(test_error)?;
    let viewport =
        HtmlBrowserViewport::new(VIEWPORT_WIDTH, VIEWPORT_HEIGHT, 1.0).map_err(test_error)?;
    HtmlInteractiveSession::start(source, viewport).map_err(test_error)
}

fn test_html() -> String {
    let default_text_inputs = DEFAULT_TEXT_INPUTS
        .iter()
        .map(|(id, input_type)| format!(r#"<input id="{id}" type="{input_type}">"#))
        .collect::<String>();
    let inputs = GENERIC_INPUT_TYPES
        .iter()
        .map(|input_type| format!(r#"<input id="{input_type}" type="{input_type}">"#))
        .collect::<String>();
    format!(
        r#"<style>html,body{{margin:0}}input{{display:block;width:80px;height:24px;margin:0}}</style><input id="text" type="text">{default_text_inputs}{inputs}"#
    )
}

fn assert_input_target(session: &mut HtmlInteractiveSession, id: &str) -> Result<(), String> {
    let node_id = session.runtime.node_for_element_id(id).ok_or(id)?.0;
    assert!(
        session
            .hit_targets
            .iter()
            .any(|target| target.node_id == node_id && matches!(target.kind, HitTargetKind::Input)),
        "missing input target for {id}"
    );
    Ok(())
}
