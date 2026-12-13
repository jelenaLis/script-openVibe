#!/usr/bin/env bash

set -euo pipefail
umask 077

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

if [[ $# -lt 2 || "${1:-}" != "--participant" ]]; then
    echo "Usage: $0 --participant ID [--plan]"
    exit 1
fi

PARTICIPANT="$2"
shift 2

MODE="${1:-}"

if [[ $# -gt 1 || ( -n "$MODE" && "$MODE" != "--plan" ) ]]; then
    echo "Invalid arguments"
    exit 1
fi

if [[ ! "$PARTICIPANT" =~ ^[A-Za-z0-9_-]+$ ]]; then
    echo "Invalid participant identifier"
    exit 1
fi

REGISTRY="${TUX3_PARTICIPANT_DIR:-$ROOT/signals/participants}"
EEG_ROOT="${TUX3_EEG_DIR:-$ROOT/signals/real-eeg}"

CALIBRATION="$EEG_ROOT/$PARTICIPANT/calibration"

# Prevent simultaneous managed acquisition sessions.
if [[ "$MODE" != "--plan" ]]; then
    if [[ ! -d "$CALIBRATION" ]]; then
        echo "ERROR: Calibration directory missing" >&2
        exit 1
    fi

    exec 9>"$EEG_ROOT/.acquisition.lock"

    if ! flock -n 9; then
        echo "ERROR: Another acquisition is running" >&2
        exit 1
    fi
fi

ORIGINAL="$ROOT/scenarios/real-eeg/01-calibration.xml"
RUNTIME="$CALIBRATION/acquisition-runtime.xml"

python3 - "$REGISTRY" "$PARTICIPANT" "$CALIBRATION" \
    "$ORIGINAL" "$RUNTIME" "$MODE" <<'PY'
import sqlite3
import sys
from pathlib import Path
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

registry, pid, calibration, original, runtime, mode = sys.argv[1:]

database = Path(registry).resolve() / "participants.sqlite"
calibration = Path(calibration).resolve()
original = Path(original).resolve()
runtime = Path(runtime).resolve()

if not database.is_file():
    raise SystemExit("ERROR: Registry not found")

with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as db:
    row = db.execute(
        "SELECT proposed_group, assigned_group, scores "
        "FROM participants WHERE id=?",
        (pid,)
    ).fetchone()

if row is None:
    raise SystemExit("ERROR: Unknown participant")

if any(value is not None for value in row):
    raise SystemExit("ERROR: Baseline already recorded or randomized")

if not calibration.is_dir():
    raise SystemExit("ERROR: Calibration directory missing")

recordings = sorted(
    calibration.glob("motor-imagery-csp-1-acquisition-*_EEG.gdf")
)

if len(recordings) >= 2:
    raise SystemExit("ERROR: Two calibration recordings already exist")

text = original.read_text()

old = "${Player_ScenarioDirectory}/../../signals/real-eeg/"

if text.count(old) != 7:
    raise SystemExit("ERROR: Unexpected scenario structure")

text = text.replace(old, escape(str(calibration) + "/"))

for token in (
    "${Player_ScenarioDirectory}",
    "${__volatile_ScenarioDir}"
):
    text = text.replace(
        token,
        escape(str(original.parent))
    )

ET.fromstring(text)

print("\n=== TUX3 CALIBRATION ACQUISITION ===")
print(f"Participant: {pid}")
print(f"Calibration directory: {calibration}")
print(f"Existing EEG recordings: {len(recordings)}")
print(f"Next recording: {len(recordings) + 1} of 2")
print(f"Runtime scenario: {runtime}")

if mode == "--plan":
    print("Planning mode: no scenario written or started")
else:
    runtime.write_text(text)
    print("Participant-specific scenario generated")
PY

if [[ "$MODE" == "--plan" ]]; then
    exit 0
fi

source scripts/shell/setup_environment.sh

LOG="$CALIBRATION/acquisition-$(date +%Y%m%d-%H%M%S-%N).log"

echo "Acquisition log: $LOG"

"$OPENVIBE_DESIGNER" \
    --no-session-management \
    --open "$RUNTIME" \
    2>&1 | tee "$LOG"
