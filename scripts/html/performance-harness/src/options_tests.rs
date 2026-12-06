#![cfg(test)]

use super::{parse_options, required_number, worker_sample};
use super::{LegacyOperationPlan, OperationPlan};
use serde_json::json;
use std::{ffi::OsString, fs, iter, path::PathBuf};

fn parse_catalog_plan(
    plan: serde_json::Value,
    trailing: bool,
) -> Result<super::Options, Box<dyn std::error::Error>> {
    let directory = tempfile::tempdir()?;
    let plan_path = directory.path().join("plan.json");
    fs::write(&plan_path, serde_json::to_vec(&plan)?)?;
    let mut args = vec![
        OsString::from("input.html"),
        OsString::from("result.json"),
        plan_path.into_os_string(),
        OsString::from("1280"),
        OsString::from("900"),
        OsString::from("1"),
    ];
    if trailing {
        args.push(OsString::from("unexpected"));
    }
    parse_options(args.into_iter())
}

fn legacy_plan() -> OperationPlan {
    OperationPlan::Legacy(LegacyOperationPlan {
        fixture_sha256: "legacy".into(),
        operation: "click".into(),
        x: 1.0,
        y: 2.0,
        expected_dom_state_path: PathBuf::from("state.json"),
        expected_dom_state_sha256: "state".into(),
    })
}

fn catalog_model() -> Result<OperationPlan, Box<dyn std::error::Error>> {
    Ok(OperationPlan::Catalog(serde_json::from_value(
        crate::test_support::TestSupport::catalog_test_plan(),
    )?))
}

#[test]
fn operation_plan_accessors_preserve_legacy_and_catalog_contracts(
) -> Result<(), Box<dyn std::error::Error>> {
    let legacy = legacy_plan();
    let catalog = catalog_model()?;
    assert_eq!(legacy.fixture_sha256(), "legacy");
    assert_eq!(legacy.operation(), "click");
    assert_eq!(legacy.expected_dom_state_sha256(), "state");
    assert_eq!(catalog.fixture_sha256(), "a".repeat(64));
    assert_eq!(catalog.operation(), "script-await-timer-microtask");
    assert_eq!(catalog.expected_dom_state_sha256(), "");
    Ok(())
}

#[test]
fn parse_options_accepts_catalog_and_rejects_bounded_drift(
) -> Result<(), Box<dyn std::error::Error>> {
    let parsed = parse_catalog_plan(crate::test_support::TestSupport::catalog_test_plan(), false)?;
    assert_eq!(
        parsed.operation_plan.operation(),
        "script-await-timer-microtask"
    );
    let trailing = parse_error(crate::test_support::TestSupport::catalog_test_plan(), true)?;
    assert_eq!(trailing, "unexpected trailing argument");
    for (label, field, value) in [
        ("profile", "profile", json!("wrong-profile")),
        ("identity", "conditionId", json!("")),
        (
            "viewport",
            "viewport",
            json!({"width": 640, "height": 900, "scale": 1.0}),
        ),
    ] {
        assert_catalog_drift_rejected(label, field, value)?;
    }
    Ok(())
}

fn assert_catalog_drift_rejected(
    label: &str,
    field: &str,
    value: serde_json::Value,
) -> Result<(), Box<dyn std::error::Error>> {
    let mut plan = crate::test_support::TestSupport::catalog_test_plan();
    plan[field] = value;
    let error = parse_error(plan, false)?;
    assert_eq!(
        error, "catalog operation plan does not match the worker viewport",
        "{label}"
    );
    Ok(())
}

fn parse_error(
    plan: serde_json::Value,
    trailing: bool,
) -> Result<String, Box<dyn std::error::Error>> {
    match parse_catalog_plan(plan, trailing) {
        Ok(_) => Err("invalid catalog plan was accepted".into()),
        Err(error) => Ok(error.to_string()),
    }
}

#[test]
fn parse_options_accepts_catalog_plan_with_matching_viewport(
) -> Result<(), Box<dyn std::error::Error>> {
    let parsed = parse_catalog_plan(crate::test_support::TestSupport::catalog_test_plan(), false)?;
    let OperationPlan::Catalog(plan) = parsed.operation_plan else {
        return Err("catalog operation was decoded as legacy".into());
    };
    assert_eq!(plan.condition_id, "async/expected-state/1280x900@1");
    assert_eq!(plan.operation_kind, "script-await-timer-microtask");
    assert_eq!(
        (plan.viewport.width, plan.viewport.height),
        (parsed.width, parsed.height)
    );
    assert_eq!(plan.viewport.scale, parsed.scale);
    assert_eq!(parsed.input, PathBuf::from("input.html"));
    assert_eq!(parsed.output, PathBuf::from("result.json"));
    Ok(())
}

#[test]
fn parse_options_accepts_legacy_plan_without_catalog_viewport(
) -> Result<(), Box<dyn std::error::Error>> {
    let plan = json!({
        "fixture_sha256": "legacy",
        "operation": "click",
        "x": 1.0,
        "y": 2.0,
        "expected_dom_state_path": "state.json",
        "expected_dom_state_sha256": "state"
    });
    let parsed = parse_catalog_plan(plan, false)?;
    let OperationPlan::Legacy(plan) = parsed.operation_plan else {
        return Err("legacy operation was decoded as catalog".into());
    };
    assert_eq!(plan.operation, "click");
    assert_eq!(plan.expected_dom_state_path, PathBuf::from("state.json"));
    assert_eq!(plan.expected_dom_state_sha256, "state");
    assert_eq!((plan.x, plan.y), (1.0, 2.0));
    Ok(())
}

