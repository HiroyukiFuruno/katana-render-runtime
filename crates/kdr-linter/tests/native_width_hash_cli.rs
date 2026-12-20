use inputs::INPUTS;
use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;

#[path = "support/native_width_hash_inputs.rs"]
mod inputs;
#[path = "support/pre_split_fixture.rs"]
mod pre_split_fixture;
#[path = "support/native_width_hash_shape_mutations.rs"]
mod shape_mutations;

fn copy_inputs(root: &Path) -> Result<(), Box<dyn std::error::Error>> {
    let repository = pre_split_fixture::root()?;
    for input in INPUTS {
        let target = root.join(input);
        fs::create_dir_all(target.parent().ok_or("missing parent")?)?;
        fs::copy(repository.join(input), target)?;
    }
    Ok(())
}

fn execute(root: &Path) -> Result<std::process::Output, std::io::Error> {
    Command::new(env!("CARGO_BIN_EXE_mathjax_consumer_facts"))
        .arg("--native-width-hash")
        .arg(root)
        .output()
}

fn rejected_diagnostic(root: &Path) -> Result<String, Box<dyn std::error::Error>> {
    let output = execute(root)?;
    assert_eq!(output.status.code(), Some(1));
    assert!(output.stdout.is_empty());
    Ok(String::from_utf8(output.stderr)?.trim().to_owned())
}

#[test]
fn native_width_cli_rejects_non_utf8_source_without_report()
-> Result<(), Box<dyn std::error::Error>> {
    let fixture = tempfile::tempdir()?;
    copy_inputs(fixture.path())?;
    assert!(execute(fixture.path())?.status.success());
    fs::write(fixture.path().join(INPUTS[1]), [0xff])?;
    assert_eq!(
        rejected_diagnostic(fixture.path())?,
        format!("invalid-utf8:{}", INPUTS[1])
    );
    Ok(())
}

#[test]
fn native_width_cli_rejects_missing_source_and_invalid_rust_without_report()
-> Result<(), Box<dyn std::error::Error>> {
    let fixture = tempfile::tempdir()?;
    copy_inputs(fixture.path())?;
    assert!(execute(fixture.path())?.status.success());
    let source = fixture.path().join(INPUTS[1]);
    fs::write(&source, "fn incomplete(")?;
    let syntax = rejected_diagnostic(fixture.path())?;
    assert!(
        syntax.starts_with(&format!("parse-source:{}:", INPUTS[1])),
        "{syntax}"
    );
    fs::remove_file(source)?;
    let missing = rejected_diagnostic(fixture.path())?;
    assert!(
        missing.starts_with(&format!("missing-source:{}:", INPUTS[1])),
        "{missing}"
    );
    Ok(())
}

#[test]
fn native_width_cli_rejects_a_nonexistent_root_without_report()
-> Result<(), Box<dyn std::error::Error>> {
    let fixture = tempfile::tempdir()?;
    let error = rejected_diagnostic(&fixture.path().join("nonexistent"))?;
    assert!(error.starts_with("invalid-root:"), "{error}");
    Ok(())
}

#[test]
fn native_width_cli_rejects_changed_format_contracts_without_report()
-> Result<(), Box<dyn std::error::Error>> {
    let fixture = tempfile::tempdir()?;
    copy_inputs(fixture.path())?;
    let accepted = execute(fixture.path())?;
    assert!(accepted.status.success());
    let report: serde_json::Value = serde_json::from_slice(&accepted.stdout)?;
    assert_eq!(report["status"], "verified");
    for &(input, before, after, expected) in
        inputs::MUTATIONS.iter().chain(shape_mutations::MUTATIONS)
    {
        reject_mutation(
            fixture.path().join(input),
            fixture.path(),
            before,
            after,
            expected,
        )?;
    }
    Ok(())
}

fn reject_mutation(
    path: PathBuf,
    root: &Path,
    before: &str,
    after: &str,
    expected: &str,
) -> Result<(), Box<dyn std::error::Error>> {
    let original = fs::read_to_string(&path)?;
    assert_eq!(original.matches(before).count(), 1);
    fs::write(&path, original.replacen(before, after, 1))?;
    assert_eq!(rejected_diagnostic(root)?, expected);
    fs::write(path, original)?;
    Ok(())
}
