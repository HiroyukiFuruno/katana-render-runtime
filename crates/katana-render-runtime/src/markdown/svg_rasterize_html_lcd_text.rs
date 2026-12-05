use super::composite::TextRasterizer;
use resvg::usvg::{self, Paint, fontdb};
use skia_safe::{Data, Font, FontHinting, GlyphId, Paint as SkiaPaint, Point, Typeface};
use std::{cell::RefCell, collections::HashMap};
use tiny_skia::{PixmapMut, Transform};

#[path = "svg_rasterize_html_lcd_surface.rs"]
mod surface;

pub(super) struct LinuxLcdText<'a> {
    database: &'a fontdb::Database,
    faces: RefCell<HashMap<fontdb::ID, Option<Typeface>>>,
}

struct GlyphRun {
    face_id: fontdb::ID,
    font: Font,
    glyphs: Vec<GlyphId>,
    points: Vec<Point>,
}

struct PaintSpan {
    paint: SkiaPaint,
    runs: Vec<GlyphRun>,
}

impl<'a> LinuxLcdText<'a> {
    pub(super) fn new(database: &'a fontdb::Database) -> Self {
        Self {
            database,
            faces: RefCell::new(HashMap::new()),
        }
    }

    fn face(&self, id: fontdb::ID) -> Option<Typeface> {
        self.faces
            .borrow_mut()
            .entry(id)
            .or_insert_with(|| load_face(self.database.face(id)?))
            .clone()
    }

    fn prepare_span(&self, span: &usvg::layout::Span, map: Transform) -> Option<PaintSpan> {
        let paint = span_paint(span)?;
        let mut runs: Vec<GlyphRun> = Vec::new();
        for glyph in &span.positioned_glyphs {
            let transform = glyph.transform();
            let scale_x = glyph_horizontal_scale(transform)?;
            let face = self.face(glyph.font)?;
            let size = face.units_per_em()? as f32 * transform.sy * map.sy;
            let id = GlyphId::try_from(glyph.id.0).ok()?;
            if runs.last().is_none_or(|run| {
                run.face_id != glyph.font
                    || run.font.size() != size
                    || run.font.scale_x() != scale_x
            }) {
                runs.push(GlyphRun::new(glyph.font, face, size, scale_x));
            }
            let run = runs.last_mut()?;
            run.glyphs.push(id);
            run.points.push(Point::new(
                transform.tx * map.sx + map.tx,
                transform.ty * map.sy + map.ty,
            ));
        }
        Some(PaintSpan { paint, runs })
    }
}

impl TextRasterizer for LinuxLcdText<'_> {
    fn render(
        &self,
        text: &usvg::Text,
        transform: Transform,
        pixmap: &mut PixmapMut<'_>,
    ) -> Result<bool, String> {
        let map = transform.pre_concat(text.flattened().transform());
        if !axis_aligned(map) {
            return Ok(false);
        }
        let Some(bounds) = surface::opaque_bounds(text, map, pixmap) else {
            return Ok(false);
        };
        /* WHY: 描画開始後にresvgへ戻ると部分的に描いた字が二重になる。 */
        let Some(spans) = text
            .layouted()
            .iter()
            .map(|span| self.prepare_span(span, map))
            .collect::<Option<Vec<_>>>()
        else {
            return Ok(false);
        };
        surface::paint_opaque_text(pixmap, bounds, |canvas| {
            for span in spans {
                span.draw(canvas);
            }
        })
        .map(|()| true)
    }
}

impl PaintSpan {
    fn draw(self, canvas: &skia_safe::Canvas) {
        for run in self.runs {
            canvas.draw_glyphs_at(
                &run.glyphs,
                run.points.as_slice(),
                Point::default(),
                &run.font,
                &self.paint,
            );
        }
    }
}

impl GlyphRun {
    fn new(face_id: fontdb::ID, face: Typeface, size: f32, scale_x: f32) -> Self {
        let mut font = Font::new(face, size);
        font.set_scale_x(scale_x)
            .set_subpixel(true)
            .set_linear_metrics(true)
            .set_baseline_snap(true)
            .set_hinting(FontHinting::Normal)
            .set_edging(skia_safe::font::Edging::SubpixelAntiAlias);
        Self {
            face_id,
            font,
            glyphs: Vec::new(),
            points: Vec::new(),
        }
    }
}

fn load_face(face: &fontdb::FaceInfo) -> Option<Typeface> {
    let data = match &face.source {
        fontdb::Source::Binary(bytes) | fontdb::Source::SharedFile(_, bytes) => {
            Data::new_copy(bytes.as_ref().as_ref())
        }
        fontdb::Source::File(path) => Data::from_filename(path)?,
    };
    let font = skia_safe::FontMgr::default().new_from_data(data, face.index)?;
    let tables = font.read_table_tags()?;
    [*b"COLR", *b"CBDT", *b"sbix", *b"SVG ", *b"fvar"]
        .into_iter()
        .all(|tag| !tables.contains(&u32::from_be_bytes(tag)))
        .then_some(font)
}

fn span_paint(span: &usvg::layout::Span) -> Option<SkiaPaint> {
    if !span.visible
        || span.stroke.is_some()
        || span.underline.is_some()
        || span.overline.is_some()
        || span.line_through.is_some()
    {
        return None;
    }
    let fill = span.fill.as_ref()?;
    let Paint::Color(color) = fill.paint() else {
        return None;
    };
    if fill.opacity().get() != 1.0 {
        return None;
    }
    let mut paint = SkiaPaint::default();
    paint.set_argb(u8::MAX, color.red, color.green, color.blue);
    Some(paint)
}

fn axis_aligned(transform: Transform) -> bool {
    transform.sx == transform.sy && has_positive_diagonal(transform)
}

fn glyph_horizontal_scale(transform: Transform) -> Option<f32> {
    if !has_positive_diagonal(transform) {
        return None;
    }
    /* WHY: SVGのlengthAdjustで字幅だけを調整しても、グリフの高さと配置は維持する。 */
    let scale = transform.sx / transform.sy;
    (scale.is_finite() && scale > 0.0).then_some(scale)
}

fn has_positive_diagonal(transform: Transform) -> bool {
    transform.kx == 0.0
        && transform.ky == 0.0
        && transform.sx.is_finite()
        && transform.sx > 0.0
        && transform.sy.is_finite()
        && transform.sy > 0.0
        && transform.tx.is_finite()
        && transform.ty.is_finite()
}

#[cfg(test)]
#[path = "svg_rasterize_html_lcd_text_tests.rs"]
mod tests;
