#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
exec uv run --extra dev graph-builder write --config graph-builder.toml
