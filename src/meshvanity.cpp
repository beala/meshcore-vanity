#include "reference.hpp"
#include <charconv>
#include <chrono>
#include <iostream>
#include <string_view>

using namespace vanity;

int main(int argc, char** argv) {
    if (sodium_init() < 0) return 1;
    if (argc != 5 || std::string_view(argv[1]) != "--prefix" ||
        std::string_view(argv[3]) != "--benchmark") {
        std::cerr << "Usage: meshvanity --prefix HEX --benchmark COUNT\n";
        return 2;
    }
    try {
        Prefix prefix(argv[2]);
        uint64_t count = 0;
        std::string_view arg(argv[4]);
        auto parsed = std::from_chars(arg.begin(), arg.end(), count);
        if (parsed.ec != std::errc{} || parsed.ptr != arg.end() || !count)
            throw std::invalid_argument("expected a positive candidate count");

        Bytes<32> seed{}, pub{};
        Bytes<64> expanded{};
        uint64_t matches = 0;
        auto start = std::chrono::steady_clock::now();
        for (uint64_t i = 0; i < count; ++i) {
            // Public, deterministic benchmark inputs. Never save a match.
            for (unsigned j = 0; j < 8; ++j) seed[j] = i >> (8*j);
            expand(seed, expanded);
            if (!derive(expanded, pub)) throw std::runtime_error("public derivation failed");
            matches += prefix.matches(pub);
        }
        std::chrono::duration<double> elapsed = std::chrono::steady_clock::now() - start;
        std::cout << "CPU benchmark only, public inputs\nraw=" << count
                  << " matches=" << matches << " seconds=" << elapsed.count()
                  << " raw/s=" << count / elapsed.count() << '\n';
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
