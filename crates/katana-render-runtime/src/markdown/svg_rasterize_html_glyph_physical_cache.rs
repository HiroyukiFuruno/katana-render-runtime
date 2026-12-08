use super::super::super::physical_font_face;
use super::super::{HTML_FONT_MANAGER, HtmlGlyphRasterizer, types::CachedTypeface};
use super::FontBytes;
use crate::resource_bytes::FontSnapshot;
use moka::sync::Cache;
use resvg::usvg::fontdb::ID;
use skia_safe::{Data, Typeface};
use std::{
    path::Path,
    sync::{Arc, OnceLock},
};

#[path = "svg_rasterize_html_glyph_native_ttc.rs"]
pub(in crate::markdown::svg_rasterize::html_glyph) mod native_ttc;

const PHYSICAL_FACE_CACHE_BYTES: u64 = 32 * 1024 * 1024;
const PHYSICAL_FACE_OVERHEAD_BYTES: usize = 4096;
type PhysicalFaceKey = (String, u32);
type PhysicalFaceValue = (Option<Typeface>, u32);
type PhysicalFaceCache = Cache<PhysicalFaceKey, PhysicalFaceValue>;
static PHYSICAL_FACES: OnceLock<PhysicalFaceCache> = OnceLock::new();

fn physical_face_cache() -> &'static PhysicalFaceCache {
    PHYSICAL_FACES.get_or_init(|| {
        Cache::builder()
            .max_capacity(PHYSICAL_FACE_CACHE_BYTES)
            .weigher(|_: &PhysicalFaceKey, value: &(Option<Typeface>, u32)| value.1)
            .build()
    })
}

impl HtmlGlyphRasterizer<'_> {
    pub(super) fn cached_file_face(
        &self,
        id: ID,
        path: &Path,
        index: u32,
        snapshot: Arc<FontSnapshot>,
    ) -> Result<Option<CachedTypeface>, String> {
        self.cached_backend_face(snapshot.cache_key(), index, || {
            let native = snapshot
                .is_immutable_mapping()
                .then(|| {
                    let face = self.database.face(id)?;
                    native_ttc::typeface(
                        path,
                        index,
                        &face.post_script_name,
                        snapshot.as_ref().as_ref(),
                    )
                })
                .flatten();
            (Data::new_with_owner(FontBytes(snapshot)), native)
        })
    }

    pub(super) fn cached_backend_face(
        &self,
        digest: String,
        index: u32,
        source: impl FnOnce() -> (Data, Option<Typeface>),
    ) -> Result<Option<CachedTypeface>, String> {
        let result = physical_face_cache()
            .try_get_with((digest, index), || self.load_backend_face(index, source()));
        cached_face_result(result)
    }

    fn load_backend_face(
        &self,
        index: u32,
        (data, native): (Data, Option<Typeface>),
    ) -> Result<PhysicalFaceValue, String> {
        if let Some(native) = native {
            return Ok((Some(native), u32::try_from(data.size()).unwrap_or(u32::MAX)));
        }
        let font_mgr = self
            .font_mgr
            .get_or_init(|| HTML_FONT_MANAGER.with(Clone::clone));
        let face = physical_font_face::create_physical_typeface(&data, index, font_mgr)?;
        /* WHY: 元のデータとTTCを再構成した場合の保持分を見積もる。 */
        let weight = data
            .size()
            .saturating_mul(2)
            .saturating_add(PHYSICAL_FACE_OVERHEAD_BYTES);
        Ok((face, u32::try_from(weight).unwrap_or(u32::MAX)))
    }
}

fn cached_face_result(
    result: Result<PhysicalFaceValue, Arc<String>>,
) -> Result<Option<CachedTypeface>, String> {
    let (typeface, _) = result.map_err(|error| error.to_string())?;
    Ok(typeface.map(CachedTypeface::Skia))
}

#[cfg(test)]
#[path = "svg_rasterize_html_glyph_physical_cache_tests.rs"]
mod tests;
