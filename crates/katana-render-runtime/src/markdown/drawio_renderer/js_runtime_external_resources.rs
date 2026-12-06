use base64::Engine as _;
use moka::sync::Cache;
use std::sync::{Arc, OnceLock};
use std::time::{Duration, Instant};
use ureq::Agent;
use url::Url;

use super::super::js_runtime_external_urls::{icon_redirect, icon_urls, resource_path};
use super::{DrawioResource, DrawioResourceEncoding};

const MAX_ICON_BYTES: usize = 1024 * 1024;
const MAX_TOTAL_BYTES: usize = 8 * 1024 * 1024;
const TOTAL_TIMEOUT: Duration = Duration::from_secs(3);
const CACHE_TTL: Duration = Duration::from_secs(600);
const MAX_CONCURRENT_ICON_REQUESTS: usize = 4;

#[path = "js_runtime_external_parallel.rs"]
mod parallel;

#[derive(Clone)]
struct CachedIcon {
    bytes: Arc<[u8]>,
}

trait IconTransport: Sync {
    fn fetch(&self, url: &Url, deadline: Instant) -> Result<Vec<u8>, String>;
}

struct UreqIconTransport {
    agent: Agent,
}

impl Default for UreqIconTransport {
    fn default() -> Self {
        Self {
            agent: shared_agent(),
        }
    }
}

impl IconTransport for UreqIconTransport {
    fn fetch(&self, url: &Url, deadline: Instant) -> Result<Vec<u8>, String> {
        let mut response = self.request(url, deadline)?;
        if response.status().is_redirection() {
            let location = response
                .headers()
                .get("location")
                .and_then(|value| value.to_str().ok())
                .ok_or("Draw.io icon redirect has no location")?;
            response = self.request(&icon_redirect(location)?, deadline)?;
        }
        if !response.status().is_success() {
            return Err("Draw.io icon response is not successful".to_string());
        }
        read_png_response(response)
    }
}

fn read_png_response(mut response: ureq::http::Response<ureq::Body>) -> Result<Vec<u8>, String> {
    let content_type = response
        .headers()
        .get("content-type")
        .and_then(|value| value.to_str().ok())
        .and_then(|value| value.split(';').next())
        .map(str::trim);
    if content_type != Some("image/png") {
        return Err("Draw.io icon response is not PNG".to_string());
    }
    response
        .body_mut()
        .with_config()
        .limit(MAX_ICON_BYTES as u64)
        .read_to_vec()
        .map_err(|error| format!("Draw.io icon body failed: {error}"))
}

impl UreqIconTransport {
    fn request(
        &self,
        url: &Url,
        deadline: Instant,
    ) -> Result<ureq::http::Response<ureq::Body>, String> {
        let remaining = deadline.saturating_duration_since(Instant::now());
        self.agent
            .get(url.as_str())
            .config()
            .timeout_global(Some(remaining))
            .build()
            .call()
            .map_err(|error| format!("Draw.io icon request failed: {error}"))
    }
}

pub(super) fn load(source: &str) -> Result<Vec<DrawioResource>, String> {
    let urls = icon_urls(source)?;
    if urls.is_empty() {
        return Ok(Vec::new());
    }
    let transport = UreqIconTransport::default();
    load_urls(
        urls,
        &transport,
        shared_cache(),
        Instant::now() + TOTAL_TIMEOUT,
    )
}

fn load_urls(
    urls: impl IntoIterator<Item = Url>,
    transport: &impl IconTransport,
    cache: &Cache<String, CachedIcon>,
    deadline: Instant,
) -> Result<Vec<DrawioResource>, String> {
    let urls: Vec<Url> = urls.into_iter().collect();
    let results = parallel::fetch_icons_in_parallel(&urls, transport, cache, deadline)?;
    Ok(urls
        .into_iter()
        .zip(results)
        .map(|(url, bytes)| DrawioResource {
            path: resource_path(&url),
            mime_type: "image/png",
            content: base64::engine::general_purpose::STANDARD.encode(bytes.as_ref()),
            encoding: DrawioResourceEncoding::Base64,
            external: true,
        })
        .collect())
}

fn shared_agent() -> Agent {
    static AGENT: OnceLock<Agent> = OnceLock::new();
    AGENT
        .get_or_init(|| Agent::config_builder().max_redirects(0).build().into())
        .clone()
}

fn shared_cache() -> &'static Cache<String, CachedIcon> {
    static CACHE: OnceLock<Cache<String, CachedIcon>> = OnceLock::new();
    CACHE.get_or_init(|| {
        Cache::builder()
            .max_capacity(MAX_TOTAL_BYTES as u64)
            .weigher(|_, value: &CachedIcon| value.bytes.len() as u32)
            .time_to_live(CACHE_TTL)
            .build()
    })
}

fn cached_or_fetch(
    url: &Url,
    transport: &impl IconTransport,
    cache: &Cache<String, CachedIcon>,
    deadline: Instant,
) -> Result<Arc<[u8]>, String> {
    let value = cache
        .try_get_with(url.to_string(), || {
            if Instant::now() >= deadline {
                return Err("Draw.io external icon budget timed out".to_string());
            }
            let bytes = transport.fetch(url, deadline)?;
            validate_png(&bytes)?;
            Ok(CachedIcon {
                bytes: bytes.into(),
            })
        })
        .map_err(|error| error.to_string())?;
    Ok(value.bytes.clone())
}

fn validate_png(bytes: &[u8]) -> Result<(), String> {
    if bytes.len() > MAX_ICON_BYTES || !bytes.starts_with(b"\x89PNG\r\n\x1a\n") {
        return Err("Draw.io external icon is not a PNG".to_string());
    }
    let dimensions = image::ImageReader::new(std::io::Cursor::new(bytes))
        .with_guessed_format()
        .map_err(|error| format!("Draw.io external icon format failed: {error}"))?
        .into_dimensions()
        .map_err(|error| format!("Draw.io external icon dimensions failed: {error}"))?;
    if dimensions.0 == 0 || dimensions.1 == 0 || dimensions.0 > 4096 || dimensions.1 > 4096 {
        return Err("Draw.io external icon dimensions are invalid".to_string());
    }
    Ok(())
}

#[cfg(test)]
#[path = "js_runtime_external_resources_tests.rs"]
mod tests;
