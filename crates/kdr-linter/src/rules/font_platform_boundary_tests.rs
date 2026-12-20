use super::{Path, violations};

#[path = "../../tests/support/owner_package.rs"]
mod owner_package;

#[test]
fn ast_linter_checks_published_svg_font_sources() -> Result<(), Box<dyn std::error::Error>> {
    let markdown = owner_package::directory("svg-root")?.join("src/markdown");
    for name in super::SHARED_FONT_FILES {
        let path = markdown.join(name);
        let source = std::fs::read_to_string(&path)?;
        let syntax = syn::parse_file(&source)?;
        assert!(!syntax.items.is_empty(), "empty font module: {name}");
        let found = violations(&path, &syntax);
        assert!(found.is_empty(), "{name}: {found:?}");
    }
    Ok(())
}

#[test]
fn font_platform_boundary_checks_only_shared_font_sources() -> Result<(), Box<dyn std::error::Error>>
{
    let directory = tempfile::tempdir()?;
    let markdown = directory.path().join(super::LIB_CRATE).join("src/markdown");
    std::fs::create_dir_all(&markdown)?;
    let shared = markdown.join(super::SHARED_FONT_FILES[0]);
    let platform = markdown.join("platform_fonts.rs");
    let source = "#[cfg(target_os = \"macos\")] fn example() {}";
    std::fs::write(&shared, source)?;
    std::fs::write(platform, source)?;
    let workspace = super::WorkspaceModel::load(directory.path())?;
    let found = super::check(&workspace);
    assert_eq!(found.len(), 1);
    assert_eq!(found[0].file, shared);
    Ok(())
}

#[test]
fn ast_linter_font_platform_boundary_rejects_os_conditions() -> syn::Result<()> {
    let source = concat!(
        "#[cfg(all(test, target_os = \"linux\"))] fn first() {}\n",
        "#[cfg_attr(not(windows), inline)] fn second() {}\n",
        "fn third() { if cfg!(target_family = \"unix\") {} }\n",
        "#[cfg(test)] fn platform_independent_test() {}",
    );
    let syntax = syn::parse_file(source)?;
    let found = violations(Path::new("shared_fonts.rs"), &syntax);
    assert_eq!(
        found
            .iter()
            .map(|diagnostic| diagnostic.line)
            .collect::<Vec<_>>(),
        [1, 2, 3]
    );
    Ok(())
}

#[test]
fn platform_condition_scanner_ignores_non_identifier_tokens() {
    let tokens = proc_macro2::TokenStream::from_iter([proc_macro2::TokenTree::Punct(
        proc_macro2::Punct::new('+', proc_macro2::Spacing::Alone),
    )]);
    assert!(!super::has_platform_condition(tokens));
}

#[test]
fn platform_condition_scanner_ignores_unrelated_identifiers_and_literals() {
    use proc_macro2::{Delimiter, Group, Ident, Literal, Span, TokenStream, TokenTree};
    let tokens = proc_macro2::TokenStream::from_iter([
        TokenTree::Ident(Ident::new("ordinary_identifier", Span::call_site())),
        TokenTree::Group(Group::new(
            Delimiter::Parenthesis,
            TokenStream::from_iter([TokenTree::Literal(Literal::string("target_os"))]),
        )),
    ]);
    assert!(!super::has_platform_condition(tokens));
}
