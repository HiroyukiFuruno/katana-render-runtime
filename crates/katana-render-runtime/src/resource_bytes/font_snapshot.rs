use super::{ENTRY_OVERHEAD, Identity, ResourceBytes, ResourceSnapshot};
use moka::sync::Cache;
use std::{
    fs::File,
    path::{Path, PathBuf},
    sync::{Arc, OnceLock},
};

const FONT_CACHE_BYTES: u64 = 32 * 1024 * 1024;
type FontCache = Cache<PathBuf, Arc<ResourceSnapshot>>;
static FONT_FILES: OnceLock<FontCache> = OnceLock::new();

impl ResourceBytes {
    pub(crate) fn font_snapshot(path: &Path) -> std::io::Result<Arc<ResourceSnapshot>> {
        let file = File::open(path)?;
        let identity = Identity::from_file(&file)?;
        let cache = FONT_FILES.get_or_init(font_cache);
        if let Some(snapshot) = Self::cached(cache, path, &identity) {
            return Ok(snapshot);
        }
        let snapshot = Self::read_snapshot(file, identity)?;
        Self::remember(cache, path, &snapshot);
        Ok(snapshot)
    }
}

fn font_cache() -> FontCache {
    Cache::builder()
        .max_capacity(FONT_CACHE_BYTES)
        .weigher(|path: &PathBuf, snapshot: &Arc<ResourceSnapshot>| {
            snapshot
                .bytes()
                .len()
                .saturating_add(path.as_os_str().len())
                .saturating_add(ENTRY_OVERHEAD)
                .try_into()
                .unwrap_or(u32::MAX)
        })
        .build()
}
