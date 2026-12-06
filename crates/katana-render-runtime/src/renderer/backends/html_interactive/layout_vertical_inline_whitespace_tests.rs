use super::super::super::html_browser::HtmlBrowserViewport;
use super::super::super::html_document::HtmlDocument;
use super::super::super::html_document::HtmlDocumentNode;
use super::super::layout::HtmlLayoutRenderer;
use super::super::style::CssStyle;
use super::{InlineEvent, VerticalInlinePlan};
use std::collections::HashMap;

const VIEWPORT_SIZE: u32 = 240;

fn positions(content: &str, extra_style: &str) -> Result<[(f32, f32); 2], String> {
    let html = format!(
        "<style>html,body{{margin:0}}</style><div style='writing-mode:vertical-rl;text-orientation:upright;height:200px;font-size:20px;line-height:20px;{extra_style}'>{content}</div>"
    );
    let mut document = HtmlDocument::parse(&html);
    let ids = ["a", "b"].map(|id| document.get_element_by_id(id));
    let nodes = document.interactive_nodes_with_styles(&HashMap::new());
    let viewport = HtmlBrowserViewport::new(VIEWPORT_SIZE, VIEWPORT_SIZE, 1.0)
        .map_err(|error| error.to_string())?;
    let layout = HtmlLayoutRenderer::render(&nodes, viewport, 0.0, &HashMap::new(), None)?;
    let position = |id: Option<u64>| {
        layout
            .element_boxes
            .iter()
            .find(|item| Some(item.node_id) == id)
            .map(|item| (item.x, item.y))
            .ok_or_else(|| "missing character box".to_owned())
    };
    Ok([position(ids[0])?, position(ids[1])?])
}

#[test]
fn collapsed_space_survives_inline_boundaries() -> Result<(), String> {
    let adjacent = positions("<span id=a>日</span><span id=b>本</span>", "")?;
    let spaced = positions("<span id=a>日 </span> \n <span id=b>本</span>", "")?;
    assert!(spaced[1].1 - spaced[0].1 > adjacent[1].1 - adjacent[0].1);
    Ok(())
}

#[test]
fn leading_collapsed_whitespace_does_not_move_vertical_text() -> Result<(), String> {
    let plain = positions("<span id=a>日</span><span id=b>本</span>", "")?;
    let leading = positions(" \n <span id=a>日</span><span id=b>本</span>", "")?;
    assert_eq!(plain, leading);
    Ok(())
}

#[test]
fn hidden_descendant_does_not_change_vertical_inline_placement() -> Result<(), String> {
    let adjacent = positions("<span id=a>日</span><span id=b>本</span>", "")?;
    let hidden = positions(
        "<span id=a>日</span><span style='display:none'>hidden</span><span id=b>本</span>",
        "",
    )?;
    assert_eq!(hidden, adjacent);
    Ok(())
}

#[test]
fn explicit_break_survives_nowrap_and_discards_pending_space() -> Result<(), String> {
    let p = positions(
        "<span id=a>日 </span><br><span id=b>本</span>",
        "white-space:nowrap",
    )?;
    assert!(p[1].0 < p[0].0, "{p:?}");
    assert!((p[1].1 - p[0].1).abs() < 1.0, "{p:?}");
    Ok(())
}

#[test]
fn vertical_text_wraps_before_a_word_that_exceeds_the_inline_limit() -> Result<(), String> {
    const POSITION_TOLERANCE: f32 = 1.0;
    let p = positions("<span id=a>日 </span><span id=b>本</span>", "height:30px")?;
    assert!(p[1].0 < p[0].0, "{p:?}");
    assert!((p[1].1 - p[0].1).abs() < POSITION_TOLERANCE, "{p:?}");
    Ok(())
}

#[test]
fn sideways_word_spacing_uses_the_font_advance() -> Result<(), String> {
    let style = "text-orientation:sideways";
    let adjacent = positions("<span id=a>AB</span><span id=b>C</span>", style)?;
    let spaced = positions("<span id=a>A B </span><span id=b>C</span>", style)?;
    assert_eq!(spaced[0].0, spaced[1].0, "{spaced:?}");
    assert!(spaced[1].1 - spaced[0].1 > adjacent[1].1 - adjacent[0].1);
    Ok(())
}

#[test]
fn vertical_inline_plan_omits_hidden_descendants() {
    let nodes = [
        HtmlDocumentNode::Element {
            node_id: 1,
            tag: "span".to_string(),
            attributes: vec![("style".to_string(), "display:none".to_string())],
            children: vec![HtmlDocumentNode::Text("hidden".to_string())],
        },
        HtmlDocumentNode::Text("visible".to_string()),
    ];
    let plan = VerticalInlinePlan::new(&nodes, &CssStyle::browser_default(), 200.0);
    let text: String = plan
        .events
        .iter()
        .filter_map(|event| match event {
            InlineEvent::Text { text, .. } => Some(text.as_str()),
            _ => None,
        })
        .collect();
    assert_eq!(text, "visible");
    assert!(
        !plan
            .events
            .iter()
            .any(|event| matches!(event, InlineEvent::Enter(1)))
    );
}
