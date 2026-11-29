use super::super::HtmlInteractiveSession;
use super::super::tests::test_error;
use super::{SELECT_HEIGHT, option_texts, select_text_inset, selected_option_text};
use crate::renderer::backends::html_browser::{HtmlBrowserSource, HtmlBrowserViewport};
use crate::renderer::backends::html_document::HtmlDocumentNode;
use crate::renderer::backends::html_interactive::style::CssStyle;

const NESTED_CONTAINER_NODE_ID: u64 = 1;
const NESTED_OPTION_NODE_ID: u64 = 2;
const SELECT_VIEWPORT_WIDTH: u32 = 320;
const SELECT_VIEWPORT_HEIGHT: u32 = 120;
const DEVICE_SCALE: f32 = 1.0;
const EXPLICIT_SELECT_WIDTH: f32 = 180.0;
const EXPLICIT_SELECT_HEIGHT: f32 = 44.0;
const EMPTY_SELECT_WIDTH: f32 = 80.0;
const SCROLL_X: f32 = 19.0;
const SCROLL_Y: f32 = 12.0;
const NATIVE_SELECT_TEXT_INSET: f32 = 4.0;
const AUTHOR_PADDING: f32 = 10.0;

#[test]
fn option_texts_walks_nested_elements_and_selected_option() {
    let options = vec![HtmlDocumentNode::Element {
        tag: "div".to_string(),
        attributes: Vec::new(),
        children: vec![HtmlDocumentNode::Element {
            node_id: NESTED_OPTION_NODE_ID,
            tag: "option".to_string(),
            attributes: vec![("selected".to_string(), String::new())],
            children: vec![HtmlDocumentNode::Text("Nested choice".to_string())],
        }],
        node_id: NESTED_CONTAINER_NODE_ID,
    }];

    let choices = option_texts(&options);
    assert_eq!(choices, vec![("Nested choice".to_string(), true)]);
    assert_eq!(selected_option_text(&choices), "Nested choice");
}

#[test]
fn selected_option_falls_back_to_first_and_empty() {
    let choices = vec![("First".to_string(), false), ("Second".to_string(), false)];
    assert_eq!(selected_option_text(&choices), "First");
    assert_eq!(selected_option_text(&[]), "");
}

fn parsed_select_session() -> Result<HtmlInteractiveSession, String> {
    let source = HtmlBrowserSource::new(
        r#"<style>html,body{margin:0}</style>
<select id=explicit style="box-sizing:border-box;width:180px;height:44px">
  <optgroup label=Group><option>fallback</option><option selected>chosen</option></optgroup>
</select>
<select id=default><option>fallback</option><option>other</option></select>
<select id=empty style="box-sizing:border-box;width:80px"></select>"#,
        "https://example.test/select.html",
    )
    .map_err(test_error)?;
    let viewport =
        HtmlBrowserViewport::new(SELECT_VIEWPORT_WIDTH, SELECT_VIEWPORT_HEIGHT, DEVICE_SCALE)
            .map_err(test_error)?;
    HtmlInteractiveSession::start(source, viewport).map_err(test_error)
}

fn select_node_id(session: &mut HtmlInteractiveSession, id: &str) -> Result<u64, String> {
    session
        .runtime
        .node_for_element_id(id)
        .map(|node| node.0)
        .ok_or(format!("{id} select node is missing"))
}

fn select_box(
    session: &HtmlInteractiveSession,
    id: u64,
) -> Result<&super::super::types::ElementBox, String> {
    session
        .element_boxes
        .iter()
        .find(|element| element.node_id == id)
        .ok_or(format!("select box {id} is missing"))
}

fn assert_hit_geometry(
    target: &super::super::types::HitTarget,
    element: &super::super::types::ElementBox,
) {
    assert_eq!(
        (target.x, target.y, target.width, target.height),
        (element.x, element.y, element.width, element.height)
    );
}

#[test]
fn parsed_select_layout_preserves_explicit_size_nested_selection_and_hit_bounds()
-> Result<(), String> {
    let mut session = parsed_select_session()?;
    let layout = session.layout().map_err(test_error)?;
    let explicit_id = select_node_id(&mut session, "explicit")?;
    let default_id = select_node_id(&mut session, "default")?;
    let explicit = select_box(&session, explicit_id)?;
    let fallback = select_box(&session, default_id)?;
    assert_eq!(
        (explicit.width, explicit.height),
        (EXPLICIT_SELECT_WIDTH, EXPLICIT_SELECT_HEIGHT)
    );
    assert_ne!(fallback.width, explicit.width);
    assert_ne!(fallback.height, explicit.height);
    assert!(layout.svg.contains(">chosen</text>"), "{}", layout.svg);
    assert!(layout.svg.contains(">fallback</text>"), "{}", layout.svg);
    let explicit_target = layout
        .hit_targets
        .iter()
        .find(|target| target.node_id == explicit_id)
        .ok_or("explicit select hit target is missing".to_string())?;
    assert_hit_geometry(explicit_target, explicit);
    assert!(explicit_target.width > fallback.width);
    Ok(())
}

