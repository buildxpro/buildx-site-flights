#!/bin/sh
# Builds web/siteflights.wasm (not committed). Set BLOOD to use a specific toolchain.
set -eu
cd "$(dirname "$0")/.."
"${BLOOD:-blood}" build siteflights.wasm.c_run --target wasm32-unknown-unknown --emit cdylib --release -o web/siteflights.wasm
ls -l web/siteflights.wasm
