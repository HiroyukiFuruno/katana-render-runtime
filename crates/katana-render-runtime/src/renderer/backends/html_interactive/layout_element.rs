use super::super::html_document::HtmlDocumentNode;
use super::control_style::apply_disabled_select_opacity;
use super::document::attribute;
use super::layout::HtmlLayoutRenderer;
use super::layout_flow::ListItemMarker;
use super::style::{CssPosition, CssStyle};
use super::types::{DetailsContext, ElementRenderContext, LayoutContext};

pub(super) struct ElementPaintScope {
    paint_start: usize,
    element_box_start: usize,
    records_inline_fragments: bool,
    deferred_paint_start: Option<usize>,
    auto_clip_paint_order: Option<u64>,
}

#[path = "layout_element_context.rs"]
mod context;
#[path = "layout_element_box.rs"]
mod element_box;
#[path = "layout_element_hit.rs"]
mod hit;
#[path = "layout_element_margin.rs"]
mod margin;
#[path = "layout_element_styled.rs"]
mod styled;

pub(super) use element_box::padding_edge;
pub(super) use styled::render_styled_list_item_for_measurement;

impl HtmlLayoutRenderer {
    pub(super) fn render_node(
        &mut self,
        node: &HtmlDocumentNode,
        x: f32,
        y: f32,
        width: f32,
        inherited: &CssStyle,
        details: DetailsContext,
    ) -> f32 {
        self.render_node_with_layout_context(
            node,
            LayoutContext::new(x, y, width, inherited, details),
        )
    }

    pub(super) fn render_node_with_layout_context(
        &mut self,
        node: &HtmlDocumentNode,
        layout: LayoutContext<'_>,
    ) -> f32 {
        match node {
            HtmlDocumentNode::Text(text) => {
                self.render_text(text, layout.x, layout.y, layout.width, layout.style)
            }
            HtmlDocumentNode::Element {
                node_id,
                tag,
                attributes,
                children,
            } => self.render_element(
                ElementRenderContext {
                    node_id: *node_id,
                    tag,
                    attributes,
                    children,
                },
                layout,
            ),
        }
    }

    fn render_element(
        &mut self,
        element: ElementRenderContext<'_>,
        layout: LayoutContext<'_>,
    ) -> f32 {
        let mut style = self.element_style(element, layout.style);
        if let Some(padding) = layout.resolved_padding {
            style.apply_resolved_padding(padding);
        } else {
            style.resolve_padding_against_inline_size(layout.percentage_padding_inline_size);
        }
        style.resolve_margin_against_inline_size(layout.percentage_padding_inline_size);
        if element.tag == "select" {
            apply_disabled_select_opacity(
                &mut style,
                attribute(element.attributes, "disabled").is_some(),
            );
        }
        self.enter_collapsible_margins(element, layout.style, &mut style, layout.width);
        let scope = self.begin_element_paint_scope(element.node_id, &style);
        let bottom = self.render_positioned_or_flow_element(element, layout, &mut style);
        self.finish_element_paint_scope(scope, element.node_id, &style);
        self.ownership.trailing_child_margins.pop();
        self.ownership.leading_child_margins.pop();
        bottom
    }

    pub(super) fn begin_element_paint_scope(
        &mut self,
        node_id: u64,
        style: &CssStyle,
    ) -> ElementPaintScope {
        let deferred_paint_start = self.begin_stacking_paint_context(node_id, style);
        let auto_clip_paint_order = if deferred_paint_start.is_none() {
            self.reserve_auto_clip_paint_order(style)
        } else {
            None
        };
        ElementPaintScope {
            auto_clip_paint_order,
            deferred_paint_start,
            paint_start: self.svg.len(),
            element_box_start: self.element_boxes.len(),
            records_inline_fragments: self.enter_element_owner(node_id, style),
        }
    }

    pub(super) fn finish_element_paint_scope(
        &mut self,
        scope: ElementPaintScope,
        node_id: u64,
        style: &CssStyle,
    ) {
        self.capture_stacking_context_children();
        let context = self.take_stacking_paint_context(node_id, scope.deferred_paint_start);
        if scope.records_inline_fragments {
            let popped_owner = self.ownership.inline_fragment_owners.pop();
            debug_assert_eq!(popped_owner, Some(node_id));
        }
        let popped_owner = self.ownership.rendering_elements.pop();
        debug_assert_eq!(popped_owner, Some(node_id));
        self.finish_element_paint(scope, node_id, style, context);
    }

