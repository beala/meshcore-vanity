#pragma once
#include <sodium.h>
#include <algorithm>
#include <array>
#include <cstdint>
#include <stdexcept>
#include <string>

namespace vanity {
template<size_t N> using Bytes = std::array<uint8_t, N>;

inline void expand(const Bytes<32>& seed, Bytes<64>& secret) {
    crypto_hash_sha512(secret.data(), seed.data(), seed.size());
    secret[0] &= 248;
    secret[31] &= 63;
    secret[31] |= 64;
}

inline bool derive(const Bytes<64>& secret, Bytes<32>& pub) {
    return crypto_scalarmult_ed25519_base_noclamp(pub.data(), secret.data()) == 0;
}

class Prefix {
    Bytes<32> pattern{};
    size_t digits;
public:
    explicit Prefix(std::string hex) : digits(hex.size()) {
        if (!digits || digits > 64) throw std::invalid_argument("expected 1 to 64 hex digits");
        if (digits % 2) hex += '0';
        if (sodium_hex2bin(pattern.data(), pattern.size(), hex.data(), hex.size(),
                           nullptr, nullptr, nullptr) != 0)
            throw std::invalid_argument("invalid hex digit");
        if (digits >= 2 && (pattern[0] == 0 || pattern[0] == 255))
            throw std::invalid_argument("MeshCore rejects 00 and ff");
    }
    bool matches(const Bytes<32>& pub) const {
        if (pub[0] == 0 || pub[0] == 255) return false;
        size_t i = digits / 2;
        return std::equal(pattern.begin(), pattern.begin()+i, pub.begin()) &&
            (!(digits % 2) || (pub[i] >> 4) == (pattern[i] >> 4));
    }
};
}
