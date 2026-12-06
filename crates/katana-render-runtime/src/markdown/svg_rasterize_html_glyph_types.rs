use resvg::usvg;
use skia_safe::Typeface;

#[derive(Clone)]
pub(super) enum CachedTypeface {
    Skia(Typeface),
}

impl CachedTypeface {
    pub(super) fn as_skia(&self) -> &Typeface {
        match self {
            Self::Skia(typeface) => typeface,
        }
    }
}

#[derive(Clone)]
pub(super) struct CachedFace {
    pub(super) typeface: CachedTypeface,
    pub(super) upem: f32,
    pub(super) ascent: f32,
    pub(super) descent: f32,
    pub(super) x_height: Option<f32>,
}

pub(super) struct SpanInput {
    pub(super) color: usvg::Color,
    pub(super) opacity: u8,
    pub(super) font: usvg::fontdb::ID,
    pub(super) face: CachedFace,
    pub(super) variable_instance: Option<std::rc::Rc<super::instances::VariableInstance>>,
    pub(super) font_size: f32,
    pub(super) synthetic_italic: bool,
    pub(super) glyph_ids: Vec<u16>,
}

impl SpanInput {
    pub(super) fn fill(&self) -> [u8; super::RGBA_CHANNELS] {
        [
            self.color.red,
            self.color.green,
            self.color.blue,
            self.opacity,
        ]
    }
}

pub(super) struct FaceMetadata {
    pub(super) upem: f32,
    pub(super) unsupported: bool,
    pub(super) ascent: f32,
    pub(super) descent: f32,
    pub(super) x_height: Option<f32>,
}

impl CachedFace {
    pub(super) fn metadata(&self) -> FaceMetadata {
        FaceMetadata {
            upem: self.upem,
            unsupported: false,
            ascent: self.ascent,
            descent: self.descent,
            x_height: self.x_height,
        }
    }
}
