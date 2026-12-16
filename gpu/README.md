# Integrated GPU experiment

This is a standalone public benchmark for the Radeon 780M. It needs a
Vulkan driver with shaderInt64, glslc, Python, libsodium and the Python
vulkan bindings. From the project root in fish run

```fish
mkdir -p build
uv venv build/vk-env
uv pip install --python build/vk-env/bin/python vulkan==1.3.275.1
build/vk-env/bin/python gpu/bench.py 128
```

The argument is 1–256 groups of 4,096 public candidates. The shader uses
64 threads per group, two symmetric points per offset and 64 denominators
per invocation. It returns the first four bytes of every public key.
Three timed dispatches repeat the same deterministic input. Reported rates
include queue submission and synchronization. Shader compilation, generating
the public inputs, memory setup and verification are excluded. Each prefix
from the final dispatch is compared to independent libsodium scalar
multiplication. A large run spends most of its wall time on that check.

This experiment has no access to production secrets or the identity writer.
The tested 128-group job measured 35–48 million/s for the GPU portion.
Use the AVX backend for an actual search on this machine.
