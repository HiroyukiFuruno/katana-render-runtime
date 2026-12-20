use std::path::{Path, PathBuf};
use std::process::Command;

pub(crate) fn directory(selector: &str) -> Result<PathBuf, Box<dyn std::error::Error>> {
    let root = Path::new(env!("CARGO_MANIFEST_DIR"))
        .ancestors()
        .nth(2)
        .ok_or("missing workspace root")?;
    let output = Command::new("python3")
        .args(["-B", "scripts/release/module_packages.py", selector])
        .current_dir(root)
        .output()?;
    if !output.status.success() {
        return Err(String::from_utf8(output.stderr)?.into());
    }
    let directory = PathBuf::from(String::from_utf8(output.stdout)?.trim());
    if !directory.is_absolute() || !directory.is_dir() {
        return Err(format!("invalid registry path for {selector}").into());
    }
    Ok(directory)
}
