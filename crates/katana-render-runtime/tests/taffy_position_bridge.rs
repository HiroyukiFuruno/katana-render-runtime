use taffy::compute::compute_leaf_layout;
use taffy::geometry::{Rect, Size};
use taffy::prelude::{AvailableSpace, Display, Position, Style, TaffyTree};
use taffy::style_helpers::{auto, length, percent};

const CONTAINING_WIDTH: f32 = 500.0;
const CONTAINING_HEIGHT: f32 = 200.0;

#[derive(Clone, Copy)]
struct MeasuredLeaf {
    size: Size<f32>,
}

#[derive(Clone, Copy, Debug, PartialEq)]
struct PositionedBox {
    x: f32,
    width: f32,
    margin_left: f32,
    margin_right: f32,
}

fn layout_absolute_leaf(
    style: Style,
    measured: Size<f32>,
) -> Result<PositionedBox, taffy::TaffyError> {
    let mut tree = TaffyTree::<MeasuredLeaf>::new();
    tree.disable_rounding();
    let target = tree.new_leaf_with_context(style, MeasuredLeaf { size: measured })?;
    let root = tree.new_with_children(containing_style(), &[target])?;
    tree.compute_layout_with_measure(root, containing_space(), |inputs, _, context, style| {
        compute_leaf_layout(
            inputs,
            style,
            |_, _| 0.0,
            |known, _| {
                let measured = context.map_or(Size::ZERO, |context| context.size);
                Size {
                    width: known.width.unwrap_or(measured.width),
                    height: known.height.unwrap_or(measured.height),
                }
            },
        )
    })?;
    let layout = tree.layout(target)?;
    Ok(PositionedBox {
        x: layout.location.x,
        width: layout.size.width,
        margin_left: layout.margin.left,
        margin_right: layout.margin.right,
    })
}

fn containing_space() -> Size<AvailableSpace> {
    Size {
        width: AvailableSpace::Definite(CONTAINING_WIDTH),
        height: AvailableSpace::Definite(CONTAINING_HEIGHT),
    }
}

fn containing_style() -> Style {
    Style {
        display: Display::Block,
        size: Size {
            width: length(CONTAINING_WIDTH),
            height: length(CONTAINING_HEIGHT),
        },
        ..Style::default()
    }
}

fn absolute_style() -> Style {
    Style {
        display: Display::Block,
        position: Position::Absolute,
        ..Style::default()
    }
}

fn assert_positioned_box(
    actual: PositionedBox,
    x: f32,
    width: f32,
    margin_left: f32,
    margin_right: f32,
) {
    assert_eq!(actual.x, x, "{actual:?}");
    assert_eq!(actual.width, width, "{actual:?}");
    assert_eq!(actual.margin_left, margin_left, "{actual:?}");
    assert_eq!(actual.margin_right, margin_right, "{actual:?}");
}

#[test]
fn taffy_bridge_matches_chrome_for_right_auto_width_and_two_inset_fill()
-> Result<(), taffy::TaffyError> {
    let mut right_auto = absolute_style();
    right_auto.inset = Rect {
        left: auto(),
        right: length(50.0),
        top: auto(),
        bottom: auto(),
    };
    let right_auto = layout_absolute_leaf(
        right_auto,
        Size {
            width: 120.0,
            height: 20.0,
        },
    )?;
    // Chrome: right:50px と120pxの内容幅は x=330, width=120 になる。
    assert_positioned_box(right_auto, 330.0, 120.0, 0.0, 0.0);

    Ok(())
}

#[test]
fn taffy_bridge_matches_chrome_for_two_inset_fill() -> Result<(), taffy::TaffyError> {
    let mut both_insets = absolute_style();
    both_insets.inset = Rect {
        left: length(40.0),
        right: length(60.0),
        top: auto(),
        bottom: auto(),
    };
    let both_insets = layout_absolute_leaf(
        both_insets,
        Size {
            width: 0.0,
            height: 20.0,
        },
    )?;
    // Chrome: left/right指定かつauto幅の通常non-replaced boxは残幅をfillする。
    assert_positioned_box(both_insets, 40.0, 400.0, 0.0, 0.0);
    Ok(())
}

#[test]
fn taffy_bridge_matches_chrome_for_percentage_constraints_and_margins()
-> Result<(), taffy::TaffyError> {
    let mut constrained = absolute_style();
    constrained.inset = Rect {
        left: length(20.0),
        right: length(30.0),
        top: auto(),
        bottom: auto(),
    };
    constrained.min_size = Size {
        width: percent(0.5),
        height: auto(),
    };
    constrained.max_size = Size {
        width: percent(0.8),
        height: auto(),
    };
    constrained.margin = Rect {
        left: auto(),
        right: auto(),
        top: length(0.0),
        bottom: length(0.0),
    };
    let constrained = layout_absolute_leaf(
        constrained,
        Size {
            width: 0.0,
            height: 20.0,
        },
    )?;
    // Chrome: min/maxの%は元の500px CB基準、残り50pxはauto marginへ等配分される。
    assert_positioned_box(constrained, 45.0, 400.0, 25.0, 25.0);

    Ok(())
}

#[test]
fn taffy_bridge_matches_chrome_for_percentage_edges() -> Result<(), taffy::TaffyError> {
    let mut percent_edges = absolute_style();
    percent_edges.inset = Rect {
        left: percent(0.1),
        right: percent(0.2),
        top: auto(),
        bottom: auto(),
    };
    percent_edges.min_size = Size {
        width: percent(0.5),
        height: auto(),
    };
    percent_edges.max_size = Size {
        width: percent(0.8),
        height: auto(),
    };
    percent_edges.margin = Rect {
        left: percent(0.1),
        right: percent(0.05),
        top: length(0.0),
        bottom: length(0.0),
    };
    let percent_edges = layout_absolute_leaf(
        percent_edges,
        Size {
            width: 0.0,
            height: 20.0,
        },
    )?;
    // Chrome: insetとmarginの%も500px CB基準で一度だけ解決される。
    assert_positioned_box(percent_edges, 100.0, 275.0, 50.0, 25.0);
    Ok(())
}
