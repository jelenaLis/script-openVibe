#!/usr/bin/env bash

set -e
set -o pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

source scripts/shell/setup_environment.sh

export OPENVIBE_DATA_DIR="${OPENVIBE_DATA_DIR:-$ROOT/signals/real-eeg}"
export OPENVIBE_CV_DIR="${OPENVIBE_CV_DIR:-$ROOT/cross_valid/real-eeg}"

mkdir -p "$OPENVIBE_DATA_DIR"

LOG="$OPENVIBE_DATA_DIR/pipeline-$(date +%Y%m%d-%H%M%S-%N).log"

echo "Calibration log: $LOG"

Rscript main.R "$@" 2>&1 | tee "$LOG"
