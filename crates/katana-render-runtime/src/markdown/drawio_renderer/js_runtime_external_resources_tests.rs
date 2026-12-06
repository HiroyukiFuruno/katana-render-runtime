use super::parallel::reserve_bytes;
use super::*;
use std::sync::{
    Condvar, Mutex,
    atomic::{AtomicUsize, Ordering},
};

#[path = "js_runtime_external_http_tests.rs"]
mod http_tests;

const CONCURRENT_TEST_TIMEOUT: Duration = Duration::from_millis(500);

const ICON: &[u8] = include_bytes!(
    "../../../../../tests/fixtures/mermaid/en/official-dark/10-01-block-diagram-horizontal.png"
);

struct FakeTransport;

impl IconTransport for FakeTransport {
    fn fetch(&self, _url: &Url, _deadline: Instant) -> Result<Vec<u8>, String> {
        Ok(ICON.to_vec())
    }
}

struct ConcurrentTransport {
    arrivals: Mutex<usize>,
    ready: Condvar,
    active: AtomicUsize,
    max_active: AtomicUsize,
}

impl IconTransport for ConcurrentTransport {
    fn fetch(&self, _url: &Url, _deadline: Instant) -> Result<Vec<u8>, String> {
        let active = self.active.fetch_add(1, Ordering::SeqCst) + 1;
        self.max_active.fetch_max(active, Ordering::SeqCst);
        let mut arrivals = self.arrivals.lock().map_err(|error| error.to_string())?;
        *arrivals += 1;
        self.ready.notify_all();
        let (_guard, _) = self
            .ready
            .wait_timeout_while(arrivals, CONCURRENT_TEST_TIMEOUT, |count| {
                *count < MAX_CONCURRENT_ICON_REQUESTS
            })
            .map_err(|error| error.to_string())?;
        self.active.fetch_sub(1, Ordering::SeqCst);
        Ok(ICON.to_vec())
    }
}

#[test]
fn fetches_icons_concurrently_and_keeps_input_order() -> Result<(), String> {
    let urls = ["first", "second", "third", "fourth"]
        .into_iter()
        .map(|name| {
            Url::parse(&format!(
                "https://icons.diagrams.net/iconfinder/data/icons/a/{name}.png"
            ))
            .map_err(|error| error.to_string())
        })
        .collect::<Result<Vec<_>, _>>()?;
    let transport = ConcurrentTransport {
        arrivals: Mutex::new(0),
        ready: Condvar::new(),
        active: AtomicUsize::new(0),
        max_active: AtomicUsize::new(0),
    };
    let resources = load_urls(
        urls,
        &transport,
        &Cache::new(MAX_TOTAL_BYTES as u64),
        Instant::now() + TOTAL_TIMEOUT,
    )?;

    assert!(transport.max_active.load(Ordering::SeqCst) >= 4);
    assert_eq!(resources[0].path, "data/icons/a/first.png");
    assert_eq!(resources[1].path, "data/icons/a/second.png");
    assert_eq!(resources[2].path, "data/icons/a/third.png");
    assert_eq!(resources[3].path, "data/icons/a/fourth.png");
    Ok(())
}

#[rstest::rstest]
#[case(1)]
#[case(5)]
fn fetches_all_icons_in_partitions(#[case] count: usize) -> Result<(), String> {
    let urls = (0..count)
        .map(|index| {
            Url::parse(&format!(
                "https://icons.diagrams.net/iconfinder/data/icons/a/{index}.png"
            ))
            .map_err(|error| error.to_string())
        })
        .collect::<Result<Vec<_>, _>>()?;
    let resources = load_urls(
        urls,
        &FakeTransport,
        &Cache::new(MAX_TOTAL_BYTES as u64),
        Instant::now() + TOTAL_TIMEOUT,
    )?;
    assert_eq!(resources.len(), count);
    for (index, resource) in resources.iter().enumerate() {
        assert_eq!(resource.path, format!("data/icons/a/{index}.png"));
    }
    Ok(())
}

#[test]
fn refuses_bytes_beyond_total_budget() {
    let reserved = AtomicUsize::new(0);
    assert!(reserve_bytes(&reserved, MAX_TOTAL_BYTES));
    assert!(!reserve_bytes(&reserved, 1));
    assert_eq!(reserved.load(Ordering::Relaxed), MAX_TOTAL_BYTES);
}

struct FailedTransport;

impl IconTransport for FailedTransport {
    fn fetch(&self, _url: &Url, _deadline: Instant) -> Result<Vec<u8>, String> {
        Err("transport unavailable".to_string())
    }
}

struct InvalidImageTransport;

impl IconTransport for InvalidImageTransport {
    fn fetch(&self, _url: &Url, _deadline: Instant) -> Result<Vec<u8>, String> {
        Ok(b"not a PNG".to_vec())
    }
}