#[test]
fn select_arrow_moves_with_both_viewport_scroll_axes() -> Result<(), String> {
    let mut session = parsed_select_session()?;
    let unscrolled = session.layout().map_err(test_error)?;
    assert!(
        unscrolled
            .svg
            .contains(r#"<path d="M 169 19.5 l 4 4 l 4 -4""#)
    );
    session.scroll_geometry.scroll_x = SCROLL_X;
    session.scroll_geometry.scroll_y = SCROLL_Y;
    let scrolled = session.layout().map_err(test_error)?;
    assert!(scrolled.svg.contains(r#"<path d="M 150 7.5 l 4 4 l 4 -4""#));
    Ok(())
}

#[test]
fn native_select_text_inset_tracks_the_left_padding_edge_and_appearance() {
    let native = CssStyle::browser_default();
    assert_eq!(select_text_inset(&native, true), NATIVE_SELECT_TEXT_INSET);

    let vertical_padding = parsed_select_style("padding-top:10px;padding-bottom:10px");
    assert!(vertical_padding.explicit_padding);
    assert!(!vertical_padding.explicit_padding_left);
    assert_eq!(
        select_text_inset(&vertical_padding, true),
        NATIVE_SELECT_TEXT_INSET
    );

    let left_padding = parsed_select_style("padding-left:10px");
    assert!(left_padding.explicit_padding_left);
    assert_eq!(select_text_inset(&left_padding, true), 0.0);
    let shorthand_padding = parsed_select_style("padding:10px");
    assert!(shorthand_padding.explicit_padding_left);
    assert_eq!(select_text_inset(&shorthand_padding, true), 0.0);
    assert_eq!(select_text_inset(&native, false), 0.0);
}

#[test]
fn native_select_auto_width_uses_only_horizontal_padding() -> Result<(), String> {
    /* Chrome: long option is default/top=199, left=209, shorthand=219. */
    let mut session = long_option_padding_session()?;
    session.layout().map_err(test_error)?;
    let default = select_dimensions(&mut session, "default")?;
    let vertical = select_dimensions(&mut session, "vertical")?;
    let left = select_dimensions(&mut session, "left")?;
    let shorthand = select_dimensions(&mut session, "shorthand")?;

    assert_eq!(vertical.0, default.0);
    assert_eq!(vertical.1, default.1 + AUTHOR_PADDING * 2.0);
    assert_eq!(left.0, default.0 + AUTHOR_PADDING);
    assert_eq!(shorthand.0, default.0 + AUTHOR_PADDING * 2.0);
    assert_eq!(shorthand.1, default.1 + AUTHOR_PADDING * 2.0);
    Ok(())
}

fn long_option_padding_session() -> Result<HtmlInteractiveSession, String> {
    let source = HtmlBrowserSource::new(
        r#"<style>html,body{margin:0}select{display:block}</style>
<select id=default><option selected>long-option-value-0123456789</option></select>
<select id=vertical style="padding-top:10px;padding-bottom:10px"><option selected>long-option-value-0123456789</option></select>
<select id=left style="padding-left:10px"><option selected>long-option-value-0123456789</option></select>
<select id=shorthand style="padding:10px"><option selected>long-option-value-0123456789</option></select>"#,
        "https://example.test/select-padding.html",
    )
    .map_err(test_error)?;
    let viewport =
        HtmlBrowserViewport::new(SELECT_VIEWPORT_WIDTH, SELECT_VIEWPORT_HEIGHT, DEVICE_SCALE)
            .map_err(test_error)?;
    HtmlInteractiveSession::start(source, viewport).map_err(test_error)
}

fn select_dimensions(session: &mut HtmlInteractiveSession, id: &str) -> Result<(f32, f32), String> {
    let node_id = select_node_id(session, id)?;
    let element = select_box(session, node_id)?;
    Ok((element.width, element.height))
}

fn parsed_select_style(declaration: &str) -> CssStyle {
    let inherited = CssStyle::browser_default();
    CssStyle::from_element(
        "select",
        &[("style".to_string(), declaration.to_string())],
        &inherited,
    )
}

#[test]
fn parsed_empty_select_keeps_click_geometry_without_a_label() -> Result<(), String> {
    const EXPECTED_LABELS: usize = 2;
    let mut session = parsed_select_session()?;
    let layout = session.layout().map_err(test_error)?;
    let id = select_node_id(&mut session, "empty")?;
    let element = select_box(&session, id)?;
    let target = layout
        .hit_targets
        .iter()
        .find(|target| target.node_id == id)
        .ok_or("empty select hit target is missing")?;
    assert_eq!(
        (element.width, element.height),
        (EMPTY_SELECT_WIDTH, SELECT_HEIGHT)
    );
    assert_hit_geometry(target, element);
    assert_eq!(layout.svg.matches("</text>").count(), EXPECTED_LABELS);
    Ok(())
}

#[test]
fn test_error_preserves_real_invalid_viewport() -> Result<(), String> {
    super::super::tests::assert_invalid_viewport_error()
}

#[test]
fn select_helpers_report_missing_nodes_and_boxes() -> Result<(), String> {
    let mut session = parsed_select_session()?;
    assert_eq!(
        select_node_id(&mut session, "absent").err(),
        Some("absent select node is missing".to_string())
    );
    let node = select_node_id(&mut session, "explicit")?;
    session.element_boxes.clear();
    assert_eq!(
        select_box(&session, node).err(),
        Some(format!("select box {node} is missing"))
    );
    Ok(())
}
