use super::{ENTRY_OVERHEAD, Identity, ResourceBytes, ResourceSnapshot};
use moka::sync::Cache;
use sha2::{Digest, Sha256};
use std::{
    fs::File,
    path::{Path, PathBuf},
    sync::{Arc, OnceLock},
};

const FONT_CACHE_BYTES: u64 = 32 * 1024 * 1024;
type SharedFontBytes = Arc<dyn AsRef<[u8]> + Send + Sync>;
type FontCache = Cache<PathBuf, Arc<FontSnapshot>>;
static FONT_FILES: OnceLock<FontCache> = OnceLock::new();

pub(crate) struct FontSnapshot {
    data: FontData,
    digest: OnceLock<String>,
}

enum FontData {
    Owned(Arc<ResourceSnapshot>),
    Mapped(Identity, SharedFontBytes),
}

impl AsRef<[u8]> for FontSnapshot {
    fn as_ref(&self) -> &[u8] {
        match &self.data {
            FontData::Owned(snapshot) => snapshot.bytes(),
            FontData::Mapped(_, data) => data.as_ref().as_ref(),
        }
    }
}

impl FontSnapshot {
    fn identity(&self) -> &Identity {
        match &self.data {
            FontData::Owned(snapshot) => &snapshot.identity,
            FontData::Mapped(identity, _) => identity,
        }
    }

    pub(crate) fn digest(&self) -> &str {
        self.digest.get_or_init(|| {
            Sha256::digest(self.as_ref())
                .iter()
                .map(|byte| format!("{byte:02x}"))
                .collect()
        })
    }
}

impl ResourceBytes {
    pub(crate) fn font_snapshot(
        path: &Path,
        map_immutable: impl FnOnce(u64) -> Option<SharedFontBytes>,
    ) -> std::io::Result<Arc<FontSnapshot>> {
        let file = File::open(path)?;
        let identity = Identity::from_file(&file)?;
        let cache = FONT_FILES.get_or_init(font_cache);
        if identity.modified.is_some()
            && let Some(snapshot) = cache
                .get(path)
                .filter(|entry| entry.identity() == &identity)
        {
            return Ok(snapshot);
        }
        let data = match map_immutable(identity.len) {
            Some(bytes) if Identity::from_file(&File::open(path)?)? == identity => {
                FontData::Mapped(identity, bytes)
            }
            _ => FontData::Owned(Self::read_snapshot(file, identity)?),
        };
        let snapshot = Arc::new(FontSnapshot {
            data,
            digest: OnceLock::new(),
        });
        if snapshot.identity().modified.is_some() {
            cache.insert(path.to_path_buf(), Arc::clone(&snapshot));
            cache.run_pending_tasks();
        }
        Ok(snapshot)
    }
}

fn font_cache() -> FontCache {
    Cache::builder()
        .max_capacity(FONT_CACHE_BYTES)
        .weigher(|path: &PathBuf, snapshot: &Arc<FontSnapshot>| {
            snapshot
                .as_ref()
                .as_ref()
                .len()
                .saturating_add(path.as_os_str().len())
                .saturating_add(ENTRY_OVERHEAD)
                .try_into()
                .unwrap_or(u32::MAX)
        })
        .build()
}
