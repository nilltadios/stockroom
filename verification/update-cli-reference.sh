#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
mkdir -p schemas
./target/debug/stockroom-cli commands --json > schemas/commands.json
./target/debug/stockroom-cli schema > schemas/request.json
./target/debug/stockroom-cli ui commands > schemas/ui-commands.json
./target/debug/stockroom-cli ui schema > schemas/ui-request.json
