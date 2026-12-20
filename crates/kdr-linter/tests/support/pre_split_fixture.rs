use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;
use tempfile::TempDir;

const BASE: &str = "805d199265c015b515af11f3e5db640a59203d04";
const INPUTS: &[&str] = &[
    "crates/katana-render-runtime/src/lib.rs",
    "crates/katana-render-runtime/src/resource_bytes.rs",
    "crates/katana-render-runtime/src/v8_script.rs",
    "crates/katana-render-runtime/src/renderer/runtime_path.rs",
    "crates/katana-render-runtime/src/renderer/backends/mathjax.rs",
    "crates/katana-render-runtime/src/renderer/backends/mermaid.rs",
    "crates/katana-render-runtime/src/markdown/diagram_js_runtime.rs",
    "crates/katana-render-runtime/src/markdown/runtime_assets.rs",
    "crates/katana-render-runtime/src/markdown/runtime_resource_loader.rs",
    "crates/katana-render-runtime/src/markdown/mathjax_renderer",
    "crates/katana-render-runtime/src/markdown/mermaid_renderer",
    "crates/katana-render-runtime/src/markdown/diagram_runtime/generated/mathjax-runtime.min.js",
    "crates/katana-render-runtime/src/markdown/diagram_runtime/source/mathjax/runtime_definition.ts",
    "scripts/runtime-bundles/runtime-bundle-definitions.ts",
];

thread_local! {
    static FIXTURE: Result<TempDir, String> = prepare().map_err(|error| error.to_string());
}

pub fn root() -> Result<PathBuf, String> {
    FIXTURE.with(|entry| {
        entry
            .as_ref()
            .map_err(Clone::clone)?
            .path()
            .canonicalize()
            .map_err(|error| error.to_string())
    })
}

fn prepare() -> Result<TempDir, Box<dyn std::error::Error>> {
    let root = Path::new(env!("CARGO_MANIFEST_DIR"))
        .parent()
        .and_then(Path::parent)
        .ok_or("workspace root")?;
    let dir = tempfile::tempdir()?;
    let tar = dir.path().join("fixture.tar");
    let archive = Command::new("git")
        .current_dir(root)
        .args(["--no-replace-objects", "archive", "--format=tar", "-o"])
        .arg(&tar)
        .args([BASE, "--"])
        .args(INPUTS)
        .output()?;
    if !archive.status.success() {
        return Err(String::from_utf8_lossy(&archive.stderr).into_owned().into());
    }
    let extract = Command::new("tar")
        .current_dir(dir.path())
        .arg("-xf")
        .arg(&tar)
        .output()?;
    if !extract.status.success() {
        return Err(String::from_utf8_lossy(&extract.stderr).into_owned().into());
    }
    fs::remove_file(tar)?;
    copy_parser_inputs(root, dir.path())?;
    Ok(dir)
}

fn copy_parser_inputs(root: &Path, target: &Path) -> std::io::Result<()> {
    fs::create_dir_all(target.join("crates/kdr-linter"))?;
    for input in ["Cargo.toml", "Cargo.lock", "crates/kdr-linter/Cargo.toml"] {
        fs::copy(root.join(input), target.join(input))?;
    }
    Ok(())
}
