#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
size=${1:-8192}
flags=(-std=c++17 -O3 -fwrapv -mavx512ifma -mavx512dq -mavx512bw -mpopcnt -fopenmp -Ibuild/math "-DWALK_SIZE=$size")
g++ "${flags[@]}" -c src/avx.cpp -o "build/avx-$size.o"
g++ "${flags[@]}" tests/avx.cpp "build/avx-$size.o" build/math/{ge,fe}.o -lsodium -o "build/bench-$size"
