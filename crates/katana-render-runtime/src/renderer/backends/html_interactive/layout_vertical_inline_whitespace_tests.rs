use super::super::super::html_browser::HtmlBrowserViewport;
use super::super::super::html_document::HtmlDocument;
use super::super::layout::HtmlLayoutRenderer;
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
fn sideways_word_spacing_uses_the_font_advance() -> Result<(), String> {
    let style = "text-orientation:sideways";
    let adjacent = positions("<span id=a>AB</span><span id=b>C</span>", style)?;
    let spaced = positions("<span id=a>A B </span><span id=b>C</span>", style)?;
    assert_eq!(spaced[0].0, spaced[1].0, "{spaced:?}");
    assert!(spaced[1].1 - spaced[0].1 > adjacent[1].1 - adjacent[0].1);
    Ok(())
}
