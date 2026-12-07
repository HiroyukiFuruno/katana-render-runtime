use super::*;
use std::io::{Read, Write};
use std::net::TcpListener;
use std::sync::mpsc;

const REQUEST_BUFFER_SIZE: usize = 1024;

type ProbedResponse = (Result<Vec<u8>, String>, bool);

fn fetch_response(response: &'static [u8]) -> Result<Vec<u8>, String> {
    let (result, _) = fetch_response_with_connection_probe(|_| response.to_vec())?;
    result
}

fn serve_response(
    listener: TcpListener,
    response: Vec<u8>,
    inspect_rx: mpsc::Receiver<()>,
) -> Result<bool, String> {
    let (mut stream, _) = listener.accept().map_err(|error| error.to_string())?;
    let mut request = [0; REQUEST_BUFFER_SIZE];
    stream
        .read(&mut request)
        .map_err(|error| error.to_string())?;
    stream
        .write_all(&response)
        .map_err(|error| error.to_string())?;
    drop(stream);
    probe_second_connection(listener, inspect_rx)
}

fn probe_second_connection(
    listener: TcpListener,
    inspect_rx: mpsc::Receiver<()>,
) -> Result<bool, String> {
    inspect_rx.recv().map_err(|error| error.to_string())?;
    listener
        .set_nonblocking(true)
        .map_err(|error| error.to_string())?;
    match listener.accept() {
        Ok(_) => Ok(true),
        Err(error) if error.kind() == std::io::ErrorKind::WouldBlock => Ok(false),
        Err(error) => Err(error.to_string()),
    }
}

fn fetch_response_with_connection_probe(
    response: impl FnOnce(std::net::SocketAddr) -> Vec<u8>,
) -> Result<ProbedResponse, String> {
    let listener = TcpListener::bind("127.0.0.1:0").map_err(|error| error.to_string())?;
    let address = listener.local_addr().map_err(|error| error.to_string())?;
    let response = response(address);
    let (inspect_tx, inspect_rx) = mpsc::sync_channel(0);
    let worker = std::thread::spawn(move || serve_response(listener, response, inspect_rx));
    let url =
        Url::parse(&format!("http://{address}/icon.png")).map_err(|error| error.to_string())?;
    let result = UreqIconTransport::default().fetch(&url, Instant::now() + TOTAL_TIMEOUT);
    inspect_tx.send(()).map_err(|error| error.to_string())?;
    let second_connection = worker
        .join()
        .map_err(|_| "HTTP worker panicked".to_string())??;
    Ok((result, second_connection))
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
fn http_icon_rejects_unsolicited_protocol_switch() {
    let response =
        b"HTTP/1.1 101 Switching Protocols\r\nConnection: Upgrade\r\nUpgrade: websocket\r\n\r\n";
    assert!(fetch_response(response).is_err());
}

#[test]
fn http_icon_rejects_unapproved_redirect_without_second_connection() -> Result<(), String> {
    let (result, second_connection) = fetch_response_with_connection_probe(|address| {
        format!(
            "HTTP/1.1 302 Found\r\nLocation: http://{address}/icon.png\r\nContent-Length: 0\r\n\r\n"
        )
        .into_bytes()
    })?;
    assert!(result.is_err_and(|error| error.contains("metadata is not allowed")));
    assert!(!second_connection);
    Ok(())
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
