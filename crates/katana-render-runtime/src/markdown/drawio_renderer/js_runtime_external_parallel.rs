use super::{
    CachedIcon, IconTransport, MAX_CONCURRENT_ICON_REQUESTS, MAX_TOTAL_BYTES, cached_or_fetch,
};
use moka::sync::Cache;
use std::sync::{
    Arc,
    atomic::{AtomicUsize, Ordering},
};
use std::time::Instant;
use url::Url;

type IconResult = Result<Vec<Arc<[u8]>>, String>;

pub(super) fn fetch_icons_in_parallel(
    urls: &[Url],
    transport: &impl IconTransport,
    cache: &Cache<String, CachedIcon>,
    deadline: Instant,
) -> IconResult {
    if urls.is_empty() {
        return Ok(Vec::new());
    }
    let worker_count = urls.len().min(MAX_CONCURRENT_ICON_REQUESTS);
    let reserved_bytes = AtomicUsize::new(0);
    let chunk_size = urls.len().div_ceil(worker_count);
    std::thread::scope(|scope| {
        let handles = urls
            .chunks(chunk_size)
            .map(|chunk| {
                let reserved = &reserved_bytes;
                scope.spawn(move || fetch_icon_chunk(chunk, transport, cache, deadline, reserved))
            })
            .collect::<Vec<_>>();
        let results = handles
            .into_iter()
            .map(join_icon_worker)
            .collect::<Vec<_>>();
        collect_in_order(results, urls.len())
    })
}

fn join_icon_worker(handle: std::thread::ScopedJoinHandle<'_, IconResult>) -> IconResult {
    handle
        .join()
        .map_err(|_| "Draw.io icon worker panicked".to_string())?
}

fn collect_in_order(results: Vec<IconResult>, count: usize) -> IconResult {
    let mut ordered = Vec::with_capacity(count);
    for result in results {
        ordered.extend(result?);
    }
    Ok(ordered)
}

fn fetch_icon_chunk(
    urls: &[Url],
    transport: &impl IconTransport,
    cache: &Cache<String, CachedIcon>,
    deadline: Instant,
    reserved: &AtomicUsize,
) -> IconResult {
    urls.iter()
        .map(|url| {
            let bytes = cached_or_fetch(url, transport, cache, deadline)?;
            /* WHY: 取得済みデータを結果へ保持する前に全体上限を予約する。 */
            reserve_bytes(reserved, bytes.len())
                .then_some(bytes)
                .ok_or_else(|| "Draw.io external icon budget exceeded".to_string())
        })
        .collect()
}

pub(super) fn reserve_bytes(reserved: &AtomicUsize, bytes: usize) -> bool {
    reserved
        .try_update(Ordering::Relaxed, Ordering::Relaxed, |current| {
            current
                .checked_add(bytes)
                .filter(|next| *next <= MAX_TOTAL_BYTES)
        })
        .is_ok()
}
