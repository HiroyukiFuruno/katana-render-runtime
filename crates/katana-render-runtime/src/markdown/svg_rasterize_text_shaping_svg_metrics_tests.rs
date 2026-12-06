use super::layout_ascent::{chromium_legacy_ascent_adjustment, is_legacy_blink_family_name};
use super::{
    include_layout_ascent, translate_ink_bounds, union_ink_bounds, validated_svg_run_metrics,
};
use crate::markdown::svg_rasterize::text_shaping::SvgTextRunMetrics;
use crate::markdown::svg_rasterize::text_shaping::{
    html_font_db_for_measured_text, matching_font_face,
};

#[cfg(not(target_os = "macos"))]
use super::svg_dom_layout_ascent;

#[test]
fn fallback_ink_union_applies_each_run_advance_in_svg_coordinates() -> Result<(), String> {
    let first = Some([0.25, -8.0, 3.5, 2.0]);
    let second = translate_ink_bounds(Some([0.5, -7.0, 2.5, 3.0]), 3.5);
    let combined = union_ink_bounds(first, second).ok_or("two runs must have ink")?;
    assert_eq!(second, Some([4.0, -7.0, 6.0, 3.0]));
    assert_eq!(combined, [0.25, -8.0, 6.0, 3.0]);
    assert!(combined.iter().all(|value| value.is_finite()));
    assert!(combined[0] <= combined[2] && combined[1] <= combined[3]);
    Ok(())
}

#[test]
fn empty_run_ink_does_not_discard_the_advance_offset() {
    let offset = 4.0 + 2.0;
    let second = translate_ink_bounds(Some([0.0, -1.0, 1.0, 1.0]), offset);
    assert_eq!(second, Some([6.0, -1.0, 7.0, 1.0]));
}

#[test]
fn validated_metrics_accept_and_reject_optional_layout_ascent() {
    let metrics = SvgTextRunMetrics {
        advance: 5.0,
        ascent: 10.0,
        descent: 2.0,
        layout_ascent: None,
        ink_bounds: None,
    };
    assert!(validated_svg_run_metrics(metrics).is_some());
    assert!(
        validated_svg_run_metrics(SvgTextRunMetrics {
            layout_ascent: Some(10.0),
            ..metrics
        })
        .is_some()
    );
    assert!(
        validated_svg_run_metrics(SvgTextRunMetrics {
            layout_ascent: Some(f32::NAN),
            ..metrics
        })
        .is_none()
    );
}

#[test]
fn chromium_legacy_ascent_is_derived_from_rounded_font_metrics() {
    assert_eq!(chromium_legacy_ascent_adjustment(10.780273, 3.219727), 2.0);
    assert_eq!(chromium_legacy_ascent_adjustment(8.085205, 2.414795), 2.0);
    assert_eq!(chromium_legacy_ascent_adjustment(9.240234, 2.759766), 2.0);
    assert!(is_legacy_blink_family_name("Helvetica"));
    assert!(is_legacy_blink_family_name("Times"));
    assert!(is_legacy_blink_family_name("Courier"));
    assert!(!is_legacy_blink_family_name("Helvetica Neue"));
    assert!(!is_legacy_blink_family_name("Open Sans"));
}

#[cfg(target_os = "macos")]
#[test]
fn c4_legacy_platform_face_adds_layout_ascent_without_changing_natural_metrics()
-> Result<(), String> {
    for (text, size, weight) in [
        ("Single Page Application", 14.0, 700),
        ("Container: javascript and react", 10.5, 400),
    ] {
        let metrics = super::shaped_svg_text_metrics(text, "Helvetica", size, weight, false)
            .ok_or("installed Helvetica must shape C4 labels")?;
        let expected_layout_ascent = metrics.ascent.round()
            + chromium_legacy_ascent_adjustment(metrics.ascent, metrics.descent);
        assert_eq!(metrics.layout_ascent, Some(expected_layout_ascent));
        assert_eq!(metrics.ascent + metrics.descent, size);
        assert!(metrics.ink_bounds.is_some());
    }
    Ok(())
}

#[test]
fn mixed_svg_faces_keep_the_largest_layout_ascent() {
    let mut ascent = None;
    include_layout_ascent(&mut ascent, None);
    assert_eq!(ascent, None);
    include_layout_ascent(&mut ascent, Some(13.0));
    include_layout_ascent(&mut ascent, Some(30.0));
    include_layout_ascent(&mut ascent, None);
    assert_eq!(ascent, Some(30.0));
    include_layout_ascent(&mut ascent, Some(10.0));
    assert_eq!(ascent, Some(30.0));
}

#[test]
fn missing_svg_family_uses_generic_sans_only_after_requested_resolution() {
    let metrics = super::shaped_svg_text_metrics("DB3", "Missing SVG Family", 16.0, 400, false);
    assert!(metrics.is_some());
}

#[test]
fn empty_svg_font_family_uses_generic_sans_after_no_requested_face() {
    let database = html_font_db_for_measured_text("", "DB3", 400, false);
    assert!(matching_font_face(&database, "", 400, false).is_none());
    assert!(matching_font_face(&database, "sans-serif", 400, false).is_some());
    assert!(
        super::shaped_svg_text_metrics("DB3", "", 16.0, 400, false)
            .is_some_and(|metrics| metrics.advance > 0.0)
    );
}

#[test]
fn svg_metric_family_list_preserves_known_second_family() {
    let database =
        html_font_db_for_measured_text("Missing SVG Family, Noto Sans", "DB3", 400, false);
    let selected = matching_font_face(&database, "Missing SVG Family, Noto Sans", 400, false)
        .and_then(|id| database.face(id));
    assert!(selected.is_some_and(|face| {
        face.families
            .iter()
            .any(|(family, _)| family.eq_ignore_ascii_case("Noto Sans"))
    }));
}

#[cfg(target_os = "macos")]
#[test]
fn svg_metric_known_verdana_remains_the_requested_face() {
    let database = html_font_db_for_measured_text("Verdana", "DB3", 400, false);
    let selected =
        matching_font_face(&database, "Verdana", 400, false).and_then(|id| database.face(id));
    assert!(selected.is_some_and(|face| {
        face.families
            .iter()
            .any(|(family, _)| family.eq_ignore_ascii_case("Verdana"))
    }));
}

#[cfg(not(target_os = "macos"))]
#[test]
fn non_macos_svg_layout_ascent_keeps_existing_path() {
    assert_eq!(svg_dom_layout_ascent(None, 10.780273, 3.219727), None);
}

#[path = "svg_rasterize_text_shaping_svg_metrics_fallback_tests.rs"]
mod fallback_tests;
