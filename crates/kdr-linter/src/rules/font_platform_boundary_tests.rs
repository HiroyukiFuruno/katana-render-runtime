#[test]
fn ast_linter_rejects_reintroduced_svg_font_modules() -> Result<(), Box<dyn std::error::Error>> {
    let directory = tempfile::tempdir()?;
    let markdown = directory.path().join(super::LIB_CRATE).join("src/markdown");
    let nested = markdown.join("layout");
    std::fs::create_dir_all(&nested)?;
    let mut expected = vec![
        markdown.join("svg_rasterize_text_font_family.rs"),
        markdown.join("svg_rasterize_text_family_runs.rs"),
        markdown.join("svg_rasterize_text_shaping_font_runs.rs"),
        nested.join("svg_rasterize_text_family_selection.rs"),
    ];
    for path in &expected {
        std::fs::write(path, "fn select_font() {}")?;
    }
    std::fs::write(markdown.join("mod.rs"), "pub use katana_svg_engine::*;")?;
    let workspace = super::WorkspaceModel::load(directory.path())?;
    let mut found: Vec<_> = super::check(&workspace)
        .into_iter()
        .map(|v| v.file)
        .collect();
    expected.sort();
    found.sort();
    assert_eq!(found, expected);
    Ok(())
}
