#!/usr/bin/env bash

# Tux3 OpenViBE runtime configuration.
# Usage: source scripts/shell/setup_environment.sh

# Override TUX3_OV_ROOT for a different installation.
export TUX3_OV_ROOT="${TUX3_OV_ROOT:-$HOME/OpenVibe/openvibe-3.6.0-python312-test}"

if [[ ! -x "$TUX3_OV_ROOT/openvibe-designer-3.6.0" ]]; then
    echo "ERROR: OpenViBE executable not found in $TUX3_OV_ROOT" >&2
    return 1
fi

export OV_PATH_ROOT="$TUX3_OV_ROOT"
export OV_PATH_BIN="$TUX3_OV_ROOT"
export OV_PATH_LIB="$TUX3_OV_ROOT/lib"
export OV_PATH_DATA="$TUX3_OV_ROOT/share/openvibe"

export LD_LIBRARY_PATH="$TUX3_OV_ROOT/lib:$TUX3_OV_ROOT/lib_miniconda3:$TUX3_OV_ROOT/lib_bonux"

export OPENVIBE_DESIGNER="$TUX3_OV_ROOT/openvibe-designer-3.6.0"

echo "Tux3 OpenViBE environment configured"
echo "OpenViBE: $OPENVIBE_DESIGNER"
