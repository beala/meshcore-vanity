#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build/public
g++ -std=c++17 -O3 -fwrapv -mavx512ifma -mavx512dq -mavx512bw -mpopcnt -mprefer-vector-width=512 -fopenmp \
    -DWALK_SIZE=8192 -Ibuild/math src/public_walk.cpp src/avx.cpp build/math/{ge,fe}.o \
    -lsodium -o build/public/public-walk
# Package only the runtime dependencies of this freshly compiled worker.
libs=()
while read -r name path; do
    cp -L "$path" "build/public/$name"
    libs+=("$name")
done < <(ldd build/public/public-walk | awk '/lib(sodium|gomp|stdc\+\+|gcc_s)\.so/ && $3 ~ /^\// {print $1,$3}')
tar -C build/public -czf build/public-walk.tar.gz public-walk "${libs[@]}"
