use super::{
    CssLength, CssPosition, CssTaffyLengthAuto, block_dimension, block_length_percentage_auto,
    dimension, margin, padding, position,
};
use crate::renderer::backends::html_interactive::style::CssStyle;
use taffy::style::{
    BoxSizing, ExpandedDimension, ExpandedLengthPercentage, ExpandedLengthPercentageAuto, Position,
    Style,
};
use taffy::style::{Dimension, LengthPercentage, LengthPercentageAuto};

fn style(source: &str) -> CssStyle {
    CssStyle::from_attributes(
        &[("style".to_string(), source.to_string())],
        &CssStyle::browser_default(),
    )
}

fn bridge(style: CssStyle) -> Style {
    style.taffy_positioning_style()
}

fn assert_positioned_core(taffy: &Style) {
    assert_eq!(taffy.position, Position::Absolute);
    assert_eq!(taffy.box_sizing, BoxSizing::ContentBox);
    assert_eq!(
        taffy.inset.top.expand(),
        ExpandedLengthPercentageAuto::Percent(0.1)
    );
    assert_eq!(
        taffy.inset.right.expand(),
        ExpandedLengthPercentageAuto::Length(12.0)
    );
    assert_eq!(
        taffy.inset.bottom.expand(),
        ExpandedLengthPercentageAuto::Auto
    );
    assert_eq!(
        taffy.inset.left.expand(),
        ExpandedLengthPercentageAuto::Percent(0.25)
    );
    assert_eq!(taffy.size.width.expand(), ExpandedDimension::Percent(0.5));
    assert_eq!(
        taffy.min_size.width.expand(),
        ExpandedLengthPercentageAuto::Percent(0.2)
    );
    assert_eq!(
        taffy.max_size.width.expand(),
        ExpandedLengthPercentageAuto::Percent(0.8)
    );
}

fn assert_supported_margin(taffy: &Style) {
    assert_eq!(
        taffy.margin.top.expand(),
        ExpandedLengthPercentageAuto::Length(1.0)
    );
    assert_eq!(
        taffy.margin.right.expand(),
        ExpandedLengthPercentageAuto::Auto
    );
    assert_eq!(
        taffy.margin.bottom.expand(),
        ExpandedLengthPercentageAuto::Percent(0.03)
    );
    assert_eq!(
        taffy.margin.left.expand(),
        ExpandedLengthPercentageAuto::Length(4.0)
    );
}

fn assert_supported_padding(taffy: &Style) {
    assert_eq!(
        taffy.padding.top.expand(),
        ExpandedLengthPercentage::Percent(0.05)
    );
    assert_eq!(
        taffy.padding.right.expand(),
        ExpandedLengthPercentage::Length(6.0)
    );
    assert_eq!(
        taffy.padding.bottom.expand(),
        ExpandedLengthPercentage::Length(7.0)
    );
    assert_eq!(
        taffy.padding.left.expand(),
        ExpandedLengthPercentage::Length(8.0)
    );
}

#[test]
fn positioned_bridge_preserves_supported_lengths_and_percentages() {
    let taffy = bridge(style(
        "position:absolute;box-sizing:content-box;inset:10% 12px auto 25%;width:50%;min-width:20%;max-width:80%;margin:1px auto 3% 4px;padding:5% 6px 7px 8px",
    ));

    assert_positioned_core(&taffy);
    assert_supported_margin(&taffy);
    assert_supported_padding(&taffy);
}

fn assert_overridden_padding(taffy: &Style) {
    assert_eq!(
        taffy.padding.top.expand(),
        ExpandedLengthPercentage::Percent(0.1)
    );
    assert_eq!(
        taffy.padding.right.expand(),
        ExpandedLengthPercentage::Percent(0.1)
    );
    assert_eq!(
        taffy.padding.bottom.expand(),
        ExpandedLengthPercentage::Percent(0.1)
    );
    assert_eq!(
        taffy.padding.left.expand(),
        ExpandedLengthPercentage::Length(4.0)
    );
}

