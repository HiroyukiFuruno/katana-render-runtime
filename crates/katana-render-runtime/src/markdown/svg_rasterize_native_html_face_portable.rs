use super::{ALIAS_PREFIX, REGISTRY};

pub(in crate::markdown::svg_rasterize) fn portable_font_family(
    value: &str,
) -> Result<Option<String>, String> {
    let name = value.trim_matches(['\'', '"']);
    if !name.starts_with(ALIAS_PREFIX) {
        return Ok(None);
    }
    REGISTRY.with(|registry| {
        registry
            .borrow()
            .as_ref()
            .and_then(|faces| {
                faces
                    .iter()
                    .find(|entry| entry.alias == name)?
                    .face
                    .families
                    .first()
                    .map(|(family, _)| family.clone())
            })
            .map(Some)
            .ok_or_else(|| format!("unregistered native SVG font alias: {name}"))
    })
}
