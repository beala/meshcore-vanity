#!/bin/bash
# Time the AVX-512 build on an SSH host or alias with a fixed, public-only workload.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ $# == 1 ]] || { echo 'Usage: tests/remote-speed.sh ALIAS|USER@HOST' >&2; exit 2; }
[[ -f build/math/ge.o ]] || tests/compat.sh >/dev/null
mkdir -p build/public
g++ -std=c++17 -O3 -fwrapv -mavx512ifma -mavx512dq -mavx512bw -mpopcnt -mprefer-vector-width=512 -fopenmp \
    -DWALK_SIZE=8192 -Ibuild/math tests/public_speed.cpp src/avx.cpp build/math/{ge,fe}.o \
    -lsodium -o build/public/public-speed
libs=()
while read -r name path; do
    cp -L "$path" "build/public/$name"
    libs+=("$name")
done < <(ldd build/public/public-speed | awk '/lib(sodium|gomp|stdc\+\+|gcc_s)\.so/ && $3 ~ /^\// {print $1,$3}')
tar -C build/public -cf - public-speed "${libs[@]}" | python3 remote.py run "$1" 'set -e
    d=$(mktemp -d /tmp/mesh-public.XXXXXXXX)
    trap '\''rm -rf -- "$d"'\'' EXIT
    cd "$d"
    tar xf -
    export LD_LIBRARY_PATH=. OMP_PLACES=cores OMP_PROC_BIND=spread
    for n in 16 32 16; do ./public-speed $n; done'