fn assert_overridden_margin(taffy: &Style) {
    assert_eq!(
        taffy.margin.top.expand(),
        ExpandedLengthPercentageAuto::Percent(0.05)
    );
    assert_eq!(
        taffy.margin.right.expand(),
        ExpandedLengthPercentageAuto::Length(7.0)
    );
    assert_eq!(
        taffy.margin.bottom.expand(),
        ExpandedLengthPercentageAuto::Percent(0.05)
    );
    assert_eq!(
        taffy.margin.left.expand(),
        ExpandedLengthPercentageAuto::Percent(0.05)
    );
}

fn assert_overridden_inset(taffy: &Style) {
    assert_eq!(
        taffy.inset.top.expand(),
        ExpandedLengthPercentageAuto::Percent(0.01)
    );
    assert_eq!(
        taffy.inset.right.expand(),
        ExpandedLengthPercentageAuto::Length(8.0)
    );
    assert_eq!(
        taffy.inset.bottom.expand(),
        ExpandedLengthPercentageAuto::Percent(0.03)
    );
    assert_eq!(
        taffy.inset.left.expand(),
        ExpandedLengthPercentageAuto::Percent(0.04)
    );
}

#[test]
fn bridge_overrides_percentages_per_side_and_ignores_invalid_declarations() {
    let taffy = bridge(style(
        "padding:10%;padding-left:4px;padding:invalid;margin:5%;margin-right:7px;margin:invalid;inset:1% 2% 3% 4%;right:8px;inset:invalid",
    ));

    assert_overridden_padding(&taffy);
    assert_overridden_margin(&taffy);
    assert_overridden_inset(&taffy);
}

#[test]
fn bridge_does_not_inherit_box_percentage_overrides() {
    let child = CssStyle::from_attributes(&[], &style("padding:10%;margin:5%;inset:4%"));
    let taffy = bridge(child);

    assert_eq!(
        taffy.padding.left.expand(),
        ExpandedLengthPercentage::Length(0.0)
    );
    assert_eq!(
        taffy.margin.left.expand(),
        ExpandedLengthPercentageAuto::Length(0.0)
    );
    assert_eq!(
        taffy.inset.left.expand(),
        ExpandedLengthPercentageAuto::Auto
    );
}

#[test]
fn bridge_preserves_block_percentage_sizes() {
    let taffy = bridge(style("height:50%;min-height:25%;max-height:75%"));

    assert_eq!(taffy.size.height.expand(), ExpandedDimension::Percent(0.5));
    assert_eq!(
        taffy.min_size.height.expand(),
        ExpandedLengthPercentageAuto::Percent(0.25)
    );
    assert_eq!(
        taffy.max_size.height.expand(),
        ExpandedLengthPercentageAuto::Percent(0.75)
    );
}

#[test]
fn bridge_preserves_px_block_min_and_max_sizes() {
    let taffy = bridge(style("min-height:24px;max-height:80px"));

    assert_eq!(
        taffy.min_size.height.expand(),
        ExpandedLengthPercentageAuto::Length(24.0)
    );
    assert_eq!(
        taffy.max_size.height.expand(),
        ExpandedLengthPercentageAuto::Length(80.0)
    );
}

#[test]
fn taffy_bridge_preserves_positions_and_explicit_lengths() {
    assert_eq!(position(CssPosition::Relative), Position::Relative);
    assert_eq!(position(CssPosition::Sticky), Position::Sticky);
    assert_eq!(dimension(None, true), Dimension::min_content());
    assert_eq!(
        block_dimension(Some(CssLength::Px(12.0)), None),
        Dimension::length(12.0)
    );
    assert_eq!(
        block_length_percentage_auto(Some(CssLength::Px(12.0)), None),
        LengthPercentageAuto::length(12.0)
    );
    assert_eq!(
        margin(Some(CssTaffyLengthAuto::Auto), 5.0, false),
        LengthPercentageAuto::auto()
    );
    assert_eq!(
        padding(Some(CssLength::Px(7.0)), 5.0),
        LengthPercentage::length(7.0)
    );
}
