use super::{CssStyle, normalized_property_name};

#[cfg(test)]
#[path = "style_writing_mode_tests.rs"]
mod tests;

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub(in crate::renderer::backends::html_interactive) enum CssWritingMode {
    #[default]
    HorizontalTb,
    VerticalRl,
    VerticalLr,
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub(in crate::renderer::backends::html_interactive) enum CssTextOrientation {
    #[default]
    Mixed,
    Upright,
    Sideways,
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub(in crate::renderer::backends::html_interactive) struct CssTextFlow {
    pub(in crate::renderer::backends::html_interactive) writing_mode: CssWritingMode,
    pub(in crate::renderer::backends::html_interactive) orientation: CssTextOrientation,
}

impl CssStyle {
    pub(super) fn apply_text_flow_declaration(&mut self, name: &str, value: &str) -> bool {
        let name = normalized_property_name(name);
        let value = value.trim().to_ascii_lowercase();
        match name.as_ref() {
            "writing-mode" => match value.as_str() {
                "horizontal-tb" | "initial" => {
                    self.text_flow.writing_mode = CssWritingMode::HorizontalTb
                }
                "vertical-rl" => self.text_flow.writing_mode = CssWritingMode::VerticalRl,
                "vertical-lr" => self.text_flow.writing_mode = CssWritingMode::VerticalLr,
                _ => {}
            },
            "text-orientation" => match value.as_str() {
                "mixed" | "initial" => self.text_flow.orientation = CssTextOrientation::Mixed,
                "upright" => self.text_flow.orientation = CssTextOrientation::Upright,
                "sideways" => self.text_flow.orientation = CssTextOrientation::Sideways,
                _ => {}
            },
            _ => return false,
        }
        true
    }

    pub(super) fn apply_inherited_text_flow(
        &mut self,
        name: &str,
        value: &str,
        inherited: CssTextFlow,
    ) -> bool {
        if !matches!(
            value.trim().to_ascii_lowercase().as_str(),
            "inherit" | "unset"
        ) {
            return false;
        }
        match normalized_property_name(name).as_ref() {
            "writing-mode" => self.text_flow.writing_mode = inherited.writing_mode,
            "text-orientation" => self.text_flow.orientation = inherited.orientation,
            _ => return false,
        }
        true
    }
}
