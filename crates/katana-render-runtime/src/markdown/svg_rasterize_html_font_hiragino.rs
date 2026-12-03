use super::HtmlFontRequest;
use resvg::usvg;

const MAX_HIRAGINO_WEIGHT_INDEX: u16 = 9;

pub(super) fn normalize_macos_hiragino_weights(
    database: &mut usvg::fontdb::Database,
    request: &HtmlFontRequest,
) {
    let named_family = request
        .families
        .iter()
        .any(|family| family.eq_ignore_ascii_case("Hiragino Sans"));
    let faces = database
        .faces()
        .filter_map(|face| {
            let weight = hiragino_css_weight(&face.post_script_name, named_family)?;
            let is_hiragino = face
                .families
                .iter()
                .any(|(family, _)| family == "Hiragino Sans");
            if is_hiragino && macos_system_font_source(&face.source) && face.weight.0 != weight {
                Some((face.clone(), weight))
            } else {
                None
            }
        })
        .collect::<Vec<_>>();
    for (mut face, weight) in faces {
        let id = face.id;
        face.weight = usvg::fontdb::Weight(weight);
        database.remove_face(id);
        database.push_face_info(face);
    }
}

fn macos_system_font_source(source: &usvg::fontdb::Source) -> bool {
    match source {
        usvg::fontdb::Source::File(path) | usvg::fontdb::Source::SharedFile(path, _) => {
            path.starts_with("/System/Library/Fonts")
        }
        _ => false,
    }
}

fn hiragino_css_weight(post_script_name: &str, named_family: bool) -> Option<u16> {
    let suffix = post_script_name.strip_prefix("HiraginoSans-W")?;
    let index = suffix.parse::<u16>().ok()?;
    const EXTRA_LIGHT_WEIGHT: u16 = 200;
    const BETWEEN_EXTRA_LIGHT_AND_LIGHT_WEIGHT: u16 = 250;
    const FIRST_LINEAR_WEIGHT_INDEX: u16 = 3;
    /* WHY: 明示されたファミリーとシステムの代替書体では、Chromeが別の太さを選ぶ。 */
    if !named_family {
        return (index <= MAX_HIRAGINO_WEIGHT_INDEX).then_some((index + 1) * 100);
    }
    match index {
        0 => Some(100),
        1 => Some(EXTRA_LIGHT_WEIGHT),
        2 => Some(BETWEEN_EXTRA_LIGHT_AND_LIGHT_WEIGHT),
        FIRST_LINEAR_WEIGHT_INDEX..=MAX_HIRAGINO_WEIGHT_INDEX => Some(index * 100),
        _ => None,
    }
}

#[cfg(test)]
mod tests {
    use super::hiragino_css_weight;

    #[test]
    fn named_hiragino_rejects_out_of_range_weight_index() {
        assert_eq!(hiragino_css_weight("HiraginoSans-W9", true), Some(900));
        assert_eq!(hiragino_css_weight("HiraginoSans-W10", true), None);
    }
}
