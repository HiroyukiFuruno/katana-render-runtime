use super::layout::HtmlLayoutRenderer;
use super::style::CssStyle;
use super::types::{ElementRenderContext, LayoutContext};

impl HtmlLayoutRenderer {
    pub(super) fn render_sticky_element(
        &mut self,
        element: ElementRenderContext<'_>,
        layout: LayoutContext<'_>,
        style: &CssStyle,
    ) -> f32 {
        let height = style.height.map_or_else(
            || self.auto_container_outer_height(element.children, layout, style),
            |height| style.outer_height(height),
        );
        let sticky_y = self.sticky_y_with_outer_height(style, layout.y, height);
        let sticky_x = self.sticky_x(style, layout.x, layout.width);
        let bottom =
            self.render_sticky_contents(element, layout, style, height, sticky_x, sticky_y);
        layout.y + (bottom - sticky_y)
    }

    fn render_sticky_contents(
        &mut self,
        element: ElementRenderContext<'_>,
        layout: LayoutContext<'_>,
        style: &CssStyle,
        height: f32,
        sticky_x: f32,
        sticky_y: f32,
    ) -> f32 {
        if style.height.is_some() {
            let layout = layout.with_static_flow_offset(layout.x - sticky_x, layout.y - sticky_y);
            return self.render_styled_element(
                element,
                LayoutContext {
                    x: sticky_x,
                    y: sticky_y,
                    style,
                    ..layout
                },
            );
        }
        self.render_auto_height_sticky_contents(element, layout, style, height, sticky_x, sticky_y)
    }

    fn render_auto_height_sticky_contents(
        &mut self,
        element: ElementRenderContext<'_>,
        layout: LayoutContext<'_>,
        style: &CssStyle,
        height: f32,
        sticky_x: f32,
        sticky_y: f32,
    ) -> f32 {
        self.push_premeasured_auto_container_height(
            element.node_id,
            element.children,
            layout,
            style,
            height,
        );
        let layout = layout.with_static_flow_offset(layout.x - sticky_x, layout.y - sticky_y);
        let bottom = self.render_styled_element(
            element,
            LayoutContext {
                x: sticky_x,
                y: sticky_y,
                style,
                ..layout
            },
        );
        self.pop_premeasured_auto_container_height(element.node_id);
        bottom
    }

    pub(super) fn sticky_y(&self, style: &CssStyle, static_y: f32) -> f32 {
        let height = style
            .height
            .map(|height| style.outer_height(height))
            .unwrap_or_else(|| style.minimum_outer_height());
        self.sticky_y_with_outer_height(style, static_y, height)
    }

    fn sticky_y_with_outer_height(&self, style: &CssStyle, static_y: f32, height: f32) -> f32 {
        if style.inset_top.is_none() && style.inset_bottom.is_none() {
            return static_y;
        }
        let mut y = static_y;
        if let Some(top) = style.inset_top {
            y = y.max(self.scroll_y + top);
        }
        if let Some(bottom) = style.inset_bottom {
            y = y.min(self.scroll_y + self.viewport_height - bottom - height);
        }
        if let Some(containing) = self.ownership.containing_blocks.last() {
            let minimum = containing.y;
            let maximum = (containing.y + containing.height - height).max(minimum);
            y = y.clamp(minimum, maximum);
        }
        y
    }

    pub(super) fn sticky_x(&self, style: &CssStyle, static_x: f32, available_width: f32) -> f32 {
        let width = style
            .explicit_width(available_width)
            .or_else(|| style.minimum_outer_width(available_width))
            .unwrap_or(0.0);
        let mut x = static_x;
        if let Some(left) = style.inset_left {
            x = x.max(self.scroll_x + left);
        }
        if let Some(right) = style.inset_right {
            x = x.min(self.scroll_x + self.viewport_width - right - width);
        }
        if let Some(containing) = self.ownership.containing_blocks.last() {
            let minimum = containing.x;
            let maximum = (containing.x + containing.width - width).max(minimum);
            x = x.clamp(minimum, maximum);
        }
        x
    }
}

#[cfg(test)]
mod tests {
    use super::super::layout::{ContainingBlock, HtmlLayoutRenderer};
    use super::super::style::{CssLength, CssStyle};
    use super::super::types::{DetailsContext, LayoutContext};
    use crate::renderer::backends::{
        html_browser::HtmlBrowserViewport, html_document::HtmlDocumentNode,
    };
    use std::collections::HashMap;

    fn renderer(scroll_y: f32) -> HtmlLayoutRenderer {
        renderer_with_scroll(0.0, scroll_y)
    }

    fn renderer_with_scroll(scroll_x: f32, scroll_y: f32) -> HtmlLayoutRenderer {
        let mut renderer = HtmlLayoutRenderer::new(
            HtmlBrowserViewport {
                width: 320,
                height: 240,
                device_scale_factor: 1.0,
            },
            scroll_y,
            &HashMap::new(),
            None,
        );
        renderer.scroll_x = scroll_x;
        renderer
    }

