use crate::diagnostics::Violation;
use crate::workspace::WorkspaceModel;

use super::architecture::LIB_CRATE;

/* WHY: 書体選択のOS分岐はSVG側で検査し、KRRでは実装の再持ち込みを防ぐ。 */
pub(super) fn check(workspace: &WorkspaceModel) -> Vec<Violation> {
    let root = workspace.root().join(LIB_CRATE).join("src");
    workspace
        .rust_files()
        .iter()
        .filter(|file| file.is_under(&root))
        .filter(|file| {
            file.path()
                .file_stem()
                .and_then(|name| name.to_str())
                .is_some_and(|name| name.starts_with("svg_rasterize_text_"))
        })
        .map(|file| {
            Violation::new(
                file.path().to_path_buf(),
                1,
                1,
                "font-platform-boundary",
                "Keep SVG text layout and font selection in katana-svg-engine.",
            )
        })
        .collect()
}

#[cfg(test)]
#[path = "font_platform_boundary_tests.rs"]
mod tests;
