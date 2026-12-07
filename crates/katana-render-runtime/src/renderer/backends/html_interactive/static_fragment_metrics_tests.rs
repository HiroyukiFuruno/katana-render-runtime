use super::{ExactTextExtents, TextExtents, baseline_pair, render, required_f32};

#[test]
fn wrapped_single_inline_span_centers_each_line() -> Result<(), Box<dyn std::error::Error>> {
    let svg = render(
        r#"<!doctype html><body style="margin:0;background:transparent"><div style="width:88px;text-align:center;font-size:12px;font-family:Arial;line-height:1.2"><p style="margin:0"><span>Victor jagt zwölf Boxkämpfer quer über den großen Sylter Deich</span></p></div></body>"#,
    )?;
    let document = roxmltree::Document::parse(&svg)?;
    let lines = text_extents(&document)?;
    assert!(lines.len() > 2);
    assert!(
        lines
            .iter()
            .all(|(x, width)| (x + width / 2.0 - 44.0).abs() < 0.1),
        "{lines:?}"
    );
    Ok(())
}

#[test]
fn centered_unwrapped_mixed_inline_run_keeps_one_group() -> Result<(), Box<dyn std::error::Error>> {
    let svg = render(
        r#"<!doctype html><body style="margin:0;background:transparent"><div style="width:200px;text-align:center;font-size:12px;font-family:Arial;white-space:nowrap"><span>plain</span><strong>bold</strong></div></body>"#,
    )?;
    let document = roxmltree::Document::parse(&svg)?;
    let lines = text_extents(&document)?;
    let [(first, width), (second, next_width)] =
        exact_runs::<2>(&lines, "expected two inline runs")?;
    assert!((first + width - second).abs() < 0.1, "{lines:?}");
    assert!(
        (first + (width + next_width) / 2.0 - 100.0).abs() < 0.1,
        "{lines:?}"
    );
    Ok(())
}

#[test]
fn nested_inline_run_advances_following_text() -> Result<(), Box<dyn std::error::Error>> {
    let svg = render(
        r#"<!doctype html><body style="margin:0;background:transparent"><div style="width:560px;font-size:30px;font-family:Lato;white-space:nowrap"><span>FORCES THAT <span style="color:#bd6300">PROMOTE</span> CHANGE</span></div></body>"#,
    )?;
    let document = roxmltree::Document::parse(&svg)?;
    let lines = text_extents(&document)?;
    let [(first, first_width), (second, second_width), _] =
        exact_runs::<3>(&lines, "expected three nested inline text runs")?;
    assert!((first + first_width - second).abs() < 0.1, "{lines:?}");
    assert!(
        (second + second_width - lines[2].0).abs() < 0.1,
        "{lines:?}"
    );
    Ok(())
}

#[test]
fn nested_inline_break_preserves_right_aligned_first_line() -> Result<(), Box<dyn std::error::Error>>
{
    let svg = render(
        r#"<!doctype html><body style="margin:0;background:transparent"><div style="width:249px;text-align:right;font:12px Helvetica"><span><span><b>First line</b><br></span><span>Longer second line</span></span></div></body>"#,
    )?;
    let document = roxmltree::Document::parse(&svg)?;
    let extents = text_extents(&document)?;
    let [(x, width), _] = exact_runs::<2>(&extents, "expected two independently aligned lines")?;
    assert!((x + width - 249.0).abs() < 0.5, "{extents:?}");
    Ok(())
}

#[test]
fn narrow_flex_label_keeps_non_wrapping_text_right_aligned()
-> Result<(), Box<dyn std::error::Error>> {
    let svg = render(
        r#"<!doctype html><body style="margin:0;background:transparent"><div style="margin-left:89px;width:1px;display:flex;justify-content:unsafe flex-end"><div style="font-size:0;text-align:right"><span style="font-size:12px;white-space:nowrap">Cloud service</span></div></div></body>"#,
    )?;
    let document = roxmltree::Document::parse(&svg)?;
    let extents = text_extents(&document)?;
    let [(x, width)] = exact_runs::<1>(&extents, "expected one unwrapped text run")?;
    assert!(x < 89.0, "{extents:?}");
    assert!((x + width - 90.0).abs() < 1.0, "{extents:?}");
    Ok(())
}

fn text_extents(
    document: &roxmltree::Document<'_>,
) -> Result<TextExtents, Box<dyn std::error::Error>> {
    document
        .descendants()
        .filter(|node| node.has_tag_name("text"))
        .map(|node| {
            Ok((
                required_f32(node, "x", "missing x")?,
                required_f32(node, "textLength", "missing textLength")?,
            ))
        })
        .collect()
}

fn exact_runs<const N: usize>(
    runs: &[(f32, f32)],
    error: &'static str,
) -> Result<ExactTextExtents<N>, Box<dyn std::error::Error>> {
    runs.try_into().map_err(|_| error.into())
}

#[test]
fn numeric_attributes_preserve_missing_and_invalid_errors() -> Result<(), Box<dyn std::error::Error>>
{
    let document = roxmltree::Document::parse(r#"<svg><text x="12" y="bad"/></svg>"#)?;
    let node = document
        .descendants()
        .find(|node| node.has_tag_name("text"))
        .ok_or("missing text")?;
    assert_eq!(required_f32(node, "x", "missing x")?, 12.0);
    assert_eq!(
        required_f32(node, "width", "width missing")
            .err()
            .ok_or("accepted missing width")?
            .to_string(),
        "width missing"
    );
    let error = required_f32(node, "y", "missing y")
        .err()
        .ok_or("accepted invalid y")?;
    assert!(error.downcast_ref::<std::num::ParseFloatError>().is_some());
    Ok(())
}

#[test]
fn exact_runs_reject_missing_and_extra_extents() -> Result<(), Box<dyn std::error::Error>> {
    let runs = [(1.0, 2.0), (3.0, 4.0)];
    assert_eq!(exact_runs::<2>(&runs, "expected two")?, runs);
    for invalid in [&runs[..1], &[(1.0, 2.0), (3.0, 4.0), (5.0, 6.0)][..]] {
        assert_eq!(
            exact_runs::<2>(invalid, "expected two")
                .err()
                .ok_or("accepted wrong count")?
                .to_string(),
            "expected two"
        );
    }
    Ok(())
}

#[test]
fn exact_run_errors_preserve_each_requested_count() {
    let runs = [(1.0, 2.0), (3.0, 4.0)];
    assert_eq!(
        exact_runs::<1>(&runs, "expected one")
            .err()
            .map(|error| error.to_string()),
        Some("expected one".to_string())
    );
    assert_eq!(
        exact_runs::<3>(&runs, "expected three")
            .err()
            .map(|error| error.to_string()),
        Some("expected three".to_string())
    );
}

#[test]
fn baseline_pair_rejects_missing_or_invalid_positions() -> Result<(), Box<dyn std::error::Error>> {
    let valid = roxmltree::Document::parse(
        r#"<svg><text y="2">first</text><text y="5">second</text></svg>"#,
    )?;
    assert_eq!(baseline_pair(&valid)?, [2.0, 5.0]);
    for markup in [
        r#"<svg><text y="2">first</text></svg>"#,
        r#"<svg><text y="bad">first</text><text y="5">second</text></svg>"#,
    ] {
        let invalid = roxmltree::Document::parse(markup)?;
        assert_eq!(
            baseline_pair(&invalid),
            Err("missing text baselines".to_string())
        );
    }
    Ok(())
}
