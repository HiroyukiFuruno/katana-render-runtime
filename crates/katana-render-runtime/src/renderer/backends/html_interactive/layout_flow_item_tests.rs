use super::super::layout_measurement_cache::FlowMeasurementKey;
use super::super::types::DetailsContext;
use super::HtmlLayoutRenderer;
use super::{CssStyle, ElementRenderContext, HtmlDocumentNode, LayoutContext};
use crate::renderer::backends::html_browser::HtmlBrowserViewport;
use std::collections::HashMap;

const LIST_ITEM_NODE_ID: u64 = 3;
const INPUT_NODE_ID: u64 = 4;
const TEST_VIEWPORT: HtmlBrowserViewport = HtmlBrowserViewport {
    width: 320,
    height: 240,
    device_scale_factor: 1.0,
};

#[test]
fn a_failed_flow_measurement_does_not_cache_a_height() -> Result<(), String> {
    let renderer = test_renderer();
    let key = FlowMeasurementKey::new(LIST_ITEM_NODE_ID, 144.0, true, None);
    let error = "nested layout failed".to_owned();
    assert_eq!(
        renderer.cache_measured_flow_height(Some(key), Err(error.clone())),
        Err(error)
    );
    assert_eq!(renderer.flow_measurements.borrow_mut().get(key), None);
    let height = 42.0;
    assert_eq!(
        renderer.cache_measured_flow_height(Some(key), Ok(height))?,
        height
    );
    assert_eq!(
        renderer.flow_measurements.borrow_mut().get(key),
        Some(height)
    );
    Ok(())
}

#[test]
fn flow_select_style_applies_disabled_opacity() {
    let renderer = test_renderer();
    let inherited = CssStyle::browser_default();
    let layout = LayoutContext::new(0.0, 0.0, 100.0, &inherited, DetailsContext::NONE);
    let attributes = [("disabled".to_string(), String::new())];
    let element = ElementRenderContext {
        node_id: 1,
        tag: "select",
        attributes: &attributes,
        children: &[],
    };
    let style = renderer.prepare_flow_style(element, layout, None);
    assert!(style.opacity < 1.0);
}

#[test]
fn used_padding_partitions_same_width_flow_measurements() {
    let renderer = test_renderer();
    let narrow = FlowMeasurementKey::new(
        LIST_ITEM_NODE_ID,
        100.0,
        false,
        Some([15.0, 15.0, 15.0, 15.0]),
    );
    let wide = FlowMeasurementKey::new(
        LIST_ITEM_NODE_ID,
        100.0,
        false,
        Some([30.0, 30.0, 30.0, 30.0]),
    );

    renderer.flow_measurements.borrow_mut().insert(narrow, 50.0);
    renderer.flow_measurements.borrow_mut().insert(wide, 80.0);

    assert_eq!(
        renderer.flow_measurements.borrow_mut().get(narrow),
        Some(50.0)
    );
    assert_eq!(
        renderer.flow_measurements.borrow_mut().get(wide),
        Some(80.0)
    );
}

#[test]
fn nested_flow_measurements_are_reused_within_one_frame() -> Result<(), String> {
    let root = nested_flow_node();
    let renderer = test_renderer();
    let style = CssStyle::browser_default();
    let first = renderer.measure_flow_node_height(&root, 300.0, &style, DetailsContext::NONE)?;
    let first_stats = renderer.flow_measurements.borrow().stats();
    let second = renderer.measure_flow_node_height(&root, 300.0, &style, DetailsContext::NONE)?;
    let second_stats = renderer.flow_measurements.borrow().stats();

    assert_eq!(first, second);
    assert!(first_stats.1 >= 2, "nested flow was not measured");
    assert_eq!(second_stats.0, first_stats.0 + 1);
    assert_eq!(second_stats.1, first_stats.1);
    Ok(())
}

#[test]
fn list_item_container_measurement_uses_a_distinct_cache_entry() -> Result<(), String> {
    let node = list_item_node();
    let renderer = test_renderer();
    let style = CssStyle::browser_default();
    let ordinary = renderer.measure_flow_node_height(&node, 144.0, &style, DetailsContext::NONE)?;
    let ordinary_stats = renderer.flow_measurements.borrow().stats();
    let list_item = renderer.measure_flow_node_height_with_list_mode(
        &node,
        144.0,
        &style,
        DetailsContext::NONE,
        true,
    )?;
    let list_stats = renderer.flow_measurements.borrow().stats();

    assert_ne!(ordinary, list_item);
    assert!(
        list_stats.1 > ordinary_stats.1,
        "list mode reused ordinary measurement"
    );
    Ok(())
}

#[test]
fn flow_style_uses_input_author_frame_sidecar() {
    let mut renderer = test_renderer();
    renderer
        .input_author_frame_sources
        .insert(INPUT_NODE_ID, "border-radius:13px".to_string());
    let inherited = CssStyle::browser_default();
    let attributes: [(String, String); 0] = [];
    let children: [HtmlDocumentNode; 0] = [];
    let element = ElementRenderContext {
        node_id: INPUT_NODE_ID,
        tag: "input",
        attributes: &attributes,
        children: &children,
    };
    let layout = LayoutContext::new(0.0, 0.0, 144.0, &inherited, DetailsContext::NONE);

    assert!(
        renderer
            .prepare_flow_style(element, layout, None)
            .input_author_frame_override
    );
}

fn list_item_node() -> HtmlDocumentNode {
    HtmlDocumentNode::Element {
        node_id: LIST_ITEM_NODE_ID,
        tag: "li".to_string(),
        attributes: vec![(
            "style".to_string(),
            "min-height:42px;padding:4px".to_string(),
        )],
        children: vec![HtmlDocumentNode::Text("Short".to_string())],
    }
}

fn nested_flow_node() -> HtmlDocumentNode {
    let nested = HtmlDocumentNode::Element {
        node_id: 2,
        tag: "section".to_string(),
        attributes: vec![("style".to_string(), "display:flex".to_string())],
        children: vec![HtmlDocumentNode::Text("Nested content".to_string())],
    };
    HtmlDocumentNode::Element {
        node_id: 1,
        tag: "main".to_string(),
        attributes: vec![(
            "style".to_string(),
            "display:flex;flex-direction:column".to_string(),
        )],
        children: vec![nested],
    }
}

fn test_renderer() -> HtmlLayoutRenderer {
    HtmlLayoutRenderer::new(TEST_VIEWPORT, 0.0, &HashMap::new(), None)
}
