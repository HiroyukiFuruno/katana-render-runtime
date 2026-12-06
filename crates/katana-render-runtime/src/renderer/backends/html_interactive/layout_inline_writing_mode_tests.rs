use crate::renderer::backends::html_browser::HtmlBrowserViewport;
use crate::renderer::backends::html_document::HtmlDocument;
use crate::renderer::backends::html_interactive::layout::HtmlLayoutRenderer;
use std::collections::HashMap;

const VIEWPORT_WIDTH: u32 = 240;
const VIEWPORT_HEIGHT: u32 = 160;
const VERTICAL_BOX_WIDTH: f32 = 58.0;
const VERTICAL_BOX_HEIGHT: f32 = 58.0;

#[derive(Debug)]
struct Position {
    x: f32,
    y: f32,
}

fn character_positions(mode: &str) -> Result<Vec<Position>, String> {
    let html = format!(
        "<style>html,body{{margin:0}}</style><div style='writing-mode:{mode};text-orientation:upright;width:160px;height:40px;font-size:20px;line-height:20px'><span id=a>日</span><span id=b>本</span><span id=c>語</span><span id=d>文</span></div>"
    );
    let mut document = HtmlDocument::parse(&html);
    let ids = character_ids(&mut document)?;
    let nodes = document.interactive_nodes_with_styles(&HashMap::new());
    let layout = HtmlLayoutRenderer::render(&nodes, viewport(), 0.0, &HashMap::new(), None)?;
    ids.into_iter()
        .map(|id| {
            let item = layout
                .element_boxes
                .iter()
                .find(|item| item.node_id == id)
                .ok_or_else(|| format!("missing character geometry for {id}"))?;
            Ok(Position {
                x: item.x,
                y: item.y,
            })
        })
        .collect()
}

fn viewport() -> HtmlBrowserViewport {
    HtmlBrowserViewport {
        width: VIEWPORT_WIDTH,
        height: VIEWPORT_HEIGHT,
        device_scale_factor: 1.0,
    }
}

fn character_ids(document: &mut HtmlDocument) -> Result<Vec<u64>, String> {
    ["a", "b", "c", "d"]
        .map(|id| {
            document
                .get_element_by_id(id)
                .ok_or_else(|| format!("missing {id}"))
        })
        .into_iter()
        .collect()
}

fn assert_vertical_columns(mode: &str, right_to_left: bool) -> Result<(), String> {
    let p = character_positions(mode)?;
    let tolerance = 1.0;
    assert!((p[0].x - p[1].x).abs() < tolerance, "{mode}: {p:?}");
    assert!(p[1].y > p[0].y, "{mode}: {p:?}");
    assert!((p[2].y - p[0].y).abs() < tolerance, "{mode}: {p:?}");
    assert!((p[2].x - p[3].x).abs() < tolerance, "{mode}: {p:?}");
    assert!(p[3].y > p[2].y, "{mode}: {p:?}");
    if right_to_left {
        assert!(p[2].x < p[0].x, "{mode}: {p:?}");
    } else {
        assert!(p[2].x > p[0].x, "{mode}: {p:?}");
    }
    Ok(())
}

#[test]
fn parsed_vertical_rl_wraps_upright_characters_into_leftward_columns() -> Result<(), String> {
    assert_vertical_columns("vertical-rl", true)
}

#[test]
fn parsed_vertical_lr_wraps_upright_characters_into_rightward_columns() -> Result<(), String> {
    assert_vertical_columns("vertical-lr", false)
}

#[test]
fn parsed_horizontal_control_places_characters_left_to_right() -> Result<(), String> {
    let p = character_positions("horizontal-tb")?;
    for pair in p.windows(2) {
        assert!(pair[1].x > pair[0].x, "{p:?}");
        assert!((pair[1].y - pair[0].y).abs() < 1.0, "{p:?}");
    }
    Ok(())
}

#[test]
fn vertical_auto_width_is_reported_to_the_consumer() -> Result<(), String> {
    let mut document = HtmlDocument::parse(
        "<style>body{margin:0}</style><div id=vertical style='writing-mode:vertical-rl;text-orientation:upright;height:40px;padding:8px;border:1px solid;font-size:20px;line-height:20px'>日本語文</div>",
    );
    let id = document
        .get_element_by_id("vertical")
        .ok_or("missing container")?;
    let nodes = document.interactive_nodes_with_styles(&HashMap::new());
    let layout = HtmlLayoutRenderer::render(&nodes, viewport(), 0.0, &HashMap::new(), None)?;
    let bounds = layout
        .element_boxes
        .iter()
        .find(|entry| entry.node_id == id)
        .ok_or("missing rendered container")?;
    assert_eq!(
        (bounds.width, bounds.height),
        (VERTICAL_BOX_WIDTH, VERTICAL_BOX_HEIGHT)
    );
    Ok(())
}