    fn sticky_style() -> CssStyle {
        let mut style = CssStyle::browser_default();
        style.height = Some(100.0);
        style
    }

    #[test]
    fn sticky_top_tracks_the_scrollport_without_leaving_normal_flow() {
        let mut style = sticky_style();
        style.inset_top = Some(12.0);

        assert_eq!(renderer(300.0).sticky_y(&style, 40.0), 312.0);
    }

    #[test]
    fn sticky_top_stops_at_the_containing_block_bottom() {
        let mut renderer = renderer(500.0);
        renderer.push_containing_block(ContainingBlock {
            owner_node_id: None,
            x: 0.0,
            y: 0.0,
            width: 320.0,
            height: 500.0,
            establishes_fixed_containing_block: false,
        });
        let mut style = sticky_style();
        style.inset_top = Some(0.0);

        assert_eq!(renderer.sticky_y(&style, 40.0), 400.0);
    }

    #[test]
    fn sticky_bottom_moves_an_element_inside_the_scrollport() {
        let mut style = sticky_style();
        style.inset_bottom = Some(10.0);

        assert_eq!(renderer(0.0).sticky_y(&style, 200.0), 130.0);
    }

    #[test]
    fn sticky_without_explicit_height_uses_the_minimum_outer_height() {
        let mut style = CssStyle::browser_default();
        style.inset_bottom = Some(10.0);
        style.min_height = 80.0;

        assert_eq!(renderer(0.0).sticky_y(&style, 200.0), 150.0);
    }

    #[test]
    fn sticky_with_auto_vertical_insets_keeps_its_natural_position_past_parent_end() {
        const PARENT_HEIGHT: f32 = 1000.0;
        const STATIC_Y: f32 = 950.0;
        let attributes = [(
            "style".to_owned(),
            "position:sticky;top:auto;bottom:auto;height:100px".to_owned(),
        )];
        let style = CssStyle::from_element("div", &attributes, &CssStyle::browser_default());
        let mut renderer = renderer(500.0);
        renderer.push_containing_block(containing_block(PARENT_HEIGHT));

        assert_eq!(renderer.sticky_y(&style, STATIC_Y), STATIC_Y);
    }

    #[test]
    fn auto_height_sticky_clamps_to_its_parent_after_measuring_children() {
        let parent = parent_style();
        let style = sticky_auto_height_style(&parent);
        let children = [HtmlDocumentNode::Element {
            node_id: 2,
            tag: "div".to_string(),
            attributes: vec![("style".to_string(), "height:180px".to_string())],
            children: Vec::new(),
        }];

        for (scroll_y, expected_y) in [(0.0, 0.0), (600.0, 600.0), (720.0, 720.0), (900.0, 720.0)] {
            let mut renderer = renderer(scroll_y);
            let height = renderer.auto_container_outer_height(
                &children,
                LayoutContext::new(0.0, 0.0, 200.0, &parent, DetailsContext::NONE),
                &style,
            );
            renderer.push_containing_block(containing_block(900.0));

            assert_eq!(height, 180.0);
            assert_eq!(
                renderer.sticky_y_with_outer_height(&style, 0.0, height),
                expected_y
            );
        }
    }

    #[test]
    fn auto_height_sticky_measurement_uses_the_container_start_for_normal_flow() {
        let parent = parent_style();
        let style = sticky_auto_height_style(&parent);
        let children = [HtmlDocumentNode::Element {
            node_id: 2,
            tag: "div".to_string(),
            attributes: vec![("style".to_string(), "height:180px".to_string())],
            children: Vec::new(),
        }];
        let mut renderer = renderer(0.0);

        let height = renderer.auto_container_outer_height(
            &children,
            LayoutContext::new(0.0, 900.0, 200.0, &parent, DetailsContext::NONE),
            &style,
        );

        assert_eq!(height, 180.0);
    }

    #[test]
    fn sticky_render_keeps_auto_and_explicit_height_in_flow() {
        let parent = parent_style();
        for extra_style in ["", ";height:180px"] {
            let node = HtmlDocumentNode::Element {
                node_id: 1,
                tag: "div".into(),
                attributes: vec![(
                    "style".into(),
                    format!("position:sticky;top:0;width:100px{extra_style}"),
                )],
                children: vec![HtmlDocumentNode::Element {
                    node_id: 2,
                    tag: "div".into(),
                    attributes: vec![("style".into(), "height:180px".into())],
                    children: Vec::new(),
                }],
            };
            let mut renderer = renderer(600.0);
            renderer.push_containing_block(containing_block(900.0));
            let layout = LayoutContext::new(0.0, 0.0, 200.0, &parent, DetailsContext::NONE);
            assert_eq!(
                renderer.render_node_with_layout_context(&node, layout),
                180.0
            );
            assert!(renderer.element_boxes.iter().any(|element| {
                element.node_id == 1 && element.y == 600.0 && element.height == 180.0
            }));
        }
    }

