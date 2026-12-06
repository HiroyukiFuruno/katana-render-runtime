use super::{CssStyle, HashSet, HtmlDocumentNode, InlineLineMetrics, InlineLinePlan};

const PARENT_FONT_SIZE: f32 = 16.0;
const PARENT_LINE_HEIGHT: f32 = 24.0;

fn span(style: &str, text: &str) -> HtmlDocumentNode {
    HtmlDocumentNode::Element {
        node_id: 1,
        tag: "span".to_string(),
        attributes: vec![("style".to_string(), style.to_string())],
        children: vec![HtmlDocumentNode::Text(text.to_string())],
    }
}

fn inherited() -> CssStyle {
    CssStyle {
        font_family: "Noto Sans".to_string(),
        font_size: PARENT_FONT_SIZE,
        line_height: PARENT_LINE_HEIGHT,
        normal_line_height: false,
        ..CssStyle::browser_default()
    }
}

#[test]
fn smaller_inline_font_preserves_the_parent_line_strut() -> Result<(), String> {
    let plan = InlineLinePlan::for_run(
        &[span("font-size:8px;line-height:12px", "small")],
        &inherited(),
        &HashSet::new(),
        200.0,
    );
    assert_eq!(plan.advance(0, 1).ok_or("line advance missing")?, 24.0);
    assert!(plan.advance(1, 1).is_none());
    Ok(())
}

#[test]
fn plain_link_wraps_after_an_existing_inline_run() {
    const WIDTH: f32 = 40.0;
    let nodes = [
        HtmlDocumentNode::Text("A".to_string()),
        HtmlDocumentNode::Element {
            node_id: 1,
            tag: "a".to_string(),
            attributes: Vec::new(),
            children: vec![HtmlDocumentNode::Text("unbreakablelink".to_string())],
        },
    ];
    let plan = InlineLinePlan::for_run(&nodes, &inherited(), &HashSet::new(), WIDTH);
    assert_eq!(plan.metrics.len(), 2);
    assert!(plan.metrics.iter().all(|line| line.height().is_some()));
}

#[test]
fn nested_wrapped_run_preserves_root_strut_after_hard_break() -> Result<(), String> {
    let parent = inherited();
    let child = CssStyle {
        font_size: 8.0,
        line_height: 12.0,
        ..parent.clone()
    };
    let plan = InlineLinePlan::with_nested_strut(
        &[HtmlDocumentNode::Text(
            "One two three four five six seven".into(),
        )],
        &child,
        &HashSet::new(),
        40.0,
        &parent,
    );
    assert!(plan.metrics.len() > 1);
    for index in 0..plan.metrics.len() {
        assert!((plan.advance(index, 1).ok_or("line missing")? - 24.0).abs() < 0.01);
    }
    Ok(())
}

#[test]
fn same_size_different_font_uses_the_parent_strut_and_actual_metrics() -> Result<(), String> {
    let mut parent = CssStyle::browser_default();
    parent.apply("font-family", "Helvetica");
    parent.apply("font-size", "18px");
    parent.apply("line-height", "1.2");
    let nodes = [span("font-family:Arial;font-size:18px", "Header")];
    let clickable = HashSet::new();
    let fragment = super::super::inline_flow_fragment(&nodes[0], &parent, &clickable, 200.0)
        .ok_or("inline fragment missing")?;
    let mut expected = InlineLineMetrics::default();
    expected.add_strut(&parent);
    expected.add_text("Header", &fragment.style);
    let expected_height = expected.height().ok_or("expected line metrics missing")?;
    let plan = InlineLinePlan::for_run(&nodes, &parent, &clickable, 200.0);
    let actual = plan.advance(0, 1).ok_or("line advance missing")?;
    assert!((actual - expected_height).abs() < 0.001);
    Ok(())
}

#[test]
fn atomic_inline_flex_wraps_as_one_box_after_existing_text() -> Result<(), String> {
    let plan = InlineLinePlan::for_run(
        &[
            HtmlDocumentNode::Text("prefix".to_string()),
            span("display:inline-flex;width:30px;height:28px", "AV"),
        ],
        &inherited(),
        &HashSet::new(),
        50.0,
    );
    assert_eq!(plan.metrics.len(), 2);
    assert_eq!(plan.advance(0, 1).ok_or("first line missing")?, 24.0);
    assert!(plan.advance(1, 1).ok_or("atomic line missing")? >= 28.0);
    Ok(())
}

#[test]
fn empty_and_block_nodes_keep_a_single_parent_line() -> Result<(), String> {
    let block = HtmlDocumentNode::Element {
        node_id: 2,
        tag: "div".to_string(),
        attributes: Vec::new(),
        children: vec![HtmlDocumentNode::Text("block".to_string())],
    };
    let plan = InlineLinePlan::for_run(
        &[HtmlDocumentNode::Text(String::new()), block],
        &inherited(),
        &HashSet::new(),
        200.0,
    );
    assert_eq!(plan.metrics.len(), 1);
    assert_eq!(plan.advance(0, 1).ok_or("parent line missing")?, 24.0);
    Ok(())
}