#[test]
fn parse_options_rejects_missing_required_paths() -> Result<(), Box<dyn std::error::Error>> {
    for (arguments, expected) in [
        (vec![], "input HTML is required"),
        (vec!["input.html"], "output JSON is required"),
        (
            vec!["input.html", "output.json"],
            "operation plan is required",
        ),
    ] {
        let error = parse_options(arguments.into_iter().map(OsString::from))
            .err()
            .ok_or("missing path was accepted")?;
        assert_eq!(error.to_string(), expected);
    }
    Ok(())
}

fn arguments_with_plan(plan: &std::path::Path, width: &str) -> impl Iterator<Item = OsString> {
    vec![
        OsString::from("input.html"),
        OsString::from("output.json"),
        plan.as_os_str().to_owned(),
        OsString::from(width),
        OsString::from("900"),
        OsString::from("1"),
    ]
    .into_iter()
}

#[test]
fn parse_options_rejects_invalid_viewport_before_reading_missing_plan(
) -> Result<(), Box<dyn std::error::Error>> {
    let directory = tempfile::tempdir()?;
    let missing_plan = directory.path().join("missing-plan.json");
    let viewport_error = parse_options(arguments_with_plan(&missing_plan, "0"))
        .err()
        .ok_or("zero-width viewport was accepted")?;
    assert_eq!(
        viewport_error.to_string(),
        "browser viewport dimensions must be non-zero"
    );
    let plan_error = parse_options(arguments_with_plan(&missing_plan, "1280"))
        .err()
        .ok_or("missing plan was accepted")?;
    assert_eq!(
        plan_error
            .downcast_ref::<std::io::Error>()
            .map(|error| error.kind()),
        Some(std::io::ErrorKind::NotFound)
    );
    Ok(())
}

#[test]
fn parse_options_rejects_malformed_plan_json() -> Result<(), Box<dyn std::error::Error>> {
    let directory = tempfile::tempdir()?;
    let malformed = directory.path().join("malformed-plan.json");
    fs::write(&malformed, b"{not-json")?;
    let error = parse_options(arguments_with_plan(&malformed, "1280"))
        .err()
        .ok_or("malformed plan was accepted")?;
    assert!(error.downcast_ref::<serde_json::Error>().is_some());
    Ok(())
}

#[test]
fn normal_invocation_preserves_first_input_argument() -> Result<(), Box<dyn std::error::Error>> {
    let input = OsString::from("fixture.html");
    let mut args = vec![
        input.clone(),
        OsString::from("result.json"),
        OsString::from("plan.json"),
    ]
    .into_iter()
    .peekable();
    assert_eq!(worker_sample(&mut args)?, None);
    assert_eq!(args.next(), Some(input));
    Ok(())
}

#[test]
fn worker_invocation_consumes_only_marker_and_sample() -> Result<(), Box<dyn std::error::Error>> {
    let mut args = vec![
        OsString::from("--worker"),
        OsString::from("4"),
        OsString::from("fixture.html"),
    ]
    .into_iter()
    .peekable();
    assert_eq!(worker_sample(&mut args)?, Some(4));
    assert_eq!(args.next(), Some(OsString::from("fixture.html")));
    Ok(())
}

#[test]
fn worker_marker_requires_a_sample() {
    let mut args = vec![OsString::from("--worker")].into_iter().peekable();
    assert!(worker_sample(&mut args).is_err());
}

#[test]
fn worker_sample_rejects_a_non_numeric_sample() {
    let mut args = vec![OsString::from("--worker"), OsString::from("four")]
        .into_iter()
        .peekable();
    assert!(worker_sample(&mut args).is_err());
}

#[test]
fn required_number_rejects_missing_and_invalid_u32_values() -> Result<(), Box<dyn std::error::Error>>
{
    let mut missing = iter::empty::<OsString>();
    let missing_error = required_number::<u32>(&mut missing, "viewport width is required")
        .err()
        .ok_or("missing u32 value must be rejected")?;
    assert_eq!(missing_error.to_string(), "viewport width is required");

    let mut invalid = iter::once(OsString::from("not-a-number"));
    let invalid_error = required_number::<u32>(&mut invalid, "viewport width is required")
        .err()
        .ok_or("invalid u32 value must be rejected")?;
    assert!(invalid_error
        .downcast_ref::<std::num::ParseIntError>()
        .is_some());
    Ok(())
}

#[test]
fn required_number_rejects_missing_and_invalid_f32_values() -> Result<(), Box<dyn std::error::Error>>
{
    let mut missing = iter::empty::<OsString>();
    let missing_error = required_number::<f32>(&mut missing, "viewport scale is required")
        .err()
        .ok_or("missing f32 value must be rejected")?;
    assert_eq!(missing_error.to_string(), "viewport scale is required");

    let mut invalid = iter::once(OsString::from("not-a-number"));
    let invalid_error = required_number::<f32>(&mut invalid, "viewport scale is required")
        .err()
        .ok_or("invalid f32 value must be rejected")?;
    assert!(invalid_error
        .downcast_ref::<std::num::ParseFloatError>()
        .is_some());
    Ok(())
}
