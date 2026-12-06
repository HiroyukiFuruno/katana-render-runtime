use super::{Path, violations};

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
