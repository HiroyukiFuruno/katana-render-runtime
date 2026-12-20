use super::snapshot_checker::{
    historical_release_target_check, historical_release_target_checker,
    parse_release_validation_snapshot, release_target_check,
    verify_release_validation_snapshot_commit,
};
use super::workspace_root;
use std::path::Path;
use std::process::Command;

const PUBLISHED_V0422_RELEASE_HEAD: &str = "185d056de67282a4056729296e57c164a6a343d6";
const PUBLISHED_V0424_RELEASE_HEAD: &str = "8869e4d4b194368ff1224fb70874f577fc455e0d";
const PUBLISHED_V0422_LEGACY_PIN: &str = "1bc497bdfd3b8c4318e9ee1609d147b6925b43e5";
const PUBLISHED_V0422_MANIFEST: &str =
    "1ddeddc37c0735a7278755f26f8985aee9176fc978b437766d57be7d0e342d9e";

#[test]
fn release_target_check_requires_v0_4_25_intent() -> Result<(), Box<dyn std::error::Error>> {
    let root = workspace_root()?;
    assert_release_target_check(root, "0.4.25", "0.4.24", "missing-release-head", false)?;
    assert_release_target_check(root, "0.4.24", "0.4.24", "HEAD", false)?;
    assert_release_target_check(root, "0.4.25", "0.4.23", "HEAD", false)?;
    assert_release_target_check(
        root,
        "0.4.25",
        "0.4.24",
        PUBLISHED_V0424_RELEASE_HEAD,
        false,
    )?;
    for version in [
        "0.3.9", "0.4.0", "0.4.1", "0.4.2", "0.4.3", "0.4.4", "0.4.5", "0.4.6", "0.4.7", "0.4.8",
        "0.4.9", "0.4.10", "0.4.11", "0.4.12", "0.4.13", "0.4.14", "0.4.15", "0.4.16", "0.4.17",
        "0.4.18", "0.4.19", "0.4.20", "0.4.21", "0.4.22", "0.4.23", "0.5.0", "1.0.0", "2.0.0",
    ] {
        assert_release_target_check(root, version, "0.4.24", "HEAD", false)?;
    }
    Ok(())
}

#[test]
fn v0_4_24_validation_snapshot_passes_the_release_contract()
-> Result<(), Box<dyn std::error::Error>> {
    let root = workspace_root()?;
    let checker = historical_release_target_checker(root, PUBLISHED_V0424_RELEASE_HEAD)?;
    let snapshot = parse_release_validation_snapshot(&checker)?;
    verify_release_validation_snapshot_commit(root, snapshot)?;
    assert!(historical_release_target_check(
        root, &checker, "0.4.24", "0.4.23", snapshot
    )?);
    assert!(historical_release_target_check(
        root, &checker, "0.4.24", "0.4.24", snapshot
    )?);
    Ok(())
}

#[test]
fn published_v0_4_22_checker_keeps_its_historical_contract()
-> Result<(), Box<dyn std::error::Error>> {
    let root = workspace_root()?;
    let checker = historical_release_target_checker(root, PUBLISHED_V0422_RELEASE_HEAD)?;
    assert_historical_v0422_versions(root, &checker)?;
    assert_historical_v0422_pin(root, &checker)?;
    assert_historical_v0422_manifest(root, &checker)?;
    Ok(())
}

fn assert_historical_v0422_versions(
    root: &Path,
    checker: &str,
) -> Result<(), Box<dyn std::error::Error>> {
    for (target, latest, expected) in [
        ("0.4.22", "0.4.21", true),
        ("0.4.22", "0.4.22", true),
        ("0.4.23", "0.4.22", false),
        ("0.4.22", "0.4.20", false),
        ("0.5.0", "0.4.21", false),
    ] {
        assert_eq!(
            historical_release_target_check(
                root,
                checker,
                target,
                latest,
                PUBLISHED_V0422_RELEASE_HEAD,
            )?,
            expected,
            "target={target}, latest={latest}"
        );
    }
    Ok(())
}

fn assert_historical_v0422_pin(
    root: &Path,
    checker: &str,
) -> Result<(), Box<dyn std::error::Error>> {
    let parent = Command::new("git")
        .args(["rev-parse", &format!("{PUBLISHED_V0422_LEGACY_PIN}^")])
        .current_dir(root)
        .output()?;
    if !parent.status.success() {
        return Err("historical release pin parent is unavailable".into());
    }
    let parent = String::from_utf8(parent.stdout)?;
    assert!(!historical_release_target_check(
        root,
        checker,
        "0.4.22",
        "0.4.21",
        parent.trim(),
    )?);
    Ok(())
}

fn assert_historical_v0422_manifest(
    root: &Path,
    checker: &str,
) -> Result<(), Box<dyn std::error::Error>> {
    let printed_manifest = Command::new("python3")
        .arg("-c")
        .arg(checker)
        .args([
            "--target-version",
            "v0.4.22",
            "--head-ref",
            PUBLISHED_V0422_RELEASE_HEAD,
            "--print-release-manifest",
        ])
        .current_dir(root)
        .output()?;
    if !printed_manifest.status.success() {
        return Err("historical release manifest command failed".into());
    }
    assert_eq!(
        String::from_utf8(printed_manifest.stdout)?.trim(),
        PUBLISHED_V0422_MANIFEST
    );
    Ok(())
}

fn assert_release_target_check(
    root: &Path,
    target: &str,
    latest: &str,
    head_ref: &str,
    expected: bool,
) -> Result<(), Box<dyn std::error::Error>> {
    assert_eq!(
        release_target_check(root, target, latest, head_ref)?,
        expected,
        "target={target}, latest={latest}, head={head_ref}"
    );
    Ok(())
}
