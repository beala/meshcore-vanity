#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
root=$PWD
revision=a2921870ce519bc05db29e1a8aa6d717ba19624c
mkdir -p build
repo=${MESHCORE_REPO:-$root/build/MeshCore}
if ! git -C "$repo" cat-file -e "$revision^{commit}" 2>/dev/null; then
    git init -q build/MeshCore
    repo=$root/build/MeshCore
    git -C "$repo" fetch --depth=1 https://github.com/meshcore-dev/MeshCore.git "$revision:refs/tags/compat-1.19.0"
fi
crypto=61e84b220fc8dfe83c2e04716d0fa88cfaddadf6
if ! git -C build/arduinolibs cat-file -e "$crypto^{commit}" 2>/dev/null; then
    git init -q build/arduinolibs
    git -C build/arduinolibs fetch --depth=1 https://github.com/rweather/arduinolibs.git "$crypto"
fi
work=$(mktemp -d "$root/build/test.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
git -C "$repo" archive "$revision" src lib/ed25519 test/mocks/Stream.h | tar x -C "$work"
mkdir "$work/crypto"
git -C build/arduinolibs archive "$crypto:libraries/Crypto" | tar xf - -C "$work/crypto"
cd "$work"
# The native mock omits println, which LocalIdentity::printTo references.
sed 's|//size_t println|size_t println|' test/mocks/Stream.h > Stream.h
flags=(-O2 -ffunction-sections -fdata-sections -fwrapv)
cc "${flags[@]}" -DED25519_NO_SEED -c lib/ed25519/{fe,ge,key_exchange,keypair,sc,sha512,sign}.c
c++ -std=c++17 "${flags[@]}" -I. -Isrc -Ilib/ed25519 -Icrypto -c \
    src/{Identity,Utils}.cpp crypto/{Crypto,Ed25519,Curve25519,BigNumberUtil,Hash,SHA512}.cpp
for target in tests/compat tests/reimport src/worker; do
    name=${target##*/}
    c++ -std=c++17 "${flags[@]}" -I. -Isrc "$root/$target.cpp" *.o -Wl,--gc-sections -lsodium -o "$name"
done
./compat
mv reimport "$root/build/reimport"
mv worker "$root/build/worker"
c++ -std=c++17 -O3 -Ilib/ed25519 "$root/src/walk.cpp" ge.o fe.o -lsodium -o walk
mv walk "$root/build/walk"
mkdir -p "$root/build/math"
cp fe.o ge.o lib/ed25519/{fe.h,ge.h,fixedint.h} "$root/build/math/"
if [[ ${BUILD_AVX:-0} == 1 ]]; then
    size=${WALK_SIZE:-8192}
    "$root/tests/compile-avx.sh" "$size"
    c++ -std=c++17 "${flags[@]}" -I. -Isrc -DWITH_AVX -DWALK_SIZE="$size" \
        "$root/src/worker.cpp" "$root/build/avx-$size.o" *.o -fopenmp -Wl,--gc-sections -lsodium -o avx
    mv avx "$root/build/avx"
fi
if [[ ${BUILD_PUBLIC:-0} == 1 ]]; then
    c++ -std=c++17 "${flags[@]}" -I. -Isrc -DPUBLIC_CLIENT -DWALK_SIZE=8192 \
        "$root/src/worker.cpp" *.o -Wl,--gc-sections -lsodium -o client
    mv client "$root/build/client"
    "$root/tests/build-public.sh"
fi
