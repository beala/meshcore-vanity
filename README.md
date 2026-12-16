# MeshCore vanity search

[Open the browser app](https://beala.github.io/meshcore-vanity/) to find a MeshCore identity whose public key starts with a chosen hex prefix. The browser runs the search locally using WebAssembly SIMD and Web Workers. No installation or account is required.

Choose 1–8 hex digits in the browser. MeshCore excludes first bytes 00 and ff. Each additional hex digit increases the expected search time by roughly 16×. Lower the worker count to leave CPU capacity for other applications.

## Private keys

The downloaded 64-byte file contains a clamped Ed25519 scalar and a signing nonce prefix in MeshCore's expanded private-key format. Keep it private. Do not import it as a seed or as a seed followed by a public key. Generate each identity with a fresh search. The search walks related scalars and discards the walk after a match.

This is an independent project. The code has compatibility tests against MeshCore v1.19.0 and has not had an independent security audit. For sensitive use, review the source and serve a trusted local copy. Anyone able to change a hosted page can change its key-generation code.

## Run the browser app locally

The checked-in docs directory is the complete static site. Run the following from the repository root and open http://127.0.0.1:8080/.

```sh
python3 -m http.server 8080 --bind 127.0.0.1 --directory docs
```

Use `make -B wasm` to rebuild with Git, GNU Make, Clang and wasm-ld. Run `make wasm-test` with Node.js 22, Python 3 and libsodium installed. The tests compare the four-lane multiplier with Python integers, projected public keys with libsodium, and temporary browser exports with their derived public keys.

## Linux CLI

Build with Bash, Git, Make, Python 3.10+, GCC/G++ with OpenMP and libsodium development headers. The build fetches pinned revisions of [MeshCore](https://github.com/meshcore-dev/MeshCore) and [Arduino Cryptography Library](https://github.com/rweather/arduinolibs). The fast native worker requires AVX-512 IFMA, DQ and BW. Run these commands separately.

```sh
make test
make avx-test
./meshvanity --avx --prefix deadbeef --benchmark 1073741824
./meshvanity --avx --prefix deadbe --output ~/meshcore-deadbe.key
```

The CLI accepts 1–64 hex digits. Benchmark mode uses public test inputs and never saves a key. A normal search creates a new 0600 file outside the checkout, by default in your home directory. Use `--limit COUNT` to bound the search. Both counts must be positive multiples of 32. Exit status 3 means the limit was reached without a match. The initial ETA uses example hardware rates and updates from observed speed.

### Remote CPU

```sh
make client-test
./meshvanity --remote user@compute --threads 16 --prefix deadbeef --benchmark 1073741824
```

Substitute an SSH login or host alias configured for noninteractive authentication. The local x86-64 Linux build packages a temporary helper and runtime libraries. Use a trusted Linux host with compatible glibc, AVX-512 support, Bash, tar, GNU coreutils and executable temporary storage. The remote process receives public starting points, prefix and work counts. Private material stays local. The client verifies the returned hit and a checkpoint locally. A faulty host can still miss matches.

### Experimental QuadRF FPGA

`make rtl` runs Verilator tests without a board. Use a recent Verilator 5 on PATH. To synthesize the 105 MHz ECP5-25F design use OSS CAD Suite with Yosys, nextpnr-ecp5, ecppll and ecppack. Run `fpga/build.sh` locally or `fpga/build.sh --remote user@builder` over SSH. The script checks timing, SRAM instructions and a pinned image digest. Toolchain differences can produce a different digest. Only the reviewed image is accepted.

The hardware backend targets a specific Raspberry Pi 5, DietPi and QuadRF configuration. Review the pin constraints, factory image hash, cooling, service names and scripts before use. The board needs noninteractive sudo for the staged script. A run temporarily stops the GUI, unloads the CSI module, changes active cooling and programs volatile FPGA SRAM. It checks TX is off, attempts factory restoration on exit and leaves flash, OTP and boot files untouched. If restoration is unconfirmed, reboot and verify factory operation.

```sh
make
MESH_HOST=user@board ./meshvanity --fpga --prefix dead --benchmark 1048576
```

## Implementation

Symmetric Edwards point pairs share intermediate products. A batch inversion recovers affine coordinates, and prefix checks use the encoded y coordinate. The browser processes four field elements per SIMD vector and uses a Karatsuba split with 75 partial products per lane. The native worker uses eight AVX-512 lanes. Reported rates count candidate prefixes. Only hits require a complete private-key export.

The WASM binary includes Ed25519 arithmetic by Orson Peters from the pinned MeshCore tree. See its [license notice](docs/ed25519-license.txt).
