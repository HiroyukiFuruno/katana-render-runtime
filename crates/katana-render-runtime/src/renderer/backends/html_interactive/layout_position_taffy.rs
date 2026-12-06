use super::ContainingBlock;
use super::intrinsic::PositionedIntrinsicWidths;
use taffy::compute::compute_leaf_layout;
use taffy::geometry::Size;
use taffy::prelude::{AvailableSpace, BoxSizing, Dimension, Display, Style, TaffyTree};
use taffy::style_helpers::length;
use taffy::tree::NodeId;

#[cfg(test)]
pub(super) fn positioned_leaf(
    style: Style,
    containing: ContainingBlock,
    intrinsic: PositionedIntrinsicWidths,
) -> Option<(f32, f32)> {
    let mut tree = TaffyTree::<PositionedIntrinsicWidths>::new();
    tree.disable_rounding();
    let leaf = tree.new_leaf_with_context(style, intrinsic).ok()?;
    let root = containing_root(&mut tree, leaf, containing)?;
    compute_positioned_layout(&mut tree, root, containing)?;
    leaf_layout(&tree, leaf, containing).map(|layout| (layout.x, layout.width))
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub(super) struct PositionedLeafLayout {
    pub(super) x: f32,
    pub(super) y: f32,
    pub(super) width: f32,
    pub(super) height: f32,
    pub(super) padding: taffy::geometry::Rect<f32>,
    pub(super) border: taffy::geometry::Rect<f32>,
    pub(super) margin: taffy::geometry::Rect<f32>,
}

pub(super) fn positioned_leaf_layout(
    style: Style,
    containing: ContainingBlock,
    intrinsic: PositionedIntrinsicWidths,
) -> Option<PositionedLeafLayout> {
    let mut tree = TaffyTree::<PositionedIntrinsicWidths>::new();
    tree.disable_rounding();
    let leaf = tree.new_leaf_with_context(style, intrinsic).ok()?;
    let root = containing_root(&mut tree, leaf, containing)?;
    compute_positioned_layout(&mut tree, root, containing)?;
    leaf_layout(&tree, leaf, containing)
}

pub(super) fn positioned_leaf_layout_with_outer_height(
    mut style: Style,
    initial: PositionedLeafLayout,
    containing: ContainingBlock,
    intrinsic: PositionedIntrinsicWidths,
    outer_height: f32,
) -> Option<PositionedLeafLayout> {
    let edge_height =
        initial.padding.top + initial.padding.bottom + initial.border.top + initial.border.bottom;
    let height = match style.box_sizing {
        BoxSizing::BorderBox => outer_height,
        BoxSizing::ContentBox => (outer_height - edge_height).max(0.0),
    };
    style.size.height = Dimension::length(height);
    positioned_leaf_layout(style, containing, intrinsic)
}

fn containing_root(
    tree: &mut TaffyTree<PositionedIntrinsicWidths>,
    leaf: NodeId,
    containing: ContainingBlock,
) -> Option<NodeId> {
    tree.new_with_children(
        Style {
            display: Display::Block,
            size: Size {
                width: length(containing.width),
                height: length(containing.height),
            },
            ..Style::default()
        },
        &[leaf],
    )
    .ok()
}

fn compute_positioned_layout(
    tree: &mut TaffyTree<PositionedIntrinsicWidths>,
    root: NodeId,
    containing: ContainingBlock,
) -> Option<()> {
    tree.compute_layout_with_measure(
        root,
        Size {
            width: AvailableSpace::Definite(containing.width),
            height: AvailableSpace::Definite(containing.height),
        },
        |inputs, _, context, style| {
            compute_leaf_layout(
                inputs,
                style,
                |_, _| 0.0,
                |known, available| positioned_measure(known, available, context),
            )
        },
    )
    .ok()
}

fn positioned_measure(
    known: Size<Option<f32>>,
    available: Size<AvailableSpace>,
    intrinsic: Option<&mut PositionedIntrinsicWidths>,
) -> Size<f32> {
    Size {
        width: known.width.unwrap_or_else(|| {
            intrinsic.map_or(0.0, |widths| intrinsic_width(*widths, available.width))
        }),
        height: known.height.unwrap_or(0.0),
    }
}

fn intrinsic_width(widths: PositionedIntrinsicWidths, available: AvailableSpace) -> f32 {
    match available {
        AvailableSpace::Definite(width) => widths.max_content.min(width.max(widths.min_content)),
        AvailableSpace::MinContent => widths.min_content,
        AvailableSpace::MaxContent => widths.max_content,
    }
}

fn leaf_layout(
    tree: &TaffyTree<PositionedIntrinsicWidths>,
    leaf: NodeId,
    containing: ContainingBlock,
) -> Option<PositionedLeafLayout> {
    let layout = tree.layout(leaf).ok()?;
    Some(PositionedLeafLayout {
        x: containing.x + layout.location.x,
        y: containing.y + layout.location.y,
        width: layout.size.width,
        height: layout.size.height,
        padding: layout.padding,
        border: layout.border,
        margin: layout.margin,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use taffy::prelude::Position;
    use taffy::style_helpers::{auto, length, percent};

    fn intrinsic(min_content: f32, max_content: f32) -> PositionedIntrinsicWidths {
        PositionedIntrinsicWidths {
            min_content,
            max_content,
        }
    }

    #[test]
    fn right_inset_auto_width_uses_measured_content() {
        let cb = ContainingBlock {
            owner_node_id: None,
            x: 10.0,
            y: 0.0,
            width: 500.0,
            height: 100.0,
            establishes_fixed_containing_block: false,
        };
        let style = Style {
            display: Display::Block,
            position: Position::Absolute,
            inset: taffy::geometry::Rect {
                left: auto(),
                right: length(50.0),
                top: auto(),
                bottom: auto(),
            },
            ..Style::default()
        };
        assert_eq!(
            positioned_leaf(style, cb, intrinsic(120.0, 120.0),),
            Some((340.0, 120.0))
        );
    }

    #[test]
    fn projected_layout_keeps_percentage_padding_and_margin() {
        let cb = ContainingBlock {
            owner_node_id: None,
            x: 0.0,
            y: 0.0,
            width: 200.0,
            height: 100.0,
            establishes_fixed_containing_block: false,
        };
        let style = Style {
            display: Display::Block,
            position: Position::Absolute,
            padding: taffy::geometry::Rect::<taffy::style::LengthPercentage> {
                left: taffy::style_helpers::percent(0.1),
                right: taffy::style_helpers::percent(0.1),
                top: taffy::style_helpers::percent(0.1),
                bottom: taffy::style_helpers::percent(0.1),
            },
            margin: taffy::geometry::Rect::<taffy::style::LengthPercentageAuto> {
                left: taffy::style_helpers::percent(0.05),
                right: taffy::style_helpers::percent(0.05),
                top: taffy::style_helpers::percent(0.05),
                bottom: taffy::style_helpers::percent(0.05),
            },
            ..Style::default()
        };
        let layout = positioned_leaf_layout(style, cb, intrinsic(0.0, 0.0));
        assert_eq!(layout.map(|layout| layout.padding.left), Some(20.0));
        assert_eq!(layout.map(|layout| layout.margin.left), Some(10.0));
    }

    #[test]
    fn explicit_width_distributes_opposing_auto_margins() {
        let layout = positioned_leaf_layout(
            explicit_width_auto_margin_style(),
            positioned_containing_block(),
            intrinsic(0.0, 0.0),
        );
        assert_eq!(layout.map(|layout| layout.x), Some(50.0));
        assert_eq!(layout.map(|layout| layout.y), Some(20.0));
        assert_eq!(layout.map(|layout| layout.margin.left), Some(30.0));
    }

    fn positioned_containing_block() -> ContainingBlock {
        ContainingBlock {
            owner_node_id: None,
            x: 0.0,
            y: 0.0,
            width: 200.0,
            height: 100.0,
            establishes_fixed_containing_block: false,
        }
    }

    fn explicit_width_auto_margin_style() -> Style {
        Style {
            display: Display::Block,
            position: Position::Absolute,
            inset: taffy::geometry::Rect {
                left: percent(0.1),
                right: percent(0.1),
                top: percent(0.1),
                bottom: auto(),
            },
            size: Size {
                width: length(100.0),
                height: length(20.0),
            },
            margin: taffy::geometry::Rect {
                left: auto(),
                right: auto(),
                top: percent(0.05),
                bottom: percent(0.05),
            },
            ..Style::default()
        }
    }

    #[test]
    fn narrow_available_width_uses_the_shrink_to_fit_range() {
        let measured = positioned_measure(
            Size {
                width: None,
                height: Some(20.0),
            },
            Size {
                width: AvailableSpace::Definite(80.0),
                height: AvailableSpace::Definite(100.0),
            },
            Some(&mut intrinsic(40.0, 160.0)),
        );

        assert_eq!(measured.width, 80.0);
        assert_eq!(measured.height, 20.0);
    }

    #[test]
    fn long_unbreakable_word_keeps_min_content_width_when_narrow() {
        let measured = positioned_measure(
            Size {
                width: None,
                height: None,
            },
            Size {
                width: AvailableSpace::Definite(80.0),
                height: AvailableSpace::MaxContent,
            },
            Some(&mut intrinsic(120.0, 200.0)),
        );

        assert_eq!(measured.width, 120.0);
    }

    #[test]
    fn content_constraints_select_the_matching_intrinsic_width() {
        assert_eq!(
            intrinsic_width(intrinsic(40.0, 160.0), AvailableSpace::MinContent),
            40.0
        );
        assert_eq!(
            intrinsic_width(intrinsic(40.0, 160.0), AvailableSpace::MaxContent),
            160.0
        );
    }
}