#[test]
fn icon_fetch_rejects_invalid_image_without_caching() -> Result<(), String> {
    let url = Url::parse("https://icons.diagrams.net/iconfinder/data/icons/a/test.png")
        .map_err(|error| error.to_string())?;
    let cache = Cache::new(MAX_TOTAL_BYTES as u64);
    let error = cached_or_fetch(
        &url,
        &InvalidImageTransport,
        &cache,
        Instant::now() + TOTAL_TIMEOUT,
    )
    .err()
    .ok_or("invalid image must be rejected")?;
    assert!(error.contains("not a PNG"));
    let result = cached_or_fetch(&url, &FakeTransport, &cache, Instant::now() + TOTAL_TIMEOUT)?;
    assert_eq!(result.as_ref(), ICON);
    Ok(())
}

struct PanicTransport;

impl IconTransport for PanicTransport {
    fn fetch(&self, _url: &Url, _deadline: Instant) -> Result<Vec<u8>, String> {
        std::panic::resume_unwind(Box::new("worker failure"))
    }
}

struct LargeTransport;

impl IconTransport for LargeTransport {
    fn fetch(&self, _url: &Url, _deadline: Instant) -> Result<Vec<u8>, String> {
        let mut bytes = ICON.to_vec();
        bytes.resize(MAX_ICON_BYTES, 0);
        Ok(bytes)
    }
}

#[test]
fn aggregate_icon_budget_rejects_ninth_megabyte() -> Result<(), String> {
    let count = MAX_TOTAL_BYTES / MAX_ICON_BYTES + 1;
    let urls = (0..count)
        .map(|index| {
            Url::parse(&format!(
                "https://icons.diagrams.net/iconfinder/data/icons/a/{index}.png"
            ))
            .map_err(|error| error.to_string())
        })
        .collect::<Result<Vec<_>, _>>()?;
    let error = load_urls(
        urls,
        &LargeTransport,
        &Cache::new(MAX_TOTAL_BYTES as u64),
        Instant::now() + TOTAL_TIMEOUT,
    )
    .err()
    .ok_or("aggregate budget must reject excessive resources")?;
    assert!(error.contains("icon budget exceeded"));
    Ok(())
}

#[test]
fn icon_fetch_rejects_expired_budget_and_transport_failure() -> Result<(), String> {
    let url = Url::parse("https://icons.diagrams.net/iconfinder/data/icons/a/test.png")
        .map_err(|error| error.to_string())?;
    let cache = Cache::new(MAX_TOTAL_BYTES as u64);
    let expired = cached_or_fetch(&url, &FakeTransport, &cache, Instant::now())
        .err()
        .ok_or("expired deadline must fail")?;
    assert!(expired.contains("budget timed out"));
    let error = cached_or_fetch(
        &url,
        &FailedTransport,
        &cache,
        Instant::now() + TOTAL_TIMEOUT,
    )
    .err()
    .ok_or("transport failure must propagate")?;
    assert!(error.contains("transport unavailable"));
    Ok(())
}

#[test]
fn icon_fetch_handles_empty_work_and_panicked_worker() -> Result<(), String> {
    let cache = Cache::new(MAX_TOTAL_BYTES as u64);
    assert!(
        parallel::fetch_icons_in_parallel(&[], &FakeTransport, &cache, Instant::now())?.is_empty()
    );
    let url = Url::parse("https://icons.diagrams.net/iconfinder/data/icons/a/test.png")
        .map_err(|error| error.to_string())?;
    let error = parallel::fetch_icons_in_parallel(
        &[url],
        &PanicTransport,
        &cache,
        Instant::now() + TOTAL_TIMEOUT,
    )
    .err()
    .ok_or("worker panic must propagate")?;
    assert!(error.contains("worker panicked"));
    Ok(())
}

#[test]
fn icon_validation_rejects_truncated_and_oversized_png() {
    let truncated = b"\x89PNG\r\n\x1a\n";
    assert!(validate_png(truncated).is_err_and(|error| error.contains("dimensions failed")));
    let mut oversized = vec![0; MAX_ICON_BYTES + 1];
    oversized[..truncated.len()].copy_from_slice(truncated);
    assert!(validate_png(&oversized).is_err_and(|error| error.contains("not a PNG")));
}

#[test]
fn icon_validation_rejects_decodable_png_with_excessive_dimensions() -> Result<(), String> {
    const EXCESSIVE_WIDTH: u32 = 4097;
    let image = image::RgbaImage::new(EXCESSIVE_WIDTH, 1);
    let mut output = std::io::Cursor::new(Vec::new());
    image::DynamicImage::ImageRgba8(image)
        .write_to(&mut output, image::ImageFormat::Png)
        .map_err(|error| error.to_string())?;
    let error = validate_png(&output.into_inner())
        .err()
        .ok_or("wide PNG must be rejected")?;
    assert!(error.contains("dimensions are invalid"));
    Ok(())
}