    fn enter_element_owner(&mut self, node_id: u64, style: &CssStyle) -> bool {
        let records_inline_fragments = style.inline_block && !style.inline_atomic;
        self.ownership.rendering_elements.push(node_id);
        if records_inline_fragments {
            self.ownership.inline_fragment_owners.push(node_id);
        }
        records_inline_fragments
    }

    fn element_style(&self, element: ElementRenderContext<'_>, inherited: &CssStyle) -> CssStyle {
        let mut style = CssStyle::from_element(element.tag, element.attributes, inherited);
        style.resolve_min_content_width(element.children);
        style.resolve_text_line_height(element.children);
        style
    }

    fn finish_element_paint(
        &mut self,
        scope: ElementPaintScope,
        node_id: u64,
        style: &CssStyle,
        context: Option<super::layout::StackingPaintContext>,
    ) {
        if let Some(context) = context {
            self.finish_context_paint(
                scope.paint_start,
                scope.element_box_start,
                node_id,
                style,
                context,
            );
            return;
        }
        self.defer_auto_clip_paint(scope.paint_start, node_id, scope.auto_clip_paint_order);
    }
    pub(super) fn render_styled_element(
        &mut self,
        element: ElementRenderContext<'_>,
        layout: LayoutContext<'_>,
    ) -> f32 {
        styled::render_styled_element(self, element, layout)
    }

    pub(super) fn render_styled_list_item_element(
        &mut self,
        element: ElementRenderContext<'_>,
        layout: LayoutContext<'_>,
        marker: ListItemMarker,
    ) -> f32 {
        styled::render_styled_list_item_element(self, element, layout, marker)
    }
}

#[path = "layout_stacking_context_tests.rs"]
#[cfg(test)]
mod stacking_context_tests;

#[path = "layout_deferred_clip_tests.rs"]
#[cfg(test)]
mod deferred_clip_tests;

#[path = "layout_paint_context_boundary_tests.rs"]
#[cfg(test)]
mod paint_context_boundary_tests;

#[path = "layout_auto_clip_tests.rs"]
#[cfg(test)]
mod auto_clip_tests;

#[path = "layout_auto_clip_parent_tests.rs"]
#[cfg(test)]
mod auto_clip_parent_tests;

#[cfg(test)]
mod tests {
    use super::HtmlLayoutRenderer;
    use crate::renderer::backends::html_browser::HtmlBrowserViewport;
    use crate::renderer::backends::html_document::HtmlDocumentNode;
    use crate::renderer::backends::html_interactive::style::CssStyle;
    use crate::renderer::backends::html_interactive::types::{
        DetailsContext, ElementBox, ElementPositioningContext, ElementRenderContext, LayoutContext,
        LayoutResult, UsedBorderBox,
    };
    use std::collections::HashMap;

    const HALF_TURN_DEGREES: f32 = 180.0;
    const TEST_BOX_CENTER_X: f32 = 20.0;
    const TEST_BOX_CENTER_Y: f32 = 10.0;
    const TEST_BOX_WIDTH: f32 = 40.0;
    const TEST_BOX_HEIGHT: f32 = 20.0;

    #[test]
    fn ancestor_rotation_updates_descendant_element_boxes() {
        assert_eq!(
            render_rotated_ancestor()
                .as_ref()
                .map(descendant_axis_aligned),
            Ok(Some((60.0, -30.0, 10.0, 20.0)))
        );
    }

    #[test]
    fn element_boxes_keep_positioning_owner_and_overflow_clip_metadata() {
        assert!(
            render_test_layout(&positioned_overflow_nodes())
                .is_ok_and(|layout| positioned_overflow_target_matches(&layout))
        );
        assert!(
            render_test_layout(&[])
                .is_ok_and(|layout| !positioned_overflow_target_matches(&layout))
        );
    }

