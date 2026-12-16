#!/bin/bash
set -eo pipefail
cd "$(dirname "$0")/.."
if ! command -v verilator >/dev/null && [[ -f ${OSS_CAD_SUITE:-/opt/oss-cad-suite}/environment ]]; then
    source "${OSS_CAD_SUITE:-/opt/oss-cad-suite}/environment"
fi
mkdir -p build
cd build
python3 ../fpga/v2/program.py
verilator --cc --build -j 4 --Mdir obj_profile --top-module core \
    --exe ../tests/profile.cpp ../fpga/v2/field.sv ../fpga/v2/core.sv >profile-build.log
PYTHONPATH=../fpga/v2:../fpga python3 ../tests/profile_core.py
PYTHONPATH=../fpga python3 ../tests/alternatives.py
python3 ../fpga/program.py
verilator --cc --build -j 4 --Mdir obj_paired --top-module core \
    --exe ../tests/paired_profile.cpp ../fpga/field.sv ../fpga/core.sv >paired-build.log
PYTHONPATH=../fpga python3 ../tests/paired_profile.py
