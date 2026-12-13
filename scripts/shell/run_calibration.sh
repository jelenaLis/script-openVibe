#!/usr/bin/env bash

set -e
set -o pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

source scripts/shell/setup_environment.sh

export OPENVIBE_DATA_DIR="${OPENVIBE_DATA_DIR:-$ROOT/signals/real-eeg}"
export OPENVIBE_CV_DIR="${OPENVIBE_CV_DIR:-$ROOT/cross_valid/real-eeg}"

if [[ "${1:-}" == "--participant" ]]; then

    if [[ $# -lt 2 ]]; then
        echo "ERROR: Missing participant identifier" >&2
        exit 1
    fi

    PARTICIPANT="$2"
    shift 2

    if [[ ! "$PARTICIPANT" =~ ^[A-Za-z0-9_-]+$ ]]; then
        echo "ERROR: Invalid participant identifier" >&2
        exit 1
    fi

    if [[ "${1:-}" != --session || ! "${2:-}" =~ ^[1-9][0-9]*$ ]]; then echo "Session required"; exit 1; fi
    SESSION="$2"; shift 2
    OPENVIBE_DATA_DIR="$(scripts/shell/participant.sh session "$PARTICIPANT" "$SESSION")"
    export OPENVIBE_DATA_DIR
    export OPENVIBE_CV_DIR="$OPENVIBE_DATA_DIR/cross_validation"

    if [[ ! -d "$OPENVIBE_DATA_DIR" ]]; then
        echo "ERROR: Participant calibration directory missing" >&2
        exit 1
    fi

    echo "Participant: $PARTICIPANT"
    echo "Calibration directory: $OPENVIBE_DATA_DIR"
    echo "Cross-validation directory: $OPENVIBE_CV_DIR"

fi

mkdir -p "$OPENVIBE_DATA_DIR"

LOG="$OPENVIBE_DATA_DIR/pipeline-$(date +%Y%m%d-%H%M%S-%N).log"

echo "Calibration log: $LOG"

Rscript main.R "$@" 2>&1 | tee "$LOG"