    #[test]
    fn release_flow_siblings_do_not_inherit_clips_or_leave_owner_stacks() {
        let root = sibling_flow_with_inline_child_and_clip();
        let mut renderer = test_renderer();
        let style = CssStyle::browser_default();

        renderer.render_node(&root, 0.0, 0.0, 320.0, &style, DetailsContext::NONE);

        assert!(renderer.ownership.rendering_elements.is_empty());
        assert!(renderer.ownership.inline_fragment_owners.is_empty());
        let sibling = renderer.element_boxes.iter().find(|item| item.node_id == 3);
        assert!(sibling.is_some_and(|item| item.overflow_clips.is_empty()));
    }

    fn positioned_overflow_target_matches(layout: &LayoutResult) -> bool {
        let Some(target) = element_box_for(layout, 2) else {
            return false;
        };

        target.positioning_context
            == ElementPositioningContext::AbsoluteContainingBlock {
                owner_node_id: Some(1),
                viewport_escape: false,
            }
            && target.overflow_clips.len() == 1
            && target.overflow_clips[0].owner_node_id == 1
            && target.overflow_clips[0].height == 38.0
            && target.overflow_clips[0].x == 2.0
            && target.overflow_clips[0].y == 2.0
            && target.overflow_clips[0].width == 108.0
    }

    #[test]
    fn styled_element_records_click_targets_and_anchors() {
        let mut renderer = test_renderer();
        let index = record_interactive_metadata(&mut renderer);

        assert_eq!(renderer.anchor_positions.get("section-link"), Some(&12.0));
        assert_eq!(renderer.hit_targets[index].node_id, 9);
        assert_eq!(renderer.hit_targets[index].y, 12.0);
        assert_eq!(renderer.hit_targets[index].height, 24.0);
    }

    #[test]
    fn used_border_box_drives_paint_element_box_and_hit_target() {
        let mut renderer = test_renderer();
        let (used, bottom) = render_used_border_box(&mut renderer, "div");
        let mut normal_renderer = test_renderer();
        render_normal_child(&mut normal_renderer, "div");

        assert_used_border_box_output(&renderer, used);
        assert_eq!(
            element_box_geometry(&renderer, 72),
            element_box_geometry(&normal_renderer, 72)
        );
        assert_eq!(bottom, 160.0);
    }

    #[test]
    fn used_border_box_preserves_inline_child_geometry() {
        let mut used_renderer = test_renderer();
        render_used_border_box(&mut used_renderer, "span");
        let mut normal_renderer = test_renderer();
        render_normal_child(&mut normal_renderer, "span");

        assert_eq!(
            element_box_geometry(&used_renderer, 72),
            element_box_geometry(&normal_renderer, 72)
        );
    }

    fn render_used_border_box(
        renderer: &mut HtmlLayoutRenderer,
        child_tag: &str,
    ) -> (UsedBorderBox, f32) {
        let attributes = vec![
            ("id".to_string(), "used-box".to_string()),
            ("onclick".to_string(), "activate()".to_string()),
            (
                "style".to_string(),
                "width:12px;padding:10%;margin-bottom:10%;background:#1e293b".to_string(),
            ),
        ];
        let children = [used_border_box_child(child_tag)];
        let element = ElementRenderContext {
            node_id: 71,
            tag: "div",
            attributes: &attributes,
            children: &children,
        };
        let style = CssStyle::from_element("div", &attributes, &CssStyle::browser_default());
        let used = used_border_box();
        let bottom = renderer.render_styled_element(
            element,
            LayoutContext::new(0.0, 0.0, 12.0, &style, DetailsContext::NONE)
                .with_used_border_box(&used),
        );
        (used, bottom)
    }

    fn render_normal_child(renderer: &mut HtmlLayoutRenderer, child_tag: &str) {
        let attributes = vec![(
            "style".to_string(),
            "width:160px;height:60px;padding:20px".to_string(),
        )];
        let children = [used_border_box_child(child_tag)];
        let element = ElementRenderContext {
            node_id: 71,
            tag: "div",
            attributes: &attributes,
            children: &children,
        };
        let style = CssStyle::from_element("div", &attributes, &CssStyle::browser_default());
        renderer.render_styled_element(
            element,
            LayoutContext::new(100.0, 40.0, 200.0, &style, DetailsContext::NONE),
        );
    }

