#include "../src/reference.hpp"
#include <Identity.h>
#include <cassert>
#include <iostream>

using namespace vanity;
using mesh::LocalIdentity;

template<size_t N> Bytes<N> decode(const std::string& hex) {
    Bytes<N> out;
    assert(hex.size() == 2*N);
    assert(sodium_hex2bin(out.data(), N, hex.data(), hex.size(), nullptr, nullptr, nullptr) == 0);
    return out;
}

struct Fixture : mesh::RNG {
    Bytes<32> seed;
    explicit Fixture(Bytes<32> value) : seed(value) {}
    void random(uint8_t* dest, size_t n) override {
        assert(n == seed.size());
        std::copy(seed.begin(), seed.end(), dest);
    }
};

LocalIdentity roundtrip(Fixture& rng, const Bytes<32>& expected) {
    Bytes<64> secret, exported, parsed;
    Bytes<32> pub;
    expand(rng.seed, secret);
    assert(derive(secret, pub) && pub == expected);
    LocalIdentity original(&rng);
    assert(original.matches(pub.data()));
    assert(original.writeTo(exported.data(), 63) == 0);
    assert(original.writeTo(exported.data(), 64) == 64 && exported == secret);

    // Same conversion, validation and binary import as CommonCLI.
    char hex[129];
    sodium_bin2hex(hex, sizeof hex, secret.data(), secret.size());
    assert(mesh::Utils::fromHex(parsed.data(), 64, hex));
    assert(parsed == secret && LocalIdentity::validatePrivateKey(parsed.data()));
    LocalIdentity imported;
    imported.readFrom(parsed.data(), parsed.size());
    assert(imported.matches(expected.data()));
    assert(imported.writeTo(exported.data(), 64) == 64 && exported == secret);
    hex[127] = 0;
    assert(!mesh::Utils::fromHex(parsed.data(), 64, hex));
    return imported;
}

int main() {
    assert(sodium_init() >= 0);
    // RFC 8032 section 7.1, tests 1 and 2. Public fixtures only.
    Fixture alice(decode<32>("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60"));
    Fixture bob(decode<32>("4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb"));
    auto pub = decode<32>("d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a");
    auto a = roundtrip(alice, pub);
    auto b = roundtrip(bob, decode<32>("3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c"));
    Bytes<64> sig{};
    uint8_t empty = 0;
    a.sign(sig.data(), &empty, 0);
    assert(sig == decode<64>("e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e06522490155"
                             "5fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b"));
    assert(a.verify(sig.data(), &empty, 0));
    assert(crypto_sign_verify_detached(sig.data(), &empty, 0, pub.data()) == 0);
    sig[0] ^= 1;
    assert(!a.verify(sig.data(), &empty, 0));

    Bytes<32> ab{}, ba{}, xpub{}, independent{};
    a.calcSharedSecret(ab.data(), b);
    b.calcSharedSecret(ba.data(), a);
    assert(ab == ba && ab != Bytes<32>{});
    Bytes<64> secret{};
    assert(!LocalIdentity::validatePrivateKey(secret.data()));
    expand(alice.seed, secret);
    assert(crypto_sign_ed25519_pk_to_curve25519(xpub.data(), b.pub_key) == 0);
    assert(crypto_scalarmult_curve25519(independent.data(), secret.data(), xpub.data()) == 0);
    assert(ab == independent);

    char displayed[65];
    mesh::Utils::toHex(displayed, a.pub_key, 32);
    assert(Prefix(displayed).matches(pub) && Prefix("D75a9").matches(pub));
    assert(!Prefix("d74").matches(pub));
    for (auto bad : std::initializer_list<std::string>{"", "00", "FfA", "aZ", " 1", "0x", std::string(65, '1')}) {
        try { Prefix rejected(bad); assert(false); }
        catch (const std::invalid_argument&) {}
    }
    for (int i = 0; i < 256; ++i) {
        pub[0] = i;
        assert(Prefix("0").matches(pub) == (i > 0 && i < 16));
        assert(Prefix("f").matches(pub) == (i >= 240 && i < 255));
    }
    std::cout << "MeshCore compatibility and prefix tests passed\n";
}
