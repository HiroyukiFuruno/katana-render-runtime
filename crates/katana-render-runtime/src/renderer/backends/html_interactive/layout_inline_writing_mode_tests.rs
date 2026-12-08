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
    positions_for_source(&html)
}

fn positions_for_source(html: &str) -> Result<Vec<Position>, String> {
    let mut document = HtmlDocument::parse(html);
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

#[test]
fn stretched_flex_child_uses_its_used_height_for_vertical_wrapping() -> Result<(), String> {
    let html = "<style>html,body{margin:0}</style><div style='display:flex;height:40px;align-items:stretch'><div style='writing-mode:vertical-rl;text-orientation:upright;font-size:20px;line-height:20px'><span id=a>日</span><span id=b>本</span><span id=c>語</span><span id=d>文</span></div></div>";
    let positions = positions_for_source(html)?;
    const TOLERANCE: f32 = 1.0;
    assert!((positions[0].x - positions[1].x).abs() < TOLERANCE);
    assert!(positions[2].x < positions[0].x);
    assert!((positions[2].y - positions[0].y).abs() < TOLERANCE);
    Ok(())
}

#[test]
fn auto_height_vertical_container_keeps_text_in_flow() -> Result<(), String> {
    let html = "<style>html,body{margin:0}</style><div id=vertical style='writing-mode:vertical-rl;text-orientation:upright;width:160px;font-size:20px;line-height:20px'><span id=a>日</span><span id=b>本</span><span id=c>語</span><span id=d>文</span></div>";
    let positions = positions_for_source(html)?;
    const TOLERANCE: f32 = 1.0;
    for pair in positions.windows(2) {
        assert!((pair[1].x - pair[0].x).abs() < TOLERANCE, "{positions:?}");
        assert!(pair[1].y > pair[0].y, "{positions:?}");
    }

    let (width, height, svg) = vertical_container_output(html)?;
    assert_eq!(width, 160.0);
    assert!(height >= positions[3].y - positions[0].y + 20.0);
    assert!(svg.contains("<text "), "vertical text should be painted");
    Ok(())
}

#[test]
fn absolute_auto_height_vertical_container_uses_its_positioned_box() -> Result<(), String> {
    let (width, height, svg) = vertical_container_output(
        "<style>html,body{margin:0}</style><div style='position:relative;width:120px;height:100px'><div id=vertical style='position:absolute;left:0;right:0;top:0;writing-mode:vertical-rl;text-orientation:upright;font-size:20px;line-height:20px'>日本語文</div></div>",
    )?;
    assert_eq!(width, 120.0);
    assert!(height > 0.0);
    assert!(
        svg.contains("<text "),
        "absolute vertical text should be painted"
    );
    Ok(())
}

#[test]
fn nested_vertical_wrapper_height_constrains_intrinsic_plan() -> Result<(), String> {
    let html = "<style>html,body{margin:0}</style><div id=vertical style='writing-mode:vertical-rl;font-size:20px;line-height:20px'><div><div style='height:40px'><span>日本語文</span></div></div></div>";
    let (width, height, svg) = vertical_container_output(html)?;
    assert!(
        width > 0.0,
        "nested vertical content should have width: {width}"
    );
    assert!(
        height >= 40.0,
        "nested height should be preserved: {height}"
    );
    assert!(
        svg.contains("<text "),
        "nested vertical text should be painted"
    );
    Ok(())
}

#[test]
fn flex_vertical_wrapper_uses_nested_height_for_two_character_columns() -> Result<(), String> {
    let html = "<style>html,body{margin:0}</style><div style='display:flex'><div id=vertical style='writing-mode:vertical-rl;text-orientation:upright;font-size:20px;line-height:20px'><div><div style='height:40px'><span id=a>日</span><span id=b>本</span><span id=c>語</span><span id=d>文</span></div></div></div></div>";
    let positions = positions_for_source(html)?;
    const TOLERANCE: f32 = 1.0;
    assert!(
        (positions[0].x - positions[1].x).abs() < TOLERANCE,
        "{positions:?}"
    );
    assert!(positions[1].y > positions[0].y, "{positions:?}");
    assert!(positions[2].x < positions[0].x, "{positions:?}");
    assert!(
        (positions[2].x - positions[3].x).abs() < TOLERANCE,
        "{positions:?}"
    );
    assert!(positions[3].y > positions[2].y, "{positions:?}");

    let (width, height, svg) = vertical_container_output(html)?;
    assert!(
        width > 0.0,
        "nested flex content should have width: {width}"
    );
    assert!(
        height >= 40.0,
        "nested height should be preserved: {height}"
    );
    assert!(svg.contains("<text "), "vertical text should be painted");
    Ok(())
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
fn vertical_block_heading_and_paragraph_use_distinct_columns() -> Result<(), String> {
    let document = HtmlDocument::parse(
        "<style>html,body{margin:0}</style><div style='writing-mode:vertical-lr;width:160px;height:80px;padding-top:20px;overflow:hidden;font-size:12px;line-height:14px'><h1>見出し</h1><p>本文</p></div>",
    );
    let nodes = document.interactive_nodes_with_styles(&HashMap::new());
    let layout = HtmlLayoutRenderer::render(&nodes, viewport(), 0.0, &HashMap::new(), None)?;
    let text = text_positions(&layout.svg);
    assert!(
        text.len() >= 2,
        "heading and paragraph should paint: {text:?}"
    );
    assert!(
        text.iter().all(|(_, y)| *y >= 20.0 && *y <= 100.0),
        "{text:?}"
    );
    assert!(
        text.windows(2)
            .any(|pair| (pair[0].0 - pair[1].0).abs() > 1.0),
        "{text:?}"
    );
    Ok(())
}

fn text_positions(svg: &str) -> Vec<(f32, f32)> {
    svg.split("<text ")
        .skip(1)
        .filter_map(parse_text_position)
        .collect()
}

fn parse_text_position(text: &str) -> Option<(f32, f32)> {
    let x = text
        .split_once("x=\"")?
        .1
        .split_once('\"')?
        .0
        .parse()
        .ok()?;
    let y = text
        .split_once("y=\"")?
        .1
        .split_once('\"')?
        .0
        .parse()
        .ok()?;
    Some((x, y))
}

#[test]
fn vertical_auto_width_is_reported_to_the_consumer() -> Result<(), String> {
    let (width, height, _) = vertical_container_output(
        "<style>body{margin:0}</style><div id=vertical style='writing-mode:vertical-rl;text-orientation:upright;height:40px;padding:8px;border:1px solid;font-size:20px;line-height:20px'>日本語文</div>",
    )?;
    assert_eq!((width, height), (VERTICAL_BOX_WIDTH, VERTICAL_BOX_HEIGHT));
    Ok(())
}

fn vertical_container_output(html: &str) -> Result<(f32, f32, String), String> {
    let mut document = HtmlDocument::parse(html);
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
    Ok((bounds.width, bounds.height, layout.svg))
}
