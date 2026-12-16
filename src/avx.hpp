#pragma once
#include "reference.hpp"
struct WalkResult {
    unsigned first;
    unsigned matches;
    uint64_t checkpoint;
};
// Public input only. Count must be nonzero, divisible by 32.
WalkResult search_avx(const vanity::Bytes<32>& start, const std::string& hex,
                      unsigned count, int threads);
