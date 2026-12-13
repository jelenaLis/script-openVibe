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

    REGISTRY="${TUX3_PARTICIPANT_DIR:-$ROOT/signals/participants}"
    EEG_ROOT="${TUX3_EEG_DIR:-$ROOT/signals/real-eeg}"

    python3 - "$REGISTRY" "$PARTICIPANT" <<'CHECK'
import sqlite3
import sys
from pathlib import Path

database = Path(sys.argv[1]).resolve() / "participants.sqlite"
pid = sys.argv[2]

if not database.is_file():
    raise SystemExit("ERROR: Participant registry not found")

with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as db:
    row = db.execute(
        "SELECT proposed_group, assigned_group FROM participants WHERE id=?",
        (pid,)
    ).fetchone()

if row is None:
    raise SystemExit("ERROR: Unknown participant")

if any(value is not None for value in row):
    raise SystemExit("ERROR: Participant already randomized")
CHECK

    export OPENVIBE_DATA_DIR="$EEG_ROOT/$PARTICIPANT/calibration"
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
