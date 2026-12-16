// Remote evaluates only public points. This program has no identity writer,
// signing routines, seed or random starting-scalar logic.
#include "avx.hpp"
#include <iostream>
#include <chrono>
int main() try {
    if (sodium_init()<0) return 1;
    std::string tag,origin,prefix;
    unsigned count,threads;
    std::cout << "READY" << std::endl;
    while (std::cin >> tag >> origin >> prefix >> count >> threads) {
        vanity::Bytes<32> pub{};
        if (origin.size()!=64 || threads<1 || threads>32 ||
            sodium_hex2bin(pub.data(),32,origin.data(),64,nullptr,nullptr,nullptr)!=0 ||
            !crypto_core_ed25519_is_valid_point(pub.data())) return 2;
        auto begin=std::chrono::steady_clock::now();
        auto result=search_avx(pub,prefix,count,threads);
        auto ns=std::chrono::duration_cast<std::chrono::nanoseconds>(
                    std::chrono::steady_clock::now()-begin).count();
        std::cout << tag << " " << result.first << " " << result.matches << " "
                  << result.checkpoint << " " << ns << std::endl;
    }
    return 0;
} catch(const std::exception& error) {
    std::cerr << error.what() << '\n';
    return 1;
}