    #[test]
    fn auto_height_sticky_measures_balanced_multicolumn_content() {
        let parent = parent_style();
        let style = CssStyle::from_attributes(
            &[(
                "style".to_string(),
                "position:sticky;top:0;bottom:0;width:200px;column-count:2".to_string(),
            )],
            &parent,
        );
        let children = multicolumn_children();
        let mut renderer = renderer(900.0);
        let height = renderer.auto_container_outer_height(
            &children,
            LayoutContext::new(0.0, 0.0, 200.0, &parent, DetailsContext::NONE),
            &style,
        );
        renderer.push_containing_block(containing_block(1000.0));

        assert_eq!(height, 200.0);
        assert_eq!(
            renderer.sticky_y_with_outer_height(&style, 950.0, height),
            800.0
        );
    }

    #[test]
    fn auto_height_sticky_measurement_uses_the_container_start_for_multicolumn_flow() {
        let parent = parent_style();
        let style = CssStyle::from_attributes(
            &[(
                "style".to_string(),
                "position:sticky;top:0;bottom:0;width:200px;column-count:2".to_string(),
            )],
            &parent,
        );
        let children = multicolumn_children();
        let mut renderer = renderer(0.0);

        let height = renderer.auto_container_outer_height(
            &children,
            LayoutContext::new(0.0, 900.0, 200.0, &parent, DetailsContext::NONE),
            &style,
        );

        assert_eq!(height, 200.0);
    }

    #[test]
    fn sticky_left_and_right_follow_the_horizontal_scrollport() {
        let mut style = sticky_style();
        style.width = Some(CssLength::Px(100.0));
        style.inset_left = Some(12.0);
        assert_eq!(
            renderer_with_scroll(30.0, 0.0).sticky_x(&style, 0.0, 320.0),
            42.0
        );

        style.inset_left = None;
        style.inset_right = Some(10.0);
        assert_eq!(
            renderer_with_scroll(30.0, 0.0).sticky_x(&style, 300.0, 320.0),
            240.0
        );
    }

    #[test]
    fn sticky_x_resolves_percentage_width_and_containing_block_clamp() {
        let mut style = sticky_style();
        style.width = Some(CssLength::Percent(0.5));
        style.inset_right = Some(10.0);
        assert_eq!(
            renderer_with_scroll(30.0, 0.0).sticky_x(&style, 300.0, 160.0),
            260.0
        );

        style.width = Some(CssLength::Px(80.0));
        style.inset_right = None;
        let mut renderer = renderer_with_scroll(30.0, 0.0);
        renderer.push_containing_block(ContainingBlock {
            owner_node_id: None,
            x: 50.0,
            y: 0.0,
            width: 180.0,
            height: 240.0,
            establishes_fixed_containing_block: false,
        });
        assert_eq!(renderer.sticky_x(&style, 0.0, 320.0), 50.0);
        assert_eq!(renderer.sticky_x(&style, 120.0, 320.0), 120.0);
        assert_eq!(renderer.sticky_x(&style, 200.0, 320.0), 150.0);
    }

    #[test]
    fn sticky_right_uses_the_minimum_outer_width_when_width_is_auto() {
        let attributes = [(
            "style".to_owned(),
            "position: sticky; right: 10px; min-width: 25%; padding: 0 5px".to_owned(),
        )];
        let style = CssStyle::from_element("div", &attributes, &CssStyle::browser_default());

        assert_eq!(
            renderer_with_scroll(30.0, 0.0).sticky_x(&style, 300.0, 160.0),
            290.0
        );
    }

    fn parent_style() -> CssStyle {
        CssStyle::from_attributes(
            &[(
                "style".to_string(),
                "position:relative;width:200px;height:900px".to_string(),
            )],
            &CssStyle::browser_default(),
        )
    }

    fn sticky_auto_height_style(parent: &CssStyle) -> CssStyle {
        CssStyle::from_attributes(
            &[(
                "style".to_string(),
                "position:sticky;top:0;bottom:0;width:100px".to_string(),
            )],
            parent,
        )
    }

    fn multicolumn_children() -> Vec<HtmlDocumentNode> {
        (0..4)
            .map(|node_id| HtmlDocumentNode::Element {
                node_id,
                tag: "div".to_string(),
                attributes: vec![("style".to_string(), "height:100px".to_string())],
                children: Vec::new(),
            })
            .collect()
    }

    fn containing_block(height: f32) -> ContainingBlock {
        ContainingBlock {
            owner_node_id: None,
            x: 0.0,
            y: 0.0,
            width: 200.0,
            height,
            establishes_fixed_containing_block: false,
        }
    }
}
