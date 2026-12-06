use super::parallel::reserve_bytes;
use super::*;
use std::sync::{
    Condvar, Mutex,
    atomic::{AtomicUsize, Ordering},
};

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
