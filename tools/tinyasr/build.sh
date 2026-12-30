#!/usr/bin/env bash
# Rebuild shorts/bin/tinyasr-run-x86_64-linux (needs Rust: https://rustup.rs).
# Linked against musl, so one file runs on any 64-bit x86 Linux.
set -euo pipefail
cd "$(dirname "$0")"
T=x86_64-unknown-linux-musl
rustup target add "$T"
cargo build --release --locked --target "$T" --target-dir "${CARGO_TARGET_DIR:-target}"
install -m 755 "${CARGO_TARGET_DIR:-target}/$T/release/tinyasr-run" ../../shorts/bin/tinyasr-run-x86_64-linux