    fn used_border_box() -> UsedBorderBox {
        UsedBorderBox {
            x: 100.0,
            y: 40.0,
            width: 200.0,
            height: 100.0,
            padding_x: 100.0,
            padding_y: 40.0,
            padding_width: 200.0,
            padding_height: 100.0,
            content_x: 120.0,
            content_y: 60.0,
            content_width: 160.0,
            content_height: 60.0,
            margin_bottom: 20.0,
        }
    }

    fn used_border_box_child(tag: &str) -> HtmlDocumentNode {
        HtmlDocumentNode::Element {
            node_id: 72,
            tag: tag.to_string(),
            attributes: vec![("style".to_string(), "width:7px;height:5px".to_string())],
            children: Vec::new(),
        }
    }

    fn element_box_geometry(
        renderer: &HtmlLayoutRenderer,
        node_id: u64,
    ) -> Option<(f32, f32, f32, f32)> {
        renderer
            .element_boxes
            .iter()
            .find(|box_| box_.node_id == node_id)
            .map(|box_| (box_.x, box_.y, box_.width, box_.height))
    }

    fn assert_used_border_box_output(renderer: &HtmlLayoutRenderer, used: UsedBorderBox) {
        assert_eq!(renderer.anchor_positions.get("used-box"), Some(&used.y));
        assert!(renderer.element_boxes.iter().any(|box_| {
            box_.node_id == 71
                && (box_.x, box_.y, box_.width, box_.height)
                    == (used.x, used.y, used.width, used.height)
        }));
        assert!(renderer.hit_targets.iter().any(|target| {
            target.node_id == 71
                && (target.x, target.y, target.width, target.height)
                    == (used.x, used.y, used.width, used.height)
        }));
        assert_eq!(
            element_box_geometry(renderer, 72),
            Some((120.0, 60.0, 7.0, 5.0))
        );
        assert!(
            renderer
                .svg
                .contains(r#"x="100" y="40" width="200" height="100""#)
        );
    }

    fn record_interactive_metadata(renderer: &mut HtmlLayoutRenderer) -> usize {
        let attributes = vec![
            ("id".to_string(), "section-link".to_string()),
            ("onclick".to_string(), "activate()".to_string()),
        ];
        let children = vec![HtmlDocumentNode::Text("Open".to_string())];
        let element = ElementRenderContext {
            node_id: 9,
            tag: "div",
            attributes: &attributes,
            children: &children,
        };
        let style = CssStyle::from_element("div", &attributes, &CssStyle::browser_default());
        let index = renderer.hit_targets.len();
        renderer.start_click_target(element);
        assert_eq!(renderer.hit_targets.len(), index + 1);
        renderer.record_anchor(element, 12.0);
        renderer.finish_click_target(
            index,
            9,
            LayoutContext::new(4.0, 12.0, 80.0, &style, DetailsContext::NONE),
            36.0,
        );
        index
    }

    #[test]
    fn absolute_target_ignores_overflow_clip_outside_its_containing_block() {
        assert!(
            render_test_layout(&absolute_target_with_unrelated_overflow_clip_nodes()).is_ok_and(
                |layout| {
                    element_box_for(&layout, 3).is_some_and(|target| {
                        target.positioning_context
                            == ElementPositioningContext::AbsoluteContainingBlock {
                                owner_node_id: Some(1),
                                viewport_escape: false,
                            }
                            && target.overflow_clips.is_empty()
                    })
                }
            )
        );
    }

    #[test]
    fn absolute_target_keeps_containing_block_and_outer_ancestor_overflow_clips() {
        assert!(
            render_test_layout(&absolute_target_with_containing_block_ancestor_overflow_clips())
                .is_ok_and(|layout| absolute_target_clip_owners_match(&layout, 4, 2, &[2, 1]))
        );
        assert!(
            render_test_layout(&absolute_target_with_containing_block_ancestor_overflow_clips())
                .is_ok_and(|layout| !absolute_target_clip_owners_match(&layout, 4, 2, &[1]))
        );
        assert!(
            render_test_layout(&absolute_target_with_containing_block_ancestor_overflow_clips())
                .is_ok_and(|layout| !absolute_target_clip_owners_match(&layout, 4, 2, &[99, 1]))
        );
        assert!(
            render_test_layout(&[]).is_ok_and(|layout| !absolute_target_clip_owners_match(
                &layout,
                4,
                2,
                &[2, 1]
            ))
        );
    }

    #[test]
    fn half_turn_rotation_removes_sine_noise() {
        let mut element_box = test_element_box();
        element_box.rotate_about(HALF_TURN_DEGREES, TEST_BOX_CENTER_X, TEST_BOX_CENTER_Y);
        assert_eq!(
            element_box.transformed_corners,
            [
                (TEST_BOX_WIDTH, TEST_BOX_HEIGHT),
                (0.0, TEST_BOX_HEIGHT),
                (0.0, 0.0),
                (TEST_BOX_WIDTH, 0.0),
            ]
        );
    }

    fn test_renderer() -> HtmlLayoutRenderer {
        HtmlLayoutRenderer::new(
            HtmlBrowserViewport {
                width: 320,
                height: 240,
                device_scale_factor: 1.0,
            },
            0.0,
            &HashMap::new(),
            None,
        )
    }

    fn render_test_layout(nodes: &[HtmlDocumentNode]) -> Result<LayoutResult, String> {
        HtmlLayoutRenderer::render(
            nodes,
            HtmlBrowserViewport {
                width: 320,
                height: 240,
                device_scale_factor: 1.0,
            },
            0.0,
            &HashMap::new(),
            None,
        )
    }

    fn element_box_for(layout: &LayoutResult, node_id: u64) -> Option<&ElementBox> {
        layout
            .element_boxes
            .iter()
            .find(|element_box| element_box.node_id == node_id)
    }

    fn test_box_padding_edge() -> super::super::types::OverflowClip {
        super::super::types::OverflowClip::new(
            1,
            0.0,
            0.0,
            TEST_BOX_WIDTH,
            TEST_BOX_HEIGHT,
            0.0,
            0.0,
        )
    }

    fn test_element_box() -> ElementBox {
        ElementBox {
            node_id: 1,
            x: 0.0,
            y: 0.0,
            width: TEST_BOX_WIDTH,
            height: TEST_BOX_HEIGHT,
            transformed_corners: ElementBox::rectangle_corners(
                0.0,
                0.0,
                TEST_BOX_WIDTH,
                TEST_BOX_HEIGHT,
            ),
            positioning_context: ElementPositioningContext::InFlow,
            positioning_origin_node_id: None,
            participates_in_flow: true,
            ancestor_node_ids: Vec::new(),
            overflow_clips: Vec::new(),
            overflow_clip_axes: (false, false),
            padding_edge: test_box_padding_edge(),
            inline_fragments: Vec::new(),
        }
    }

    fn render_rotated_ancestor() -> Result<LayoutResult, String> {
        HtmlLayoutRenderer::render(
            &rotated_ancestor_nodes(),
            HtmlBrowserViewport {
                width: 320,
                height: 240,
                device_scale_factor: 1.0,
            },
            0.0,
            &HashMap::new(),
            None,
        )
    }

    fn rotated_ancestor_nodes() -> Vec<HtmlDocumentNode> {
        vec![HtmlDocumentNode::Element {
            node_id: 1,
            tag: "div".to_string(),
            attributes: vec![(
                "style".to_string(),
                "width: 100px; height: 40px; transform: rotate(90deg)".to_string(),
            )],
            children: vec![HtmlDocumentNode::Element {
                node_id: 2,
                tag: "div".to_string(),
                attributes: vec![("style".to_string(), "width: 20px; height: 10px".to_string())],
                children: Vec::new(),
            }],
        }]
    }

    fn positioned_overflow_nodes() -> Vec<HtmlDocumentNode> {
        vec![HtmlDocumentNode::Element {
            node_id: 1,
            tag: "div".to_string(),
            attributes: vec![(
                "style".to_string(),
                "position: relative; width: 100px; height: 30px; border: 2px solid #000; padding: 4px; overflow: hidden".to_string(),
            )],
            children: vec![HtmlDocumentNode::Element {
                node_id: 2,
                tag: "div".to_string(),
                attributes: vec![(
                    "style".to_string(),
                    "position: absolute; top: 0; width: 20px; height: 50px".to_string(),
                )],
                children: Vec::new(),
            }],
        }]
    }

    fn sibling_flow_with_inline_child_and_clip() -> HtmlDocumentNode {
        styled_element(
            1,
            "position: relative; width: 100px; height: 100px",
            vec![
                styled_element(
                    2,
                    "width: 80px; height: 20px; overflow: hidden",
                    vec![HtmlDocumentNode::Element {
                        node_id: 4,
                        tag: "span".to_string(),
                        attributes: Vec::new(),
                        children: vec![HtmlDocumentNode::Text("inline".to_string())],
                    }],
                ),
                styled_element(
                    3,
                    "position: absolute; top: 0; width: 20px; height: 20px",
                    Vec::new(),
                ),
            ],
        )
    }

    fn absolute_target_with_unrelated_overflow_clip_nodes() -> Vec<HtmlDocumentNode> {
        vec![HtmlDocumentNode::Element {
            node_id: 1,
            tag: "div".to_string(),
            attributes: vec![(
                "style".to_string(),
                "position: relative; width: 100px; height: 100px".to_string(),
            )],
            children: vec![HtmlDocumentNode::Element {
                node_id: 2,
                tag: "div".to_string(),
                attributes: vec![(
                    "style".to_string(),
                    "width: 20px; height: 20px; overflow: hidden".to_string(),
                )],
                children: vec![HtmlDocumentNode::Element {
                    node_id: 3,
                    tag: "div".to_string(),
                    attributes: vec![(
                        "style".to_string(),
                        "position: absolute; width: 50px; height: 50px".to_string(),
                    )],
                    children: Vec::new(),
                }],
            }],
        }]
    }

    fn absolute_target_with_containing_block_ancestor_overflow_clips() -> Vec<HtmlDocumentNode> {
        vec![styled_element(
            1,
            "width: 100px; height: 100px; overflow: hidden",
            vec![styled_element(
                2,
                "position: relative; width: 80px; height: 80px; overflow: hidden",
                vec![styled_element(
                    3,
                    "width: 40px; height: 40px; overflow: hidden",
                    vec![styled_element(
                        4,
                        "position: absolute; width: 120px; height: 120px",
                        Vec::new(),
                    )],
                )],
            )],
        )]
    }

    fn styled_element(
        node_id: u64,
        style: &str,
        children: Vec<HtmlDocumentNode>,
    ) -> HtmlDocumentNode {
        HtmlDocumentNode::Element {
            node_id,
            tag: "div".to_string(),
            attributes: vec![("style".to_string(), style.to_string())],
            children,
        }
    }

    fn absolute_target_clip_owners_match(
        layout: &LayoutResult,
        target_node_id: u64,
        containing_block_node_id: u64,
        owner_node_ids: &[u64],
    ) -> bool {
        let Some(target) = element_box_for(layout, target_node_id) else {
            return false;
        };

        target.positioning_context
            == ElementPositioningContext::AbsoluteContainingBlock {
                owner_node_id: Some(containing_block_node_id),
                viewport_escape: false,
            }
            && overflow_clip_owner_ids_match(&target.overflow_clips, owner_node_ids)
    }

    fn overflow_clip_owner_ids_match(
        clips: &[crate::renderer::backends::html_interactive::types::OverflowClip],
        owner_node_ids: &[u64],
    ) -> bool {
        if clips.len() != owner_node_ids.len() {
            return false;
        }
        for (clip, owner_node_id) in clips.iter().zip(owner_node_ids) {
            if clip.owner_node_id != *owner_node_id {
                return false;
            }
        }
        true
    }

    fn descendant_axis_aligned(layout: &LayoutResult) -> Option<(f32, f32, f32, f32)> {
        layout
            .element_boxes
            .iter()
            .find(|element| element.node_id == 2)
            .map(|target| target.transformed_axis_aligned())
    }
}
