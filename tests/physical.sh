#!/usr/bin/env bash
# Hardware regression. Uses only public benchmark inputs and an existing SSH socket.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${MESH_SOCKET:?set an authenticated control socket}"
make board-test
./meshvanity --fpga --benchmark 1048576 --prefix dead | tee build/hw-prefix.log
grep -q '1,048,576 raw .*matches 15$' build/hw-prefix.log
./meshvanity --fpga --benchmark 16777216 --prefix deadbeef | tee build/hw-speed.log
grep -q '16,777,216 raw .*matches 0$' build/hw-speed.log
