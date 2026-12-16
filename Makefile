CXXFLAGS ?= -O3 -Wall -Wextra
.PHONY: all test rtl board-test profile
all: build/meshvanity build/worker

build/meshvanity: src/meshvanity.cpp src/reference.hpp
	mkdir -p build
	$(CXX) $(CXXFLAGS) -std=c++17 $< -lsodium -o $@

build/worker: src/walk.cpp src/worker.cpp src/reference.hpp tests/compat.cpp tests/reimport.cpp tests/compat.sh
	tests/compat.sh

test: build/meshvanity
	tests/compat.sh
	./build/meshvanity --prefix D75 --benchmark 1000
	python3 tests/failures.py
	python3 tests/eta.py

rtl: build/worker
	tests/rtl.sh

# Needs the board login (MESH_HOST or [board] in the meshvanity config).
board-test: build/worker
	PYTHONPATH=fpga python3 tests/board.py

profile:
	tests/profile.sh
.PHONY: avx
avx:
	BUILD_AVX=1 tests/compat.sh

.PHONY: avx-test
avx-test: avx
	$(CXX) -std=c++17 -O3 -fwrapv -mavx512ifma -mavx512dq -mavx512bw -fopenmp -Ibuild/math tests/avx_field.cpp build/math/ge.o build/math/fe.o -lsodium -o build/avx-field
	python3 tests/avx_check.py

.PHONY: remote-avx
remote-avx:
	BUILD_PUBLIC=1 tests/compat.sh

.PHONY: client-test
client-test: remote-avx
	python3 tests/public_client.py
	python3 tests/remote_alias.py

WASM_BUILD = clang --target=wasm32 -O3 -flto -fwrapv -nostdlib -Ibuild/websrc $< build/websrc/fe.c build/websrc/ge.c -Wl,--no-entry,--export=init,--export=scan,--export=origin,--export=prefixes,--export=public_key -o $@
.PHONY: wasm
wasm: docs/walk.wasm docs/walk-scalar.wasm
docs/walk.wasm: web/walk.c web/field.h Makefile build/websrc/ge.c
	$(WASM_BUILD) -msimd128
# Fallback for browsers without WebAssembly SIMD.
docs/walk-scalar.wasm: web/walk.c web/field.h Makefile build/websrc/ge.c
	$(WASM_BUILD) -mcpu=mvp

build/websrc/ge.c:
	mkdir -p build/websrc
	@set -e; repo="$${MESHCORE_REPO:-build/MeshCore}"; rev=a2921870ce519bc05db29e1a8aa6d717ba19624c; \
	if ! git -C "$$repo" cat-file -e "$$rev^{commit}" 2>/dev/null; then \
		repo=build/MeshCore; git init -q "$$repo"; \
		git -C "$$repo" fetch --depth=1 https://github.com/meshcore-dev/MeshCore.git "$$rev"; \
	fi; \
	git -C "$$repo" archive "$$rev" lib/ed25519 > build/websrc.tar
	tar -xf build/websrc.tar -C build/websrc --strip-components=2
	cp build/websrc/license.txt docs/ed25519-license.txt

.PHONY: wasm-test
wasm-test: wasm
	clang --target=wasm32 -msimd128 -O3 -flto -fwrapv -nostdlib -Ibuild/websrc tests/wasm_field.c -Wl,--no-entry,--export=inputs,--export=multiply -o build/field.wasm
	clang --target=wasm32 -mcpu=mvp -O3 -flto -fwrapv -nostdlib -Ibuild/websrc tests/wasm_field.c -Wl,--no-entry,--export=inputs,--export=multiply -o build/field-scalar.wasm
	python3 tests/wasm_field.py build/field.wasm
	python3 tests/wasm_field.py build/field-scalar.wasm
	python3 tests/wasm_check.py docs/walk.wasm
	python3 tests/wasm_check.py docs/walk-scalar.wasm
	python3 tests/browser_bench.py --smoke

.PHONY: standalone
standalone:
	python3 tools/standalone.py

.PHONY: standalone-test
standalone-test: standalone
	python3 tests/standalone.py
