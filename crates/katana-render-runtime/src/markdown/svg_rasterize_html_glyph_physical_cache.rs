use super::super::super::physical_font_face;
use super::super::{HTML_FONT_MANAGER, HtmlGlyphRasterizer, types::CachedTypeface};
use moka::sync::Cache;
use skia_safe::{Data, Typeface};
use std::sync::OnceLock;

const PHYSICAL_FACE_CACHE_BYTES: u64 = 32 * 1024 * 1024;
const PHYSICAL_FACE_OVERHEAD_BYTES: usize = 4096;
type PhysicalFaceKey = (String, u32);
type PhysicalFaceCache = Cache<PhysicalFaceKey, (Option<Typeface>, u32)>;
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
    pub(super) fn cached_backend_face(
        &self,
        digest: String,
        index: u32,
        data: impl FnOnce() -> Data,
    ) -> Result<Option<CachedTypeface>, String> {
        let (typeface, _) = physical_face_cache()
            .try_get_with((digest, index), || {
                let font_mgr = self
                    .font_mgr
                    .get_or_init(|| HTML_FONT_MANAGER.with(Clone::clone));
                let data = data();
                let face = physical_font_face::create_physical_typeface(&data, index, font_mgr)?;
                /* WHY: 元のデータとTTCを再構成した場合の保持分を見積もる。 */
                let weight = data
                    .size()
                    .saturating_mul(2)
                    .saturating_add(PHYSICAL_FACE_OVERHEAD_BYTES);
                Ok::<_, String>((face, u32::try_from(weight).unwrap_or(u32::MAX)))
            })
            .map_err(|error| error.to_string())?;
        Ok(typeface.map(CachedTypeface::Skia))
    }
}
