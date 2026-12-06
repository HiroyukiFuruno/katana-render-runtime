use super::*;
use std::io::{Read, Write};
use std::net::TcpListener;

const REQUEST_BUFFER_SIZE: usize = 1024;

fn fetch_response(response: &'static [u8]) -> Result<Vec<u8>, String> {
    let listener = TcpListener::bind("127.0.0.1:0").map_err(|error| error.to_string())?;
    let address = listener.local_addr().map_err(|error| error.to_string())?;
    let worker = std::thread::spawn(move || -> Result<(), String> {
        let (mut stream, _) = listener.accept().map_err(|error| error.to_string())?;
        let mut request = [0; REQUEST_BUFFER_SIZE];
        stream
            .read(&mut request)
            .map_err(|error| error.to_string())?;
        stream
            .write_all(response)
            .map_err(|error| error.to_string())
    });
    let url =
        Url::parse(&format!("http://{address}/icon.png")).map_err(|error| error.to_string())?;
    let result = UreqIconTransport::default().fetch(&url, Instant::now() + TOTAL_TIMEOUT);
    worker
        .join()
        .map_err(|_| "HTTP worker panicked".to_string())??;
    result
}

#[test]
fn http_icon_rejects_error_status_and_non_png_content() {
    let not_found = b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n";
    assert!(
        fetch_response(not_found)
            .is_err_and(|error| { error.contains("icon request failed") && error.contains("404") })
    );
    let html = b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: 0\r\n\r\n";
    assert!(fetch_response(html).is_err_and(|error| error.contains("not PNG")));
}

#[test]
fn http_icon_rejects_redirect_without_location() {
    let redirect = b"HTTP/1.1 302 Found\r\nContent-Length: 0\r\n\r\n";
    assert!(fetch_response(redirect).is_err_and(|error| error.contains("no location")));
}

#[test]
fn http_icon_rejects_truncated_body() {
    let response = b"HTTP/1.1 200 OK\r\nContent-Type: image/png\r\nContent-Length: 10\r\n\r\nshort";
    assert!(fetch_response(response).is_err_and(|error| error.contains("body failed")));
}

#[test]
fn http_icon_reports_connection_failure() -> Result<(), String> {
    let url = Url::parse("http://127.0.0.1:0/icon.png").map_err(|error| error.to_string())?;
    let error = UreqIconTransport::default()
        .fetch(&url, Instant::now() + TOTAL_TIMEOUT)
        .err()
        .ok_or("port zero cannot accept connections")?;
    assert!(error.contains("icon request failed"));
    Ok(())
}
