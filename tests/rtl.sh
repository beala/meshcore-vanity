#!/bin/bash
set -eo pipefail
cd "$(dirname "$0")/.."
if ! command -v verilator >/dev/null && [[ -f ${OSS_CAD_SUITE:-/opt/oss-cad-suite}/environment ]]; then
    source "${OSS_CAD_SUITE:-/opt/oss-cad-suite}/environment"
fi
mkdir -p build
cd build
python3 ../fpga/program.py
for top in field core; do
    verilator --cc --build -j 4 --Mdir "obj_$top" --top-module "$top" ../fpga/{field,core}.sv
done
inc=$(verilator --getenv VERILATOR_ROOT)/include
g++ -O2 -Iobj_core -Iobj_field -I"$inc" -I"$inc/vltstd" ../tests/rtl.cpp obj_{core/Vcore,field/Vfield}__ALL.a obj_core/libverilated.a -pthread -o rtl
PYTHONPATH=../fpga python3 ../tests/rtl.py
python3 ../tests/handshake.py
