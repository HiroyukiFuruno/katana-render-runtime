use std::path::Path;
use std::process::Command;

pub(super) fn release_target_check(
    root: &Path,
    target_version: &str,
    latest_version: &str,
    head_ref: &str,
) -> Result<bool, Box<dyn std::error::Error>> {
    let output = Command::new("python3")
        .args([
            "scripts/release/verify-release-target.py",
            "--target-version",
            target_version,
            "--latest-version",
            latest_version,
            "--head-ref",
            head_ref,
        ])
        .current_dir(root)
        .output()?;
    Ok(output.status.success())
}

pub(super) fn parse_release_validation_snapshot(
    contract: &str,
) -> Result<&str, Box<dyn std::error::Error>> {
    const DECLARATION: &str = "RELEASE_VALIDATION_SNAPSHOT = ";
    let declarations: Vec<_> = contract
        .lines()
        .filter(|line| {
            line.split_once('=')
                .is_some_and(|(name, _)| name.trim() == "RELEASE_VALIDATION_SNAPSHOT")
        })
        .collect();
    if declarations.len() != 1 {
        return Err("release validation snapshot declaration must occur exactly once".into());
    }
    let snapshot = declarations[0]
        .trim_start()
        .strip_prefix(DECLARATION)
        .and_then(|value| value.strip_prefix('"'))
        .and_then(|value| value.strip_suffix('"'))
        .ok_or("release validation snapshot declaration is malformed")?;
    if snapshot.len() != 40
        || !snapshot
            .bytes()
            .all(|byte| byte.is_ascii_hexdigit() && !byte.is_ascii_uppercase())
    {
        return Err("release validation snapshot must be a lowercase 40-digit SHA".into());
    }
    Ok(snapshot)
}

pub(super) fn verify_release_validation_snapshot_commit(
    root: &Path,
    snapshot: &str,
) -> Result<(), Box<dyn std::error::Error>> {
    let resolved = Command::new("git")
        .args(["rev-parse", "--verify", &format!("{snapshot}^{{commit}}")])
        .current_dir(root)
        .output()?;
    if !resolved.status.success() || String::from_utf8(resolved.stdout)?.trim() != snapshot {
        return Err("release validation snapshot does not resolve to that commit".into());
    }
    Ok(())
}

pub(super) fn historical_release_target_checker(
    root: &Path,
    commit: &str,
) -> Result<String, Box<dyn std::error::Error>> {
    let output = Command::new("git")
        .args([
            "show",
            &format!("{commit}:scripts/release/verify-release-target.py"),
        ])
        .current_dir(root)
        .output()?;
    if !output.status.success() {
        return Err(format!("published release checker is unavailable: {commit}").into());
    }
    Ok(String::from_utf8(output.stdout)?)
}

pub(super) fn historical_release_target_check(
    root: &Path,
    checker: &str,
    target: &str,
    latest: &str,
    head_ref: &str,
) -> Result<bool, Box<dyn std::error::Error>> {
    let output = Command::new("python3")
        .arg("-c")
        .arg(checker)
        .args([
            "--target-version",
            target,
            "--latest-version",
            latest,
            "--head-ref",
            head_ref,
        ])
        .current_dir(root)
        .output()?;
    Ok(output.status.success())
}
