# MeshCore vanity search

[Open the browser app](https://beala.github.io/meshcore-vanity/) to find a MeshCore identity whose public key starts with a chosen hex prefix. The browser runs the search locally using WebAssembly SIMD and Web Workers. No installation or account is required.

Choose 1–8 hex digits in the browser. MeshCore excludes first bytes 00 and ff. Each additional hex digit increases the expected search time by roughly 16×. Lower the worker count to leave CPU capacity for other applications. Browsers without WebAssembly SIMD load a scalar build of the same code, at roughly half speed in Chromium, and the page shows a notice.

## Performance comparisons

On the **Ryzen 9 9950X**, this project reached **1.87 billion candidates/s** with 32 threads. The fastest [MeshVanityKey](https://github.com/h3lix1/MeshVanityKey/tree/7931bd26b78f584a68d45979aaea21d4937021a3) CPU result on that processor was **279 million/s**. On the **Ryzen 7 PRO 8840U**, the fastest results were **325 million/s** and **64 million/s**, respectively. Both use incremental Ed25519 walks and batch inversion. This project's x86 worker also uses eight-way AVX-512 IFMA multiplication and shares work between symmetric point pairs.

All tables report medians of three runs in **millions of MeshCore prefix candidates per second**. A candidate is a prefix check. Only a match needs a complete identity for export. Different machines, background workloads and browser versions can change the results.

### Native CPU

#### Ryzen 9 9950X · 16 cores, 32 threads

| Threads | This project (M candidates/s) | MeshVanityKey release (M candidates/s) | MeshVanityKey tuned (M candidates/s) | Speedup over faster Rust build |
| ---: | ---: | ---: | ---: | ---: |
| 8 | 909.51 | 128.46 | 127.19 | 7.08× |
| 16 | 1,643.42 | 244.02 | 240.54 | 6.73× |
| 32 | 1,869.15 | 279.09 | 272.93 | 6.70× |

Moving from 16 to 32 threads increased this project's throughput by **13.7%**. Both CLIs ran directly on the processor. The timing excludes SSH setup and file transfer.

#### Ryzen 7 PRO 8840U · 8 cores, 16 threads

| Threads | This project (M candidates/s) | MeshVanityKey release (M candidates/s) | MeshVanityKey tuned (M candidates/s) | Speedup over faster Rust build |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 68.39 | 11.08 | 11.31 | 6.05× |
| 8 | 324.84 | 59.57 | 59.03 | 5.45× |
| 16 | 311.46 | 63.92 | 62.78 | 4.87× |

Moving from 8 to 16 threads reduced this project's throughput by **4.1%**. The two hardware threads on each physical core share execution resources. The best worker count depends on the processor and workload.

#### How we measured

The CLI runs rotated through the three builds using prefix `deadbeefcafe`. Rates include process startup and use actual attempts divided by wall time. The Rust builds used `cargo build --release --locked` with default settings and a second time with `-C target-cpu=znver5` on the 9950X or `-C target-cpu=native` on the 8840U. This project used public benchmark inputs on the 9950X and bounded searches on the 8840U. Different attempt caps kept durations comparable. On the 9950X, the eight-thread caps were 2^31 candidates here and 2^28 for MeshVanityKey. Both caps doubled for 16 and 32 threads. The eight-thread 8840U runs used these commands in the respective repositories.

```sh
./meshvanity --avx --threads 8 --prefix deadbeefcafe --limit 1073741824
./target/release/mtvanitykey meshcore deadbeefcafe --cpu-only --threads 8 --max-attempts 134217728 --json
```

These commands perform real searches. A rare hit can create a private key file or print secret material. For public test inputs in this project use `--benchmark` in place of `--limit`.

### Browser WASM

| Comparison | Browser | This project (M candidates/s) | Other engine (M candidates/s) | Speedup |
| --- | --- | ---: | ---: | ---: |
| MeshVanityKey | Chromium 156 | 50.53 | 15.06 | 3.36× |
| MeshVanityKey | Firefox 159 | 41.50 | 11.02 | 3.77× |
| [Gessaman](https://gessaman.com/mc-keygen/) | Chromium 156 | 41.63 | 5.40 | 7.71× |
| Gessaman | Firefox 159 | 39.20 | 5.72 | 6.86× |

All browser measurements used the Ryzen 7 PRO 8840U. Each row compares two engines in the same session. A common harness used 16 Web Workers, prefix `deadbeef` and three-second trials after warm-up. Rates exclude compilation and UI time. The MeshVanityKey comparison used a small wrapper around its [Rust Stepper](https://github.com/h3lix1/MeshVanityKey/blob/7931bd26b78f584a68d45979aaea21d4937021a3/src/stepper.rs) compiled with WASM SIMD enabled. The Gessaman comparison used its deployed WASM module in a separate session while a background backup was running.

### Other hardware

An earlier 32-thread remote build on a Ryzen 9 9950X reached **1.88 billion/s** end to end over SSH. On the same machine, [Gessaman's Python CLI](https://github.com/agessaman/meshcore-keygen/tree/cb1b4ea06544d69f04552074184dc97c55e44c65) reached approximately **1.39 million/s** using 32 workers. That CLI hashes a fresh seed and derives a full public key per attempt. Its rate uses the requested count and may undercount extra work at batch boundaries. The Python and browser versions are separate implementations.

The experimental QuadRF ECP5-25F ran at 105 MHz and measured **1.63 million/s** in the FPGA core, or **0.62 million/s** including setup and restoration for a 16,777,216-candidate job. This is a single board measurement.

[MeshVanityKey also supports CUDA and Metal](https://github.com/h3lix1/MeshVanityKey/tree/7931bd26b78f584a68d45979aaea21d4937021a3#performance). Its authors report 10.1 billion/s for a whole eight-character MeshCore search on an RTX 5090. We did not test either GPU backend.

## Private keys

The downloaded 64-byte file contains a clamped Ed25519 scalar and a signing nonce prefix in MeshCore's expanded private-key format. Keep it private. Do not import it as a seed or as a seed followed by a public key. Generate each identity with a fresh search. The search walks related scalars and discards the walk after a match.

This is an independent project. The code has compatibility tests against MeshCore v1.19.0 and has not had an independent security audit. For sensitive use, review the source and serve a trusted local copy. Anyone able to change a hosted page can change its key-generation code.

## Run the browser app locally

The checked-in docs directory is the complete static site. Run the following from the repository root and open http://127.0.0.1:8080/.

```sh
python3 -m http.server 8080 --bind 127.0.0.1 --directory docs
```

### Single-file version

[docs/meshcore-vanity.html](docs/meshcore-vanity.html) bundles the page, worker and WebAssembly module, with the license notices in a trailing comment. Upload it to any static host under any path, or open it directly from disk. It makes no network requests. Run `make standalone` after changing anything in docs/ to regenerate it, and `make standalone-test` (needs the Python `playwright` package, Chromium and libsodium) to check a search and export from both `file://` and a served subdirectory.

Use `make -B wasm` to rebuild both modules with Git, GNU Make, Clang and wasm-ld. Run `make wasm-test` with Node.js 22, Python 3 and libsodium installed. The tests compare the four-lane multiplier with Python integers, projected public keys with libsodium, and temporary browser exports with their derived public keys.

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

Substitute an SSH login or a meshvanity alias, configured for noninteractive authentication.

To save hosts, create `~/.config/meshvanity/config` (or point `MESHVANITY_CONFIG` at another file). It stays outside the checkout. A `--remote` value without a matching section is used as a plain SSH login. `wrap` is an optional command prefix run on the login host, for example to enter a Proxmox container. `threads` sets the alias default.

```ini
[remote fast]
login = root@proxmox
wrap = pct exec 100 --
threads = 32

[board]
login = user@board
```

`./meshvanity --remote fast --prefix deadbeef` then runs the helper inside container 100. `tests/remote-speed.sh fast` times a fixed public workload on the same target. The local x86-64 Linux build packages a temporary helper and runtime libraries. Use a trusted Linux host with compatible glibc, AVX-512 support, Bash, tar, GNU coreutils and executable temporary storage. The remote process receives public starting points, prefix and work counts. Private material stays local. The client verifies the returned hit and a checkpoint locally. A faulty host can still miss matches.

### Experimental QuadRF FPGA

`make rtl` runs Verilator tests without a board. Use a recent Verilator 5 on PATH. To synthesize the 105 MHz ECP5-25F design use OSS CAD Suite with Yosys, nextpnr-ecp5, ecppll and ecppack. Run `fpga/build.sh` locally or `fpga/build.sh --remote ALIAS|USER@HOST` over SSH. Add `FREQ_MHZ SEED` to sweep other placements; only the reviewed 105 MHz seed 11 image is copied to build/top.svf. Set `OSS_CAD_SUITE` if the suite is not on PATH or in /opt/oss-cad-suite. The script checks timing, SRAM instructions and a pinned image digest. Toolchain differences can produce a different digest. Only the reviewed image is accepted.

The hardware backend targets a specific Raspberry Pi 5, DietPi and QuadRF configuration. Review the pin constraints, factory image hash, cooling, service names and scripts before use. The board needs noninteractive sudo for the staged script. A run temporarily stops the GUI, unloads the CSI module, changes active cooling and programs volatile FPGA SRAM. It checks TX is off, attempts factory restoration on exit and leaves flash, OTP and boot files untouched. If restoration is unconfirmed, reboot and verify factory operation.

```sh
make
./meshvanity --fpga --prefix dead --benchmark 1048576   # board login from [board] or MESH_HOST
```

## Development tools

- `make profile` profiles FPGA microcode variants in Verilator, including the earlier design in fpga/v2.
- `make board-test` and `tests/physical.sh` run hardware regressions on public inputs. They need the board login and, for the latter, an authenticated `MESH_SOCKET`.
- `python3 tests/browser_bench.py` compares WASM engines in Chromium and Firefox. `--smoke` runs a quick search instead.
- `python3 tests/gessaman_remote.py ALIAS|USER@HOST` repeats the Python CLI comparison on a remote host and needs root there.
- gpu/ holds the Vulkan experiment described in its README.

## Implementation

Symmetric Edwards point pairs share intermediate products. A batch inversion recovers affine coordinates, and prefix checks use the encoded y coordinate. The browser processes four field elements per SIMD vector and uses a Karatsuba split with 75 partial products per lane. The native worker uses eight AVX-512 lanes. Reported rates count candidate prefixes. Only hits require a complete private-key export.

## License

This project's original code, including the browser app, CLI and FPGA design, is available under the [MIT License](LICENSE). Third-party code retains its own licenses and copyright notices.

- The browser binary incorporates Orson Peters' Ed25519 arithmetic from MeshCore. Keep the [Ed25519 license](docs/ed25519-license.txt), [MeshCore MIT notice](docs/meshcore-license.txt) and [project MIT notice](docs/license.txt) with the static site.
- Native builds fetch [MeshCore](https://github.com/meshcore-dev/MeshCore/tree/a2921870ce519bc05db29e1a8aa6d717ba19624c) and [Arduino Cryptography Library](https://github.com/rweather/arduinolibs/tree/61e84b220fc8dfe83c2e04716d0fa88cfaddadf6/libraries/Crypto). Keep the applicable upstream notices when redistributing compiled software, including any shared libraries packaged for remote execution.
