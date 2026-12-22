from __future__ import annotations

from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[2]


SCHEMA = 1
FRESHNESS_SECONDS = 24 * 60 * 60
MARKER = "<!-- krr-local-macos-evidence:v1 -->"
SHA_RE = re.compile(r"^[0-9a-f]{40}$")


NEXTEST_URL = ("https://github.com/nextest-rs/nextest/releases/download/"
               "cargo-nextest-0.9.148/cargo-nextest-0.9.148-universal-apple-darwin.tar.gz")
NEXTEST_ARCHIVE_SHA256 = "6c23b7fb4ca82c571fc8dfedbab45bfa773d45918f933170c85d21cd7f4b852b"
NEXTEST_BINARY_SHA256 = "aac4a0d9109efcfb4d83ec729c6e3204d5c15bf16ff554b5ee4476f6c5f60b37"
JAVA_VENDOR = "Eclipse Adoptium"
COMMAND_PATH_POLICY = "isolated-bound-symlinks-plus-os-system-directories-v2"
SYSTEM_COMMAND_PATH = ("/usr/bin", "/bin", "/usr/sbin", "/sbin")
HOMEBREW_ROOT = Path("/opt/homebrew")
CHROME = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
JAVA_INSTALL_ROOT = Path("/Library/Java/JavaVirtualMachines")
PREPARATION_COMMANDS = {"bun-install", "graphviz-install", "plantuml-install"}
SUPPORTED_RUST_RELEASE = "1.100.1"
RUST_RELEASE_MANIFEST_URL = f"https://static.rust-lang.org/dist/channel-rust-{SUPPORTED_RUST_RELEASE}.toml"
MAX_RUST_STABLE_MANIFEST_BYTES = 8 * 1024 * 1024
MAX_RUST_COMPONENT_ARCHIVE_BYTES = 128 * 1024 * 1024
MAX_RUST_COMPONENT_ENTRIES = 100_000
MAX_RUST_COMPONENT_FILE_BYTES = 512 * 1024 * 1024
MAX_RUST_COMPONENT_CONTENT_BYTES = 2 * 1024 * 1024 * 1024
RUST_HOST = "aarch64-apple-darwin"
RUST_COMPONENT_PACKAGES = {
    "rustc": "rustc", "cargo": "cargo", "clippy": "clippy-preview",
    "rustfmt": "rustfmt-preview", "rust-std": "rust-std",
}
RUST_COMPONENT_ARCHIVE_DIRS = {
    "rustc": "rustc", "cargo": "cargo", "clippy": "clippy-preview",
    "rustfmt": "rustfmt-preview", "rust-std": f"rust-std-{RUST_HOST}",
}
RUST_COMPONENT_ARCHIVE_NAMES = {
    "rustc": "rustc", "cargo": "cargo", "clippy": "clippy",
    "rustfmt": "rustfmt", "rust-std": "rust-std",
}
RUST_EXECUTABLE_PATHS = {
    "cargo": "bin/cargo", "rustc": "bin/rustc", "cargo-clippy": "bin/cargo-clippy",
    "clippy-driver": "bin/clippy-driver", "cargo-fmt": "bin/cargo-fmt", "rustfmt": "bin/rustfmt",
}
JUST_RELEASE_REPOSITORY = "casey/just"
MAX_JUST_ASSET_BYTES = 8 * 1024 * 1024
MAX_JUST_BINARY_BYTES = 32 * 1024 * 1024
MAX_JUST_ARCHIVE_ENTRIES = 128
MAX_JUST_ARCHIVE_CONTENT_BYTES = 16 * 1024 * 1024
BUN_RELEASE_REPOSITORY = "oven-sh/bun"
BUN_RELEASE_TAG = "bun-v1.4.5"
BUN_VERSION = "1.4.5"
BUN_ASSET_NAME = "bun-darwin-aarch64.zip"
MAX_BUN_ASSET_BYTES = 39_827_261
MAX_BUN_BINARY_BYTES = 88_661_024
HOST_ENVIRONMENT_KEYS = (
    "PATH", "HOME", "TMPDIR", "CARGO_HOME", "RUSTUP_HOME", "LANG", "LC_ALL",
    "LC_CTYPE", "LC_MESSAGES", "LC_COLLATE", "LC_NUMERIC", "LC_TIME", "TERM",
)
