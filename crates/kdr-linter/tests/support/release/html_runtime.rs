use super::workspace_root;
use std::path::Path;
use std::path::PathBuf;
use std::process::Command;

#[test]
fn interactive_runtime_has_no_external_browser_or_helper_path()
-> Result<(), Box<dyn std::error::Error>> {
    let root = workspace_root()?;
    let owner = html_package_root(root)?;
    for path in interactive_runtime_surfaces(root, &owner)? {
        assert_surface_has_no_external_browser_path(&path)?;
    }
    let session = std::fs::read_to_string(owner.join(HTML_BROWSER_SESSION_PATH))?;
    let static_renderer = std::fs::read_to_string(owner.join(STATIC_HTML_RENDERER_PATH))?;
    assert!(session.contains("HtmlInteractiveSession"));
    assert!(static_renderer.contains("HtmlRenderer"));
    Ok(())
}

fn html_package_root(root: &Path) -> Result<PathBuf, Box<dyn std::error::Error>> {
    let output = Command::new("python3")
        .args(["-B", "scripts/release/module_packages.py", "html-root"])
        .current_dir(root)
        .output()?;
    if !output.status.success() {
        return Err(String::from_utf8(output.stderr)?.into());
    }
    let directory = PathBuf::from(String::from_utf8(output.stdout)?.trim());
    if !directory.is_absolute() || !directory.is_dir() {
        return Err("HTML package path must be an absolute directory".into());
    }
    Ok(directory)
}

const HTML_BROWSER_SESSION_PATH: &str = "src/renderer/backends/html_browser/session.rs";
const STATIC_HTML_RENDERER_PATH: &str = "src/renderer/backends/html.rs";

fn interactive_runtime_surfaces(
    root: &Path,
    owner: &Path,
) -> Result<Vec<PathBuf>, Box<dyn std::error::Error>> {
    let mut surfaces = ["Cargo.toml", "crates/katana-render-runtime/Cargo.toml"]
        .map(|relative_path| root.join(relative_path))
        .to_vec();
    collect_production_rust_sources(
        &root.join("crates/katana-render-runtime/src"),
        &mut surfaces,
    )?;
    collect_html_sources(owner, &mut surfaces)?;
    surfaces.sort();
    surfaces.dedup();
    Ok(surfaces)
}

fn collect_html_sources(
    owner: &Path,
    surfaces: &mut Vec<PathBuf>,
) -> Result<(), Box<dyn std::error::Error>> {
    surfaces.extend(
        [
            "Cargo.toml",
            "src/lib.rs",
            "src/renderer/backends/html_css.rs",
            "src/renderer/backends/html_css_rule.rs",
            "src/renderer/backends/html_css_selector.rs",
            "src/renderer/backends/html_document.rs",
            "src/renderer/backends/html_dom_helpers.rs",
            "src/renderer/backends/html_browser/mod.rs",
            "src/renderer/backends/html_runtime.rs",
            HTML_BROWSER_SESSION_PATH,
        ]
        .map(|relative_path| owner.join(relative_path)),
    );

    for relative_directory in [
        "src/renderer/backends/html_browser",
        "src/renderer/backends/html_interactive",
        "src/renderer/backends/html_runtime",
        "src/renderer/backends/html_subresources",
    ] {
        collect_production_rust_sources(&owner.join(relative_directory), surfaces)?;
    }
    Ok(())
}

fn collect_production_rust_sources(
    directory: &Path,
    surfaces: &mut Vec<PathBuf>,
) -> Result<(), Box<dyn std::error::Error>> {
    for entry in std::fs::read_dir(directory)? {
        let path = entry?.path();
        if path.is_dir() {
            collect_production_rust_sources(&path, surfaces)?;
            continue;
        }
        let Some(file_name) = path.file_name().and_then(|name| name.to_str()) else {
            continue;
        };
        if path.extension().and_then(|extension| extension.to_str()) == Some("rs")
            && file_name != "tests.rs"
            && !file_name.ends_with("_tests.rs")
        {
            surfaces.push(path);
        }
    }
    Ok(())
}

fn assert_surface_has_no_external_browser_path(
    path: &Path,
) -> Result<(), Box<dyn std::error::Error>> {
    let surface = std::fs::read_to_string(path)?;
    for forbidden in forbidden_external_browser_surfaces() {
        assert!(
            !surface.contains(forbidden),
            "external browser surface must not re-enter KRR: {forbidden}"
        );
    }
    Ok(())
}

fn forbidden_external_browser_surfaces() -> [&'static str; 6] {
    [
        "headless_chrome",
        "html_chromium_engine",
        "HtmlBrowserProcess",
        "HtmlBrowserProcessConfig",
        "HtmlBrowserCommand",
        "HTML_BROWSER_PROTOCOL_VERSION",
    ]
}
